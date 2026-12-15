"""Bulk Excel case enrichment service for Bengaluru Urban courts."""

from __future__ import annotations

import asyncio
import inspect
import io
import json
import logging
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from sqlalchemy.exc import SQLAlchemyError
from bharat_courts import DistrictCourtClient
from bharat_courts.districtcourts.parser import CaptchaError, ServerError, parse_complex_value

from app.config import settings
from app.ecourts.courts import (
    BENGALURU_COMPLEXES,
    BENGALURU_DISTRICT_CODE,
    BENGALURU_STATE_CODE,
    get_court_complex,
)
from app.ecourts.solver import get_captcha_solver, polite_delay
from app.ecourts.storage import (
    build_case_lookup_key,
    clear_cached_case_records,
    get_bulk_job_record,
    get_cached_case_record,
    resolve_path,
    upsert_bulk_job,
    upsert_case_record,
)

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
EXPORTS_DIR = Path(os.getenv("ECOURTS_EXPORT_DIR", "ecourts_data/exports"))
_DEFAULT_SECONDS_PER_LIVE_ROW = 6.0

OUTPUT_COLUMNS = [
    "case_number",
    "case_type",
    "registration_year",
    "cnr_number",
    "court_name",
    "filing_number",
    "filing_date",
    "registration_date",
    "petitioner_name",
    "respondent_name",
    "advocate_names",
    "previous_hearing_date",
    "next_hearing_date",
    "current_case_stage",
    "case_status",
    "disposal_date",
    "case_history",
    "acts_and_sections",
    "orders_and_judgments",
    "last_retrieved_at",
    "retrieval_status",
    "retrieval_error",
]

CRIMINAL_CASE_TYPES = {"CC", "PCR", "SPLCC", "CRLMC", "CRLMISC", "SC", "MC", "CRL", "CRLA"}

_CASE_TYPE_ALIASES: dict[str, tuple[str, ...]] = {
    "OS": ("OS", "ORIGINALSUIT"),
    "CC": ("CC", "CRIMINALCASE"),
    "PCR": ("PCR", "PRIVATECOMPLAINT", "PRIVATECOMPLAINTREPORT"),
    "CRLMC": ("CRLMC", "CRLMISC", "CRLMP", "CRIMINALMISC"),
    "CRLMISC": ("CRLMISC", "CRLMC", "CRLMP", "CRIMINALMISC"),
    "COMOS": ("COMOS", "COMMERCIALOS", "COMMERCIALORIGINALSUIT"),
    "SPLCC": ("SPLCC", "SPECIALCC", "SPECIALCRIMINALCASE"),
    "SC": ("SC", "SESSIONSCASE"),
    "MC": ("MC", "MISCELLANEOUSCASE", "MISC"),
    "MVC": ("MVC", "MOTORVEHICLECASE"),
    "RA": ("RA", "REGULARAPPEAL"),
    "EX": ("EX", "EXECUTION", "EXECUTIONCASE", "EXECUTIONPETITION"),
    "EP": ("EP", "EX", "EXECUTIONPETITION"),
}

_JOBS: dict[str, dict[str, Any]] = {}


def _public_job_view(job: dict[str, Any]) -> dict[str, Any]:
    view = {k: v for k, v in job.items() if not k.startswith("_")}
    started_at = job.get("_started_at")
    status = job.get("status")

    if status in {"queued", "running"} and isinstance(started_at, (int, float)):
        now = time.monotonic()
        view["elapsed_seconds"] = round(max(now - started_at, 0.0), 1)
        total = int(job.get("total") or 0)
        processed = int(job.get("processed") or 0)
        remaining = max(total - processed, 0)
        if total > 0 and remaining > 0:
            live_started = job.get("_live_started_at")
            live_done = int(job.get("_live_processed") or 0)
            if live_done > 0 and isinstance(live_started, (int, float)):
                avg_sec = max((now - live_started) / live_done, 0.5)
                view["eta_seconds"] = round(remaining * avg_sec, 1)
            else:
                view["eta_seconds"] = round(remaining * _DEFAULT_SECONDS_PER_LIVE_ROW, 1)
        elif total > 0:
            view["eta_seconds"] = 0.0
        else:
            view["eta_seconds"] = None

    return view


def _persist_job(job_id: str, db_path: Path | None = None) -> None:
    job = _JOBS.get(job_id)
    if job is None:
        return
    try:
        upsert_bulk_job(_public_job_view(job), db_path=db_path)
    except (OSError, SQLAlchemyError, ValueError) as exc:
        logger.debug("Could not persist bulk job %s: %s", job_id, exc)


def register_queued_job(job_id: str, total: int = 0) -> dict[str, Any]:
    """Register a queued background bulk enrichment job for live status polling."""
    _JOBS[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "processed": 0,
        "total": total,
        "retrieved_count": 0,
        "cache_hits": 0,
        "current_case": None,
        "current_step": "Queued for processing...",
        "elapsed_seconds": 0.0,
        "eta_seconds": None,
        "download_url": None,
        "_started_at": time.monotonic(),
        "_live_started_at": None,
        "_live_processed": 0,
    }
    _persist_job(job_id)
    return _public_job_view(_JOBS[job_id])


def _load_completed_job_from_disk(
    job_id: str,
    persisted: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    safe_id = Path(job_id).name
    report_path = resolve_path(EXPORTS_DIR) / f"court_report_{safe_id}.xlsx"
    if not report_path.exists():
        return None
    try:
        out_df = pd.read_excel(report_path)
        rows_records = out_df.astype(object).where(pd.notna(out_df), None).to_dict(orient="records")
        retrieved_total = (
            int((out_df["retrieval_status"] == "Retrieved").sum())
            if "retrieval_status" in out_df.columns
            else 0
        )
        return {
            "job_id": safe_id,
            "status": "completed",
            "processed": len(out_df),
            "total": len(out_df),
            "total_rows": len(out_df),
            "retrieved_count": retrieved_total,
            "cache_hits": int(persisted.get("cache_hits") or 0) if persisted else 0,
            "current_case": None,
            "current_step": "Completed",
            "elapsed_seconds": persisted.get("elapsed_seconds") if persisted else None,
            "eta_seconds": 0.0,
            "download_url": f"/api/cases/bulk-enrich/{safe_id}/download",
            "excel_path": str(report_path),
            "rows": rows_records,
        }
    except (OSError, ValueError) as exc:
        logger.debug("Could not reconstruct completed job %s from %s: %s", safe_id, report_path, exc)
        return None


def get_bulk_job(job_id: str) -> dict[str, Any] | None:
    """Return live progress, elapsed time, ETA, and completed payload for a bulk job."""
    job = _JOBS.get(job_id)
    if job is not None:
        return _public_job_view(job)

    safe_id = Path(job_id).name
    persisted = get_bulk_job_record(safe_id)
    disk_completed = _load_completed_job_from_disk(safe_id, persisted=persisted)
    if disk_completed is not None:
        return disk_completed

    if persisted is None:
        return None

    if persisted.get("status") in {"queued", "running"} and persisted.get("pid") != os.getpid():
        persisted["status"] = "failed"
        persisted["current_case"] = None
        persisted["current_step"] = "Failed"
        persisted["eta_seconds"] = None
        persisted["error"] = (
            "Server restarted while job was running. Please re-submit the Excel file."
        )
        try:
            upsert_bulk_job(persisted)
        except (OSError, SQLAlchemyError, ValueError) as exc:
            logger.debug("Could not update interrupted bulk job %s: %s", safe_id, exc)

    return {k: v for k, v in persisted.items() if k not in {"pid", "updated_at"}}


def build_sample_template_bytes() -> bytes:
    """Generate a sample .xlsx workbook with the required bulk enrichment columns."""
    sample_df = pd.DataFrame(
        [
            {"case_type": "O.S.", "case_number": "3719", "year": 2026},
            {"case_type": "C.C.", "case_number": "2167", "year": 2024},
            {"case_type": "Com.O.S.", "case_number": "101", "year": 2025},
        ]
    )
    buf = io.BytesIO()
    sample_df.to_excel(buf, index=False)
    return buf.getvalue()


def list_bulk_reports(export_dir: Path | None = None) -> list[dict[str, Any]]:
    """List generated court_report_*.xlsx files in data/exports newest-first."""
    target_dir = export_dir if export_dir is not None else resolve_path(EXPORTS_DIR)
    if not target_dir.exists():
        return []

    reports: list[dict[str, Any]] = []
    files = sorted(
        target_dir.glob("court_report_*.xlsx"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for file_path in files:
        stat = file_path.stat()
        job_id = file_path.stem.removeprefix("court_report_")
        job = _JOBS.get(job_id)

        total_rows: int | None = None
        retrieved_count: int | None = None
        cache_hits: int | None = None

        if job and job.get("status") == "completed":
            total_rows = int(job.get("total_rows") or job.get("total") or 0)
            retrieved_count = int(job.get("retrieved_count") or 0)
            cache_hits = int(job.get("cache_hits") or 0)
        else:
            try:
                summary_df = pd.read_excel(file_path, usecols=["retrieval_status"])
                total_rows = len(summary_df)
                retrieved_count = int((summary_df["retrieval_status"] == "Retrieved").sum())
            except (OSError, ValueError, KeyError) as exc:
                logger.debug("Could not read summary metadata from %s: %s", file_path, exc)

        reports.append(
            {
                "job_id": job_id,
                "filename": file_path.name,
                "size_bytes": stat.st_size,
                "created_at": datetime.fromtimestamp(stat.st_mtime, tz=IST).isoformat(
                    timespec="seconds"
                ),
                "download_url": f"/api/cases/bulk-enrich/{job_id}/download",
                "total_rows": total_rows,
                "retrieved_count": retrieved_count,
                "cache_hits": cache_hits,
            }
        )

    return reports


def clear_bulk_data(
    *,
    clear_reports: bool = True,
    db_path: Path | None = None,
    export_dir: Path | None = None,
) -> dict[str, int]:
    """Clear SQLite bulk case cache, job state, and optionally generated .xlsx reports."""
    counts = clear_cached_case_records(db_path=db_path)
    _JOBS.clear()
    deleted_reports = 0
    if clear_reports:
        target_dir = export_dir if export_dir is not None else resolve_path(EXPORTS_DIR)
        if target_dir.exists():
            for file_path in target_dir.glob("court_report_*.xlsx"):
                try:
                    file_path.unlink()
                    deleted_reports += 1
                except OSError as exc:
                    logger.debug("Could not remove %s: %s", file_path, exc)
    return {
        **counts,
        "deleted_reports": deleted_reports,
    }


def _canon_type(val: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(val or "").upper())


def _clean_num_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    s = str(val).strip()
    return s.removesuffix(".0")


def _clean_case_number(val: Any) -> str:
    """Extract numeric case number even if a row contains 'C.C/2167/2024'."""
    s = _clean_num_str(val)
    if "/" in s:
        parts = [p.strip() for p in s.split("/") if p.strip()]
        if len(parts) >= 2 and parts[1].isdigit():
            return parts[1]
        for p in parts:
            if p.isdigit() and len(p) != 4:
                return p
    digits_only = re.sub(r"\D", "", s)
    return digits_only or s


def _candidate_complexes(requested_complex: str | None, case_type: str) -> list[str]:
    if requested_complex and requested_complex.strip().lower() not in {"", "auto", "all"}:
        try:
            cfg = get_court_complex(requested_complex)
        except KeyError as exc:
            raise ValueError(str(exc)) from exc
        return [cfg.key]

    canon = _canon_type(case_type)
    if canon in CRIMINAL_CASE_TYPES:
        return ["cmm", "small_causes", "mayo_hall", "city_civil", "nyaya_degula"]
    return ["city_civil", "commercial_court", "small_causes", "nyaya_degula", "mayo_hall", "cmm"]


async def _retry_ecourts(coro_factory, retries: int = 3, base_delay: float = 2.0):
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            return await coro_factory()
        except ServerError as exc:
            msg = str(exc).lower()
            if any(phrase in msg for phrase in ("should be numeric", "invalid", "select")):
                raise
            last_exc = exc
            logger.warning("Bulk enrichment retry %d/%d: %s", attempt, retries, exc)
            if attempt < retries:
                await asyncio.sleep(base_delay * attempt)
        except (CaptchaError, httpx.HTTPError) as exc:
            last_exc = exc
            logger.warning("Bulk enrichment retry %d/%d: %s", attempt, retries, exc)
            if attempt < retries:
                await asyncio.sleep(base_delay * attempt)
    assert last_exc is not None
    raise last_exc


def _resolve_case_type_code(case_types_map: Any, target_type: str) -> str | None:
    """Resolve a human case type (e.g. 'OS', 'O.S.', 'Com.O.S.') to eCourts dropdown code."""
    target_canon = _canon_type(target_type)
    if not target_canon:
        return None

    items: list[tuple[str, str]] = []
    if isinstance(case_types_map, dict):
        items = [(str(k).strip(), str(v).strip()) for k, v in case_types_map.items()]
    else:
        for obj in case_types_map or []:
            code = str(getattr(obj, "value", getattr(obj, "code", ""))).strip()
            label = str(getattr(obj, "name", getattr(obj, "label", obj))).strip()
            if code:
                items.append((code, label))

    parsed: list[tuple[str, str, str]] = []
    for code, label in items:
        prefix = re.split(r"\s*[-–(]\s*", label, maxsplit=1)[0].strip()
        parsed.append((code, _canon_type(prefix), _canon_type(label)))

    for code, _, label_canon in parsed:
        if _canon_type(code) == target_canon or label_canon == target_canon:
            return code

    for code, prefix_canon, _ in parsed:
        if prefix_canon == target_canon:
            return code

    aliases = _CASE_TYPE_ALIASES.get(target_canon, ())
    if aliases:
        for code, prefix_canon, label_canon in parsed:
            if prefix_canon in aliases or any(alias == label_canon for alias in aliases):
                return code

    for code, prefix_canon, label_canon in parsed:
        if prefix_canon.startswith(target_canon) or label_canon.startswith(target_canon):
            return code

    for code, _, label_canon in parsed:
        if target_canon in label_canon:
            return code

    return None


def _build_case_number_kwargs(
    fn,
    state_code: str,
    dist_code: str,
    complex_code: str,
    est_code: str,
    case_type_code: str,
    case_number: str,
    year: str,
) -> dict[str, Any]:
    """Bind arguments safely to whatever parameter names bharat-courts exposes."""
    params = inspect.signature(fn).parameters
    num_str = str(case_number).strip()
    yr_str = str(year).strip()

    candidates: dict[str, Any] = {
        "state_code": state_code,
        "dist_code": dist_code,
        "district_code": dist_code,
        "court_complex_code": complex_code,
        "complex_code": complex_code,
        "est_code": est_code,
        "establishment_code": est_code,
        "case_type": case_type_code,
        "case_type_code": case_type_code,
        "case_number": num_str,
        "case_no": num_str,
        "year": yr_str,
        "reg_year": yr_str,
        "registration_year": yr_str,
    }
    return {k: v for k, v in candidates.items() if k in params}


def _to_dict(obj: Any) -> dict[str, Any]:
    if obj is None:
        return {}
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if isinstance(obj, dict):
        return obj
    return vars(obj)


def _extract_parties_and_advocates(detail: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
    """Extract petitioner, respondent, and deduplicated advocate names across CaseInfo/CaseDetail."""
    pet_list = detail.get("petitioners")
    resp_list = detail.get("respondents")

    pet_name = detail.get("petitioner_name") or detail.get("petitioner") or None
    if not pet_name and isinstance(pet_list, list):
        names = [str(p.get("name") or "").strip() for p in pet_list if isinstance(p, dict) and p.get("name")]
        pet_name = "; ".join(names) or None

    resp_name = detail.get("respondent_name") or detail.get("respondent") or None
    if not resp_name and isinstance(resp_list, list):
        names = [str(r.get("name") or "").strip() for r in resp_list if isinstance(r, dict) and r.get("name")]
        resp_name = "; ".join(names) or None

    advocates = detail.get("advocate_names")
    adv_items: list[str] = []
    if isinstance(advocates, (list, tuple)):
        adv_items.extend(str(a).strip() for a in advocates if str(a).strip())
    elif isinstance(advocates, str) and advocates.strip():
        adv_items.append(advocates.strip())

    for group in (pet_list, resp_list):
        if isinstance(group, list):
            for entry in group:
                if isinstance(entry, dict):
                    adv = str(entry.get("advocate") or "").strip()
                    if adv and adv not in adv_items:
                        adv_items.append(adv)

    advocates_str = ", ".join(adv_items) or None
    return pet_name, resp_name, advocates_str


def _format_acts(acts_val: Any) -> str | None:
    if not acts_val:
        return None
    if isinstance(acts_val, str):
        return acts_val.strip() or None
    if isinstance(acts_val, list):
        formatted: list[str] = []
        for item in acts_val:
            if isinstance(item, dict):
                act = str(item.get("act") or "").strip()
                sections = str(item.get("sections") or "").strip()
                if act and sections:
                    formatted.append(f"{act} ({sections})")
                elif act or sections:
                    formatted.append(act or sections)
            elif str(item).strip():
                formatted.append(str(item).strip())
        return "; ".join(formatted) or None
    return json.dumps(acts_val, ensure_ascii=False)


def _extract_previous_hearing(
    detail: dict[str, Any], history: Any, next_hearing: str | None = None
) -> str | None:
    prev = detail.get("previous_hearing_date")
    if prev:
        return str(prev).strip() or None
    if isinstance(history, list) and history:
        candidates: list[str] = []
        for entry in history:
            if not isinstance(entry, dict):
                continue
            b_dt = entry.get("business_date")
            h_dt = entry.get("hearing_date")
            if b_dt:
                candidates.append(str(b_dt).strip())
            elif h_dt and str(h_dt).strip() != str(next_hearing or "").strip():
                candidates.append(str(h_dt).strip())
        if candidates:
            # Prefer ISO/chronological maximum when formatted YYYY-MM-DD; otherwise first (newest) entry.
            iso_dates = [c for c in candidates if re.match(r"^\d{4}-\d{2}-\d{2}$", c)]
            return max(iso_dates) if iso_dates else candidates[0]
    return None


def _extract_stage_from_history(history: Any) -> str | None:
    if not isinstance(history, list):
        return None
    for entry in history:
        if isinstance(entry, dict):
            purpose = str(entry.get("purpose") or "").strip()
            if purpose and purpose.lower() != "disposed":
                return purpose
    return None


def _format_enriched_row(
    raw_type: str,
    raw_number: str,
    raw_year: str,
    detail: dict[str, Any] | None,
    error_msg: str | None = None,
) -> dict[str, Any]:
    now_ist = datetime.now(IST).isoformat(timespec="seconds")
    formatted_case_no = f"{raw_type}/{raw_number}/{raw_year}".strip("/")

    if not detail:
        return {
            "case_number": formatted_case_no,
            "case_type": raw_type,
            "case_number_raw": raw_number,
            "registration_year": int(raw_year) if raw_year.isdigit() else raw_year,
            "cnr_number": None,
            "court_name": None,
            "filing_number": None,
            "filing_date": None,
            "registration_date": None,
            "petitioner_name": None,
            "respondent_name": None,
            "advocate_names": None,
            "previous_hearing_date": None,
            "next_hearing_date": None,
            "current_case_stage": None,
            "case_status": None,
            "disposal_date": None,
            "case_history": None,
            "acts_and_sections": None,
            "orders_and_judgments": None,
            "last_retrieved_at": now_ist,
            "retrieval_status": "Failed" if error_msg else "Not Found",
            "retrieval_error": error_msg,
        }

    disposal_date = detail.get("disposal_date") or detail.get("decision_date") or None
    next_hearing = detail.get("next_hearing_date") or None
    raw_status = str(detail.get("case_status") or detail.get("status") or "").strip()
    inferred_status = raw_status or ("Disposed" if disposal_date else "Pending")

    history = detail.get("case_history")
    if history is None:
        history = detail.get("history")
    history_str = (
        json.dumps(history, ensure_ascii=False)
        if isinstance(history, (list, dict)) and history
        else (str(history) if isinstance(history, str) and history.strip() else None)
    )

    orders = detail.get("orders_and_judgments")
    if orders is None:
        orders = detail.get("orders")
    orders_str = (
        json.dumps(orders, ensure_ascii=False)
        if isinstance(orders, (list, dict)) and orders
        else (str(orders) if isinstance(orders, str) and orders.strip() else None)
    )

    pet_name, resp_name, advocates_str = _extract_parties_and_advocates(detail)
    prev_hearing = _extract_previous_hearing(detail, history, next_hearing=next_hearing)
    acts_str = _format_acts(detail.get("acts_and_sections") or detail.get("acts"))
    stage = (
        detail.get("current_case_stage")
        or detail.get("case_stage")
        or detail.get("purpose")
        or (None if disposal_date else _extract_stage_from_history(history))
        or None
    )

    judges = detail.get("judges")
    judges_str = ", ".join(str(j).strip() for j in judges if str(j).strip()) if isinstance(judges, list) else None
    court_name = (
        detail.get("court_name")
        or detail.get("court_number_and_judge")
        or detail.get("judge_name")
        or judges_str
        or None
    )

    return {
        "case_number": detail.get("case_number") or detail.get("registration_number") or formatted_case_no,
        "case_type": raw_type,
        "case_number_raw": raw_number,
        "registration_year": int(raw_year) if raw_year.isdigit() else raw_year,
        "cnr_number": detail.get("cnr_number") or detail.get("cnr") or None,
        "court_name": court_name,
        "filing_number": detail.get("filing_number") or None,
        "filing_date": detail.get("filing_date") or None,
        "registration_date": detail.get("registration_date") or None,
        "petitioner_name": pet_name,
        "respondent_name": resp_name,
        "advocate_names": advocates_str,
        "previous_hearing_date": prev_hearing,
        "next_hearing_date": next_hearing,
        "current_case_stage": stage,
        "case_status": inferred_status,
        "disposal_date": disposal_date,
        "case_history": history_str,
        "acts_and_sections": acts_str,
        "orders_and_judgments": orders_str,
        "last_retrieved_at": detail.get("last_retrieved_at") or now_ist,
        "retrieval_status": "Retrieved",
        "retrieval_error": None,
    }


def _from_cache_row(cached: dict[str, Any], raw_type: str, raw_number: str, raw_year: str) -> dict[str, Any]:
    return {
        "case_number": cached.get("case_number_formatted") or f"{raw_type}/{raw_number}/{raw_year}",
        "case_type": cached.get("case_type") or raw_type,
        "case_number_raw": raw_number,
        "registration_year": int(raw_year) if raw_year.isdigit() else raw_year,
        "cnr_number": cached.get("cnr_number"),
        "court_name": cached.get("court_name"),
        "filing_number": cached.get("filing_number"),
        "filing_date": cached.get("filing_date"),
        "registration_date": cached.get("registration_date"),
        "petitioner_name": cached.get("petitioner_name"),
        "respondent_name": cached.get("respondent_name"),
        "advocate_names": cached.get("advocate_names"),
        "previous_hearing_date": cached.get("previous_hearing_date"),
        "next_hearing_date": cached.get("next_hearing_date"),
        "current_case_stage": cached.get("current_case_stage"),
        "case_status": cached.get("case_status"),
        "disposal_date": cached.get("disposal_date"),
        "case_history": cached.get("case_history"),
        "acts_and_sections": cached.get("acts_and_sections"),
        "orders_and_judgments": cached.get("orders_and_judgments"),
        "last_retrieved_at": cached.get("last_retrieved_at"),
        "retrieval_status": cached.get("retrieval_status") or "Retrieved",
        "retrieval_error": cached.get("retrieval_error"),
    }


def _read_excel_bytes(excel_bytes: bytes, sheet_name: str | int, filename: str | None) -> pd.DataFrame:
    if filename and filename.lower().endswith(".xls"):
        try:
            return pd.read_excel(io.BytesIO(excel_bytes), sheet_name=sheet_name, engine="xlrd")
        except (OSError, ValueError, ImportError) as exc:
            logger.debug("xlrd read fallback for %s: %s", filename, exc)
    return pd.read_excel(io.BytesIO(excel_bytes), sheet_name=sheet_name)


def _find_cached_record(
    complex_key: str | None,
    raw_type: str,
    raw_num: str,
    raw_year: str,
    max_cache_age_hours: float,
    db_path: Path | None,
) -> tuple[str, dict[str, Any] | None]:
    primary_key = build_case_lookup_key(complex_key, raw_type, raw_num, raw_year)
    cached = get_cached_case_record(primary_key, max_age_hours=max_cache_age_hours, db_path=db_path)
    if cached:
        return primary_key, cached

    if not complex_key or complex_key.strip().lower() in {"", "auto", "all"}:
        for candidate_key in _candidate_complexes(complex_key, raw_type):
            alt_key = build_case_lookup_key(candidate_key, raw_type, raw_num, raw_year)
            cached = get_cached_case_record(
                alt_key, max_age_hours=max_cache_age_hours, db_path=db_path
            )
            if cached:
                return primary_key, cached

    return primary_key, None


async def enrich_cases_from_excel(
    excel_bytes: bytes,
    sheet_name: str | int = 0,
    complex_key: str | None = "auto",
    max_cache_age_hours: float = 24.0,
    job_id: str | None = None,
    *,
    filename: str | None = None,
    db_path: Path | None = None,
    export_dir: Path | None = None,
) -> dict[str, Any]:
    """Enrich case_type, case_number, year rows with zero manual CAPTCHAs and export .xlsx."""
    active_job_id = job_id or uuid.uuid4().hex[:8]
    existing_job = _JOBS.get(active_job_id)
    started_at = (
        existing_job.get("_started_at")
        if existing_job and isinstance(existing_job.get("_started_at"), (int, float))
        else time.monotonic()
    )

    _JOBS[active_job_id] = {
        "job_id": active_job_id,
        "status": "running",
        "processed": 0,
        "total": 0,
        "retrieved_count": 0,
        "cache_hits": 0,
        "current_case": None,
        "current_step": "Parsing Excel workbook...",
        "elapsed_seconds": 0.0,
        "eta_seconds": None,
        "download_url": None,
        "_started_at": started_at,
        "_live_started_at": None,
        "_live_processed": 0,
    }
    _persist_job(active_job_id, db_path=db_path)

    try:
        input_df = _read_excel_bytes(excel_bytes, sheet_name=sheet_name, filename=filename)
        col_map = {re.sub(r"[^a-z0-9]+", "", str(c).strip().lower()): c for c in input_df.columns}

        type_col = col_map.get("casetype") or col_map.get("type")
        num_col = (
            col_map.get("casenumber")
            or col_map.get("casenum")
            or col_map.get("caseno")
            or col_map.get("number")
            or col_map.get("num")
        )
        year_col = (
            col_map.get("year")
            or col_map.get("registrationyear")
            or col_map.get("caseyear")
            or col_map.get("regyear")
        )
        cnr_col = col_map.get("cnrnumber") or col_map.get("cnr")
        party_col = (
            col_map.get("partyname")
            or col_map.get("party")
            or col_map.get("petitioner")
            or col_map.get("petitionername")
            or col_map.get("respondent")
            or col_map.get("respondentname")
        )
        row_complex_col = col_map.get("complexkey") or col_map.get("complex")
        est_col = col_map.get("estcode") or col_map.get("establishment") or col_map.get("courtname")

        if not ((type_col and num_col and year_col) or cnr_col):
            raise ValueError(
                f"Excel must contain case_type, case_number, and year columns (or cnr_number). Found: {list(input_df.columns)}"
            )

        # Validate explicit complex_key upfront before processing rows.
        if complex_key and complex_key.strip().lower() not in {"", "auto", "all"}:
            _candidate_complexes(complex_key, "")

        if len(input_df) > settings.max_bulk_rows:
            raise ValueError(
                f"Excel file contains {len(input_df)} rows, exceeding the maximum allowed {settings.max_bulk_rows} rows."
            )

        total_rows = len(input_df)
        _JOBS[active_job_id]["total"] = total_rows
        _persist_job(active_job_id, db_path=db_path)

        solver = get_captcha_solver()
        case_type_cache: dict[tuple[str, str], Any] = {}
        complex_est_cache: dict[str, tuple[str, list[str]]] = {}
        enriched_rows: list[dict[str, Any]] = []
        client_initialized = False

        async with DistrictCourtClient(captcha_solver=solver) as client:
            search_fn = getattr(client, "case_status", None) or getattr(
                client, "case_status_by_number", None
            )
            if search_fn is None:
                raise RuntimeError("DistrictCourtClient exposes neither case_status nor case_status_by_number")

            for idx, (_, row) in enumerate(input_df.iterrows(), start=1):
                raw_type = _clean_num_str(row[type_col]) if type_col else ""
                raw_num = _clean_case_number(row[num_col]) if num_col else ""
                raw_year = _clean_num_str(row[year_col]) if year_col else ""
                raw_cnr = re.sub(r"[^A-Za-z0-9]", "", _clean_num_str(row[cnr_col])).upper() if cnr_col else ""
                row_party_hint = _clean_num_str(row[party_col]).lower() if party_col else ""
                row_complex_hint = _clean_num_str(row[row_complex_col]) if row_complex_col else ""
                row_est_hint = _clean_num_str(row[est_col]) if est_col else ""
                row_complex = row_complex_hint or complex_key
                case_label = (
                    raw_cnr
                    if (raw_cnr and not (raw_type and raw_num and raw_year))
                    else (f"{raw_type}/{raw_num}/{raw_year}".strip("/") or f"Row {idx}")
                )

                _JOBS[active_job_id]["current_case"] = case_label
                _JOBS[active_job_id]["current_step"] = f"Checking SQLite cache for {case_label}..."

                if not ((raw_type and raw_num and raw_year) or len(raw_cnr) == 16):
                    enriched_rows.append(
                        _format_enriched_row(
                            raw_type,
                            raw_num,
                            raw_year,
                            None,
                            "Missing case_type, case_number, or year",
                        )
                    )
                    _JOBS[active_job_id]["processed"] = idx
                    _persist_job(active_job_id, db_path=db_path)
                    continue

                cache_key_id = raw_cnr if len(raw_cnr) == 16 else raw_num
                lookup_key, cached = _find_cached_record(
                    row_complex,
                    raw_type or "CNR",
                    cache_key_id,
                    raw_year,
                    max_cache_age_hours=max_cache_age_hours,
                    db_path=db_path,
                )
                if cached and not row_party_hint and not row_est_hint:
                    enriched_rows.append(_from_cache_row(cached, raw_type, raw_num, raw_year))
                    _JOBS[active_job_id]["processed"] = idx
                    _JOBS[active_job_id]["retrieved_count"] += 1
                    _JOBS[active_job_id]["cache_hits"] += 1
                    _persist_job(active_job_id, db_path=db_path)
                    continue

                if _JOBS[active_job_id]["_live_started_at"] is None:
                    _JOBS[active_job_id]["_live_started_at"] = time.monotonic()

                if len(raw_cnr) == 16 and hasattr(client, "case_status_by_cnr"):
                    _JOBS[active_job_id]["current_step"] = f"Querying eCourts by CNR {raw_cnr}..."
                    found_detail = None
                    last_err = None
                    matched_complex = row_complex if row_complex and row_complex != "auto" else None
                    try:
                        await polite_delay()
                        cnr_res = await _retry_ecourts(
                            lambda cnr=raw_cnr: client.case_status_by_cnr(cnr)
                        )
                        found_detail = _to_dict(cnr_res)
                    except (
                        CaptchaError,
                        ServerError,
                        httpx.HTTPError,
                        ValueError,
                        RuntimeError,
                    ) as exc:
                        last_err = str(exc)

                    formatted = _format_enriched_row(raw_type, raw_num, raw_year, found_detail, last_err)
                    if formatted["retrieval_status"] == "Retrieved":
                        upsert_case_record(lookup_key, matched_complex, formatted, db_path=db_path)
                        _JOBS[active_job_id]["retrieved_count"] += 1
                    enriched_rows.append(formatted)
                    _JOBS[active_job_id]["processed"] = idx
                    _JOBS[active_job_id]["_live_processed"] += 1
                    _persist_job(active_job_id, db_path=db_path)
                    continue

                if not client_initialized:
                    _JOBS[active_job_id]["current_step"] = "Connecting to eCourts portal..."
                    live_complexes = await _retry_ecourts(
                        lambda: client.list_complexes(
                            state_code=BENGALURU_STATE_CODE,
                            dist_code=BENGALURU_DISTRICT_CODE,
                        )
                    )
                    for c_key, cfg in BENGALURU_COMPLEXES.items():
                        matched_val: str | None = None
                        if isinstance(live_complexes, dict):
                            matched_val = next(
                                (
                                    str(val)
                                    for val, label in live_complexes.items()
                                    if cfg.complex_code in str(val)
                                    or cfg.short_name.lower() in str(label).lower()
                                ),
                                None,
                            )
                        else:
                            matched_obj = next(
                                (
                                    c
                                    for c in live_complexes
                                    if cfg.complex_code in str(getattr(c, "value", c))
                                    or cfg.short_name.lower() in str(getattr(c, "name", c)).lower()
                                ),
                                None,
                            )
                            if matched_obj is not None:
                                matched_val = str(getattr(matched_obj, "value", matched_obj))

                        if matched_val:
                            parsed_code, est_codes, needs_est = parse_complex_value(matched_val)
                            est_list = (
                                list(est_codes)
                                if (needs_est and est_codes)
                                else (list(cfg.establishment_codes) if cfg.establishment_codes else [""])
                            )
                            complex_est_cache[c_key] = (parsed_code, est_list)
                        else:
                            complex_est_cache[c_key] = (
                                cfg.complex_code,
                                list(cfg.establishment_codes or [""]),
                            )
                    client_initialized = True

                found_detail = None
                matched_complex = None
                last_err = None

                for c_key in _candidate_complexes(row_complex, raw_type):
                    _JOBS[active_job_id]["current_step"] = (
                        f"Querying eCourts ({c_key}) for {case_label}..."
                    )
                    parsed_complex_code, est_list = complex_est_cache[c_key]
                    ordered_ests = list(est_list)
                    if row_est_hint and row_est_hint in ordered_ests:
                        ordered_ests = [row_est_hint]
                    for est_code in ordered_ests:
                        cache_key = (c_key, est_code)
                        if cache_key not in case_type_cache:
                            try:
                                await polite_delay()
                                case_type_cache[cache_key] = await _retry_ecourts(
                                    lambda code=parsed_complex_code, est=est_code: client.list_case_types(
                                        state_code=BENGALURU_STATE_CODE,
                                        dist_code=BENGALURU_DISTRICT_CODE,
                                        court_complex_code=code,
                                        est_code=est,
                                    )
                                )
                            except (
                                CaptchaError,
                                ServerError,
                                httpx.HTTPError,
                                ValueError,
                                RuntimeError,
                            ) as exc:
                                logger.debug(
                                    "Case type lookup failed for %s est=%s: %s",
                                    c_key,
                                    est_code,
                                    exc,
                                )
                                case_type_cache[cache_key] = {}

                        resolved_type_code = _resolve_case_type_code(
                            case_type_cache[cache_key], raw_type
                        )
                        if not resolved_type_code:
                            continue

                        try:
                            await polite_delay()
                            call_kwargs = _build_case_number_kwargs(
                                search_fn,
                                state_code=BENGALURU_STATE_CODE,
                                dist_code=BENGALURU_DISTRICT_CODE,
                                complex_code=parsed_complex_code,
                                est_code=est_code,
                                case_type_code=resolved_type_code,
                                case_number=raw_num,
                                year=raw_year,
                            )
                            matches = await _retry_ecourts(lambda kw=call_kwargs: search_fn(**kw))
                            if matches:
                                match_list = matches if isinstance(matches, list) else [matches]
                                selected_match = None
                                if row_party_hint:
                                    for m in match_list:
                                        m_dict = _to_dict(m)
                                        parties_blob = (
                                            f"{m_dict.get('petitioner', '')} "
                                            f"{m_dict.get('respondent', '')}"
                                        ).lower()
                                        if row_party_hint in parties_blob:
                                            selected_match = m_dict
                                            break
                                    if selected_match is None:
                                        continue
                                else:
                                    selected_match = _to_dict(match_list[0])

                                found_detail = selected_match
                                matched_complex = c_key
                                cnr_val = str(found_detail.get("cnr_number") or "").strip()
                                if cnr_val and hasattr(client, "case_status_by_cnr"):
                                    try:
                                        await polite_delay()
                                        full_res = await _retry_ecourts(
                                            lambda cnr=cnr_val: client.case_status_by_cnr(cnr)
                                        )
                                        cnr_dict = {
                                            k: v
                                            for k, v in _to_dict(full_res).items()
                                            if v not in (None, "", [])
                                        }
                                        found_detail = {**found_detail, **cnr_dict}
                                    except (
                                        CaptchaError,
                                        ServerError,
                                        httpx.HTTPError,
                                        ValueError,
                                        RuntimeError,
                                    ) as exc:
                                        logger.debug(
                                            "CNR detail enrichment skipped for %s: %s", cnr_val, exc
                                        )
                                break
                        except (
                            CaptchaError,
                            ServerError,
                            httpx.HTTPError,
                            ValueError,
                            RuntimeError,
                        ) as exc:
                            last_err = str(exc)

                    if found_detail:
                        break

                formatted = _format_enriched_row(raw_type, raw_num, raw_year, found_detail, last_err)
                if formatted["retrieval_status"] == "Retrieved":
                    upsert_case_record(lookup_key, matched_complex, formatted, db_path=db_path)
                    if matched_complex and lookup_key != build_case_lookup_key(
                        matched_complex, raw_type, raw_num, raw_year
                    ):
                        upsert_case_record(
                            build_case_lookup_key(matched_complex, raw_type, raw_num, raw_year),
                            matched_complex,
                            formatted,
                            db_path=db_path,
                        )
                    _JOBS[active_job_id]["retrieved_count"] += 1

                enriched_rows.append(formatted)
                _JOBS[active_job_id]["processed"] = idx
                _JOBS[active_job_id]["_live_processed"] += 1
                _persist_job(active_job_id, db_path=db_path)

        _JOBS[active_job_id]["current_case"] = None
        _JOBS[active_job_id]["current_step"] = "Generating 22-column .xlsx report..."

        out_df = pd.DataFrame(enriched_rows, columns=OUTPUT_COLUMNS)
        target_export_dir = export_dir if export_dir is not None else resolve_path(EXPORTS_DIR)
        target_export_dir.mkdir(parents=True, exist_ok=True)
        out_path = target_export_dir / f"court_report_{active_job_id}.xlsx"
        out_df.to_excel(out_path, index=False)

        download_url = f"/api/cases/bulk-enrich/{active_job_id}/download"
        rows_records = out_df.astype(object).where(pd.notna(out_df), None).to_dict(orient="records")
        retrieved_total = int((out_df["retrieval_status"] == "Retrieved").sum())
        elapsed_total = round(max(time.monotonic() - started_at, 0.0), 1)

        try:
            from src.cloud_push import push_case_records

            retrieved_payloads = [
                {
                    "lookup_key": build_case_lookup_key(
                        None,
                        str(r.get("case_type") or ""),
                        str(r.get("case_number") or ""),
                        str(r.get("registration_year") or ""),
                    ),
                    "case_type": r.get("case_type"),
                    "case_number_formatted": r.get("case_number"),
                    "registration_year": r.get("registration_year"),
                    "cnr_number": r.get("cnr_number"),
                    "court_name": r.get("court_name"),
                    "filing_number": r.get("filing_number"),
                    "filing_date": r.get("filing_date"),
                    "registration_date": r.get("registration_date"),
                    "petitioner_name": r.get("petitioner_name"),
                    "respondent_name": r.get("respondent_name"),
                    "advocate_names": r.get("advocate_names"),
                    "previous_hearing_date": r.get("previous_hearing_date"),
                    "next_hearing_date": r.get("next_hearing_date"),
                    "current_case_stage": r.get("current_case_stage"),
                    "case_status": r.get("case_status"),
                    "disposal_date": r.get("disposal_date"),
                    "case_history": r.get("case_history"),
                    "acts_and_sections": r.get("acts_and_sections"),
                    "orders_and_judgments": r.get("orders_and_judgments"),
                    "last_retrieved_at": r.get("last_retrieved_at"),
                    "retrieval_status": r.get("retrieval_status"),
                    "retrieval_error": r.get("retrieval_error"),
                }
                for r in rows_records
                if r.get("retrieval_status") == "Retrieved"
            ]
            if retrieved_payloads:
                await asyncio.to_thread(push_case_records, retrieved_payloads)
        except Exception as exc:
            logger.warning("Cloud auto-push hook failed after bulk enrichment: %s", exc)

        result = {
            "job_id": active_job_id,
            "total_rows": len(out_df),
            "retrieved_count": retrieved_total,
            "cache_hits": _JOBS[active_job_id]["cache_hits"],
            "excel_path": str(out_path),
            "download_url": download_url,
            "rows": rows_records,
        }
        _JOBS[active_job_id].update(
            {
                "status": "completed",
                "current_case": None,
                "current_step": "Completed",
                "elapsed_seconds": elapsed_total,
                "eta_seconds": 0.0,
                "download_url": download_url,
                "total_rows": len(out_df),
                "retrieved_count": retrieved_total,
                "excel_path": str(out_path),
                "rows": rows_records,
            }
        )
        _persist_job(active_job_id, db_path=db_path)
        return result
    except Exception as exc:
        elapsed_total = round(max(time.monotonic() - started_at, 0.0), 1)
        _JOBS[active_job_id].update(
            {
                "status": "failed",
                "current_case": None,
                "current_step": "Failed",
                "elapsed_seconds": elapsed_total,
                "eta_seconds": None,
                "error": str(exc),
            }
        )
        _persist_job(active_job_id, db_path=db_path)
        raise
