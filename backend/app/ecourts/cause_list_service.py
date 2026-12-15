"""Cause list fetching, active-board caching, and row normalization."""

from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from bharat_courts import DistrictCourtClient
from bharat_courts.districtcourts import endpoints
from bharat_courts.districtcourts.parser import (
    CaptchaError,
    MalformedResponseError,
    ServerError,
    _clean_text,
    _extract_parties,
    parse_complex_value,
)
from bharat_courts.models import CauseListEntry
from bs4 import BeautifulSoup

from app.ecourts.courts import (
    BENGALURU_DISTRICT_CODE,
    BENGALURU_STATE_CODE,
    CourtComplex,
    get_court_complex,
    list_court_complexes,
)
from app.ecourts.solver import (
    call_with_retry,
    get_captcha_solver,
    get_max_concurrent_boards,
    polite_delay,
)
from app.ecourts.storage import (
    export_causelist_complex_json,
    get_sync_board_progress,
    mark_sync_board,
    resolve_causelist_dir,
    resolve_path,
    save_causelist_board_rows,
    seed_sync_boards,
    split_parties,
)

logger = logging.getLogger(__name__)

ACTIVE_BOARDS_PATH = Path(os.getenv("ECOURTS_ACTIVE_BOARDS_PATH", "ecourts_data/active_boards.json"))
CAUSELIST_ROOT = Path(os.getenv("ECOURTS_CAUSELIST_DIR", "ecourts_data/causelists"))

BoardKey = tuple[str, str, str, str]  # (complex_key, est_code, court_no, list_type)
_CAUSELIST_SYNC_JOBS: dict[str, dict[str, Any]] = {}
_CURRENT_SYNC_JOB: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "_CURRENT_SYNC_JOB", default=None
)


def normalize_causelist_date(raw_date: str) -> str:
    """Accept YYYY-MM-DD or DD-MM-YYYY and return DD-MM-YYYY."""
    cleaned = raw_date.strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%d-%m-%Y")
        except ValueError:
            continue
    raise ValueError(f"Invalid date '{raw_date}'. Expected DD-MM-YYYY or YYYY-MM-DD.")


def _public_sync_job(job: dict[str, Any]) -> dict[str, Any]:
    view = {k: v for k, v in job.items() if not k.startswith("_")}
    started_at = job.get("_started_at")
    if job.get("status") in {"queued", "running"} and isinstance(started_at, (int, float)):
        view["elapsed_seconds"] = round(max(time.monotonic() - started_at, 0.0), 1)
    return view


def register_causelist_sync_job(
    job_id: str,
    target_date: str,
    complex_key: str = "all",
    *,
    resume: bool = True,
) -> dict[str, Any]:
    """Register a queued cause list sync job for live progress polling."""
    clean_date = normalize_causelist_date(target_date)
    clean_complex = (complex_key or "all").strip().lower()
    if clean_complex != "all":
        clean_complex = get_court_complex(clean_complex).key
    total_complexes = len(list_court_complexes()) if clean_complex == "all" else 1
    _CAUSELIST_SYNC_JOBS[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "target_date": clean_date,
        "complex_key": clean_complex,
        "resume": resume,
        "completed_complexes": 0,
        "total_complexes": total_complexes,
        "current_complex": None,
        "completed_boards": 0,
        "total_boards": 0,
        "current_board": None,
        "rows_synced": 0,
        "elapsed_seconds": 0.0,
        "eta_seconds": None,
        "errors": [],
        "error": None,
        "cancel_requested": False,
        "_base_rows_synced": 0,
        "_started_at": time.monotonic(),
    }
    return _public_sync_job(_CAUSELIST_SYNC_JOBS[job_id])


def get_causelist_sync_job(job_id: str) -> dict[str, Any] | None:
    job = _CAUSELIST_SYNC_JOBS.get(job_id)
    if all_synced_rows and not was_cancelled:
        try:
            from src.cloud_push import push_causelist_rows

            await asyncio.to_thread(push_causelist_rows, all_synced_rows)
        except Exception as exc:
            logger.warning("Cloud auto-push hook failed after causelist sync: %s", exc)

    return _public_sync_job(job) if job is not None else None


def cancel_causelist_sync_job(job_id: str) -> dict[str, Any] | None:
    job = _CAUSELIST_SYNC_JOBS.get(job_id)
    if job is None:
        return None
    if job.get("status") in {"queued", "running"}:
        job["cancel_requested"] = True
    if all_synced_rows and not was_cancelled:
        try:
            from src.cloud_push import push_causelist_rows

            await asyncio.to_thread(push_causelist_rows, all_synced_rows)
        except Exception as exc:
            logger.warning("Cloud auto-push hook failed after causelist sync: %s", exc)

    return _public_sync_job(job)


async def run_causelist_sync_job(
    job_id: str,
    target_date: str,
    complex_key: str = "all",
    *,
    use_active_boards: bool = True,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Run live cause list fetching for one or all 6 complexes on target_date."""
    if job_id not in _CAUSELIST_SYNC_JOBS:
        register_causelist_sync_job(job_id, target_date, complex_key)

    job = _CAUSELIST_SYNC_JOBS[job_id]
    started_at = float(job.get("_started_at") or time.monotonic())
    clean_date = job["target_date"]
    clean_complex = job["complex_key"]
    targets = (
        list_court_complexes()
        if clean_complex == "all"
        else [get_court_complex(clean_complex)]
    )

    job.update(
        {
            "status": "running",
            "total_complexes": len(targets),
            "completed_complexes": 0,
            "completed_boards": 0,
            "total_boards": 0,
            "current_board": None,
            "rows_synced": 0,
            "eta_seconds": None,
            "errors": [],
            "error": None,
            "_base_rows_synced": 0,
        }
    )

    errors: list[str] = []
    total_rows = 0
    all_synced_rows: list[dict[str, Any]] = []
    token = _CURRENT_SYNC_JOB.set(job)
    try:
        for idx, cfg in enumerate(targets, start=1):
            if job.get("cancel_requested"):
                break
            if idx > 1:
                await polite_delay()
            job["current_complex"] = cfg.short_name
            job["completed_boards"] = 0
            job["total_boards"] = 0
            job["current_board"] = None
            job["_base_rows_synced"] = total_rows
            try:
                rows = await fetch_complex_causelist(
                    cfg,
                    clean_date,
                    use_active_boards=use_active_boards,
                    db_path=db_path,
                )
                total_rows += len(rows)
                all_synced_rows.extend(rows)
                job["rows_synced"] = total_rows
            except Exception as exc:
                logger.exception("Failed live cause list sync for %s (%s)", cfg.key, clean_date)
                errors.append(f"{cfg.short_name}: {exc}")
                job["errors"] = list(errors)
            job["completed_complexes"] = idx
    finally:
        _CURRENT_SYNC_JOB.reset(token)

    elapsed = round(max(time.monotonic() - started_at, 0.0), 1)
    was_cancelled = bool(job.get("cancel_requested"))
    all_failed = not was_cancelled and len(errors) == len(targets) and total_rows == 0
    final_status = "cancelled" if was_cancelled else ("failed" if all_failed else "completed")
    job.update(
        {
            "status": final_status,
            "current_complex": None,
            "current_board": None,
            "eta_seconds": 0.0 if final_status == "completed" else None,
            "rows_synced": total_rows,
            "elapsed_seconds": elapsed,
            "errors": errors,
            "error": "; ".join(errors) if all_failed else None,
        }
    )
    if all_synced_rows and not was_cancelled:
        try:
            from src.cloud_push import push_causelist_rows

            await asyncio.to_thread(push_causelist_rows, all_synced_rows)
        except Exception as exc:
            logger.warning("Cloud auto-push hook failed after causelist sync: %s", exc)

    return _public_sync_job(job)


def _resolve_active_boards_path(path: Path | None = None) -> Path:
    if path is not None:
        return path
    return resolve_path(ACTIVE_BOARDS_PATH)


def build_active_boards_from_snapshot(
    snapshot_date: str = "07-12-2026",
    *,
    causelist_root: Path | None = None,
    output_path: Path | None = None,
) -> set[BoardKey]:
    """Extract active (complex_key, est_code, court_no, list_type) keys from a saved date."""
    active: set[BoardKey] = set()
    root = resolve_causelist_dir(causelist_root)
    snap_dir = root / snapshot_date
    if not snap_dir.exists():
        return active

    for json_file in sorted(snap_dir.glob("*.json")):
        rows = json.loads(json_file.read_text(encoding="utf-8"))
        for row in rows:
            c_key = str(row.get("complex_key") or json_file.stem).strip()
            est = str(row.get("est_code") or "").strip()
            c_no = str(row.get("court_no") or "").strip()
            l_type = str(row.get("list_type") or "").strip().upper()
            if c_key and c_no and l_type in {"CIVIL", "CRIMINAL"}:
                active.add((c_key, est, c_no, l_type))

    save_active_boards(active, path=output_path)
    return active


def save_active_boards(boards: set[BoardKey], path: Path | None = None) -> Path:
    """Persist active boards to disk as a sorted JSON list."""
    target = _resolve_active_boards_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = [
        {
            "complex_key": c_key,
            "est_code": est,
            "court_no": c_no,
            "list_type": l_type,
        }
        for c_key, est, c_no, l_type in sorted(boards)
    ]
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


def load_active_boards(path: Path | None = None) -> set[BoardKey] | None:
    """Load cached active boards if present; return None when no cache exists yet."""
    target = _resolve_active_boards_path(path)
    if not target.exists():
        return None
    items = json.loads(target.read_text(encoding="utf-8"))
    if not items:
        return None
    return {
        (
            str(item["complex_key"]).strip(),
            str(item.get("est_code") or "").strip(),
            str(item["court_no"]).strip(),
            str(item["list_type"]).strip().upper(),
        )
        for item in items
    }


def _serialize_item(item: Any) -> dict[str, Any]:
    """Convert bharat-courts Pydantic/dataclass models into plain dicts."""
    if hasattr(item, "to_dict"):
        return item.to_dict()
    if hasattr(item, "model_dump"):
        return item.model_dump()
    if isinstance(item, dict):
        return item
    return vars(item)


_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _roman_to_int(token: str) -> int | None:
    s = (token or "").strip().upper()
    if not s or any(ch not in _ROMAN_VALUES for ch in s):
        return None
    total = 0
    prev = 0
    for ch in reversed(s):
        val = _ROMAN_VALUES[ch]
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total if total > 0 else None


def extract_court_hall(judge_label: str) -> str:
    """Extract a readable court hall label (e.g. SCCH-05, ACJM-40, MMTC-5) from judge_name."""
    text = re.sub(r"\s+", " ", (judge_label or "")).strip()
    if not text:
        return ""

    direct = re.search(
        r"\b(CCH(?:\s*-\s*|\s*)\d+|ACMM(?:\s*-\s*|\s*)\d+|ACJM(?:\s*-\s*|\s*)\d+|SCCH(?:\s*-\s*|\s*)\d+|SCH(?:\s*-\s*|\s*)\d+|MMTC(?:\s*-\s*|\s*)\d+|COM\.?CH(?:\s*-\s*|\s*)\d+)\b",
        text,
        flags=re.IGNORECASE,
    )
    if direct:
        return re.sub(r"\s*-\s*|\s+", "-", direct.group(1).strip().upper())

    roman_acjm = re.search(
        r"\b([IVXL]+)\s+ADDL\.?\s*(?:CHIEF\s+JUDICIAL\s+MAGISTRATE|C\.?J\.?M\.?|A\.?C\.?J\.?M\.?|C\.?M\.?M\.?)\b",
        text,
        flags=re.IGNORECASE,
    )
    if roman_acjm:
        num = _roman_to_int(roman_acjm.group(1))
        if num is not None:
            return f"ACJM-{num}"

    if re.search(r"\bCHIEF\s+JUDICIAL\s+MAGISTRATE\b", text, flags=re.IGNORECASE):
        return "CJM"

    traffic = re.search(r"TRAFFIC\s+COURT\s*[-\s]*([IVX]+|\d+)\b", text, flags=re.IGNORECASE)
    if traffic:
        tok = traffic.group(1).upper()
        num = int(tok) if tok.isdigit() else _roman_to_int(tok)
        return f"MMTC-{num}" if num is not None else f"MMTC-{tok}"

    ftsc = re.search(r"\b(FTSC)\s*[-\s]*([IVX]+|\d+)\b", text, flags=re.IGNORECASE)
    if ftsc:
        tok = ftsc.group(2).upper()
        num = int(tok) if tok.isdigit() else _roman_to_int(tok)
        return f"FTSC-{num}" if num is not None else f"FTSC-{tok}"

    if re.search(r"ECONOMIC\s+OFFENCES", text, flags=re.IGNORECASE):
        return "Spl. Economic Offences"

    family_addl = re.search(r"\b([IVX]+)\s+ADDL\.?\s*(?:PRL\.?\s*)?JUDGE,\s*FAMILY\s+COURT\b", text, flags=re.IGNORECASE)
    if family_addl:
        num = _roman_to_int(family_addl.group(1))
        if num is not None:
            return f"Family Court-{num}"
    if re.search(r"FAMILY\s+COURT", text, flags=re.IGNORECASE):
        return "Prl. Family Court"

    labour_addl = re.search(r"\b([IVX]+)\s+ADDL\.?\s*LABOUR\s+COURT\b", text, flags=re.IGNORECASE)
    if labour_addl:
        num = _roman_to_int(labour_addl.group(1))
        if num is not None:
            return f"Labour Court-{num}"
    if re.search(r"LABOUR\s+COURT", text, flags=re.IGNORECASE):
        return "Labour Court"

    if re.search(r"ADDL\.?\s*INDUSTRIAL\s+TRIBUNAL", text, flags=re.IGNORECASE):
        return "Addl. Industrial Tribunal"
    if re.search(r"INDUSTRIAL\s+TRIBUNAL", text, flags=re.IGNORECASE):
        return "Industrial Tribunal"

    if re.search(r"\bCMM\b", text, flags=re.IGNORECASE):
        return "CMM"

    return ""


def clean_causelist_row(row: dict[str, Any], court_no: str, judge_label: str) -> dict[str, Any]:
    """Normalize concatenated eCourts HTML fields into clean structured columns."""
    raw_case = str(row.get("case_number") or "").strip()
    next_date = str(row.get("next_hearing_date") or "").strip()
    if "Next hearing date:-" in raw_case:
        raw_case, _, date_part = raw_case.partition("Next hearing date:-")
        if not next_date:
            next_date = date_part.strip()
    clean_case = re.sub(r"^View\s*", "", raw_case).strip()

    raw_pet = str(row.get("petitioner") or "").strip()
    raw_resp = str(row.get("respondent") or "").strip()
    petitioner, respondent = split_parties(raw_pet, raw_resp)

    extracted_hall = extract_court_hall(judge_label)
    existing_hall = str(row.get("court_hall") or "").strip()
    court_hall = existing_hall if (existing_hall and not re.match(r"^\d+\^\d+$", existing_hall)) else extracted_hall

    row["case_number"] = clean_case
    row["case_type"] = re.sub(r"^View\s*", "", str(row.get("case_type") or "")).strip()
    if not row["case_type"] and "/" in clean_case:
        row["case_type"] = clean_case.split("/", 1)[0].strip()
    row["next_hearing_date"] = next_date
    row["petitioner"] = petitioner
    row["respondent"] = respondent
    row["court_number"] = court_no
    row["court_no"] = court_no
    row["judge"] = judge_label
    row["judge_name"] = judge_label
    row["court_hall"] = court_hall
    row["purpose"] = re.sub(r"\s+", " ", str(row.get("purpose") or "")).strip()
    return row


def parse_cause_list_html_with_stage(html: str) -> list[CauseListEntry]:
    """Parse cause list HTML while preserving eCourts stage/purpose section header rows."""
    if not html or not html.strip():
        return []
    soup = BeautifulSoup(html, "lxml")
    table = soup.find("table")
    if not table:
        return []

    results: list[CauseListEntry] = []
    current_stage = ""

    for row in table.find_all("tr"):
        cols = row.find_all("td")
        if not cols:
            continue
        if len(cols) < 4:
            heading = _clean_text(" ".join(c.get_text(" ", strip=True) for c in cols))
            if heading and not re.search(r"^(?:sr\.?\s*no|no\s+record|nil|total)\b", heading, re.IGNORECASE):
                current_stage = heading
            continue

        try:
            serial = int(_clean_text(cols[0].get_text()))
        except ValueError:
            serial = 0

        case_number = _clean_text(cols[1].get_text())
        if not case_number:
            continue
        petitioner, respondent = _extract_parties(cols[2])
        advocate = _clean_text(cols[3].get_text()) if len(cols) > 3 else ""
        court_no = _clean_text(cols[4].get_text()) if len(cols) > 4 else ""
        judge = _clean_text(cols[5].get_text()) if len(cols) > 5 else ""

        clean_case = re.sub(r"^View\s*", "", case_number).strip()
        results.append(
            CauseListEntry(
                serial_number=serial,
                case_number=case_number,
                case_type=clean_case.split("/")[0] if "/" in clean_case else "",
                petitioner=petitioner,
                respondent=respondent,
                advocate_petitioner=advocate,
                court_number=court_no,
                judge=judge,
                purpose=current_stage,
            )
        )

    return results


def _normalize_courts(courts: Any) -> list[tuple[str, str]]:
    """Extract valid (court_no, court_name) pairs, skipping optgroup header keys like 'D'."""
    if isinstance(courts, dict):
        return [
            (str(k).strip(), str(v).strip())
            for k, v in courts.items()
            if str(k).strip() and ("^" in str(k) or str(k).strip().isdigit())
        ]
    normalized: list[tuple[str, str]] = []
    for court in courts:
        c_no = str(getattr(court, "value", getattr(court, "code", court))).strip()
        c_name = str(getattr(court, "name", "")).strip()
        if c_no and ("^" in c_no or c_no.isdigit()):
            normalized.append((c_no, c_name))
    return normalized


class _SessionState:
    """Tracks reusable eCourts session & establishment state within a complex run."""

    def __init__(self, *, force_reinit: bool = False) -> None:
        self.ready: bool = False
        self.force_reinit: bool = force_reinit
        self.est_code: str | None = None


async def _fetch_board_entries(
    client: DistrictCourtClient,
    *,
    complex_code: str,
    est_code: str,
    court_no: str,
    court_name: str,
    causelist_date: str,
    civil: bool,
    session_state: _SessionState | None = None,
    max_attempts: int = 5,
) -> list[Any]:
    """Submit cause list form reusing the active session when valid and extract rows."""
    bare_complex = client._bare_complex_code(complex_code)
    state = session_state or _SessionState()

    def build_form(captcha: str) -> dict[str, Any]:
        return endpoints.cause_list_form(
            state_code=BENGALURU_STATE_CODE,
            dist_code=BENGALURU_DISTRICT_CODE,
            court_complex_code=bare_complex,
            est_code=est_code,
            court_no=court_no,
            court_name=court_name,
            causelist_date=causelist_date,
            civil=civil,
            captcha=captcha,
        )

    last_error: Exception | None = None
    captcha_failures = 0
    for attempt in range(max_attempts):
        if not state.ready:
            has_live_token = bool(getattr(client, "_app_token", ""))
            if state.force_reinit or not has_live_token:
                await client._init_session()
                state.force_reinit = False
            await client._setup_court(
                state_code=BENGALURU_STATE_CODE,
                dist_code=BENGALURU_DISTRICT_CODE,
                court_complex_code=bare_complex,
                est_code=est_code,
            )
            state.ready = True
            state.est_code = est_code
        elif state.est_code != est_code:
            await client._setup_court(
                state_code=BENGALURU_STATE_CODE,
                dist_code=BENGALURU_DISTRICT_CODE,
                court_complex_code=bare_complex,
                est_code=est_code,
            )
            state.est_code = est_code

        captcha = await client._solve_captcha()
        if not captcha:
            logger.debug("CAPTCHA attempt %d skipped (empty OCR decode)", attempt + 1)
            if attempt + 1 < max_attempts:
                await polite_delay(0.8, 1.5)
            continue

        try:
            result = await client._post_ajax("cause_list/submitCauseList", build_form(captcha))
            html = (
                result.get("case_data")
                or result.get("causelist_data")
                or result.get("cause_list_data")
                or ""
            )
            return parse_cause_list_html_with_stage(html)
        except CaptchaError as exc:
            last_error = exc
            captcha_failures += 1
            if captcha_failures >= 2:
                state.ready = False
                state.force_reinit = True
            if attempt + 1 < max_attempts:
                await polite_delay(1.0, 2.0)
        except (MalformedResponseError, ServerError, httpx.HTTPError) as exc:
            last_error = exc
            state.ready = False
            state.force_reinit = True
            if attempt + 1 < max_attempts:
                await polite_delay(1.0, 2.0)

    if last_error is not None:
        raise last_error
    raise CaptchaError(f"CAPTCHA failed after {max_attempts} attempts")


def _list_modes_for_complex(complex_key: str) -> tuple[tuple[bool, str], ...]:
    if complex_key == "cmm":
        return ((False, "CRIMINAL"),)
    if complex_key == "commercial_court":
        return ((True, "CIVIL"),)
    return ((True, "CIVIL"), (False, "CRIMINAL"))


async def fetch_complex_causelist(
    complex_cfg: CourtComplex,
    causelist_date: str,  # Format: "DD-MM-YYYY"
    *,
    use_active_boards: bool = True,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Fetch Civil & Criminal cause lists sequentially with per-board SQLite checkpointing."""
    solver = get_captcha_solver()
    collected_rows: list[dict[str, Any]] = []

    existing_boards = load_active_boards()
    complex_cached_boards = (
        {b for b in existing_boards if b[0] == complex_cfg.key}
        if (use_active_boards and existing_boards)
        else set()
    )
    discovered_active: set[BoardKey] = set()
    active_job = _CURRENT_SYNC_JOB.get()
    resume_mode = bool(active_job.get("resume", True)) if active_job else True

    async with DistrictCourtClient(captcha_solver=solver) as client:
        complexes = await call_with_retry(
            lambda: client.list_complexes(
                state_code=BENGALURU_STATE_CODE,
                dist_code=BENGALURU_DISTRICT_CODE,
            )
        )
        matched_complex = next(
            (
                val
                for val in complexes
                if complex_cfg.complex_code in str(val)
                or complex_cfg.short_name.lower() in str(complexes[val]).lower()
            ),
            None,
        )
        if not matched_complex:
            raise RuntimeError(f"Could not resolve live complex code for {complex_cfg.name}")

        parsed_code, parsed_est_codes, needs_est = parse_complex_value(str(matched_complex))

        if needs_est:
            target_ests = tuple(parsed_est_codes) if parsed_est_codes else complex_cfg.establishment_codes
        else:
            target_ests = ("",)

        list_modes = _list_modes_for_complex(complex_cfg.key)
        discovered_seed: list[tuple[str, str, str, str]] = []

        for est_code in target_ests:
            if active_job and active_job.get("cancel_requested"):
                break
            await polite_delay()
            try:
                courts = await call_with_retry(
                    lambda est=est_code: client.list_cause_list_courts(
                        state_code=BENGALURU_STATE_CODE,
                        dist_code=BENGALURU_DISTRICT_CODE,
                        court_complex_code=parsed_code,
                        est_code=est,
                    ),
                    retries=2,
                )
            except (CaptchaError, ServerError, httpx.HTTPError, ValueError, RuntimeError) as exc:
                logger.warning("Failed listing courts for %s (est=%r): %s", complex_cfg.key, est_code, exc)
                continue

            for court_no, court_name in _normalize_courts(courts):
                for _is_civil, list_label in list_modes:
                    board_key: BoardKey = (complex_cfg.key, est_code, court_no, list_label)
                    if complex_cached_boards and board_key not in complex_cached_boards:
                        continue
                    discovered_seed.append((est_code, court_no, court_name, list_label))

        if discovered_seed:
            seed_sync_boards(
                causelist_date,
                complex_cfg.key,
                discovered_seed,
                reset_existing=not resume_mode,
                db_path=db_path,
            )

        progress = get_sync_board_progress(causelist_date, complex_cfg.key, db_path=db_path)
        pending_boards = [b for b in progress["boards"] if b["status"] == "pending"]
        already_done_count = sum(1 for b in progress["boards"] if b["status"] == "done")
        total_complex_boards = len(pending_boards) + already_done_count

        if active_job is not None:
            active_job["total_boards"] = total_complex_boards
            active_job["completed_boards"] = already_done_count

        max_concurrent = get_max_concurrent_boards()
        worker_count = min(max_concurrent, max(len(pending_boards), 1))
        board_started_at = time.monotonic()
        completed_in_run = 0
        state_lock = asyncio.Lock()

        async def _process_board(
            worker_client: DistrictCourtClient,
            worker_session: _SessionState,
            board: dict[str, Any],
        ) -> None:
            nonlocal completed_in_run
            if active_job and active_job.get("cancel_requested"):
                return
            est_code = str(board["est_code"])
            court_no = str(board["court_no"])
            court_name = str(board.get("court_name") or "")
            list_label = str(board["list_type"]).upper()
            is_civil = list_label == "CIVIL"
            board_key = (complex_cfg.key, est_code, court_no, list_label)

            if active_job is not None:
                active_job["current_board"] = f"{court_name} ({list_label})"

            await polite_delay()
            try:
                entries = await asyncio.wait_for(
                    _fetch_board_entries(
                        worker_client,
                        complex_code=parsed_code,
                        est_code=est_code,
                        court_no=court_no,
                        court_name=court_name,
                        causelist_date=causelist_date,
                        civil=is_civil,
                        session_state=worker_session,
                    ),
                    timeout=120.0,
                )
                board_rows: list[dict[str, Any]] = []
                for entry in entries:
                    row = _serialize_item(entry)
                    row.update(
                        {
                            "complex_key": complex_cfg.key,
                            "est_code": est_code,
                            "court_no": court_no,
                            "judge_name": court_name,
                            "list_type": list_label,
                        }
                    )
                    cleaned = clean_causelist_row(row, court_no, court_name)
                    board_rows.append(cleaned)

                save_causelist_board_rows(
                    causelist_date,
                    complex_cfg.key,
                    est_code,
                    court_no,
                    list_label,
                    board_rows,
                    db_path=db_path,
                )
                mark_sync_board(
                    causelist_date,
                    complex_cfg.key,
                    est_code,
                    court_no,
                    list_label,
                    status="done",
                    row_count=len(board_rows),
                    db_path=db_path,
                )
                async with state_lock:
                    if entries:
                        discovered_active.add(board_key)
                    collected_rows.extend(board_rows)
            except (TimeoutError, CaptchaError, ServerError, httpx.HTTPError, ValueError, RuntimeError) as exc:
                err_msg = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
                worker_session.ready = False
                worker_session.force_reinit = True
                mark_sync_board(
                    causelist_date,
                    complex_cfg.key,
                    est_code,
                    court_no,
                    list_label,
                    status="failed",
                    error=err_msg,
                    db_path=db_path,
                )
                logger.warning(
                    "Skipped %s | est=%s court=%s (%s): %s",
                    complex_cfg.key,
                    est_code,
                    court_no,
                    list_label,
                    err_msg,
                )

            async with state_lock:
                completed_in_run += 1
                if active_job is not None:
                    done_now = already_done_count + completed_in_run
                    active_job["completed_boards"] = done_now
                    active_job["rows_synced"] = int(active_job.get("_base_rows_synced") or 0) + len(collected_rows)
                    elapsed_boards = max(time.monotonic() - board_started_at, 0.1)
                    remaining = len(pending_boards) - completed_in_run
                    active_job["eta_seconds"] = round((elapsed_boards / completed_in_run) * remaining, 1)

        primary_session = _SessionState(force_reinit=not bool(getattr(client, "_app_token", "")))
        if worker_count <= 1:
            for board in pending_boards:
                if active_job and active_job.get("cancel_requested"):
                    break
                await _process_board(client, primary_session, board)
        else:
            queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
            for board in pending_boards:
                queue.put_nowait(board)

            async def _worker(worker_id: int) -> None:
                if worker_id == 0:
                    while not queue.empty():
                        if active_job and active_job.get("cancel_requested"):
                            break
                        try:
                            board = queue.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                        try:
                            await _process_board(client, primary_session, board)
                        finally:
                            queue.task_done()
                else:
                    async with DistrictCourtClient(captcha_solver=solver) as extra_client:
                        extra_session = _SessionState(force_reinit=True)
                        while not queue.empty():
                            if active_job and active_job.get("cancel_requested"):
                                break
                            try:
                                board = queue.get_nowait()
                            except asyncio.QueueEmpty:
                                break
                            try:
                                await _process_board(extra_client, extra_session, board)
                            finally:
                                queue.task_done()

            await asyncio.gather(*(_worker(idx) for idx in range(worker_count)))

    was_cancelled = bool(active_job and active_job.get("cancel_requested"))
    if not use_active_boards and not was_cancelled:
        other_boards = {b for b in (existing_boards or set()) if b[0] != complex_cfg.key}
        save_active_boards(other_boards | discovered_active)
    elif discovered_active:
        merged_boards = set(existing_boards or set()) | discovered_active
        save_active_boards(merged_boards)

    export_causelist_complex_json(causelist_date, complex_cfg.key, db_path=db_path)
    logger.info("Saved %d new cause list rows for %s (%s)", len(collected_rows), complex_cfg.short_name, causelist_date)
    return collected_rows
