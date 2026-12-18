"""PostgreSQL persistence and JSON snapshot helpers for Bengaluru eCourts data."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db import get_session, init_db as init_app_db
from app.ecourts.courts import list_court_complexes
from app.orm_models import (
    EcourtsAutoSyncConfigModel,
    EcourtsBulkJobModel,
    EcourtsCaseRecordModel,
    EcourtsCauselistEntryModel,
    EcourtsSyncBoardModel,
    EcourtsTrackedCaseModel,
)

IST = timezone(timedelta(hours=5, minutes=30))
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(os.getenv("ECOURTS_DATA_DIR", "ecourts_data"))
CAUSELIST_DIR = Path(os.getenv("ECOURTS_CAUSELIST_DIR", "ecourts_data/causelists"))

VERSUS_SPLIT_RE = re.compile(
    r"(?:\b(?:versus|v/s|vs\.?)\b|(?<=[A-Za-z0-9.)])versus(?=[A-Z0-9(]))",
    flags=re.IGNORECASE,
)


def resolve_path(path: Path) -> Path:
    """Resolve relative storage paths against the backend project root."""
    if path.is_absolute() or path.exists():
        return path
    return PROJECT_ROOT / path


def resolve_causelist_dir(causelist_dir: Path | None = None) -> Path:
    if causelist_dir is not None:
        return causelist_dir
    return resolve_path(CAUSELIST_DIR)


def split_parties(petitioner: str, respondent: str, fallback_parties: str = "") -> tuple[str, str]:
    pet = petitioner.strip()
    resp = respondent.strip()
    if not pet and fallback_parties:
        pet = fallback_parties.strip()
    if pet and not resp:
        parts = VERSUS_SPLIT_RE.split(pet, maxsplit=1)
        if len(parts) == 2:
            pet = parts[0].strip(" -:")
            resp = parts[1].strip(" -:")
    return pet, resp


def init_db(db_path: Any = None) -> None:
    """Ensure unified PostgreSQL tables (including eCourts tables) are initialized."""
    del db_path
    init_app_db()


def _model_to_dict(obj: Any) -> dict[str, Any]:
    return {col.key: getattr(obj, col.key) for col in obj.__table__.columns}


def _build_entry_mappings(
    causelist_date: str,
    complex_key: str,
    rows: list[dict[str, Any]],
    now_ist: str,
) -> list[dict[str, Any]]:
    mappings: list[dict[str, Any]] = []
    for r in rows:
        pet, resp = split_parties(
            str(r.get("petitioner") or ""),
            str(r.get("respondent") or ""),
            str(r.get("parties") or ""),
        )
        serial_val = str(r.get("serial_number") or r.get("sr_no") or "")
        adv_pet = str(r.get("advocate_petitioner") or r.get("advocate") or "")
        adv_resp = str(r.get("advocate_respondent") or "")
        mappings.append(
            {
                "causelist_date": causelist_date,
                "complex_key": complex_key,
                "est_code": str(r.get("est_code") or ""),
                "court_no": str(r.get("court_no") or r.get("court_number") or ""),
                "court_hall": str(r.get("court_hall") or ""),
                "judge_name": str(r.get("judge_name") or r.get("judge") or ""),
                "list_type": str(r.get("list_type") or ""),
                "serial_number": serial_val,
                "case_number": str(r.get("case_number") or ""),
                "case_type": str(r.get("case_type") or ""),
                "petitioner": pet,
                "respondent": resp,
                "advocate_petitioner": adv_pet,
                "advocate_respondent": adv_resp,
                "next_hearing_date": str(r.get("next_hearing_date") or ""),
                "purpose": str(r.get("purpose") or ""),
                "raw_json": json.dumps(r, ensure_ascii=False),
                "synced_at": now_ist,
            }
        )
    return mappings


def save_causelist_board_rows(
    causelist_date: str,
    complex_key: str,
    est_code: str,
    court_no: str,
    list_type: str,
    rows: list[dict[str, Any]],
    *,
    db_path: Any = None,
) -> int:
    """Persist one court board's rows immediately in PostgreSQL without disturbing other boards."""
    del db_path
    now_ist = datetime.now(IST).isoformat(timespec="seconds")
    norm_list_type = list_type.strip().upper()
    with get_session() as session:
        session.execute(
            delete(EcourtsCauselistEntryModel).where(
                EcourtsCauselistEntryModel.causelist_date == causelist_date,
                EcourtsCauselistEntryModel.complex_key == complex_key,
                func.coalesce(EcourtsCauselistEntryModel.est_code, "") == est_code,
                func.coalesce(EcourtsCauselistEntryModel.court_no, "") == court_no,
                func.upper(func.coalesce(EcourtsCauselistEntryModel.list_type, "")) == norm_list_type,
            )
        )
        if rows:
            mappings = _build_entry_mappings(causelist_date, complex_key, rows, now_ist)
            session.bulk_insert_mappings(EcourtsCauselistEntryModel, mappings)
    return len(rows)


def list_causelist_entries(
    causelist_date: str,
    complex_key: str = "all",
    *,
    db_path: Any = None,
) -> list[dict[str, Any]]:
    """Return raw scraped cause list entries from PostgreSQL for adapter mapping."""
    del db_path
    clean_complex = (complex_key or "all").strip().lower()
    with get_session() as session:
        stmt = select(EcourtsCauselistEntryModel).where(
            EcourtsCauselistEntryModel.causelist_date == causelist_date
        )
        if clean_complex != "all":
            stmt = stmt.where(EcourtsCauselistEntryModel.complex_key == clean_complex)
        stmt = stmt.order_by(EcourtsCauselistEntryModel.id.asc())
        rows = session.execute(stmt).scalars().all()
        return [_model_to_dict(r) for r in rows]


def export_causelist_complex_json(
    causelist_date: str,
    complex_key: str,
    *,
    db_path: Any = None,
    causelist_dir: Path | None = None,
) -> Path:
    """Export all indexed PostgreSQL rows for a complex & date to JSON snapshot."""
    del db_path
    with get_session() as session:
        raw_values = session.execute(
            select(EcourtsCauselistEntryModel.raw_json)
            .where(
                EcourtsCauselistEntryModel.causelist_date == causelist_date,
                EcourtsCauselistEntryModel.complex_key == complex_key,
            )
            .order_by(EcourtsCauselistEntryModel.id.asc())
        ).scalars().all()

    parsed: list[dict[str, Any]] = []
    for raw in raw_values:
        try:
            parsed.append(json.loads(raw or ""))
        except (TypeError, json.JSONDecodeError):
            continue
    snap_dir = resolve_causelist_dir(causelist_dir) / causelist_date
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_path = snap_dir / f"{complex_key}.json"
    snap_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
    return snap_path


def seed_sync_boards(
    causelist_date: str,
    complex_key: str,
    boards: list[tuple[str, str, str, str]],
    *,
    reset_existing: bool = False,
    db_path: Any = None,
) -> None:
    """Register discovered court boards in PostgreSQL so syncs can resume board-by-board."""
    del db_path
    now_ist = datetime.now(IST).isoformat(timespec="seconds")
    deduped: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    for est_code, court_no, court_name, list_type in boards:
        norm_lt = list_type.upper()
        key = (causelist_date, complex_key, est_code, court_no, norm_lt)
        deduped[key] = {
            "causelist_date": causelist_date,
            "complex_key": complex_key,
            "est_code": est_code,
            "court_no": court_no,
            "court_name": court_name,
            "list_type": norm_lt,
            "status": "pending",
            "row_count": 0,
            "error": None,
            "updated_at": now_ist,
        }

    with get_session() as session:
        if reset_existing:
            session.execute(
                delete(EcourtsSyncBoardModel).where(
                    EcourtsSyncBoardModel.causelist_date == causelist_date,
                    EcourtsSyncBoardModel.complex_key == complex_key,
                )
            )
        if deduped:
            stmt = pg_insert(EcourtsSyncBoardModel).values(list(deduped.values()))
            stmt = stmt.on_conflict_do_update(
                index_elements=["causelist_date", "complex_key", "est_code", "court_no", "list_type"],
                set_={"court_name": stmt.excluded.court_name},
            )
            session.execute(stmt)


def mark_sync_board(
    causelist_date: str,
    complex_key: str,
    est_code: str,
    court_no: str,
    list_type: str,
    *,
    status: str,
    row_count: int = 0,
    error: str | None = None,
    db_path: Any = None,
) -> None:
    """Update checkpoint status for a single court board."""
    del db_path
    now_ist = datetime.now(IST).isoformat(timespec="seconds")
    norm_lt = list_type.upper()
    with get_session() as session:
        board = session.execute(
            select(EcourtsSyncBoardModel).where(
                EcourtsSyncBoardModel.causelist_date == causelist_date,
                EcourtsSyncBoardModel.complex_key == complex_key,
                EcourtsSyncBoardModel.est_code == est_code,
                EcourtsSyncBoardModel.court_no == court_no,
                EcourtsSyncBoardModel.list_type == norm_lt,
            )
        ).scalar_one_or_none()
        if board is not None:
            board.status = status
            board.row_count = row_count
            board.error = error
            board.updated_at = now_ist


def get_sync_board_progress(
    causelist_date: str,
    complex_key: str | None = None,
    *,
    db_path: Any = None,
) -> dict[str, Any]:
    """Return board-level checkpoint summary and rows for a date."""
    del db_path
    with get_session() as session:
        stmt = select(EcourtsSyncBoardModel).where(
            EcourtsSyncBoardModel.causelist_date == causelist_date
        )
        if complex_key and complex_key != "all":
            stmt = stmt.where(EcourtsSyncBoardModel.complex_key == complex_key)
        stmt = stmt.order_by(
            EcourtsSyncBoardModel.complex_key.asc(),
            EcourtsSyncBoardModel.est_code.asc(),
            EcourtsSyncBoardModel.court_no.asc(),
            EcourtsSyncBoardModel.list_type.asc(),
        )
        board_rows = session.execute(stmt).scalars().all()
        items = [_model_to_dict(r) for r in board_rows]

    by_complex: dict[str, dict[str, int]] = {}
    for cfg in list_court_complexes():
        by_complex[cfg.key] = {
            "total": 0,
            "done": 0,
            "pending": 0,
            "failed": 0,
            "rows_synced": 0,
        }

    for item in items:
        bucket = by_complex.setdefault(
            item["complex_key"],
            {"total": 0, "done": 0, "pending": 0, "failed": 0, "rows_synced": 0},
        )
        bucket["total"] += 1
        st = item["status"]
        if st == "done":
            bucket["done"] += 1
        elif st == "failed":
            bucket["failed"] += 1
        else:
            bucket["pending"] += 1
        bucket["rows_synced"] += int(item.get("row_count") or 0)

    return {
        "causelist_date": causelist_date,
        "total": len(items),
        "done": sum(1 for i in items if i["status"] == "done"),
        "pending": sum(1 for i in items if i["status"] == "pending"),
        "failed": sum(1 for i in items if i["status"] == "failed"),
        "rows_synced": sum(int(i.get("row_count") or 0) for i in items),
        "by_complex": [
            {"key": cfg.key, "short_name": cfg.short_name, **by_complex[cfg.key]}
            for cfg in list_court_complexes()
        ],
        "boards": items,
    }


def reset_failed_sync_boards(
    causelist_date: str,
    complex_key: str | None = None,
    *,
    db_path: Any = None,
) -> int:
    """Reset failed boards back to pending so a retry pass picks them up."""
    del db_path
    now_ist = datetime.now(IST).isoformat(timespec="seconds")
    with get_session() as session:
        stmt = select(EcourtsSyncBoardModel).where(
            EcourtsSyncBoardModel.causelist_date == causelist_date,
            EcourtsSyncBoardModel.status == "failed",
        )
        if complex_key and complex_key != "all":
            stmt = stmt.where(EcourtsSyncBoardModel.complex_key == complex_key)
        rows = session.execute(stmt).scalars().all()
        for row in rows:
            row.status = "pending"
            row.error = None
            row.updated_at = now_ist
        return len(rows)


def reset_single_sync_board(
    causelist_date: str,
    complex_key: str,
    est_code: str,
    court_no: str,
    list_type: str,
    *,
    db_path: Any = None,
) -> int:
    """Reset a single court board back to pending so it can be retried individually."""
    del db_path
    now_ist = datetime.now(IST).isoformat(timespec="seconds")
    norm_lt = list_type.upper()
    with get_session() as session:
        rows = session.execute(
            select(EcourtsSyncBoardModel).where(
                EcourtsSyncBoardModel.causelist_date == causelist_date,
                EcourtsSyncBoardModel.complex_key == complex_key,
                EcourtsSyncBoardModel.est_code == est_code,
                EcourtsSyncBoardModel.court_no == court_no,
                func.upper(EcourtsSyncBoardModel.list_type) == norm_lt,
            )
        ).scalars().all()
        for row in rows:
            row.status = "pending"
            row.error = None
            row.updated_at = now_ist
        return len(rows)


def save_causelist_snapshot(
    causelist_date: str,
    complex_key: str,
    rows: list[dict[str, Any]],
    *,
    db_path: Any = None,
    causelist_dir: Path | None = None,
) -> Path:
    """Save a complex's cause list rows to JSON and index them in PostgreSQL."""
    del db_path
    snap_dir = resolve_causelist_dir(causelist_dir) / causelist_date
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_path = snap_dir / f"{complex_key}.json"
    snap_path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

    now_ist = datetime.now(IST).isoformat(timespec="seconds")
    with get_session() as session:
        session.execute(
            delete(EcourtsCauselistEntryModel).where(
                EcourtsCauselistEntryModel.causelist_date == causelist_date,
                EcourtsCauselistEntryModel.complex_key == complex_key,
            )
        )
        if rows:
            mappings = _build_entry_mappings(causelist_date, complex_key, rows, now_ist)
            session.bulk_insert_mappings(EcourtsCauselistEntryModel, mappings)

    return snap_path


def delete_causelist_snapshots(causelist_date: str) -> int:
    """Delete JSON snapshots for one validated DD-MM-YYYY cause-list date."""
    try:
        clean_date = datetime.strptime(causelist_date, "%d-%m-%Y").strftime("%d-%m-%Y")
    except ValueError as exc:
        raise ValueError("Invalid cause-list snapshot date.") from exc

    root = resolve_causelist_dir().resolve()
    snapshot_dir = (root / clean_date).resolve()
    if snapshot_dir.parent != root:
        raise ValueError("Invalid cause-list snapshot path.")
    if not snapshot_dir.exists():
        return 0
    if not snapshot_dir.is_dir():
        raise ValueError("Cause-list snapshot path is not a directory.")

    deleted = 0
    for snapshot in snapshot_dir.iterdir():
        if snapshot.is_file() and snapshot.suffix.lower() == ".json":
            snapshot.unlink()
            deleted += 1
    if not any(snapshot_dir.iterdir()):
        snapshot_dir.rmdir()
    return deleted


def build_case_lookup_key(complex_key: str | None, case_type: str, case_number: str, year: str) -> str:
    c_part = (complex_key or "any").strip().lower()
    t_part = "".join(ch for ch in str(case_type or "").upper() if ch.isalnum())
    n_part = str(case_number or "").strip()
    y_part = str(year or "").strip()
    return f"{c_part}:{t_part}:{n_part}:{y_part}"


def get_cached_case_record(
    lookup_key: str,
    max_age_hours: float = 24.0,
    *,
    db_path: Any = None,
) -> dict[str, Any] | None:
    """Return a cached case row if fresh within max_age_hours and status is Retrieved."""
    del db_path
    if max_age_hours <= 0:
        return None
    with get_session() as session:
        row = session.execute(
            select(EcourtsCaseRecordModel).where(
                EcourtsCaseRecordModel.lookup_key == lookup_key
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        data = _model_to_dict(row)

    if data.get("retrieval_status") != "Retrieved":
        return None

    retrieved_at_raw = data.get("last_retrieved_at")
    if retrieved_at_raw and max_age_hours > 0:
        try:
            retrieved_dt = datetime.fromisoformat(retrieved_at_raw)
            if retrieved_dt.tzinfo is None:
                retrieved_dt = retrieved_dt.replace(tzinfo=IST)
            age_hours = (datetime.now(IST) - retrieved_dt).total_seconds() / 3600.0
            if age_hours > max_age_hours:
                return None
        except ValueError:
            pass

    return data


def upsert_case_record(
    lookup_key: str,
    complex_key: str | None,
    record: dict[str, Any],
    *,
    db_path: Any = None,
) -> None:
    """Insert or update an enriched case record in PostgreSQL."""
    del db_path
    values = {
        "lookup_key": lookup_key,
        "complex_key": complex_key,
        "case_type": record.get("case_type"),
        "case_number_raw": record.get("case_number_raw"),
        "registration_year": str(record.get("registration_year") or ""),
        "case_number_formatted": record.get("case_number"),
        "cnr_number": record.get("cnr_number"),
        "court_name": record.get("court_name"),
        "filing_number": record.get("filing_number"),
        "filing_date": record.get("filing_date"),
        "registration_date": record.get("registration_date"),
        "petitioner_name": record.get("petitioner_name"),
        "respondent_name": record.get("respondent_name"),
        "advocate_names": record.get("advocate_names"),
        "previous_hearing_date": record.get("previous_hearing_date"),
        "next_hearing_date": record.get("next_hearing_date"),
        "current_case_stage": record.get("current_case_stage"),
        "case_status": record.get("case_status"),
        "disposal_date": record.get("disposal_date"),
        "case_history": record.get("case_history"),
        "acts_and_sections": record.get("acts_and_sections"),
        "orders_and_judgments": record.get("orders_and_judgments"),
        "last_retrieved_at": str(record.get("last_retrieved_at") or datetime.now(IST).isoformat(timespec="seconds")),
        "retrieval_status": str(record.get("retrieval_status") or "Failed"),
        "retrieval_error": record.get("retrieval_error"),
        "raw_json": json.dumps(record, ensure_ascii=False),
    }
    with get_session() as session:
        stmt = pg_insert(EcourtsCaseRecordModel).values(values)
        update_cols = {k: getattr(stmt.excluded, k) for k in values if k != "lookup_key"}
        stmt = stmt.on_conflict_do_update(index_elements=["lookup_key"], set_=update_cols)
        session.execute(stmt)


def list_cached_case_records(*, limit: int = 100, db_path: Any = None) -> list[dict[str, Any]]:
    del db_path
    with get_session() as session:
        rows = session.execute(
            select(EcourtsCaseRecordModel)
            .order_by(EcourtsCaseRecordModel.last_retrieved_at.desc())
            .limit(limit)
        ).scalars().all()
        return [_model_to_dict(r) for r in rows]


def upsert_bulk_job(
    job_data: dict[str, Any],
    *,
    db_path: Any = None,
) -> None:
    """Persist bulk enrichment job progress/status in PostgreSQL so status survives reloads."""
    del db_path
    now = datetime.now(IST).isoformat(timespec="seconds")
    values = {
        "job_id": job_data["job_id"],
        "status": job_data.get("status", "queued"),
        "processed": int(job_data.get("processed") or 0),
        "total": int(job_data.get("total") or 0),
        "retrieved_count": int(job_data.get("retrieved_count") or 0),
        "cache_hits": int(job_data.get("cache_hits") or 0),
        "current_case": job_data.get("current_case"),
        "current_step": job_data.get("current_step"),
        "elapsed_seconds": job_data.get("elapsed_seconds"),
        "eta_seconds": job_data.get("eta_seconds"),
        "download_url": job_data.get("download_url"),
        "error": job_data.get("error"),
        "pid": os.getpid(),
        "updated_at": now,
    }
    with get_session() as session:
        stmt = pg_insert(EcourtsBulkJobModel).values(values)
        update_cols = {k: getattr(stmt.excluded, k) for k in values if k != "job_id"}
        stmt = stmt.on_conflict_do_update(index_elements=["job_id"], set_=update_cols)
        session.execute(stmt)


def get_bulk_job_record(job_id: str, *, db_path: Any = None) -> dict[str, Any] | None:
    """Fetch persisted bulk job state from PostgreSQL."""
    del db_path
    with get_session() as session:
        row = session.get(EcourtsBulkJobModel, job_id)
        return _model_to_dict(row) if row else None


def clear_cached_case_records(*, db_path: Any = None) -> dict[str, int]:
    """Delete all cached bulk case records and persisted bulk job rows (preserving cause lists)."""
    del db_path
    with get_session() as session:
        res_cases = session.execute(delete(EcourtsCaseRecordModel))
        res_jobs = session.execute(delete(EcourtsBulkJobModel))
    return {
        "deleted_case_records": int(res_cases.rowcount or 0),
        "deleted_bulk_jobs": int(res_jobs.rowcount or 0),
    }


def upsert_case_status(
    cnr: str,
    complex_key: str,
    payload: dict[str, Any],
    *,
    db_path: Any = None,
) -> None:
    """Save or update a CNR snapshot in tracked_cases in PostgreSQL."""
    del db_path
    now = datetime.now(IST).isoformat(timespec="seconds")
    case_no = str(payload.get("case_number") or payload.get("registration_number") or "").strip()
    petitioners = payload.get("petitioners")
    pet = str(payload.get("petitioner") or payload.get("petitioner_name") or "").strip()
    if not pet and isinstance(petitioners, list):
        pet = "; ".join(str(p.get("name") or "").strip() for p in petitioners if isinstance(p, dict) and p.get("name"))
    respondents = payload.get("respondents")
    resp = str(payload.get("respondent") or payload.get("respondent_name") or "").strip()
    if not resp and isinstance(respondents, list):
        resp = "; ".join(str(r.get("name") or "").strip() for r in respondents if isinstance(r, dict) and r.get("name"))
    status = str(payload.get("case_status") or payload.get("status") or payload.get("case_stage") or "").strip()
    next_date = str(payload.get("next_hearing_date") or "").strip()
    court_hall = str(payload.get("court_hall") or payload.get("court_number_and_judge") or payload.get("court_name") or "").strip()

    clean_cnr = cnr.upper().strip()
    values = {
        "cnr": clean_cnr,
        "complex_key": complex_key,
        "case_number": case_no,
        "petitioner": pet,
        "respondent": resp,
        "case_status": status,
        "next_hearing_date": next_date,
        "court_hall": court_hall,
        "raw_json": json.dumps(payload, ensure_ascii=False),
        "updated_at": now,
    }
    with get_session() as session:
        stmt = pg_insert(EcourtsTrackedCaseModel).values(values)
        update_cols = {k: getattr(stmt.excluded, k) for k in values if k != "cnr"}
        stmt = stmt.on_conflict_do_update(index_elements=["cnr"], set_=update_cols)
        session.execute(stmt)


def get_tracked_case(cnr: str, *, db_path: Any = None) -> dict[str, Any] | None:
    del db_path
    with get_session() as session:
        row = session.get(EcourtsTrackedCaseModel, cnr.upper().strip())
        if not row:
            return None
        d = _model_to_dict(row)
    raw = {}
    if d.get("raw_json"):
        try:
            raw = json.loads(d["raw_json"])
        except json.JSONDecodeError:
            raw = {}
    d["raw"] = raw
    return d


def list_tracked_cases(*, db_path: Any = None) -> list[dict[str, Any]]:
    del db_path
    with get_session() as session:
        rows = session.execute(
            select(EcourtsTrackedCaseModel).order_by(EcourtsTrackedCaseModel.updated_at.desc())
        ).scalars().all()
        dicts = [_model_to_dict(r) for r in rows]

    out = []
    for d in dicts:
        raw = {}
        if d.get("raw_json"):
            try:
                raw = json.loads(d["raw_json"])
            except json.JSONDecodeError:
                raw = {}
        d["raw"] = raw
        out.append(d)
    return out


def delete_tracked_case(cnr: str, *, db_path: Any = None) -> bool:
    del db_path
    with get_session() as session:
        res = session.execute(
            delete(EcourtsTrackedCaseModel).where(EcourtsTrackedCaseModel.cnr == cnr.upper().strip())
        )
        return (res.rowcount or 0) > 0


def _parse_ddmmyyyy_sort_key(date_str: str) -> datetime:
    try:
        return datetime.strptime(date_str.strip(), "%d-%m-%Y")
    except ValueError:
        return datetime.min


def get_causelist_dates(*, db_path: Any = None) -> dict[str, Any]:
    del db_path
    with get_session() as session:
        rows = session.execute(
            select(
                EcourtsCauselistEntryModel.causelist_date,
                func.count(EcourtsCauselistEntryModel.id),
            ).group_by(EcourtsCauselistEntryModel.causelist_date)
        ).all()
    dates = [{"date": str(r[0]), "count": int(r[1])} for r in rows]
    dates.sort(key=lambda item: _parse_ddmmyyyy_sort_key(item["date"]), reverse=True)
    return {"latest": dates[0]["date"] if dates else None, "dates": dates}


def get_causelist_summary(
    causelist_date: str | None = None,
    *,
    db_path: Any = None,
) -> dict[str, Any]:
    del db_path
    dates_info = get_causelist_dates()
    target_date = causelist_date or dates_info["latest"]

    with get_session() as session:
        cached_cases_count = int(
            session.execute(select(func.count()).select_from(EcourtsCaseRecordModel)).scalar() or 0
        )
        tracked_count = int(
            session.execute(select(func.count()).select_from(EcourtsTrackedCaseModel)).scalar() or 0
        )
        if not target_date:
            return {
                "causelist_date": None,
                "total_entries": 0,
                "civil_count": 0,
                "criminal_count": 0,
                "judge_count": 0,
                "tracked_cases": tracked_count,
                "cached_case_records": cached_cases_count,
                "complexes": [
                    {
                        "key": cfg.key,
                        "name": cfg.name,
                        "short_name": cfg.short_name,
                        "entry_count": 0,
                        "judge_count": 0,
                        "civil_count": 0,
                        "criminal_count": 0,
                    }
                    for cfg in list_court_complexes()
                ],
            }

        civil_expr = func.coalesce(
            func.sum(case((func.upper(EcourtsCauselistEntryModel.list_type) == "CIVIL", 1), else_=0)),
            0,
        )
        criminal_expr = func.coalesce(
            func.sum(case((func.upper(EcourtsCauselistEntryModel.list_type) == "CRIMINAL", 1), else_=0)),
            0,
        )
        totals = session.execute(
            select(
                func.count(EcourtsCauselistEntryModel.id),
                func.count(func.distinct(EcourtsCauselistEntryModel.judge_name)),
                civil_expr,
                criminal_expr,
            ).where(EcourtsCauselistEntryModel.causelist_date == target_date)
        ).one()

        complex_rows = session.execute(
            select(
                EcourtsCauselistEntryModel.complex_key,
                func.count(EcourtsCauselistEntryModel.id),
                func.count(func.distinct(EcourtsCauselistEntryModel.judge_name)),
                civil_expr,
                criminal_expr,
            )
            .where(EcourtsCauselistEntryModel.causelist_date == target_date)
            .group_by(EcourtsCauselistEntryModel.complex_key)
        ).all()

    by_complex = {
        str(r[0]): {
            "entry_count": int(r[1] or 0),
            "judge_count": int(r[2] or 0),
            "civil_count": int(r[3] or 0),
            "criminal_count": int(r[4] or 0),
        }
        for r in complex_rows
    }
    return {
        "causelist_date": target_date,
        "total_entries": int(totals[0] or 0),
        "civil_count": int(totals[2] or 0),
        "criminal_count": int(totals[3] or 0),
        "judge_count": int(totals[1] or 0),
        "tracked_cases": tracked_count,
        "cached_case_records": cached_cases_count,
        "complexes": [
            {
                "key": cfg.key,
                "name": cfg.name,
                "short_name": cfg.short_name,
                "entry_count": int(by_complex.get(cfg.key, {}).get("entry_count") or 0),
                "judge_count": int(by_complex.get(cfg.key, {}).get("judge_count") or 0),
                "civil_count": int(by_complex.get(cfg.key, {}).get("civil_count") or 0),
                "criminal_count": int(by_complex.get(cfg.key, {}).get("criminal_count") or 0),
            }
            for cfg in list_court_complexes()
        ],
    }


def _norm_advocate_col(column: Any) -> Any:
    expr = func.replace(func.replace(func.upper(func.coalesce(column, "")), ".", " "), ",", " ")
    return func.replace(func.replace(expr, "  ", " "), "  ", " ")


def _compact_advocate_col(column: Any) -> Any:
    return func.replace(
        func.replace(
            func.replace(func.replace(func.upper(func.coalesce(column, "")), ".", ""), ",", ""),
            "-",
            "",
        ),
        " ",
        "",
    )


def _advocate_match_expr(query: str) -> Any:
    norm_q = re.sub(r"[.,]+", " ", query.strip().upper())
    norm_q = re.sub(r"\s+", " ", norm_q).strip()
    compact_q = re.sub(r"[^A-Z0-9]+", "", query.upper())
    like_norm = f"%{norm_q}%"
    clauses = [
        _norm_advocate_col(EcourtsCauselistEntryModel.advocate_petitioner).like(like_norm),
        _norm_advocate_col(EcourtsCauselistEntryModel.advocate_respondent).like(like_norm),
    ]
    if len(compact_q) >= 4:
        like_compact = f"%{compact_q}%"
        clauses.extend(
            [
                _compact_advocate_col(EcourtsCauselistEntryModel.advocate_petitioner).like(like_compact),
                _compact_advocate_col(EcourtsCauselistEntryModel.advocate_respondent).like(like_compact),
            ]
        )
    return or_(*clauses)


def search_causelists(
    causelist_date: str | None = None,
    complex_key: str | None = None,
    query: str | None = None,
    court_hall: str | None = None,
    list_type: str | None = None,
    limit: int = 100,
    *,
    advocate: str | None = None,
    court_name: str | None = None,
    db_path: Any = None,
) -> list[dict[str, Any]]:
    """Query indexed cause list rows from PostgreSQL."""
    del db_path
    stmt = select(EcourtsCauselistEntryModel)

    if causelist_date:
        clean_date = causelist_date.strip()
        stmt = stmt.where(
            or_(
                EcourtsCauselistEntryModel.causelist_date == clean_date,
                EcourtsCauselistEntryModel.next_hearing_date == clean_date,
            )
        )
    if complex_key and complex_key.strip().lower() not in {"", "all"}:
        stmt = stmt.where(EcourtsCauselistEntryModel.complex_key == complex_key.strip().lower())
    if list_type and list_type.strip().lower() not in {"", "all"}:
        stmt = stmt.where(func.upper(EcourtsCauselistEntryModel.list_type) == list_type.strip().upper())
    if court_hall and court_hall.strip():
        raw_hall = court_hall.strip().upper()
        norm_hall = re.sub(r"[\s\-]+", "", raw_hall)
        like_raw = f"%{raw_hall}%"
        like_norm = f"%{norm_hall}%"
        hall_norm_col = func.replace(
            func.replace(func.upper(func.coalesce(EcourtsCauselistEntryModel.court_hall, "")), " ", ""),
            "-",
            "",
        )
        judge_norm_col = func.replace(
            func.replace(func.upper(func.coalesce(EcourtsCauselistEntryModel.judge_name, "")), " ", ""),
            "-",
            "",
        )
        stmt = stmt.where(
            or_(
                hall_norm_col.like(like_norm),
                judge_norm_col.like(like_norm),
                func.upper(func.coalesce(EcourtsCauselistEntryModel.court_no, "")).like(like_raw),
            )
        )
    if advocate and advocate.strip():
        stmt = stmt.where(_advocate_match_expr(advocate))
    if court_name and court_name.strip():
        like_cn = f"%{court_name.strip()}%"
        stmt = stmt.where(
            or_(
                EcourtsCauselistEntryModel.judge_name.ilike(like_cn),
                EcourtsCauselistEntryModel.complex_key.ilike(like_cn),
                EcourtsCauselistEntryModel.court_hall.ilike(like_cn),
            )
        )
    if query and query.strip():
        like_q = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                EcourtsCauselistEntryModel.case_number.ilike(like_q),
                EcourtsCauselistEntryModel.petitioner.ilike(like_q),
                EcourtsCauselistEntryModel.respondent.ilike(like_q),
                _advocate_match_expr(query),
                EcourtsCauselistEntryModel.judge_name.ilike(like_q),
            )
        )

    stmt = stmt.order_by(EcourtsCauselistEntryModel.id.asc()).limit(limit)
    with get_session() as session:
        rows = session.execute(stmt).scalars().all()
        return [_model_to_dict(r) for r in rows]


def _default_auto_sync_row() -> dict[str, Any]:
    enabled_env = os.getenv("AUTO_SYNC_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
    time_env = os.getenv("AUTO_SYNC_TIME_IST", "11:00,17:00").strip() or "11:00,17:00"
    return {
        "enabled": enabled_env,
        "run_time_ist": time_env,
        "complex_key": "all",
        "full_scan": False,
        "target_day": "tomorrow",
        "run_date": None,
        "target_date": None,
        "auto_retry_enabled": True,
        "retry_delay_minutes": 30,
        "pending_retry_at": None,
        "pending_retry_target_date": None,
        "last_retry_status": None,
        "last_retry_at": None,
        "last_run_date_ist": None,
        "last_job_id": None,
        "last_status": None,
        "last_rows_synced": None,
        "last_run_at": None,
        "updated_at": datetime.now(IST).isoformat(timespec="seconds"),
    }


def _auto_sync_row_to_view(d: dict[str, Any]) -> dict[str, Any]:
    return {
        "enabled": bool(d["enabled"]),
        "run_time_ist": str(d["run_time_ist"]),
        "complex_key": str(d["complex_key"]),
        "full_scan": bool(d["full_scan"]),
        "target_day": str(d["target_day"]),
        "run_date": d.get("run_date") or None,
        "target_date": d.get("target_date") or None,
        "auto_retry_enabled": bool(d.get("auto_retry_enabled", 1)),
        "retry_delay_minutes": int(d.get("retry_delay_minutes") or 30),
        "pending_retry_at": d.get("pending_retry_at") or None,
        "pending_retry_target_date": d.get("pending_retry_target_date") or None,
        "last_retry_status": d.get("last_retry_status") or None,
        "last_retry_at": d.get("last_retry_at") or None,
        "last_run_date_ist": d.get("last_run_date_ist"),
        "last_job_id": d.get("last_job_id"),
        "last_status": d.get("last_status"),
        "last_rows_synced": d.get("last_rows_synced"),
        "last_run_at": d.get("last_run_at"),
        "updated_at": d.get("updated_at"),
    }


def get_auto_sync_config(*, db_path: Any = None) -> dict[str, Any]:
    """Return persistent daily auto-sync settings and last run state."""
    del db_path
    with get_session() as session:
        row = session.get(EcourtsAutoSyncConfigModel, 1)
        if row is None:
            defaults = _default_auto_sync_row()
            values = {
                "id": 1,
                "enabled": 1 if defaults["enabled"] else 0,
                "run_time_ist": defaults["run_time_ist"],
                "complex_key": defaults["complex_key"],
                "full_scan": 1 if defaults["full_scan"] else 0,
                "target_day": defaults["target_day"],
                "run_date": defaults["run_date"],
                "target_date": defaults["target_date"],
                "auto_retry_enabled": 1 if defaults["auto_retry_enabled"] else 0,
                "retry_delay_minutes": defaults["retry_delay_minutes"],
                "pending_retry_at": defaults["pending_retry_at"],
                "pending_retry_target_date": defaults["pending_retry_target_date"],
                "last_retry_status": defaults["last_retry_status"],
                "last_retry_at": defaults["last_retry_at"],
                "last_run_date_ist": defaults["last_run_date_ist"],
                "last_job_id": defaults["last_job_id"],
                "last_status": defaults["last_status"],
                "last_rows_synced": defaults["last_rows_synced"],
                "last_run_at": defaults["last_run_at"],
                "updated_at": defaults["updated_at"],
            }
            stmt = pg_insert(EcourtsAutoSyncConfigModel).values(values).on_conflict_do_nothing(
                index_elements=["id"]
            )
            session.execute(stmt)
            row = session.get(EcourtsAutoSyncConfigModel, 1)
            if row is None:
                return defaults
        return _auto_sync_row_to_view(_model_to_dict(row))


def save_auto_sync_config(
    *,
    enabled: bool | None = None,
    run_time_ist: str | None = None,
    complex_key: str | None = None,
    full_scan: bool | None = None,
    target_day: str | None = None,
    run_date: str | None = None,
    target_date: str | None = None,
    auto_retry_enabled: bool | None = None,
    retry_delay_minutes: int | None = None,
    db_path: Any = None,
) -> dict[str, Any]:
    """Update daily auto-sync schedule settings in PostgreSQL."""
    del db_path
    current = get_auto_sync_config()
    now_ist = datetime.now(IST).isoformat(timespec="seconds")
    resolved_run_date = (
        current.get("run_date")
        if run_date is None
        else (run_date.strip() or None)
    )
    resolved_target_date = (
        current.get("target_date")
        if target_date is None
        else (target_date.strip() or None)
    )
    resolved_delay = (
        int(current.get("retry_delay_minutes") or 30)
        if retry_delay_minutes is None
        else max(1, min(240, int(retry_delay_minutes)))
    )
    updated = {
        "enabled": current["enabled"] if enabled is None else bool(enabled),
        "run_time_ist": current["run_time_ist"] if run_time_ist is None else run_time_ist,
        "complex_key": current["complex_key"] if complex_key is None else complex_key,
        "full_scan": current["full_scan"] if full_scan is None else bool(full_scan),
        "target_day": current["target_day"] if target_day is None else target_day,
        "run_date": resolved_run_date,
        "target_date": resolved_target_date,
        "auto_retry_enabled": (
            current.get("auto_retry_enabled", True)
            if auto_retry_enabled is None
            else bool(auto_retry_enabled)
        ),
        "retry_delay_minutes": resolved_delay,
    }

    future_time_today = False
    if run_time_ist is not None and run_time_ist != current.get("run_time_ist") and not resolved_run_date:
        try:
            now_dt = datetime.now(IST)
            h, m = (int(p) for p in run_time_ist.split(":", 1))
            future_time_today = now_dt.replace(hour=h, minute=m, second=0, microsecond=0) > now_dt
        except ValueError:
            future_time_today = False

    clear_run_marker = (
        (
            current.get("last_status") == "cancelled"
            and (
                (run_time_ist is not None and run_time_ist != current.get("run_time_ist"))
                or (target_day is not None and target_day != current.get("target_day"))
                or (enabled is True and not current.get("enabled"))
            )
        )
        or (run_date is not None and resolved_run_date != current.get("run_date"))
        or future_time_today
    )

    with get_session() as session:
        row = session.get(EcourtsAutoSyncConfigModel, 1)
        if row is not None:
            row.enabled = 1 if updated["enabled"] else 0
            row.run_time_ist = updated["run_time_ist"]
            row.complex_key = updated["complex_key"]
            row.full_scan = 1 if updated["full_scan"] else 0
            row.target_day = updated["target_day"]
            row.run_date = updated["run_date"]
            row.target_date = updated["target_date"]
            row.auto_retry_enabled = 1 if updated["auto_retry_enabled"] else 0
            row.retry_delay_minutes = updated["retry_delay_minutes"]
            if clear_run_marker:
                row.last_run_date_ist = None
            row.updated_at = now_ist

    return get_auto_sync_config()


def update_auto_sync_run_state(
    *,
    last_run_date_ist: str | None = None,
    last_job_id: str | None = None,
    last_status: str | None = None,
    last_rows_synced: int | None = None,
    last_run_at: str | None = None,
    pending_retry_at: str | None = None,
    pending_retry_target_date: str | None = None,
    last_retry_status: str | None = None,
    last_retry_at: str | None = None,
    db_path: Any = None,
) -> dict[str, Any]:
    """Persist metadata of the latest scheduled sync and delayed retry state in PostgreSQL."""
    del db_path
    current = get_auto_sync_config()
    now_ist = datetime.now(IST).isoformat(timespec="seconds")

    def _resolve_opt(incoming: str | None, existing: Any) -> Any:
        if incoming is None:
            return existing
        return incoming.strip() or None

    with get_session() as session:
        row = session.get(EcourtsAutoSyncConfigModel, 1)
        if row is not None:
            row.last_run_date_ist = (
                last_run_date_ist if last_run_date_ist is not None else current.get("last_run_date_ist")
            )
            row.last_job_id = last_job_id if last_job_id is not None else current.get("last_job_id")
            row.last_status = last_status if last_status is not None else current.get("last_status")
            row.last_rows_synced = (
                last_rows_synced if last_rows_synced is not None else current.get("last_rows_synced")
            )
            row.last_run_at = last_run_at if last_run_at is not None else current.get("last_run_at")
            row.pending_retry_at = _resolve_opt(pending_retry_at, current.get("pending_retry_at"))
            row.pending_retry_target_date = _resolve_opt(
                pending_retry_target_date, current.get("pending_retry_target_date")
            )
            row.last_retry_status = _resolve_opt(last_retry_status, current.get("last_retry_status"))
            row.last_retry_at = _resolve_opt(last_retry_at, current.get("last_retry_at"))
            row.updated_at = now_ist

    return get_auto_sync_config()
