"""Shared helpers to push finished daily cause list rosters from local DB to live PostgreSQL."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from app.orm_models import (
    AuditLogModel,
    Base,
    CauseListRecordModel,
    DailyCollectionModel,
    EcourtsCauselistEntryModel,
    EcourtsSyncBoardModel,
    IngestionRunModel,
)

_IST = ZoneInfo("Asia/Kolkata")


def normalize_pg_url(raw_url: str) -> str:
    """Normalize a PostgreSQL connection string for SQLAlchemy + psycopg."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise ValueError(
            "LIVE_DATABASE_URL is not set. Add LIVE_DATABASE_URL=... in backend/.env or pass --live-url."
        )
    if cleaned.startswith("prisma+postgres://"):
        raise ValueError(
            "Use your Prisma Postgres Direct TCP URL (postgres://... or postgresql://...), not prisma+postgres://."
        )
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    if cleaned.startswith("postgresql+") or cleaned.startswith("sqlite"):
        return cleaned
    raise ValueError("Unsupported database URL scheme in LIVE_DATABASE_URL.")


def parse_target_date(raw: str) -> str:
    """Accept today, tomorrow, YYYY-MM-DD, or DD-MM-YYYY and return YYYY-MM-DD."""
    cleaned = (raw or "").strip().lower()
    today_ist = datetime.now(_IST).date()
    if cleaned == "today":
        return today_ist.strftime("%Y-%m-%d")
    if cleaned == "tomorrow":
        return (today_ist + timedelta(days=1)).strftime("%Y-%m-%d")
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw.strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Invalid date '{raw}'. Use today, tomorrow, YYYY-MM-DD, or DD-MM-YYYY.")


def _parse_ec_date(raw_ddmmyyyy: str) -> datetime | None:
    try:
        return datetime.strptime((raw_ddmmyyyy or "").strip(), "%d-%m-%Y")
    except ValueError:
        return None


def resolve_local_dates_to_push(
    source_engine: Engine,
    raw_dates: list[str],
    *,
    all_local: bool = False,
) -> list[str]:
    if raw_dates:
        seen: list[str] = []
        for item in raw_dates:
            iso = parse_target_date(item)
            if iso not in seen:
                seen.append(iso)
        return seen

    with Session(source_engine) as session:
        local_dates = (
            session.execute(
                select(DailyCollectionModel.hearing_date).order_by(
                    DailyCollectionModel.hearing_date.desc()
                )
            )
            .scalars()
            .all()
        )
    if all_local:
        return list(local_dates)

    now_ist = datetime.now(_IST).date()
    today_str = now_ist.strftime("%Y-%m-%d")
    tomorrow_str = (now_ist + timedelta(days=1)).strftime("%Y-%m-%d")
    candidates = [d for d in (today_str, tomorrow_str) if d in set(local_dates)]
    return candidates if candidates else list(local_dates[:2])


def push_dates_to_live(
    source_engine: Engine,
    target_engine: Engine,
    dates: list[str],
    *,
    keep_days: int = 4,
    chunk_size: int = 1000,
) -> dict[str, Any]:
    """Copy finished daily rosters from source_engine to target_engine and prune old live days."""
    Base.metadata.create_all(bind=target_engine)

    pushed: list[dict[str, Any]] = []
    skipped: list[str] = []

    for hearing_date in dates:
        with Session(source_engine) as src_session:
            meta = src_session.get(DailyCollectionModel, hearing_date)
            runs = (
                src_session.execute(
                    select(IngestionRunModel).where(IngestionRunModel.hearing_date == hearing_date)
                )
                .scalars()
                .all()
            )
            records = (
                src_session.execute(
                    select(CauseListRecordModel)
                    .where(CauseListRecordModel.hearing_date == hearing_date)
                    .order_by(CauseListRecordModel.id.asc())
                )
                .scalars()
                .all()
            )

            if meta is None and not records:
                skipped.append(hearing_date)
                continue

            meta_payload = (
                {
                    "hearing_date": meta.hearing_date,
                    "is_complete": meta.is_complete,
                    "is_demo_data": meta.is_demo_data,
                    "total_channels_checked": meta.total_channels_checked,
                    "successful_channels": meta.successful_channels,
                    "empty_channels": meta.empty_channels,
                    "failed_channels": meta.failed_channels,
                    "documents_downloaded": meta.documents_downloaded,
                    "records_requiring_verification": meta.records_requiring_verification,
                    "channel_results_json": meta.channel_results_json,
                    "warnings_json": meta.warnings_json,
                    "updated_at": meta.updated_at,
                }
                if meta is not None
                else {
                    "hearing_date": hearing_date,
                    "is_complete": 1,
                    "is_demo_data": 0,
                    "total_channels_checked": 0,
                    "successful_channels": 0,
                    "empty_channels": 0,
                    "failed_channels": 0,
                    "documents_downloaded": 0,
                    "records_requiring_verification": sum(1 for r in records if r.needs_verification),
                    "channel_results_json": "[]",
                    "warnings_json": "[]",
                }
            )
            run_payloads = [
                {
                    "hearing_date": r.hearing_date,
                    "channel_id": r.channel_id,
                    "channel_name": r.channel_name,
                    "district": r.district,
                    "status": r.status,
                    "messages_scanned": r.messages_scanned,
                    "documents_downloaded": r.documents_downloaded,
                    "records_extracted": r.records_extracted,
                    "error": r.error,
                }
                for r in runs
            ]
            record_payloads = [
                {
                    "hearing_date": rec.hearing_date,
                    "record_fingerprint": rec.record_fingerprint,
                    "district": rec.district,
                    "court_name": rec.court_name,
                    "court_hall": rec.court_hall,
                    "judge_name": rec.judge_name,
                    "case_number": rec.case_number,
                    "petitioner": rec.petitioner,
                    "respondent": rec.respondent,
                    "lawyer_name": rec.lawyer_name,
                    "case_stage": rec.case_stage,
                    "telegram_channel": rec.telegram_channel,
                    "source_message_id": rec.source_message_id,
                    "source_references_json": rec.source_references_json,
                    "needs_verification": rec.needs_verification,
                    "verification_reason": rec.verification_reason,
                }
                for rec in records
            ]

        with Session(target_engine) as dst_session:
            dst_session.execute(
                delete(IngestionRunModel).where(IngestionRunModel.hearing_date == hearing_date)
            )
            dst_session.execute(
                delete(DailyCollectionModel).where(DailyCollectionModel.hearing_date == hearing_date)
            )
            dst_session.execute(
                delete(CauseListRecordModel).where(CauseListRecordModel.hearing_date == hearing_date)
            )
            dst_session.flush()

            dst_session.add(DailyCollectionModel(**meta_payload))
            dst_session.flush()
            if run_payloads:
                dst_session.bulk_insert_mappings(IngestionRunModel, run_payloads)
            for idx in range(0, len(record_payloads), chunk_size):
                dst_session.bulk_insert_mappings(
                    CauseListRecordModel, record_payloads[idx : idx + chunk_size]
                )
            dst_session.add(
                AuditLogModel(
                    event_type="local_push_sync",
                    hearing_date=hearing_date,
                    summary=f"Pushed {len(record_payloads)} cases for {hearing_date} from local scraper",
                    details_json="{}",
                )
            )
            dst_session.commit()

        pushed.append({"hearing_date": hearing_date, "records": len(record_payloads)})

    pruned_dates: list[str] = []
    if keep_days > 0:
        cutoff_date = datetime.now(_IST).date() - timedelta(days=keep_days)
        cutoff_iso = cutoff_date.strftime("%Y-%m-%d")
        with Session(target_engine) as dst_session:
            old_collection_dates = (
                dst_session.execute(
                    select(DailyCollectionModel.hearing_date).where(
                        DailyCollectionModel.hearing_date < cutoff_iso
                    )
                )
                .scalars()
                .all()
            )
            old_record_dates = (
                dst_session.execute(
                    select(CauseListRecordModel.hearing_date)
                    .where(CauseListRecordModel.hearing_date < cutoff_iso)
                    .distinct()
                )
                .scalars()
                .all()
            )
            pruned_dates = sorted(set(old_collection_dates) | set(old_record_dates))
            if pruned_dates:
                dst_session.execute(
                    delete(CauseListRecordModel).where(CauseListRecordModel.hearing_date < cutoff_iso)
                )
                dst_session.execute(
                    delete(DailyCollectionModel).where(DailyCollectionModel.hearing_date < cutoff_iso)
                )

            ec_dates = (
                dst_session.execute(select(EcourtsCauselistEntryModel.causelist_date).distinct())
                .scalars()
                .all()
            )
            old_ec_dates = [
                d
                for d in ec_dates
                if (parsed := _parse_ec_date(d)) is not None and parsed.date() < cutoff_date
            ]
            if old_ec_dates:
                dst_session.execute(
                    delete(EcourtsCauselistEntryModel).where(
                        EcourtsCauselistEntryModel.causelist_date.in_(old_ec_dates)
                    )
                )
                dst_session.execute(
                    delete(EcourtsSyncBoardModel).where(
                        EcourtsSyncBoardModel.causelist_date.in_(old_ec_dates)
                    )
                )
            dst_session.commit()

    with Session(target_engine) as dst_session:
        live_rows = dst_session.execute(
            select(
                CauseListRecordModel.hearing_date,
                func.count(CauseListRecordModel.id),
            )
            .group_by(CauseListRecordModel.hearing_date)
            .order_by(CauseListRecordModel.hearing_date.desc())
        ).all()
        live_dates_remaining = [{"hearing_date": str(r[0]), "count": int(r[1])} for r in live_rows]

    return {
        "pushed": pushed,
        "skipped": skipped,
        "pruned_dates": pruned_dates,
        "live_dates_remaining": live_dates_remaining,
    }
