from enum import Enum
from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class ChannelAccessType(str, Enum):
    PUBLIC = "public"
    PRIVATE = "private"


class ChannelCollectionStatus(str, Enum):
    SUCCESS = "success"
    EMPTY = "empty"
    FAILED = "failed"
    UNCONFIGURED = "unconfigured"


class ChannelConfig(BaseModel):
    id: str
    name: str
    username_or_link: str
    district: str = ""
    court_name: str = ""
    access_type: ChannelAccessType = ChannelAccessType.PUBLIC
    enabled: bool = True


class SourceReference(BaseModel):
    telegram_channel: str
    source_message_id: str
    file_name: Optional[str] = None


class CauseListRecord(BaseModel):
    hearing_date: str = ""
    district: str = ""
    court_name: str = ""
    court_hall: str = ""
    judge_name: str = ""
    case_number: str = ""
    petitioner: str = ""
    respondent: str = ""
    lawyer_name: str = ""
    case_stage: str = ""
    telegram_channel: str = ""
    source_message_id: str = ""
    source_references: List[SourceReference] = Field(default_factory=list)
    needs_verification: bool = False
    verification_reason: str = ""


class ChannelResult(BaseModel):
    channel_id: str
    channel_name: str
    district: str = ""
    status: ChannelCollectionStatus
    messages_scanned: int = 0
    documents_downloaded: int = 0
    records_extracted: int = 0
    error: Optional[str] = None


class FetchCauseListRequest(BaseModel):
    hearing_date: str
    channels: Optional[List[str]] = None
    use_demo_if_unconfigured: bool = True
    source: Literal["telegram", "ecourts", "auto", "both"] = "telegram"
    complex_key: str = "all"
    full_scan: bool = False
    resume: bool = True


class FetchCauseListResponse(BaseModel):
    hearing_date: str
    is_complete: bool
    is_demo_data: bool = False
    total_channels_checked: int
    successful_channels: int
    empty_channels: int
    failed_channels: int
    documents_downloaded: int
    records_extracted: int
    records_requiring_verification: int
    channel_results: List[ChannelResult]
    records: List[CauseListRecord]
    warnings: List[str] = Field(default_factory=list)


class FetchJobStatusResponse(BaseModel):
    job_id: str
    hearing_date: str
    status: str
    percent: int = 0
    stage: str = "Initializing..."
    detail: str = ""
    completed_items: int = 0
    total_items: int = 0
    records_found: int = 0
    result: Optional[FetchCauseListResponse] = None
    error: Optional[str] = None


class CauseListSearchResponse(BaseModel):
    items: List[CauseListRecord]
    total: int
    page: int
    page_size: int


class DailySummaryResponse(BaseModel):
    hearing_date: str
    is_complete: bool
    is_demo_data: bool = False
    total_channels_checked: int
    successful_channels: int
    empty_channels: int
    failed_channels: int
    documents_downloaded: int
    total_records: int
    records_requiring_verification: int
    unique_lawyers: int
    unique_court_halls: int
    unique_districts: int
    channel_results: List[ChannelResult]
    warnings: List[str] = Field(default_factory=list)


class ExportRequest(BaseModel):
    hearing_date: str
    lawyer_name: Optional[str] = None
    court_hall: Optional[str] = None
    district: Optional[str] = None
    court_name: Optional[str] = None
    query: Optional[str] = None


class LawyerReportItem(BaseModel):
    lawyer_name: str
    total_cases: int
    districts: List[str]
    court_halls: List[str]
    cases: List[CauseListRecord]


class FrequentLawyerItem(BaseModel):
    lawyer_name: str
    total_cases: int


class CourtHallReportItem(BaseModel):
    court_hall: str
    court_name: str
    district: str
    judge_name: str
    total_cases: int
    lawyers: List[str]
    cases: List[CauseListRecord]


class ProcessMemoItem(BaseModel):
    court_hall_number: str = ""
    case_prefix: str = "CC"
    case_number_part: str = ""
    case_year: str = ""
    petitioner: str = ""
    respondent: str = ""
    process_type: str = "SUMMONS"
    process_fee: str = "₹2"
    party_witness: str = ""
    memo_date: str = ""


class ProcessMemoBatchRequest(BaseModel):
    lawyer_name: str = Field(default="", max_length=200)
    hearing_date: str = Field(default="", max_length=32)
    items: List[ProcessMemoItem] = Field(..., max_length=100)
