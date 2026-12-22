from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
import re
import threading
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple
from sqlalchemy import Engine, create_engine, delete, func, inspect, or_, select, text
from sqlalchemy.orm import Session, sessionmaker
from app.config import settings
from app.models import (
    CauseListRecord,
    ChannelAccessType,
    ChannelConfig,
    ChannelResult,
    FetchCauseListResponse,
    FetchJobStatusResponse,
    SourceReference,
)
from app.orm_models import (
    AuditLogModel,
    Base,
    CauseListRecordModel,
    ChannelModel,
    DailyCollectionModel,
    EcourtsCaseRecordModel,
    EcourtsCauselistEntryModel,
    EcourtsSyncBoardModel,
    FetchJobModel,
    IngestionRunModel,
    PageViewModel,
)

_ENGINES: Dict[str, Engine] = {}
_SESSION_FACTORIES: Dict[str, sessionmaker[Session]] = {}
_INITIALIZED_URLS: set[str] = set()

_READ_CACHE_TTL_SEC = 3600.0
_MAX_CACHED_DATES = 7
_CACHE_LOCK = threading.Lock()
_RECORDS_CACHE: Dict[Tuple[str, str], Tuple[float, List[CauseListRecord]]] = {}
_DATES_CACHE: Dict[str, Tuple[float, List[str]]] = {}


def clear_read_cache() -> None:
    """Clear in-memory DB read caches (after writes or in test resets)."""
    with _CACHE_LOCK:
        _RECORDS_CACHE.clear()
        _DATES_CACHE.clear()


def get_database_url() -> str:
    """Resolve the active PostgreSQL SQLAlchemy connection URL."""
    return settings.resolved_database_url


def get_engine() -> Engine:
    url = get_database_url()
    engine = _ENGINES.get(url)
    if engine is None:
        engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=3,
            pool_recycle=300,
            future=True,
        )
        _ENGINES[url] = engine
    return engine


def get_session_factory() -> sessionmaker[Session]:
    url = get_database_url()
    factory = _SESSION_FACTORIES.get(url)
    if factory is None:
        factory = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False, future=True)
        _SESSION_FACTORIES[url] = factory
    return factory


@contextmanager
def get_session() -> Iterator[Session]:
    init_db()
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    url = get_database_url()
    if url in _INITIALIZED_URLS:
        return
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    _INITIALIZED_URLS.add(url)


def compute_record_fingerprint(rec: CauseListRecord, hearing_date: str) -> str:
    """Deterministic fingerprint for idempotent PostgreSQL upserts."""
    if rec.case_number and rec.case_number.strip():
        norm_case = re.sub(r"\s+", "", rec.case_number.strip().upper())
        hall_or_court = (rec.court_hall or rec.court_name or "").strip().upper()
        raw_key = f"{hearing_date}|{norm_case}|{hall_or_court}"
    else:
        raw_key = "|".join([
            hearing_date,
            (rec.court_hall or "").strip().upper(),
            (rec.court_name or "").strip().upper(),
            (rec.petitioner or "").strip().lower(),
            (rec.respondent or "").strip().lower(),
            (rec.lawyer_name or "").strip().lower(),
            (rec.source_message_id or "").strip(),
        ])
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:48]


def _model_to_record(row: CauseListRecordModel) -> CauseListRecord:
    raw_refs = row.source_references_json
    if not raw_refs or raw_refs == "[]":
        refs: List[SourceReference] = []
    else:
        refs = [SourceReference.model_construct(**ref) for ref in json.loads(raw_refs)]
    return CauseListRecord.model_construct(
        hearing_date=row.hearing_date,
        district=row.district,
        court_name=row.court_name,
        court_hall=row.court_hall,
        judge_name=row.judge_name,
        case_number=row.case_number,
        petitioner=row.petitioner,
        respondent=row.respondent,
        lawyer_name=row.lawyer_name,
        case_stage=row.case_stage,
        telegram_channel=row.telegram_channel,
        source_message_id=row.source_message_id,
        source_references=refs,
        needs_verification=bool(row.needs_verification),
        verification_reason=row.verification_reason,
    )


def save_collection(
    response: FetchCauseListResponse,
    event_type: str = "fetch_collection",
    audit_summary: Optional[str] = None,
) -> None:
    """Upsert daily collection metadata, channel telemetry runs, and deduplicated records."""
    with get_session() as session:
        existing_meta = session.get(DailyCollectionModel, response.hearing_date)
        channel_results_json = json.dumps([c.model_dump() for c in response.channel_results])
        warnings_json = json.dumps(response.warnings)
        now = datetime.now(timezone.utc)

        if existing_meta is None:
            existing_meta = DailyCollectionModel(
                hearing_date=response.hearing_date,
                is_complete=int(response.is_complete),
                is_demo_data=int(response.is_demo_data),
                total_channels_checked=response.total_channels_checked,
                successful_channels=response.successful_channels,
                empty_channels=response.empty_channels,
                failed_channels=response.failed_channels,
                documents_downloaded=response.documents_downloaded,
                records_requiring_verification=response.records_requiring_verification,
                channel_results_json=channel_results_json,
                warnings_json=warnings_json,
                updated_at=now,
            )
            session.add(existing_meta)
        else:
            existing_meta.is_complete = int(response.is_complete)
            existing_meta.is_demo_data = int(response.is_demo_data)
            existing_meta.total_channels_checked = response.total_channels_checked
            existing_meta.successful_channels = response.successful_channels
            existing_meta.empty_channels = response.empty_channels
            existing_meta.failed_channels = response.failed_channels
            existing_meta.documents_downloaded = response.documents_downloaded
            existing_meta.records_requiring_verification = response.records_requiring_verification
            existing_meta.channel_results_json = channel_results_json
            existing_meta.warnings_json = warnings_json
            existing_meta.updated_at = now

        session.execute(
            delete(IngestionRunModel).where(IngestionRunModel.hearing_date == response.hearing_date)
        )
        for ch_res in response.channel_results:
            session.add(
                IngestionRunModel(
                    hearing_date=response.hearing_date,
                    channel_id=ch_res.channel_id,
                    channel_name=ch_res.channel_name,
                    district=ch_res.district,
                    status=ch_res.status.value if hasattr(ch_res.status, "value") else str(ch_res.status),
                    messages_scanned=ch_res.messages_scanned,
                    documents_downloaded=ch_res.documents_downloaded,
                    records_extracted=ch_res.records_extracted,
                    error=ch_res.error,
                )
            )

        existing_rows = session.execute(
            select(CauseListRecordModel).where(CauseListRecordModel.hearing_date == response.hearing_date)
        ).scalars().all()
        existing_by_fp: Dict[str, CauseListRecordModel] = {}
        for row in existing_rows:
            fp = row.record_fingerprint or compute_record_fingerprint(_model_to_record(row), response.hearing_date)
            existing_by_fp[fp] = row

        seen_fps: set[str] = set()
        to_insert: List[Dict[str, Any]] = []
        for r in response.records:
            base_fp = compute_record_fingerprint(r, response.hearing_date)
            fp = base_fp
            dup_idx = 1
            while fp in seen_fps:
                fp = f"{base_fp[:42]}_d{dup_idx}"
                dup_idx += 1
            seen_fps.add(fp)

            refs_json = json.dumps([ref.model_dump() for ref in r.source_references])
            existing_row = existing_by_fp.get(fp)
            if existing_row is not None:
                existing_row.record_fingerprint = fp
                existing_row.district = r.district
                existing_row.court_name = r.court_name
                existing_row.court_hall = r.court_hall
                existing_row.judge_name = r.judge_name
                existing_row.case_number = r.case_number
                existing_row.petitioner = r.petitioner
                existing_row.respondent = r.respondent
                existing_row.lawyer_name = r.lawyer_name
                existing_row.case_stage = r.case_stage
                existing_row.telegram_channel = r.telegram_channel
                existing_row.source_message_id = r.source_message_id
                existing_row.source_references_json = refs_json
                existing_row.needs_verification = int(r.needs_verification)
                existing_row.verification_reason = r.verification_reason
            else:
                to_insert.append(
                    {
                        "hearing_date": response.hearing_date,
                        "record_fingerprint": fp,
                        "district": r.district,
                        "court_name": r.court_name,
                        "court_hall": r.court_hall,
                        "judge_name": r.judge_name,
                        "case_number": r.case_number,
                        "petitioner": r.petitioner,
                        "respondent": r.respondent,
                        "lawyer_name": r.lawyer_name,
                        "case_stage": r.case_stage,
                        "telegram_channel": r.telegram_channel,
                        "source_message_id": r.source_message_id,
                        "source_references_json": refs_json,
                        "needs_verification": int(r.needs_verification),
                        "verification_reason": r.verification_reason,
                    }
                )

        if to_insert:
            session.bulk_insert_mappings(CauseListRecordModel, to_insert)

        stale_ids = [row.id for fp, row in existing_by_fp.items() if fp not in seen_fps]
        if stale_ids:
            session.execute(
                delete(CauseListRecordModel).where(CauseListRecordModel.id.in_(stale_ids))
            )

        summary_text = audit_summary or (
            f"Saved {len(response.records)} records for {response.hearing_date} "
            f"({response.successful_channels} ok, {response.failed_channels} failed)"
        )
        session.add(
            AuditLogModel(
                event_type=event_type,
                hearing_date=response.hearing_date,
                summary=summary_text,
                details_json=json.dumps({
                    "records_extracted": len(response.records),
                    "documents_downloaded": response.documents_downloaded,
                    "is_demo_data": response.is_demo_data,
                    "is_complete": response.is_complete,
                }),
            )
        )
    clear_read_cache()


def load_records(
    hearing_date: str,
    district: Optional[str] = None,
    court_name: Optional[str] = None,
) -> List[CauseListRecord]:
    use_cache = not os.getenv("PYTEST_CURRENT_TEST")
    db_key = get_database_url()
    cache_key = (db_key, hearing_date)
    now_mono = time.monotonic()

    if use_cache:
        with _CACHE_LOCK:
            cached = _RECORDS_CACHE.get(cache_key)
            if cached and (now_mono - cached[0]) < _READ_CACHE_TTL_SEC:
                return cached[1]

    has_narrow_filter = bool((district and district.strip()) or (court_name and court_name.strip()))
    with get_session() as session:
        stmt = select(CauseListRecordModel).where(CauseListRecordModel.hearing_date == hearing_date)
        if district and district.strip():
            stmt = stmt.where(CauseListRecordModel.district.ilike(f"%{district.strip()}%"))
        if court_name and court_name.strip():
            stmt = stmt.where(CauseListRecordModel.court_name.ilike(f"%{court_name.strip()}%"))
        stmt = stmt.order_by(CauseListRecordModel.id.asc())
        rows = session.execute(stmt).scalars().all()
    result = [_model_to_record(row) for row in rows]

    if use_cache and not has_narrow_filter:
        with _CACHE_LOCK:
            if len(_RECORDS_CACHE) >= _MAX_CACHED_DATES and cache_key not in _RECORDS_CACHE:
                oldest_key = min(_RECORDS_CACHE.items(), key=lambda item: item[1][0])[0]
                _RECORDS_CACHE.pop(oldest_key, None)
            _RECORDS_CACHE[cache_key] = (now_mono, result)
    return result


def search_records_paginated(
    hearing_date: str,
    *,
    lawyer_name: Optional[str] = None,
    court_hall: Optional[str] = None,
    district: Optional[str] = None,
    court_name: Optional[str] = None,
    query: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_order: str = "asc",
    page: int = 1,
    page_size: int = 50,
) -> Tuple[List[CauseListRecord], int]:
    page = max(1, page)
    page_size = max(1, min(page_size, 100))

    with get_session() as session:
        stmt = select(CauseListRecordModel).where(
            CauseListRecordModel.hearing_date == hearing_date
        )

        if lawyer_name and lawyer_name.strip():
            needle = f"%{lawyer_name.strip()}%"
            stmt = stmt.where(CauseListRecordModel.lawyer_name.ilike(needle))
        if court_hall and court_hall.strip():
            stmt = stmt.where(CauseListRecordModel.court_hall.ilike(f"%{court_hall.strip()}%"))
        if district and district.strip():
            stmt = stmt.where(CauseListRecordModel.district.ilike(f"%{district.strip()}%"))
        if court_name and court_name.strip():
            stmt = stmt.where(CauseListRecordModel.court_name.ilike(f"%{court_name.strip()}%"))
        if query and query.strip():
            needle = f"%{query.strip()}%"
            stmt = stmt.where(or_(
                CauseListRecordModel.case_number.ilike(needle),
                CauseListRecordModel.petitioner.ilike(needle),
                CauseListRecordModel.respondent.ilike(needle),
                CauseListRecordModel.lawyer_name.ilike(needle),
                CauseListRecordModel.judge_name.ilike(needle),
                CauseListRecordModel.court_name.ilike(needle),
            ))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = int(session.execute(count_stmt).scalar_one())

        allowed_sort_fields = {
            "case_number": CauseListRecordModel.case_number,
            "court_hall": CauseListRecordModel.court_hall,
            "district": CauseListRecordModel.district,
            "court_name": CauseListRecordModel.court_name,
            "lawyer_name": CauseListRecordModel.lawyer_name,
            "case_stage": CauseListRecordModel.case_stage,
            "judge_name": CauseListRecordModel.judge_name,
        }
        if sort_by in allowed_sort_fields:
            sort_column = allowed_sort_fields[sort_by]
            stmt = stmt.order_by(
                sort_column.desc() if sort_order.lower() == "desc" else sort_column.asc()
            )
        else:
            stmt = stmt.order_by(CauseListRecordModel.id.asc())

        rows = session.execute(
            stmt.offset((page - 1) * page_size).limit(page_size)
        ).scalars().all()

    return [_model_to_record(row) for row in rows], total


def load_collection(hearing_date: str) -> Optional[FetchCauseListResponse]:
    with get_session() as session:
        meta = session.get(DailyCollectionModel, hearing_date)
        if not meta:
            return None
        rows = session.execute(
            select(CauseListRecordModel)
            .where(CauseListRecordModel.hearing_date == hearing_date)
            .order_by(CauseListRecordModel.id.asc())
        ).scalars().all()
        records = [_model_to_record(row) for row in rows]
        return FetchCauseListResponse(
            hearing_date=meta.hearing_date,
            is_complete=bool(meta.is_complete),
            is_demo_data=bool(meta.is_demo_data),
            total_channels_checked=meta.total_channels_checked,
            successful_channels=meta.successful_channels,
            empty_channels=meta.empty_channels,
            failed_channels=meta.failed_channels,
            documents_downloaded=meta.documents_downloaded,
            records_extracted=len(records),
            records_requiring_verification=meta.records_requiring_verification,
            channel_results=[ChannelResult(**c) for c in json.loads(meta.channel_results_json or "[]")],
            records=records,
            warnings=json.loads(meta.warnings_json or "[]"),
        )


def list_stored_dates() -> List[str]:
    use_cache = not os.getenv("PYTEST_CURRENT_TEST")
    db_key = get_database_url()
    now_mono = time.monotonic()
    if use_cache:
        with _CACHE_LOCK:
            cached = _DATES_CACHE.get(db_key)
            if cached and (now_mono - cached[0]) < _READ_CACHE_TTL_SEC:
                return list(cached[1])
    with get_session() as session:
        rows = session.execute(
            select(DailyCollectionModel.hearing_date).order_by(DailyCollectionModel.hearing_date.desc())
        ).scalars().all()
    dates = list(rows)
    if use_cache:
        with _CACHE_LOCK:
            _DATES_CACHE[db_key] = (now_mono, dates)
    return list(dates)


def delete_day_db(hearing_date: str) -> Dict[str, Any]:
    """Delete a single hearing date's collection metadata, ingestion runs, and case records."""
    try:
        ecourts_date = datetime.strptime(hearing_date, "%Y-%m-%d").strftime("%d-%m-%Y")
    except ValueError:
        ecourts_date = None

    with get_session() as session:
        rec_res = session.execute(
            delete(CauseListRecordModel).where(CauseListRecordModel.hearing_date == hearing_date)
        )
        deleted_records = int(rec_res.rowcount or 0)

        deleted_ecourts_records = 0
        deleted_sync_boards = 0
        if ecourts_date:
            ec_records_res = session.execute(
                delete(EcourtsCauselistEntryModel).where(
                    EcourtsCauselistEntryModel.causelist_date == ecourts_date
                )
            )
            deleted_ecourts_records = int(ec_records_res.rowcount or 0)
            boards_res = session.execute(
                delete(EcourtsSyncBoardModel).where(
                    EcourtsSyncBoardModel.causelist_date == ecourts_date
                )
            )
            deleted_sync_boards = int(boards_res.rowcount or 0)

        col_obj = session.get(DailyCollectionModel, hearing_date)
        deleted_collection = col_obj is not None
        if col_obj is not None:
            session.delete(col_obj)

        if deleted_records > 0 or deleted_ecourts_records > 0 or deleted_sync_boards > 0 or deleted_collection:
            session.add(
                AuditLogModel(
                    event_type="delete_day",
                    hearing_date=hearing_date,
                    summary=(
                        f"Deleted hearing date {hearing_date} "
                        f"({deleted_records} cause-list and {deleted_ecourts_records} eCourts records removed)"
                    ),
                    details_json=json.dumps({
                        "hearing_date": hearing_date,
                        "deleted_records": deleted_records,
                        "deleted_ecourts_records": deleted_ecourts_records,
                        "deleted_sync_boards": deleted_sync_boards,
                        "deleted_collection": deleted_collection,
                    }),
                )
            )

    clear_read_cache()
    return {
        "hearing_date": hearing_date,
        "deleted_records": deleted_records,
        "deleted_ecourts_records": deleted_ecourts_records,
        "deleted_sync_boards": deleted_sync_boards,
        "deleted_collection": deleted_collection,
    }


def purge_days_older_than_db(keep_days: int = 3) -> Dict[str, Any]:
    """Delete all stored days older than `keep_days` days from today."""
    keep_days = max(0, keep_days)
    cutoff_date = (date.today() - timedelta(days=keep_days)).isoformat()

    with get_session() as session:
        old_collection_dates = session.execute(
            select(DailyCollectionModel.hearing_date).where(DailyCollectionModel.hearing_date < cutoff_date)
        ).scalars().all()
        old_record_dates = session.execute(
            select(CauseListRecordModel.hearing_date)
            .where(CauseListRecordModel.hearing_date < cutoff_date)
            .distinct()
        ).scalars().all()
        deleted_dates = sorted(set(old_collection_dates) | set(old_record_dates))

        rec_res = session.execute(
            delete(CauseListRecordModel).where(CauseListRecordModel.hearing_date < cutoff_date)
        )
        deleted_records = int(rec_res.rowcount or 0)

        col_objs = session.execute(
            select(DailyCollectionModel).where(DailyCollectionModel.hearing_date < cutoff_date)
        ).scalars().all()
        for col_obj in col_objs:
            session.delete(col_obj)

        if deleted_dates or deleted_records > 0:
            session.add(
                AuditLogModel(
                    event_type="purge_old_days",
                    summary=f"Purged {len(deleted_dates)} day(s) older than {keep_days}d (cutoff {cutoff_date}, {deleted_records} records)",
                    details_json=json.dumps({
                        "keep_days": keep_days,
                        "cutoff_date": cutoff_date,
                        "deleted_dates": deleted_dates,
                        "deleted_records": deleted_records,
                    }),
                )
            )

    clear_read_cache()
    return {
        "keep_days": keep_days,
        "cutoff_date": cutoff_date,
        "deleted_dates": deleted_dates,
        "deleted_records": deleted_records,
    }


def seed_channels_db(seed_items: List[ChannelConfig]) -> None:
    if not seed_items:
        return
    with get_session() as session:
        for ch in seed_items:
            exists = session.execute(
                select(ChannelModel).where(
                    or_(
                        ChannelModel.id == ch.id,
                        ChannelModel.username_or_link == ch.username_or_link,
                    )
                )
            ).scalar_one_or_none()
            if exists is None:
                session.add(
                    ChannelModel(
                        id=ch.id,
                        name=ch.name,
                        username_or_link=ch.username_or_link,
                        district=ch.district,
                        court_name=ch.court_name,
                        access_type=ch.access_type.value,
                        enabled=ch.enabled,
                    )
                )


def list_channels_db(enabled_only: bool = False) -> List[ChannelConfig]:
    with get_session() as session:
        stmt = select(ChannelModel).order_by(ChannelModel.created_at.asc())
        if enabled_only:
            stmt = stmt.where(ChannelModel.enabled.is_(True))
        rows = session.execute(stmt).scalars().all()
    return [
        ChannelConfig(
            id=r.id,
            name=r.name,
            username_or_link=r.username_or_link,
            district=r.district,
            court_name=r.court_name,
            access_type=ChannelAccessType(r.access_type),
            enabled=bool(r.enabled),
        )
        for r in rows
    ]


def upsert_channel_db(channel: ChannelConfig) -> ChannelConfig:
    with get_session() as session:
        existing = session.execute(
            select(ChannelModel).where(
                or_(
                    ChannelModel.id == channel.id,
                    ChannelModel.username_or_link == channel.username_or_link,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            session.add(
                ChannelModel(
                    id=channel.id,
                    name=channel.name,
                    username_or_link=channel.username_or_link,
                    district=channel.district,
                    court_name=channel.court_name,
                    access_type=channel.access_type.value,
                    enabled=channel.enabled,
                )
            )
            action = "added"
            result_id = channel.id
        else:
            existing.name = channel.name
            existing.username_or_link = channel.username_or_link
            existing.district = channel.district
            existing.court_name = channel.court_name
            existing.access_type = channel.access_type.value
            existing.enabled = channel.enabled
            action = "updated"
            result_id = existing.id

        session.add(
            AuditLogModel(
                event_type=f"channel_{action}",
                summary=f"Channel '{channel.name}' ({channel.username_or_link}) {action}",
                details_json=json.dumps({"channel_id": result_id, "district": channel.district}),
            )
        )
        return channel.model_copy(update={"id": result_id})


def delete_channel_db(channel_id: str) -> bool:
    with get_session() as session:
        row = session.get(ChannelModel, channel_id)
        if row is None:
            return False
        name = row.name
        session.delete(row)
        session.add(
            AuditLogModel(
                event_type="channel_deleted",
                summary=f"Channel '{name}' ({channel_id}) removed",
                details_json=json.dumps({"channel_id": channel_id}),
            )
        )
        return True


def record_audit_log(
    event_type: str,
    summary: str,
    hearing_date: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    with get_session() as session:
        session.add(
            AuditLogModel(
                event_type=event_type,
                hearing_date=hearing_date,
                summary=summary,
                details_json=json.dumps(details or {}),
            )
        )


def check_db_health() -> bool:
    """Verify live PostgreSQL database connectivity."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def upsert_fetch_job_db(job: FetchJobStatusResponse) -> None:
    """Persist fetch job progress in PostgreSQL for multi-worker status polling."""
    with get_session() as session:
        existing = session.get(FetchJobModel, job.job_id)
        now = datetime.now(timezone.utc)
        if existing is None:
            session.add(
                FetchJobModel(
                    job_id=job.job_id,
                    hearing_date=job.hearing_date,
                    status=job.status,
                    percent=job.percent,
                    stage=job.stage,
                    detail=job.detail,
                    completed_items=job.completed_items,
                    total_items=job.total_items,
                    records_found=job.records_found,
                    error=job.error,
                    updated_at=now,
                )
            )
        else:
            existing.status = job.status
            existing.percent = max(existing.percent, job.percent) if job.status == "running" else job.percent
            existing.stage = job.stage
            existing.detail = job.detail
            existing.completed_items = job.completed_items
            existing.total_items = job.total_items
            existing.records_found = job.records_found
            existing.error = job.error
            existing.updated_at = now


def get_fetch_job_db(job_id: str) -> Optional[FetchJobStatusResponse]:
    """Load persisted fetch job status (and attach collection result once completed)."""
    with get_session() as session:
        row = session.get(FetchJobModel, job_id)
        if row is None:
            return None
        resp = FetchJobStatusResponse(
            job_id=row.job_id,
            hearing_date=row.hearing_date,
            status=row.status,
            percent=row.percent,
            stage=row.stage,
            detail=row.detail,
            completed_items=row.completed_items,
            total_items=row.total_items,
            records_found=row.records_found,
            error=row.error,
        )
    if resp.status == "completed":
        resp.result = load_collection(resp.hearing_date)
    return resp


def list_audit_logs(limit: int = 50) -> List[Dict[str, Any]]:
    limit = min(max(1, limit), 200)
    with get_session() as session:
        rows = session.execute(
            select(AuditLogModel).order_by(AuditLogModel.id.desc()).limit(limit)
        ).scalars().all()
    return [
        {
            "id": r.id,
            "event_type": r.event_type,
            "hearing_date": r.hearing_date,
            "summary": r.summary,
            "details": json.loads(r.details_json or "{}"),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


def _get_app_tables_size_bytes(conn: Any) -> int:
    """Return total disk bytes (heap + indexes + TOAST) used by public app tables."""
    val = conn.execute(
        text(
            "SELECT COALESCE(SUM(pg_total_relation_size(c.oid)), 0) "
            "FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')"
        )
    ).scalar()
    return int(val or 0)


def run_db_maintenance() -> Dict[str, Any]:
    """Run VACUUM FULL ANALYZE on PostgreSQL to reclaim disk pages and refresh planner statistics."""
    init_db()
    engine = get_engine()
    with engine.connect() as conn:
        before_bytes = _get_app_tables_size_bytes(conn)

    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("VACUUM (FULL, ANALYZE)"))

    with engine.connect() as conn:
        after_bytes = _get_app_tables_size_bytes(conn)

    reclaimed = max(0, before_bytes - after_bytes)
    record_audit_log(
        event_type="db_maintenance",
        summary=f"Ran PostgreSQL VACUUM (FULL, ANALYZE): reclaimed {reclaimed} bytes",
        details={"dialect": "postgresql", "before_bytes": before_bytes, "after_bytes": after_bytes},
    )
    return {
        "dialect": "postgresql",
        "before_bytes": before_bytes,
        "after_bytes": after_bytes,
        "reclaimed_bytes": reclaimed,
    }


def _format_size(bytes_num: int) -> str:
    val = float(bytes_num)
    for unit in ["B", "KB", "MB", "GB"]:
        if val < 1024.0:
            return f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{val:.2f} TB"


_INSPECTABLE_TABLES = {
    "causelist_records": CauseListRecordModel,
    "causelist_entries": EcourtsCauselistEntryModel,
    "causelist_sync_boards": EcourtsSyncBoardModel,
    "case_records": EcourtsCaseRecordModel,
    "daily_collections": DailyCollectionModel,
    "channels": ChannelModel,
    "ingestion_runs": IngestionRunModel,
    "audit_logs": AuditLogModel,
    "page_views": PageViewModel,
}


def get_db_stats() -> Dict[str, Any]:
    init_db()
    engine = get_engine()
    db_display_path = re.sub(r"://([^:]+):([^@]+)@", r"://\1:***@", get_database_url())

    inspector = inspect(engine)
    tables_info = []
    total_records = 0
    total_collections = 0
    dates_breakdown = []

    with get_session() as session:
        db_name = str(session.execute(text("SELECT current_database()")).scalar() or "causelist")
        app_tables_size = _get_app_tables_size_bytes(session)
        db_total_size = int(session.execute(text("SELECT pg_database_size(current_database())")).scalar() or 0)

        for tbl_name, model_cls in _INSPECTABLE_TABLES.items():
            cnt = session.execute(select(func.count()).select_from(model_cls)).scalar() or 0
            cols = [c["name"] for c in inspector.get_columns(tbl_name)]
            tables_info.append({
                "name": tbl_name,
                "row_count": cnt,
                "columns": cols,
            })
            if tbl_name == "causelist_records":
                total_records = cnt
            elif tbl_name == "daily_collections":
                total_collections = cnt

        date_rows = session.execute(
            select(
                CauseListRecordModel.hearing_date,
                func.count(CauseListRecordModel.id).label("record_count"),
            )
            .group_by(CauseListRecordModel.hearing_date)
            .order_by(CauseListRecordModel.hearing_date.desc())
        ).all()
        for r in date_rows:
            dates_breakdown.append({
                "hearing_date": r.hearing_date,
                "record_count": r.record_count,
            })

    return {
        "dialect": "postgresql",
        "db_path": db_display_path,
        "db_filename": db_name,
        "file_size_bytes": app_tables_size,
        "file_size_formatted": _format_size(app_tables_size),
        "database_total_bytes": db_total_size,
        "database_total_formatted": _format_size(db_total_size),
        "freelist_pages": 0,
        "total_records": total_records,
        "total_collections": total_collections,
        "tables": tables_info,
        "dates": dates_breakdown,
    }


def _serialize_row(obj: Any, columns: List[str]) -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    for col in columns:
        val = getattr(obj, col, None)
        if isinstance(val, datetime):
            val = val.isoformat()
        data[col] = val
    return data


def query_table(
    table_name: str,
    limit: int = 50,
    offset: int = 0,
    search: Optional[str] = None,
    hearing_date: Optional[str] = None,
    needs_verification: Optional[bool] = None,
) -> Dict[str, Any]:
    init_db()
    if table_name not in _INSPECTABLE_TABLES:
        table_name = "causelist_records"

    model_cls = _INSPECTABLE_TABLES[table_name]
    limit = min(max(1, limit), 200)
    offset = max(0, offset)

    engine = get_engine()
    inspector = inspect(engine)
    columns = [c["name"] for c in inspector.get_columns(table_name)]

    stmt = select(model_cls)
    count_stmt = select(func.count()).select_from(model_cls)

    filters = []
    if table_name == "causelist_records":
        if hearing_date:
            filters.append(CauseListRecordModel.hearing_date == hearing_date)
        if needs_verification is not None:
            filters.append(CauseListRecordModel.needs_verification == (1 if needs_verification else 0))
        if search and search.strip():
            pat = f"%{search.strip()}%"
            filters.append(
                or_(
                    CauseListRecordModel.case_number.ilike(pat),
                    CauseListRecordModel.lawyer_name.ilike(pat),
                    CauseListRecordModel.court_hall.ilike(pat),
                    CauseListRecordModel.district.ilike(pat),
                    CauseListRecordModel.court_name.ilike(pat),
                    CauseListRecordModel.petitioner.ilike(pat),
                    CauseListRecordModel.respondent.ilike(pat),
                    CauseListRecordModel.judge_name.ilike(pat),
                )
            )
    elif table_name == "daily_collections":
        if hearing_date:
            filters.append(DailyCollectionModel.hearing_date == hearing_date)
        if search and search.strip():
            filters.append(DailyCollectionModel.hearing_date.ilike(f"%{search.strip()}%"))
    elif table_name == "channels":
        if search and search.strip():
            pat = f"%{search.strip()}%"
            filters.append(
                or_(
                    ChannelModel.name.ilike(pat),
                    ChannelModel.username_or_link.ilike(pat),
                    ChannelModel.district.ilike(pat),
                )
            )
    elif table_name == "ingestion_runs":
        if hearing_date:
            filters.append(IngestionRunModel.hearing_date == hearing_date)
        if search and search.strip():
            pat = f"%{search.strip()}%"
            filters.append(
                or_(
                    IngestionRunModel.channel_name.ilike(pat),
                    IngestionRunModel.status.ilike(pat),
                )
            )
    elif table_name == "audit_logs":
        if hearing_date:
            filters.append(AuditLogModel.hearing_date == hearing_date)
        if search and search.strip():
            pat = f"%{search.strip()}%"
            filters.append(
                or_(
                    AuditLogModel.event_type.ilike(pat),
                    AuditLogModel.summary.ilike(pat),
                )
            )

    for f in filters:
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    if hasattr(model_cls, "id"):
        order_col = getattr(model_cls, "id").desc()
    elif hasattr(model_cls, "created_at"):
        order_col = getattr(model_cls, "created_at").desc()
    elif hasattr(model_cls, "updated_at"):
        order_col = getattr(model_cls, "updated_at").desc()
    else:
        order_col = getattr(model_cls, "hearing_date").desc()

    with get_session() as session:
        total = session.execute(count_stmt).scalar() or 0
        rows_obj = session.execute(stmt.order_by(order_col).limit(limit).offset(offset)).scalars().all()
        rows = [_serialize_row(obj, columns) for obj in rows_obj]

    return {
        "table_name": table_name,
        "total": total,
        "limit": limit,
        "offset": offset,
        "columns": columns,
        "rows": rows,
    }
