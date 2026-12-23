from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class ChannelModel(Base):
    """Persisted Telegram channel configurations monitored by the collector."""

    __tablename__ = "channels"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    username_or_link: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    district: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    court_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    access_type: Mapped[str] = mapped_column(String(32), nullable=False, default="public")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class DailyCollectionModel(Base):
    """Summary metadata for a single hearing date's collection run."""

    __tablename__ = "daily_collections"

    hearing_date: Mapped[str] = mapped_column(String(16), primary_key=True)
    is_complete: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_demo_data: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_channels_checked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    successful_channels: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    empty_channels: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_channels: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    documents_downloaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_requiring_verification: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    channel_results_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    warnings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=func.now(), onupdate=func.now()
    )

    runs: Mapped[List["IngestionRunModel"]] = relationship(
        back_populates="collection", cascade="all, delete-orphan"
    )


class IngestionRunModel(Base):
    """Per-channel ingestion execution telemetry for each daily collection."""

    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hearing_date: Mapped[str] = mapped_column(
        String(16), ForeignKey("daily_collections.hearing_date", ondelete="CASCADE"), nullable=False, index=True
    )
    channel_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    channel_name: Mapped[str] = mapped_column(String(255), nullable=False)
    district: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    messages_scanned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    documents_downloaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_extracted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    collection: Mapped[DailyCollectionModel] = relationship(back_populates="runs")


class CauseListRecordModel(Base):
    """Indexed judicial cause list case row."""

    __tablename__ = "causelist_records"
    __table_args__ = (
        Index("idx_records_date", "hearing_date"),
        Index("idx_records_lawyer", "lawyer_name"),
        Index("idx_records_hall", "court_hall"),
        Index("idx_records_date_district_hall", "hearing_date", "district", "court_hall"),
        Index("idx_records_date_case", "hearing_date", "case_number"),
        Index("uq_records_date_fingerprint", "hearing_date", "record_fingerprint", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hearing_date: Mapped[str] = mapped_column(String(16), nullable=False)
    record_fingerprint: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    district: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    court_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    court_hall: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    judge_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    case_number: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    petitioner: Mapped[str] = mapped_column(Text, nullable=False, default="")
    respondent: Mapped[str] = mapped_column(Text, nullable=False, default="")
    lawyer_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    case_stage: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    telegram_channel: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    source_message_id: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    source_references_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    needs_verification: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verification_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=func.now()
    )


class AuditLogModel(Base):
    """Persistent operational audit log for fetches, uploads, channel edits, and maintenance."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    hearing_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )


class FetchJobModel(Base):
    """Database-persisted background fetch job progress for multi-worker deployments."""

    __tablename__ = "fetch_jobs"

    job_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    hearing_date: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="running")
    percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stage: Mapped[str] = mapped_column(String(128), nullable=False, default="Initializing...")
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    completed_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PageViewModel(Base):
    """Privacy-friendly first-party page view telemetry for public traffic analytics."""

    __tablename__ = "page_views"
    __table_args__ = (
        Index("idx_page_views_date_path", "date_ist", "path"),
        Index("idx_page_views_date_visitor", "date_ist", "visitor_hash"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    path: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    visitor_hash: Mapped[str] = mapped_column(String(32), nullable=False)
    referrer_host: Mapped[str] = mapped_column(String(128), nullable=False, default="direct")
    device_type: Mapped[str] = mapped_column(String(24), nullable=False, default="desktop")
    date_ist: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )


class EcourtsCauselistEntryModel(Base):
    """Scraped Bengaluru eCourts cause list entries stored in PostgreSQL."""

    __tablename__ = "causelist_entries"
    __table_args__ = (
        Index("idx_causelist_date_complex", "causelist_date", "complex_key"),
        Index("idx_causelist_case_number", "case_number"),
        Index("idx_causelist_lookup", "causelist_date", "complex_key", "court_hall", "case_number"),
        Index(
            "idx_causelist_board",
            "causelist_date",
            "complex_key",
            "est_code",
            "court_no",
            "list_type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    causelist_date: Mapped[str] = mapped_column(String(16), nullable=False)
    complex_key: Mapped[str] = mapped_column(String(64), nullable=False)
    est_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    court_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    court_hall: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    judge_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    list_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    serial_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    case_number: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    case_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    petitioner: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    respondent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    advocate_petitioner: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    advocate_respondent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    next_hearing_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    purpose: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    synced_at: Mapped[str] = mapped_column(String(64), nullable=False)


class EcourtsCaseRecordModel(Base):
    """Cached bulk Excel case lookup records stored in PostgreSQL."""

    __tablename__ = "case_records"
    __table_args__ = (Index("idx_case_records_cnr", "cnr_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lookup_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    complex_key: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    case_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    case_number_raw: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    registration_year: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    case_number_formatted: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    cnr_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    court_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    filing_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    filing_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    registration_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    petitioner_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    respondent_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    advocate_names: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    previous_hearing_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    next_hearing_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    current_case_stage: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    case_status: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    disposal_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    case_history: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    acts_and_sections: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    orders_and_judgments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_retrieved_at: Mapped[str] = mapped_column(String(64), nullable=False)
    retrieval_status: Mapped[str] = mapped_column(String(64), nullable=False)
    retrieval_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class EcourtsTrackedCaseModel(Base):
    """Individually tracked CNR snapshots in PostgreSQL."""

    __tablename__ = "tracked_cases"

    cnr: Mapped[str] = mapped_column(String(32), primary_key=True)
    complex_key: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    case_number: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    petitioner: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    respondent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    case_status: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    next_hearing_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    court_hall: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    raw_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class EcourtsBulkJobModel(Base):
    """Persisted async bulk Excel enrichment jobs in PostgreSQL."""

    __tablename__ = "bulk_jobs"

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retrieved_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cache_hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_case: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    current_step: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    elapsed_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    eta_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    download_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pid: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class EcourtsAutoSyncConfigModel(Base):
    """Single-row (id=1) IST auto-sync and auto-retry configuration in PostgreSQL."""

    __tablename__ = "auto_sync_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    run_time_ist: Mapped[str] = mapped_column(String(16), nullable=False, default="17:00")
    complex_key: Mapped[str] = mapped_column(String(64), nullable=False, default="all")
    full_scan: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    target_day: Mapped[str] = mapped_column(String(16), nullable=False, default="tomorrow")
    run_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    target_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    auto_retry_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    retry_delay_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    pending_retry_at: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    pending_retry_target_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    last_retry_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_retry_at: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_run_date_ist: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    last_job_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_rows_synced: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_run_at: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class EcourtsSyncBoardModel(Base):
    """Per-court board sync checkpoints and failure diagnostics in PostgreSQL."""

    __tablename__ = "causelist_sync_boards"

    causelist_date: Mapped[str] = mapped_column(String(16), primary_key=True)
    complex_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    est_code: Mapped[str] = mapped_column(String(64), primary_key=True)
    court_no: Mapped[str] = mapped_column(String(64), primary_key=True)
    court_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    list_type: Mapped[str] = mapped_column(String(32), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class MakeListFetchModel(Base):
    """Tracks Make List advocate fetches with timestamp and device type."""

    __tablename__ = "makelist_fetches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lawyer_names: Mapped[str] = mapped_column(Text, nullable=False)
    device_type: Mapped[str] = mapped_column(String(32), nullable=False, default="Desktop")
    date_ist: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
