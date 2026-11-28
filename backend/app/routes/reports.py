from typing import List, Optional
from fastapi import APIRouter, Query
from app.models import CourtHallReportItem, LawyerReportItem
from app.services.causelist_service import causelist_service
from app.services.report_service import build_court_hall_report, build_lawyer_report
from app.services.search_service import filter_records

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/lawyers", response_model=List[LawyerReportItem])
def lawyer_report(
    hearing_date: str = Query(...),
    district: Optional[str] = Query(None),
    lawyer_name: Optional[str] = Query(None),
):
    records = filter_records(
        records=causelist_service.get_records(hearing_date),
        district=district,
        lawyer_name=lawyer_name,
    )
    return build_lawyer_report(records)


@router.get("/court-halls", response_model=List[CourtHallReportItem])
def court_hall_report(
    hearing_date: str = Query(...),
    district: Optional[str] = Query(None),
    court_hall: Optional[str] = Query(None),
):
    records = filter_records(
        records=causelist_service.get_records(hearing_date),
        district=district,
        court_hall=court_hall,
    )
    return build_court_hall_report(records)

