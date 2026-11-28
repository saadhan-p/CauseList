from typing import List, Tuple
from app.models import (
    CauseListRecord,
    ChannelCollectionStatus,
    ChannelResult,
    SourceReference,
)


def get_demo_causelist(hearing_date: str) -> Tuple[List[CauseListRecord], List[ChannelResult], int, List[str]]:
    """
    Provide sample Karnataka Judiciary cause list data when Telegram credentials
    or channels are not yet configured, clearly marked as demo data.
    """
    records = [
        CauseListRecord(
            hearing_date=hearing_date,
            district="Bengaluru",
            court_name="Chief Judge Court of Small Causes",
            court_hall="SCCH-13",
            judge_name="Smt. Kavitha R.",
            case_number="SC/1245/2026",
            petitioner="M/s Kaveri Traders",
            respondent="Ramesh Babu",
            lawyer_name="Suresh Kumar",
            case_stage="HEARING",
            telegram_channel="bengaluru_causelist_demo",
            source_message_id="10421",
            source_references=[
                SourceReference(
                    telegram_channel="bengaluru_causelist_demo",
                    source_message_id="10421",
                    file_name="BLR_SCCH13_CauseList.pdf",
                ),
                SourceReference(
                    telegram_channel="karnataka_bar_updates_demo",
                    source_message_id="8812",
                    file_name="BLR_Combined.xlsx",
                ),
            ],
        ),
        CauseListRecord(
            hearing_date=hearing_date,
            district="Bengaluru",
            court_name="City Civil and Sessions Court",
            court_hall="CCH-18",
            judge_name="Sri. Manjunath B.",
            case_number="OS/3412/2025",
            petitioner="Anitha Hegde",
            respondent="Prakash Shetty",
            lawyer_name="Suresh Kumar",
            case_stage="EVIDENCE",
            telegram_channel="bengaluru_causelist_demo",
            source_message_id="10422",
            source_references=[
                SourceReference(
                    telegram_channel="bengaluru_causelist_demo",
                    source_message_id="10422",
                    file_name="BLR_CCH18.pdf",
                )
            ],
        ),
        CauseListRecord(
            hearing_date=hearing_date,
            district="Mysuru",
            court_name="Principal District and Sessions Court",
            court_hall="CH-1",
            judge_name="Sri. Venkatesh Murthy",
            case_number="RA/88/2026",
            petitioner="Mahadeva Swamy",
            respondent="State of Karnataka",
            lawyer_name="Deepa Narasimhan",
            case_stage="ARGUMENTS",
            telegram_channel="mysuru_courts_demo",
            source_message_id="5510",
            source_references=[
                SourceReference(
                    telegram_channel="mysuru_courts_demo",
                    source_message_id="5510",
                )
            ],
        ),
        CauseListRecord(
            hearing_date=hearing_date,
            district="Dharwad",
            court_name="High Court of Karnataka, Dharwad Bench",
            court_hall="CH-4",
            judge_name="Hon'ble Justice R. Kulkarni",
            case_number="WP/10294/2026",
            petitioner="Basavaraj Patil",
            respondent="Hubballi-Dharwad Municipal Corp.",
            lawyer_name="Arvind Deshpande",
            case_stage="ADMISSION",
            telegram_channel="dharwad_bench_demo",
            source_message_id="7731",
            source_references=[
                SourceReference(
                    telegram_channel="dharwad_bench_demo",
                    source_message_id="7731",
                    file_name="DWD_Bench_List.pdf",
                )
            ],
        ),
        CauseListRecord(
            hearing_date=hearing_date,
            district="Dakshina Kannada",
            court_name="Principal Civil Judge & JMFC, Mangaluru",
            court_hall="CH-2",
            judge_name="Smt. Preethi Alva",
            case_number="CC/904/2026",
            petitioner="State by Barke Police",
            respondent="Karthik Rao",
            lawyer_name="Deepa Narasimhan",
            case_stage="TRIAL",
            telegram_channel="mangaluru_bar_demo",
            source_message_id="3190",
            source_references=[
                SourceReference(
                    telegram_channel="mangaluru_bar_demo",
                    source_message_id="3190",
                )
            ],
            needs_verification=True,
            verification_reason="Extracted from scanned image; verify case number",
        ),
    ]

    channel_results = [
        ChannelResult(
            channel_id="demo_blr",
            channel_name="bengaluru_causelist_demo",
            district="Bengaluru",
            status=ChannelCollectionStatus.SUCCESS,
            messages_scanned=18,
            documents_downloaded=2,
            records_extracted=2,
        ),
        ChannelResult(
            channel_id="demo_mys",
            channel_name="mysuru_courts_demo",
            district="Mysuru",
            status=ChannelCollectionStatus.SUCCESS,
            messages_scanned=10,
            documents_downloaded=0,
            records_extracted=1,
        ),
        ChannelResult(
            channel_id="demo_dwd",
            channel_name="dharwad_bench_demo",
            district="Dharwad",
            status=ChannelCollectionStatus.SUCCESS,
            messages_scanned=12,
            documents_downloaded=1,
            records_extracted=1,
        ),
        ChannelResult(
            channel_id="demo_mng",
            channel_name="mangaluru_bar_demo",
            district="Dakshina Kannada",
            status=ChannelCollectionStatus.SUCCESS,
            messages_scanned=6,
            documents_downloaded=1,
            records_extracted=1,
        ),
        ChannelResult(
            channel_id="demo_udupi",
            channel_name="udupi_courts_demo",
            district="Udupi",
            status=ChannelCollectionStatus.EMPTY,
            messages_scanned=4,
            documents_downloaded=0,
            records_extracted=0,
        ),
    ]

    warnings = [
        "Running in demo mode because Telegram API credentials or channels are not configured in backend/.env."
    ]
    return records, channel_results, 4, warnings

