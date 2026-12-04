from datetime import datetime
from typing import List, Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func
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
