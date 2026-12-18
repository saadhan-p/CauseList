"""FastAPI routes for Bengaluru eCourts web scraper controls and Bulk Excel Filler."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Annotated, Any, Optional
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.ecourts.adapter import to_ecourts_date, to_iso_date
from app.ecourts.courts import get_court_complex, list_court_complexes
from app.ecourts.storage import (
    get_causelist_dates,
    get_causelist_summary,
    get_sync_board_progress,
    list_cached_case_records,
    reset_failed_sync_boards,
    reset_single_sync_board,
    resolve_path,
    save_auto_sync_config,
)
from app.config import settings
from app.models import FetchCauseListResponse, FetchJobStatusResponse
from app.security import rate_limit, require_admin
from app.services.causelist_service import causelist_service

router = APIRouter(prefix="/api", tags=["ecourts"])
_BULK_JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{4,32}$")


def _reject_court_holiday(hearing_date: str) -> str:
    try:
        clean_date = to_ecourts_date(hearing_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    from app.ecourts.auto_sync import is_court_holiday

    is_holiday, reason = is_court_holiday(clean_date)
    if is_holiday:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot process cause lists for {hearing_date}: {reason}.",
        )
    return clean_date


class ImportCachedRequest(BaseModel):
    hearing_date: str
    complex_key: str = "all"


class RetrySingleBoardRequest(BaseModel):
    hearing_date: str
    complex_key: str
    est_code: str = ""
    court_no: str
    list_type: str


class AutoSyncConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    run_time_ist: Optional[str] = None
    complex_key: Optional[str] = None
    full_scan: Optional[bool] = None
    target_day: Optional[str] = None
    run_date: Optional[str] = None
    target_date: Optional[str] = None
    auto_retry_enabled: Optional[bool] = None
    retry_delay_minutes: Optional[int] = None


# ---------------------------------------------------------------------------
# eCourts Metadata, Cached DB Import, & Auto-Sync Controls
# ---------------------------------------------------------------------------


@router.get("/ecourts/complexes")
def get_ecourts_complexes() -> list[dict[str, Any]]:
    summary = get_causelist_summary()
    counts = {item["key"]: item for item in summary["complexes"]}
    return [
        {
            "key": c.key,
            "name": c.name,
            "short_name": c.short_name,
            "complex_code": c.complex_code,
            **counts.get(c.key, {"entry_count": 0, "judge_count": 0}),
        }
        for c in list_court_complexes()
    ]


@router.get("/ecourts/cached-dates")
def get_ecourts_cached_dates() -> dict[str, Any]:
    raw = get_causelist_dates()
    dates = []
    for item in raw.get("dates", []):
        ec_date = str(item["date"])
        try:
            iso = to_iso_date(ec_date)
        except ValueError:
            iso = ec_date
        dates.append(
            {
                "date": iso,
                "ecourts_date": ec_date,
                "count": int(item["count"]),
            }
        )
    return {"dates": dates}


@router.post("/ecourts/import-cached", response_model=FetchCauseListResponse, dependencies=[Depends(require_admin)])
def import_cached_ecourts_date(req: ImportCachedRequest) -> FetchCauseListResponse:
    _reject_court_holiday(req.hearing_date)
    return causelist_service.import_ecourts_cached(
        hearing_date=req.hearing_date,
        complex_key=req.complex_key,
    )


@router.get("/ecourts/sync-boards", dependencies=[Depends(require_admin)])
def ecourts_sync_boards(
    date: str = Query(...),
    complex_key: Optional[str] = Query(default=None),
) -> dict[str, Any]:
    try:
        clean_date = to_ecourts_date(date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    progress = get_sync_board_progress(clean_date, complex_key)
    failed_boards = [b for b in progress["boards"] if b["status"] == "failed"]
    return {
        "causelist_date": progress["causelist_date"],
        "total": progress["total"],
        "done": progress["done"],
        "pending": progress["pending"],
        "failed": progress["failed"],
        "rows_synced": progress["rows_synced"],
        "by_complex": progress["by_complex"],
        "failed_boards": failed_boards[:500],
    }


@router.post("/ecourts/retry-failed", response_model=FetchJobStatusResponse, dependencies=[Depends(require_admin)])
def retry_failed_ecourts_boards(req: ImportCachedRequest) -> FetchJobStatusResponse:
    try:
        clean_date = _reject_court_holiday(req.hearing_date)
        clean_complex = (req.complex_key or "all").strip().lower()
        if clean_complex != "all":
            clean_complex = get_court_complex(clean_complex).key
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    reset_failed_sync_boards(clean_date, clean_complex)
    return causelist_service.start_fetch_job(
        hearing_date=req.hearing_date,
        source="ecourts",
        complex_key=clean_complex,
        full_scan=False,
        resume=True,
    )


@router.post("/ecourts/retry-board", response_model=FetchJobStatusResponse, dependencies=[Depends(require_admin)])
def retry_single_ecourts_board(req: RetrySingleBoardRequest) -> FetchJobStatusResponse:
    try:
        clean_date = _reject_court_holiday(req.hearing_date)
        clean_complex = get_court_complex(req.complex_key).key
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    reset_single_sync_board(
        clean_date,
        clean_complex,
        req.est_code,
        req.court_no,
        req.list_type,
    )
    return causelist_service.start_fetch_job(
        hearing_date=req.hearing_date,
        source="ecourts",
        complex_key=clean_complex,
        full_scan=False,
        resume=True,
    )


@router.get("/ecourts/auto-sync", dependencies=[Depends(require_admin)])
def get_ecourts_auto_sync() -> dict[str, Any]:
    from app.ecourts.auto_sync import get_auto_sync_status_view

    return get_auto_sync_status_view()


@router.put("/ecourts/auto-sync", dependencies=[Depends(require_admin)])
def update_ecourts_auto_sync(req: AutoSyncConfigUpdate) -> dict[str, Any]:
    from app.ecourts.auto_sync import (
        get_auto_sync_status_view,
        validate_complex_key,
        validate_hhmm,
        validate_optional_date,
        validate_target_day,
    )

    try:
        clean_time = validate_hhmm(req.run_time_ist) if req.run_time_ist is not None else None
        clean_complex = validate_complex_key(req.complex_key) if req.complex_key is not None else None
        clean_target_day = validate_target_day(req.target_day) if req.target_day is not None else None
        clean_run_date = (
            ""
            if req.run_date == ""
            else (validate_optional_date(req.run_date) if req.run_date is not None else None)
        )
        clean_target_date = (
            ""
            if req.target_date == ""
            else (validate_optional_date(req.target_date) if req.target_date is not None else None)
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    save_auto_sync_config(
        enabled=req.enabled,
        run_time_ist=clean_time,
        complex_key=clean_complex,
        full_scan=req.full_scan,
        target_day=clean_target_day,
        run_date=clean_run_date,
        target_date=clean_target_date,
        auto_retry_enabled=req.auto_retry_enabled,
        retry_delay_minutes=req.retry_delay_minutes,
    )
    return get_auto_sync_status_view()


@router.post("/ecourts/auto-sync/run-now", dependencies=[Depends(require_admin)])
def run_ecourts_auto_sync_now(background_tasks: BackgroundTasks) -> dict[str, Any]:
    from app.ecourts.auto_sync import (
        execute_prepared_auto_sync_job,
        get_auto_sync_status_view,
        has_active_sync_job,
        prepare_auto_sync_job,
    )

    if has_active_sync_job():
        raise HTTPException(status_code=409, detail="A cause list sync job is already running.")
    try:
        job, cfg = prepare_auto_sync_job(scheduled=False)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    background_tasks.add_task(
        execute_prepared_auto_sync_job,
        job["job_id"],
        job["target_date"],
        job["complex_key"],
        full_scan=bool(cfg.get("full_scan")),
        scheduled=False,
    )
    return {"job": job, "config": get_auto_sync_status_view()}


# ---------------------------------------------------------------------------
# Bulk Excel Sheet Filler (Web Scrape + Cache -> 22-column .xlsx)
# ---------------------------------------------------------------------------


@router.get("/cases/cached", dependencies=[Depends(require_admin)])
def get_cached_cases(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
    rows = list_cached_case_records(limit=limit)
    return {"count": len(rows), "rows": rows}


@router.delete("/cases/cache", dependencies=[Depends(require_admin)])
def clear_cases_cache(clear_reports: bool = Query(default=True)) -> dict[str, Any]:
    from app.ecourts.bulk_case_service import clear_bulk_data

    deleted = clear_bulk_data(clear_reports=clear_reports)
    return {"status": "cleared", **deleted}


@router.get("/cases/bulk-reports", dependencies=[Depends(rate_limit("bulk_read", 60, 60))])
def get_bulk_reports() -> dict[str, Any]:
    from app.ecourts.bulk_case_service import list_bulk_reports

    reports = list_bulk_reports()
    return {"count": len(reports), "reports": reports}


@router.get("/cases/bulk-template", dependencies=[Depends(rate_limit("bulk_read", 60, 60))])
def download_bulk_template() -> Response:
    from app.ecourts.bulk_case_service import build_sample_template_bytes

    return Response(
        content=build_sample_template_bytes(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="court_bulk_template.xlsx"'},
    )


@router.post("/cases/bulk-enrich", dependencies=[Depends(rate_limit("bulk_enrich", 10, 600))])
async def bulk_enrich_cases(
    file: Annotated[UploadFile, File(...)],
    complex_key: Annotated[str, Form()] = "auto",
    max_cache_age_hours: Annotated[float, Form()] = 24.0,
) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xlsm", ".xls")):
        raise HTTPException(status_code=400, detail="Please upload an .xlsx or .xls file.")

    content = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum allowed upload size is {settings.max_upload_mb} MB.",
        )
    from app.ecourts.bulk_case_service import enrich_cases_from_excel

    try:
        return await enrich_cases_from_excel(
            excel_bytes=content,
            complex_key=complex_key,
            max_cache_age_hours=max_cache_age_hours,
            filename=file.filename,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/cases/bulk-enrich/async", dependencies=[Depends(rate_limit("bulk_enrich", 10, 600))])
async def bulk_enrich_cases_async(
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File(...)],
    complex_key: Annotated[str, Form()] = "auto",
    max_cache_age_hours: Annotated[float, Form()] = 24.0,
) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xlsm", ".xls")):
        raise HTTPException(status_code=400, detail="Please upload an .xlsx or .xls file.")

    content = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum allowed upload size is {settings.max_upload_mb} MB.",
        )
    from app.ecourts.bulk_case_service import enrich_cases_from_excel, register_queued_job

    job_id = uuid.uuid4().hex[:8]
    register_queued_job(job_id)
    background_tasks.add_task(
        enrich_cases_from_excel,
        content,
        0,
        complex_key,
        max_cache_age_hours,
        job_id,
        filename=file.filename,
    )
    return {
        "job_id": job_id,
        "status": "queued",
        "status_url": f"/api/cases/bulk-enrich/{job_id}",
        "download_url": f"/api/cases/bulk-enrich/{job_id}/download",
    }


@router.get("/cases/bulk-enrich/{job_id}")
def bulk_enrich_job_status(job_id: str) -> dict[str, Any]:
    if not _BULK_JOB_ID_PATTERN.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="Invalid job ID format.")
    from app.ecourts.bulk_case_service import get_bulk_job

    job = get_bulk_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.get("/cases/bulk-enrich/{job_id}/download")
def download_enriched_excel(job_id: str) -> FileResponse:
    if not _BULK_JOB_ID_PATTERN.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="Invalid job ID format.")
    from app.ecourts.bulk_case_service import EXPORTS_DIR

    exports_root = resolve_path(EXPORTS_DIR).resolve()
    file_path = (exports_root / f"court_report_{job_id}.xlsx").resolve()
    if file_path.parent != exports_root or not file_path.exists():
        raise HTTPException(status_code=404, detail="Enriched Excel report not found.")
    return FileResponse(
        path=file_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=f"court_report_{job_id}.xlsx",
    )
