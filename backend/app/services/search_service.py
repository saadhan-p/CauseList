import re
from typing import List, Optional
from app.models import CauseListRecord


def _norm_name_search(value: str) -> str:
    return re.sub(r"[\s\.]+", "", (value or "").lower())


def _norm_hall_search(value: str) -> str:
    cleaned = re.sub(r"[\s\.\-]+", "", (value or "").lower())
    return re.sub(r"([a-z]+)0+(\d+)", r"\1\2", cleaned)


def filter_records(
    records: List[CauseListRecord],
    lawyer_name: Optional[str] = None,
    court_hall: Optional[str] = None,
    district: Optional[str] = None,
    court_name: Optional[str] = None,
    query: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_order: str = "asc",
) -> List[CauseListRecord]:
    """Filter cause list records by lawyer, court hall, district, court, or free-text case/party query."""
    results = records

    if lawyer_name and lawyer_name.strip():
        needle = lawyer_name.strip().lower()
        needle_norm = _norm_name_search(lawyer_name)
        results = [
            r for r in results
            if needle in r.lawyer_name.lower() or (needle_norm and needle_norm in _norm_name_search(r.lawyer_name))
        ]

    if court_hall and court_hall.strip():
        needle = court_hall.strip().lower()
        needle_norm = _norm_hall_search(court_hall)
        has_digits_with_prefix = bool(re.match(r"^[a-z]+\d+$", needle_norm))
        results = [
            r for r in results
            if needle in r.court_hall.lower()
            or (
                _norm_hall_search(r.court_hall) == needle_norm
                if has_digits_with_prefix
                else needle_norm in _norm_hall_search(r.court_hall)
            )
        ]

    if district and district.strip():
        needle = district.strip().lower()
        results = [r for r in results if needle == r.district.lower() or needle in r.district.lower()]

    if court_name and court_name.strip():
        needle = court_name.strip().lower()
        results = [r for r in results if needle in r.court_name.lower()]

    if query and query.strip():
        needle = query.strip().lower()
        results = [
            r for r in results
            if (
                needle in r.case_number.lower()
                or needle in r.petitioner.lower()
                or needle in r.respondent.lower()
                or needle in r.lawyer_name.lower()
                or needle in r.judge_name.lower()
                or needle in r.court_name.lower()
            )
        ]

    allowed_sort_fields = {
        "case_number",
        "court_hall",
        "district",
        "court_name",
        "lawyer_name",
        "case_stage",
        "judge_name",
    }
    if sort_by and sort_by in allowed_sort_fields:
        reverse = sort_order.lower() == "desc"
        results = sorted(
            results,
            key=lambda r: (getattr(r, sort_by) or "").lower(),
            reverse=reverse,
        )

    return results

