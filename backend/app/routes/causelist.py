from pathlib import Path
import re
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, Response
from app.config import settings
from app.models import (
    CauseListRecord,
    DailySummaryResponse,
    ExportRequest,
    FetchCauseListRequest,
    FetchCauseListResponse,
    FetchJobStatusResponse,
    ProcessMemoBatchRequest,
)
from app.parser.normalizer import parse_text_causelist
from app.security import rate_limit, require_admin
from app.services.causelist_service import causelist_service
from app.services.search_service import filter_records

router = APIRouter(prefix="/api", tags=["causelist"])
_JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


def _reject_court_holiday(hearing_date: str) -> None:
    from app.ecourts.auto_sync import is_court_holiday

    is_holiday, reason = is_court_holiday(hearing_date)
    if is_holiday:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot fetch cause lists for {hearing_date}: {reason}.",
        )


@router.post("/causelist/fetch", response_model=FetchCauseListResponse, dependencies=[Depends(require_admin)])
async def fetch_causelist(payload: FetchCauseListRequest):
    _reject_court_holiday(payload.hearing_date)
    return await causelist_service.fetch_for_date(
        hearing_date=payload.hearing_date,
        channel_ids=payload.channels,
        use_demo_if_unconfigured=payload.use_demo_if_unconfigured,
        source=payload.source,
        complex_key=payload.complex_key,
        full_scan=payload.full_scan,
        resume=payload.resume,
    )


@router.post("/causelist/fetch/start", response_model=FetchJobStatusResponse, dependencies=[Depends(require_admin)])
async def start_fetch_causelist(payload: FetchCauseListRequest):
    """Start a background cause list fetch job and return a job_id for progress polling."""
    _reject_court_holiday(payload.hearing_date)
    return causelist_service.start_fetch_job(
        hearing_date=payload.hearing_date,
        channel_ids=payload.channels,
        use_demo_if_unconfigured=payload.use_demo_if_unconfigured,
        source=payload.source,
        complex_key=payload.complex_key,
        full_scan=payload.full_scan,
        resume=payload.resume,
    )


@router.get("/causelist/fetch/status/{job_id}", response_model=FetchJobStatusResponse, dependencies=[Depends(require_admin)])
def get_fetch_causelist_status(job_id: str):
    """Get live progress and final result for a cause list fetch job."""
    if not _JOB_ID_PATTERN.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="Invalid job ID format")
    job = causelist_service.get_fetch_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Fetch job not found")
    return job


@router.post("/causelist/upload", response_model=FetchCauseListResponse, dependencies=[Depends(require_admin)])
async def upload_causelist_file(
    hearing_date: str = Form(...),
    district: str = Form(""),
    court_name: str = Form(""),
    file: UploadFile = File(...),
):
    """Manually upload a PDF, Excel, CSV, or image cause list for parsing."""
    raw_name = file.filename or "uploaded_file"
    filename = Path(raw_name).name
    ext = Path(filename).suffix.lower()
    content = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_mb} MB.",
        )

    tmp_path = settings.temp_dir / f"manual_{uuid.uuid4().hex[:8]}_{filename}"
    tmp_path.write_bytes(content)

    warnings: List[str] = []
    try:
        if ext == ".pdf":
            from app.parser.pdf_parser import parse_pdf_causelist

            records, warnings = parse_pdf_causelist(
                file_path=tmp_path,
                hearing_date=hearing_date,
                telegram_channel="manual_upload",
                source_message_id=filename,
                default_district=district,
                default_court_name=court_name,
            )
        elif ext in {".xlsx", ".xls", ".csv"}:
            from app.parser.excel_parser import parse_excel_causelist

            records = parse_excel_causelist(
                file_path=tmp_path,
                hearing_date=hearing_date,
                telegram_channel="manual_upload",
                source_message_id=filename,
                default_district=district,
                default_court_name=court_name,
            )
        elif ext in {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".bmp"}:
            from app.parser.image_parser import extract_text_from_image

            ocr_text, _ = extract_text_from_image(content)
            records = parse_text_causelist(
                raw_text=ocr_text,
                hearing_date=hearing_date,
                telegram_channel="manual_upload",
                source_message_id=filename,
                default_district=district,
                default_court_name=court_name,
                file_name=filename,
            )
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")
    finally:
        tmp_path.unlink(missing_ok=True)

    return causelist_service.add_manual_records(hearing_date, records, warnings)


@router.get("/causelist/dates", response_model=List[str])
def get_available_dates():
    return causelist_service.get_stored_dates()


@router.get("/causelist/collection", response_model=Optional[FetchCauseListResponse])
def get_stored_collection(hearing_date: str = Query(...)):
    return causelist_service.get_collection(hearing_date)


@router.get("/causelist/search", dependencies=[Depends(rate_limit("search", 120, 60))])
def search_causelist(
    hearing_date: str = Query(...),
    lawyer_name: Optional[str] = Query(None),
    court_hall: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    court_name: Optional[str] = Query(None),
    query: Optional[str] = Query(None),
    sort_by: Optional[str] = Query(None),
    sort_order: str = Query("asc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    records, total = causelist_service.search_records(
        hearing_date,
        lawyer_name=lawyer_name,
        court_hall=court_hall,
        district=district,
        court_name=court_name,
        query=query,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return JSONResponse(
        content={
            "items": [r.model_dump() for r in records],
            "total": total,
            "page": page,
            "page_size": page_size,
        },
        headers={"Cache-Control": "private, max-age=30"},
    )


@router.get("/causelist/summary", response_model=DailySummaryResponse)
def get_summary(hearing_date: str = Query(...)):
    summary = causelist_service.get_summary(hearing_date)
    if not summary:
        raise HTTPException(
            status_code=404,
            detail=f"No cause list fetched yet for {hearing_date}. Call POST /api/causelist/fetch first.",
        )
    return summary


@router.post("/export/excel", dependencies=[Depends(rate_limit("export", 30, 60))])
def export_excel(payload: ExportRequest):
    from app.exporters.excel_exporter import export_records_to_excel

    records = filter_records(
        records=causelist_service.get_records(payload.hearing_date),
        lawyer_name=payload.lawyer_name,
        court_hall=payload.court_hall,
        district=payload.district,
        court_name=payload.court_name,
        query=payload.query,
    )
    excel_bytes = export_records_to_excel(records, payload.hearing_date)
    return Response(
        content=excel_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="causelist_{payload.hearing_date}.xlsx"'},
    )


@router.post("/export/pdf", dependencies=[Depends(rate_limit("export", 30, 60))])
def export_pdf(payload: ExportRequest):
    from app.exporters.pdf_exporter import export_records_to_pdf

    records = filter_records(
        records=causelist_service.get_records(payload.hearing_date),
        lawyer_name=payload.lawyer_name,
        court_hall=payload.court_hall,
        district=payload.district,
        court_name=payload.court_name,
        query=payload.query,
    )
    parts = [
        f"{k}={v}"
        for k, v in [
            ("Lawyer", payload.lawyer_name),
            ("Hall", payload.court_hall),
            ("District", payload.district),
            ("Court", payload.court_name),
            ("Search", payload.query),
        ]
        if v
    ]
    pdf_bytes = export_records_to_pdf(
        records=records,
        hearing_date=payload.hearing_date,
        filter_summary=", ".join(parts) if parts else "All Records",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="causelist_{payload.hearing_date}.pdf"'},
    )


@router.post("/export/process-memo", dependencies=[Depends(rate_limit("export", 30, 60))])
def export_process_memo(payload: ProcessMemoBatchRequest):
    """Generate filled Process Memo PDF pages for one or more individual cases."""
    if not payload.items:
        raise HTTPException(status_code=400, detail="At least one case form item is required.")
    from app.exporters.process_memo_exporter import generate_process_memo_pdf

    pdf_bytes = generate_process_memo_pdf(payload.items)
    safe_lawyer = "".join(c if c.isalnum() else "_" for c in (payload.lawyer_name or "lawyer")).strip("_") or "lawyer"
    date_part = "".join(c if c.isalnum() or c in "-_" else "_" for c in (payload.hearing_date or "memo")).strip("_") or "memo"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="process_memo_{safe_lawyer}_{date_part}.pdf"'},
    )


@router.post("/export/process-memo/preview", dependencies=[Depends(rate_limit("export", 30, 60))])
def preview_process_memo(payload: ProcessMemoBatchRequest):
    """Render Process Memo PDF pages as PNG data URLs for cross-platform mobile & desktop preview."""
    if not payload.items:
        raise HTTPException(status_code=400, detail="At least one case form item is required.")
    if len(payload.items) > 50:
        raise HTTPException(status_code=400, detail="Preview supports at most 50 cases per request.")
    from app.exporters.process_memo_exporter import render_process_memo_preview_images

    total_pages, preview_pages = render_process_memo_preview_images(payload.items[:25])
    return {
        "total_pages": total_pages,
        "rendered_pages": len(preview_pages),
        "preview_pages": preview_pages,
    }
