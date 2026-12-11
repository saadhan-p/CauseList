"""Adapter bridging Bengaluru eCourts PostgreSQL scraper results into CauseListRecord models."""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging
from typing import Callable, Dict, List, Optional, Tuple
import uuid

from app.ecourts.courts import get_court_complex, list_court_complexes
from app.ecourts.storage import get_sync_board_progress, init_db, list_causelist_entries
from app.models import (
    CauseListRecord,
    ChannelCollectionStatus,
    ChannelResult,
    SourceReference,
)

logger = logging.getLogger(__name__)

ProgressCallback = Optional[Callable[[int, str, str, int, int, int], None]]


def to_ecourts_date(raw_date: str) -> str:
    """Convert YYYY-MM-DD (or DD-MM-YYYY) to DD-MM-YYYY."""
    cleaned = raw_date.strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%d-%m-%Y")
        except ValueError:
            continue
    raise ValueError(f"Invalid date '{raw_date}'. Expected DD-MM-YYYY or YYYY-MM-DD.")


def to_iso_date(raw_date: str) -> str:
    """Convert DD-MM-YYYY (or YYYY-MM-DD) to YYYY-MM-DD."""
    cleaned = raw_date.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Invalid date '{raw_date}'. Expected YYYY-MM-DD or DD-MM-YYYY.")


def _combine_advocates(adv_pet: Optional[str], adv_resp: Optional[str]) -> str:
    parts: List[str] = []
    for raw in (adv_pet, adv_resp):
        cleaned = " ".join((raw or "").split()).strip()
        if cleaned and cleaned not in parts:
            parts.append(cleaned)
    return " / ".join(parts)


def load_ecourts_records_from_sqlite(
    hearing_date: str,
    complex_key: str = "all",
    sync_errors: Optional[List[str]] = None,
) -> Tuple[List[CauseListRecord], List[ChannelResult], int, List[str]]:
    """Read scraped cause list rows for a date from PostgreSQL and map to CauseListRecord."""
    init_db()
    ec_date = to_ecourts_date(hearing_date)
    iso_date = to_iso_date(hearing_date)
    clean_complex = (complex_key or "all").strip().lower()
    if clean_complex != "all":
        clean_complex = get_court_complex(clean_complex).key

    target_complexes = (
        list_court_complexes()
        if clean_complex == "all"
        else [get_court_complex(clean_complex)]
    )

    rows = list_causelist_entries(ec_date, clean_complex)

    board_progress = get_sync_board_progress(
        ec_date, None if clean_complex == "all" else clean_complex
    )
    by_complex_boards: Dict[str, dict] = {
        item["key"]: item for item in board_progress.get("by_complex", [])
    }
    failed_boards_by_complex: Dict[str, List[str]] = {}
    for b in board_progress.get("boards", []):
        if b.get("status") == "failed":
            c_key = str(b.get("complex_key") or "")
            err = str(b.get("error") or "Board failed")
            failed_boards_by_complex.setdefault(c_key, []).append(
                f"{b.get('court_name') or b.get('court_no')} ({b.get('list_type')}): {err}"
            )

    records: List[CauseListRecord] = []
    counts_by_complex: Dict[str, int] = {}

    for r in rows:
        row = dict(r)
        c_key = str(row.get("complex_key") or "").strip()
        counts_by_complex[c_key] = counts_by_complex.get(c_key, 0) + 1
        try:
            court_name = get_court_complex(c_key).name
        except KeyError:
            court_name = c_key

        court_hall = str(row.get("court_hall") or row.get("court_no") or "").strip()
        case_number = str(row.get("case_number") or "").strip()
        source_id = ":".join(
            [
                str(row.get("est_code") or ""),
                str(row.get("court_no") or ""),
                str(row.get("list_type") or ""),
                str(row.get("serial_number") or row.get("id") or ""),
            ]
        )
        source_channel = f"ecourts:{c_key}"

        records.append(
            CauseListRecord(
                hearing_date=iso_date,
                district="Bengaluru",
                court_name=court_name,
                court_hall=court_hall,
                judge_name=str(row.get("judge_name") or "").strip(),
                case_number=case_number,
                petitioner=str(row.get("petitioner") or "").strip(),
                respondent=str(row.get("respondent") or "").strip(),
                lawyer_name=_combine_advocates(
                    row.get("advocate_petitioner"),
                    row.get("advocate_respondent"),
                ),
                case_stage=str(row.get("purpose") or "").strip(),
                telegram_channel=source_channel,
                source_message_id=source_id,
                source_references=[
                    SourceReference(
                        telegram_channel=source_channel,
                        source_message_id=source_id,
                        file_name=f"{c_key}.json",
                    )
                ],
                needs_verification=not bool(case_number),
                verification_reason="" if case_number else "Missing case number",
            )
        )

    channel_results: List[ChannelResult] = []
    warnings: List[str] = list(sync_errors or [])
    total_boards_done = 0

    for cfg in target_complexes:
        b_info = by_complex_boards.get(cfg.key, {})
        rec_count = counts_by_complex.get(cfg.key, 0)
        done_boards = int(b_info.get("done") or 0)
        total_boards = int(b_info.get("total") or 0)
        failed_boards = int(b_info.get("failed") or 0)
        total_boards_done += done_boards

        complex_failed_msgs = failed_boards_by_complex.get(cfg.key, [])
        if rec_count > 0:
            status = ChannelCollectionStatus.SUCCESS
        elif failed_boards > 0:
            status = ChannelCollectionStatus.FAILED
        else:
            status = ChannelCollectionStatus.EMPTY

        err_text = "; ".join(complex_failed_msgs[:3]) if complex_failed_msgs else None
        if complex_failed_msgs:
            for msg in complex_failed_msgs[:5]:
                warnings.append(f"eCourts {cfg.short_name} — {msg}")

        channel_results.append(
            ChannelResult(
                channel_id=f"ecourts_{cfg.key}",
                channel_name=f"eCourts • {cfg.short_name}",
                district="Bengaluru",
                status=status,
                messages_scanned=total_boards,
                documents_downloaded=done_boards if done_boards > 0 else (1 if rec_count > 0 else 0),
                records_extracted=rec_count,
                error=err_text,
            )
        )

    docs_count = total_boards_done if total_boards_done > 0 else sum(
        1 for c in channel_results if c.records_extracted > 0
    )
    return records, channel_results, docs_count, warnings


async def collect_from_ecourts(
    hearing_date: str,
    complex_key: str = "all",
    full_scan: bool = False,
    resume: bool = True,
    progress_cb: ProgressCallback = None,
) -> Tuple[List[CauseListRecord], List[ChannelResult], int, List[str]]:
    """Run live eCourts web scraping for hearing_date and map results to CauseListRecord."""
    from app.ecourts.cause_list_service import (
        get_causelist_sync_job,
        register_causelist_sync_job,
        run_causelist_sync_job,
    )

    ec_date = to_ecourts_date(hearing_date)
    job_id = f"ec-{uuid.uuid4().hex[:8]}"
    register_causelist_sync_job(job_id, ec_date, complex_key, resume=resume)

    if progress_cb is not None:
        progress_cb(
            8,
            "Scraping Bengaluru eCourts",
            f"Initializing eCourts web scraper for {ec_date}...",
            0,
            6 if complex_key == "all" else 1,
            0,
        )

    sync_task = asyncio.create_task(
        run_causelist_sync_job(
            job_id,
            ec_date,
            complex_key,
            use_active_boards=not full_scan,
        )
    )

    while not sync_task.done():
        await asyncio.sleep(0.6)
        status = get_causelist_sync_job(job_id)
        if status and progress_cb is not None:
            total_c = max(int(status.get("total_complexes") or 1), 1)
            done_c = int(status.get("completed_complexes") or 0)
            total_b = int(status.get("total_boards") or 0)
            done_b = int(status.get("completed_boards") or 0)
            frac = (done_c + (done_b / total_b if total_b > 0 else 0.0)) / total_c
            pct = max(10, min(85, int(10 + frac * 75)))
            cur_c = status.get("current_complex") or "Bengaluru Complexes"
            cur_b = status.get("current_board") or "Fetching boards..."
            progress_cb(
                pct,
                f"Scraping eCourts • {cur_c}",
                f"{cur_b} ({done_b}/{total_b} boards)" if total_b else str(cur_b),
                done_b if total_b else done_c,
                total_b if total_b else total_c,
                int(status.get("rows_synced") or 0),
            )

    sync_result = await sync_task
    sync_errors = list(sync_result.get("errors") or [])

    if progress_cb is not None:
        progress_cb(
            88,
            "Mapping eCourts records",
            "Loading scraped entries into CauseList format...",
            0,
            0,
            int(sync_result.get("rows_synced") or 0),
        )

    return load_ecourts_records_from_sqlite(
        hearing_date=hearing_date,
        complex_key=complex_key,
        sync_errors=sync_errors,
    )
