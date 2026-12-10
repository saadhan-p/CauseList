from collections import Counter, defaultdict
import re
from typing import Dict, List
from app.models import CauseListRecord, CourtHallReportItem, FrequentLawyerItem, LawyerReportItem


def build_frequent_lawyers(
    records: List[CauseListRecord],
    limit: int = 8,
) -> List[FrequentLawyerItem]:
    counts: Counter[str] = Counter()
    for rec in records:
        raw = (rec.lawyer_name or "").strip()
        if not raw or raw.lower() in {"-", "na", "n/a", "unassigned", "unassigned / unknown advocate"}:
            continue
        for part in re.split(r"\s+/\s+", raw):
            name = part.strip()
            if name and name.lower() not in {"-", "na", "n/a"}:
                counts[name] += 1

    sorted_items = sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:limit]
    return [FrequentLawyerItem(lawyer_name=name, total_cases=cnt) for name, cnt in sorted_items]


def build_lawyer_report(records: List[CauseListRecord]) -> List[LawyerReportItem]:
    grouped: Dict[str, List[CauseListRecord]] = defaultdict(list)
    for rec in records:
        key = rec.lawyer_name or "Unassigned / Unknown Advocate"
        grouped[key].append(rec)

    report = []
    for lawyer, cases in sorted(grouped.items(), key=lambda x: (-len(x[1]), x[0])):
        districts = sorted({c.district for c in cases if c.district})
        halls = sorted({c.court_hall for c in cases if c.court_hall})
        report.append(
            LawyerReportItem(
                lawyer_name=lawyer,
                total_cases=len(cases),
                districts=districts,
                court_halls=halls,
                cases=cases,
            )
        )
    return report


def build_court_hall_report(records: List[CauseListRecord]) -> List[CourtHallReportItem]:
    grouped: Dict[tuple, List[CauseListRecord]] = defaultdict(list)
    for rec in records:
        key = (rec.court_hall or "Unspecified Hall", rec.court_name or "Unspecified Court", rec.district or "Unspecified")
        grouped[key].append(rec)

    report = []
    for (hall, court_name, district), cases in sorted(grouped.items(), key=lambda x: (x[0][2], x[0][0])):
        judge = next((c.judge_name for c in cases if c.judge_name), "")
        lawyers = sorted({c.lawyer_name for c in cases if c.lawyer_name})
        report.append(
            CourtHallReportItem(
                court_hall=hall,
                court_name=court_name,
                district=district,
                judge_name=judge,
                total_cases=len(cases),
                lawyers=lawyers,
                cases=cases,
            )
        )
    return report

