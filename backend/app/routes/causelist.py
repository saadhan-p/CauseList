from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from app.config import settings
from app.exporters.excel_exporter import export_records_to_excel
from app.exporters.pdf_exporter import export_records_to_pdf
from app.models import (
    CauseListRecord,
    DailySummaryResponse,
    ExportRequest,
    FetchCauseListRequest,
    FetchCauseListResponse,
)
from app.parser.excel_parser import parse_excel_causelist
from app.parser.image_parser import extract_text_from_image
from app.parser.normalizer import parse_text_causelist
from app.parser.pdf_parser import parse_pdf_causelist
from app.services.causelist_service import causelist_service
from app.services.search_service import filter_records

router = APIRouter(prefix="/api", tags=["causelist"])


@router.post("/causelist/fetch", response_model=FetchCauseListResponse)
async def fetch_causelist(payload: FetchCauseListRequest):
    return await causelist_service.fetch_for_date(
        hearing_date=payload.hearing_date,
        channel_ids=payload.channels,
        use_demo_if_unconfigured=payload.use_demo_if_unconfigured,
    )


@router.post("/causelist/upload", response_model=FetchCauseListResponse)
async def upload_causelist_file(
    hearing_date: str = Form(...),
    district: str = Form(""),
    court_name: str = Form(""),
    file: UploadFile = File(...),
):
    """Manually upload a PDF, Excel, CSV, or image cause list for parsing."""
    filename = file.filename or "uploaded_file"
    ext = Path(filename).suffix.lower()
    tmp_path = settings.temp_dir / f"manual_{filename}"
    content = await file.read()
    tmp_path.write_bytes(content)

    warnings: List[str] = []
    try:
        if ext == ".pdf":
            records, warnings = parse_pdf_causelist(
                file_path=tmp_path,
                hearing_date=hearing_date,
                telegram_channel="manual_upload",
                source_message_id=filename,
                default_district=district,
                default_court_name=court_name,
            )
        elif ext in {".xlsx", ".xls", ".csv"}:
            records = parse_excel_causelist(
                file_path=tmp_path,
                hearing_date=hearing_date,
                telegram_channel="manual_upload",
                source_message_id=filename,
                default_district=district,
                default_court_name=court_name,
            )
        elif ext in {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".bmp"}:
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


@router.get("/causelist/search", response_model=List[CauseListRecord])
def search_causelist(
    hearing_date: str = Query(...),
    lawyer_name: Optional[str] = Query(None),
    court_hall: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    court_name: Optional[str] = Query(None),
    query: Optional[str] = Query(None),
    sort_by: Optional[str] = Query(None),
    sort_order: str = Query("asc"),
):
    records = causelist_service.get_records(hearing_date)
    return filter_records(
        records=records,
        lawyer_name=lawyer_name,
        court_hall=court_hall,
        district=district,
        court_name=court_name,
        query=query,
        sort_by=sort_by,
        sort_order=sort_order,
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


@router.post("/export/excel")
def export_excel(payload: ExportRequest):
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


@router.post("/export/pdf")
def export_pdf(payload: ExportRequest):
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

