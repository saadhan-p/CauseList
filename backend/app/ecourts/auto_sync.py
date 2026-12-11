"""Daily automatic cause list sync scheduler for FastAPI lifespan."""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from app.ecourts.courts import get_court_complex
from app.ecourts.storage import (
    IST,
    get_auto_sync_config,
    get_sync_board_progress,
    reset_failed_sync_boards,
    update_auto_sync_run_state,
)

logger = logging.getLogger(__name__)

HHMM_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
_AUTO_SYNC_LOCK = asyncio.Lock()


def validate_hhmm(raw: str) -> str:
    cleaned = (raw or "").strip()
    if not HHMM_RE.match(cleaned):
        raise ValueError(f"Invalid time '{raw}'. Expected 24-hour HH:MM format (e.g. '17:30').")
    return cleaned


def validate_target_day(raw: str) -> str:
    cleaned = (raw or "tomorrow").strip().lower()
    if cleaned not in {"auto", "today", "tomorrow", "custom"}:
        raise ValueError("target_day must be one of: auto, today, tomorrow, custom.")
    return cleaned


def validate_optional_date(raw: str | None) -> str | None:
    """Accept YYYY-MM-DD or DD-MM-YYYY or blank; return DD-MM-YYYY or None."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%d-%m-%Y")
        except ValueError:
            continue
    raise ValueError(f"Invalid calendar date '{raw}'. Expected DD-MM-YYYY or YYYY-MM-DD.")


def validate_complex_key(raw: str) -> str:
    cleaned = (raw or "all").strip().lower()
    if cleaned == "all":
        return "all"
    return get_court_complex(cleaned).key


def resolve_auto_target_date(
    target_day: str = "tomorrow",
    now_ist: datetime | None = None,
    custom_target_date: str | None = None,
) -> str:
    """Resolve DD-MM-YYYY target date from target_day policy ('tomorrow', 'auto', 'today', 'custom')."""
    now = now_ist or datetime.now(IST)
    mode = (target_day or "tomorrow").strip().lower()
    if mode == "custom" and custom_target_date:
        clean_custom = validate_optional_date(custom_target_date)
        if clean_custom:
            return clean_custom
    if mode == "today":
        target = now
    elif mode == "tomorrow":
        target = now + timedelta(days=1)
    else:
        target = now + timedelta(days=1) if now.hour >= 16 else now
    return target.strftime("%d-%m-%Y")


def _parse_hhmm(raw: str) -> tuple[int, int]:
    try:
        hour, minute = (int(part) for part in (raw or "17:30").split(":", 1))
        return hour, minute
    except ValueError:
        return 17, 30


def _parse_run_date(raw: str | None) -> datetime | None:
    if not raw or not str(raw).strip():
        return None
    try:
        dt = datetime.strptime(str(raw).strip(), "%d-%m-%Y")
        return dt.replace(tzinfo=IST)
    except ValueError:
        return None


def compute_next_run_at(config: dict[str, Any], now_ist: datetime | None = None) -> str | None:
    """Return the next scheduled IST timestamp, or None when disabled/completed."""
    if not config.get("enabled"):
        return None
    now = now_ist or datetime.now(IST)
    hour, minute = _parse_hhmm(str(config.get("run_time_ist") or "17:30"))

    specific_date = _parse_run_date(config.get("run_date"))
    if specific_date is not None:
        scheduled = specific_date.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if config.get("last_run_date_ist") == scheduled.strftime("%Y-%m-%d"):
            return None
        return scheduled.isoformat(timespec="seconds")

    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    today_key = now.strftime("%Y-%m-%d")
    if config.get("last_run_date_ist") == today_key or candidate <= now:
        candidate = candidate + timedelta(days=1)
    return candidate.isoformat(timespec="seconds")


def should_run_auto_sync(config: dict[str, Any], now_ist: datetime | None = None) -> bool:
    """Check whether today's or exact-date scheduled sync is due and has not run yet."""
    if not config.get("enabled"):
        return False
    now = now_ist or datetime.now(IST)
    hhmm = str(config.get("run_time_ist") or "17:30")
    if not HHMM_RE.match(hhmm.strip()):
        return False
    hour, minute = _parse_hhmm(hhmm)

    specific_date = _parse_run_date(config.get("run_date"))
    if specific_date is not None:
        scheduled = specific_date.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if config.get("last_run_date_ist") == scheduled.strftime("%Y-%m-%d"):
            return False
        return now >= scheduled

    today_key = now.strftime("%Y-%m-%d")
    if config.get("last_run_date_ist") == today_key:
        return False
    scheduled = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return now >= scheduled


def has_active_sync_job() -> bool:
    from app.ecourts.cause_list_service import _CAUSELIST_SYNC_JOBS

    return any(
        job.get("status") in {"queued", "running"}
        for job in _CAUSELIST_SYNC_JOBS.values()
    )


def get_auto_sync_status_view(*, db_path: Path | None = None) -> dict[str, Any]:
    from app.ecourts.cause_list_service import get_causelist_sync_job

    config = get_auto_sync_config(db_path=db_path)
    last_job_id = config.get("last_job_id")
    active_job = get_causelist_sync_job(last_job_id) if last_job_id else None
    next_run_at = compute_next_run_at(config)
    next_ref = datetime.fromisoformat(next_run_at) if next_run_at else datetime.now(IST)
    next_target_date = resolve_auto_target_date(
        str(config.get("target_day") or "tomorrow"),
        now_ist=next_ref,
        custom_target_date=config.get("target_date"),
    )
    return {
        **config,
        "next_run_at": next_run_at,
        "next_target_date": next_target_date,
        "active_job": active_job,
    }


def prepare_auto_sync_job(
    *,
    scheduled: bool = True,
    now_ist: datetime | None = None,
    db_path: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Register a sync job for the configured schedule and record it in SQLite."""
    now = now_ist or datetime.now(IST)
    config = get_auto_sync_config(db_path=db_path)
    target_date = resolve_auto_target_date(
        config.get("target_day", "tomorrow"),
        now_ist=now,
        custom_target_date=config.get("target_date"),
    )
    complex_key = config.get("complex_key") or "all"
    from app.ecourts.cause_list_service import register_causelist_sync_job

    job_id = f"auto-{uuid.uuid4().hex[:6]}"
    job = register_causelist_sync_job(job_id, target_date, complex_key)
    specific_date = _parse_run_date(config.get("run_date")) if scheduled else None
    run_date_marker = (
        specific_date.strftime("%Y-%m-%d")
        if specific_date is not None
        else now.strftime("%Y-%m-%d")
    )
    updated_cfg = update_auto_sync_run_state(
        last_run_date_ist=run_date_marker if scheduled else None,
        last_job_id=job_id,
        last_status="running",
        last_rows_synced=0,
        last_run_at=now.isoformat(timespec="seconds"),
        db_path=db_path,
    )
    return job, updated_cfg


async def execute_prepared_auto_sync_job(
    job_id: str,
    target_date: str,
    complex_key: str,
    *,
    full_scan: bool = False,
    scheduled: bool = True,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Run a previously registered auto-sync job and persist its completion state."""
    from app.ecourts.cause_list_service import run_causelist_sync_job

    async with _AUTO_SYNC_LOCK:
        result = await run_causelist_sync_job(
            job_id,
            target_date,
            complex_key,
            use_active_boards=not full_scan,
            db_path=db_path,
        )
        now = datetime.now(IST)
        finished_ist = now.isoformat(timespec="seconds")
        status_str = str(result.get("status") or "completed")
        mark_date: str | None = None
        if scheduled:
            mark_date = now.strftime("%Y-%m-%d")
        elif status_str == "completed":
            cfg = get_auto_sync_config(db_path=db_path)
            hhmm = str(cfg.get("run_time_ist") or "17:30")
            try:
                hour, minute = (int(p) for p in hhmm.split(":", 1))
                sched_dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if now >= sched_dt:
                    mark_date = now.strftime("%Y-%m-%d")
            except ValueError:
                pass
        update_auto_sync_run_state(
            last_run_date_ist=mark_date,
            last_job_id=job_id,
            last_status=status_str,
            last_rows_synced=int(result.get("rows_synced") or 0),
            last_run_at=finished_ist,
            db_path=db_path,
        )
        if db_path is None:
            try:
                from app.ecourts.adapter import to_iso_date
                from app.services.causelist_service import causelist_service

                iso_target = to_iso_date(target_date)
                if int(result.get("rows_synced") or 0) > 0:
                    causelist_service.import_ecourts_cached(iso_target, complex_key=complex_key)
                elif status_str != "cancelled":
                    await causelist_service.fetch_for_date(
                        hearing_date=iso_target,
                        source="telegram",
                    )
            except Exception:
                logger.exception("Failed syncing auto-sync result into CauseList PostgreSQL for %s", target_date)

        # Schedule delayed error check/retry if any board failed during auto-fetch
        if status_str != "cancelled":
            cfg = get_auto_sync_config(db_path=db_path)
            progress = get_sync_board_progress(
                target_date, None if complex_key == "all" else complex_key, db_path=db_path
            )
            failed_count = int(progress.get("failed") or 0)
            if failed_count > 0 and cfg.get("auto_retry_enabled", True):
                delay_mins = max(1, int(cfg.get("retry_delay_minutes") or 30))
                retry_at = (now + timedelta(minutes=delay_mins)).isoformat(timespec="seconds")
                update_auto_sync_run_state(
                    pending_retry_at=retry_at,
                    pending_retry_target_date=target_date,
                    last_retry_status=f"scheduled ({failed_count} error(s) • runs in {delay_mins}m)",
                    db_path=db_path,
                )
                logger.info(
                    "Scheduled delayed retry at %s for %s (%d failed board(s))",
                    retry_at,
                    target_date,
                    failed_count,
                )
            else:
                update_auto_sync_run_state(
                    pending_retry_at="",
                    pending_retry_target_date="",
                    last_retry_status="no_errors" if failed_count == 0 else "disabled",
                    db_path=db_path,
                )
        return result


def should_run_auto_retry(config: dict[str, Any], now_ist: datetime | None = None) -> bool:
    """Return True when a delayed post-sync error retry is due."""
    if not config.get("auto_retry_enabled", True):
        return False
    raw_at = config.get("pending_retry_at")
    raw_target = config.get("pending_retry_target_date")
    if not raw_at or not raw_target:
        return False
    try:
        due_dt = datetime.fromisoformat(str(raw_at))
        if due_dt.tzinfo is None:
            due_dt = due_dt.replace(tzinfo=IST)
    except ValueError:
        return False
    now = now_ist or datetime.now(IST)
    return now >= due_dt


async def execute_pending_auto_retry(
    config: dict[str, Any],
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Check failed boards for pending_retry_target_date and retry only if errors still exist."""
    target_date = str(config.get("pending_retry_target_date") or "").strip()
    complex_key = str(config.get("complex_key") or "all").strip() or "all"
    now_str = datetime.now(IST).isoformat(timespec="seconds")

    if not target_date:
        update_auto_sync_run_state(pending_retry_at="", pending_retry_target_date="", db_path=db_path)
        return {"status": "skipped", "reason": "no_target_date"}

    before = get_sync_board_progress(
        target_date, None if complex_key == "all" else complex_key, db_path=db_path
    )
    failed_before = int(before.get("failed") or 0)
    if failed_before == 0:
        update_auto_sync_run_state(
            pending_retry_at="",
            pending_retry_target_date="",
            last_retry_status="no_errors (already clean)",
            last_retry_at=now_str,
            db_path=db_path,
        )
        return {"status": "skipped", "reason": "no_errors", "target_date": target_date}

    async with _AUTO_SYNC_LOCK:
        from app.ecourts.cause_list_service import register_causelist_sync_job, run_causelist_sync_job

        reset_count = reset_failed_sync_boards(
            target_date, None if complex_key == "all" else complex_key, db_path=db_path
        )
        retry_job_id = f"retry-{uuid.uuid4().hex[:6]}"
        register_causelist_sync_job(retry_job_id, target_date, complex_key, resume=True)
        update_auto_sync_run_state(
            last_job_id=retry_job_id,
            last_retry_status=f"retrying {reset_count} failed board(s)...",
            db_path=db_path,
        )
        result = await run_causelist_sync_job(
            retry_job_id,
            target_date,
            complex_key,
            use_active_boards=True,
            db_path=db_path,
        )
        after = get_sync_board_progress(
            target_date, None if complex_key == "all" else complex_key, db_path=db_path
        )
        failed_after = int(after.get("failed") or 0)
        finished_str = datetime.now(IST).isoformat(timespec="seconds")

        if db_path is None:
            try:
                from app.ecourts.adapter import to_iso_date
                from app.services.causelist_service import causelist_service

                causelist_service.import_ecourts_cached(
                    to_iso_date(target_date), complex_key=complex_key
                )
            except Exception:
                logger.exception("Failed syncing auto-retry result into PostgreSQL for %s", target_date)

        update_auto_sync_run_state(
            pending_retry_at="",
            pending_retry_target_date="",
            last_retry_status=(
                f"clean (resolved all {failed_before})"
                if failed_after == 0
                else f"completed ({failed_after} still failing)"
            ),
            last_retry_at=finished_str,
            db_path=db_path,
        )
        return {
            "status": result.get("status"),
            "target_date": target_date,
            "failed_before": failed_before,
            "failed_after": failed_after,
            "rows_synced": result.get("rows_synced", 0),
        }


async def auto_sync_scheduler_loop(poll_interval_seconds: float = 60.0) -> None:
    """Background loop inside FastAPI lifespan that runs daily cause list syncs and delayed retries."""
    logger.info("Daily cause list auto-sync scheduler started.")
    try:
        while True:
            try:
                config = get_auto_sync_config()
                now = datetime.now(IST)
                if should_run_auto_sync(config, now_ist=now) and not has_active_sync_job():
                    job, _ = prepare_auto_sync_job(now_ist=now)
                    logger.info(
                        "Starting scheduled daily cause list sync %s for %s (%s)",
                        job["job_id"],
                        job["target_date"],
                        job["complex_key"],
                    )
                    await execute_prepared_auto_sync_job(
                        job["job_id"],
                        job["target_date"],
                        job["complex_key"],
                        full_scan=bool(config.get("full_scan")),
                    )
                elif should_run_auto_retry(config, now_ist=now) and not has_active_sync_job():
                    logger.info(
                        "Running delayed auto-retry check for %s",
                        config.get("pending_retry_target_date"),
                    )
                    await execute_pending_auto_retry(config)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Error inside daily auto-sync scheduler tick")
            await asyncio.sleep(poll_interval_seconds)
    except asyncio.CancelledError:
        logger.info("Daily cause list auto-sync scheduler stopped.")
