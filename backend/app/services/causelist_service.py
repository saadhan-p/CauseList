import asyncio
import logging
from typing import Callable, Dict, List, Optional
import uuid
from app.config import settings
from app.db import (
    get_fetch_job_db,
    list_stored_dates,
    load_collection,
    load_records,
    save_collection,
    search_records_paginated,
    upsert_fetch_job_db,
)
from app.models import (
    CauseListRecord,
    ChannelCollectionStatus,
    ChannelResult,
    DailySummaryResponse,
    FetchCauseListResponse,
    FetchJobStatusResponse,
)
from app.ecourts.adapter import collect_from_ecourts
from app.parser.normalizer import deduplicate_records
from app.services.demo_data import get_demo_causelist
from app.telegram.channel_registry import channel_registry

ProgressCallback = Callable[[int, str, str, int, int, int], None]

logger = logging.getLogger(__name__)


class CauseListService:
    """Manages daily cause list collection, persistence, deduplication, and summaries."""

    def __init__(self) -> None:
        # Retained as a no-op dict for test compatibility; DB is the single source of truth.
        self._cache: Dict[str, FetchCauseListResponse] = {}

    async def _collect_telegram(
        self,
        hearing_date: str,
        channel_ids: Optional[List[str]],
        use_demo_if_unconfigured: bool,
        progress_cb: Optional[ProgressCallback],
        emit_fn,
    ):
        channels = channel_registry.list_channels(enabled_only=True)
        if channel_ids:
            id_set = set(channel_ids)
            channels = [c for c in channels if c.id in id_set or c.username_or_link in id_set]

        if not settings.telegram_configured or not channels:
            if use_demo_if_unconfigured and settings.enable_demo_data:
                emit_fn(45, "Generating demo data", f"Simulating channels for {hearing_date}...", 0, 1, 0)
                records, channel_results, docs_downloaded, warnings = get_demo_causelist(hearing_date)
                return records, channel_results, docs_downloaded, warnings, True
            reason = (
                "Telegram API credentials missing in backend/.env"
                if not settings.telegram_configured
                else "No enabled Telegram channels configured"
            )
            channel_results = [
                ChannelResult(
                    channel_id="system",
                    channel_name="Telegram Collector",
                    status=ChannelCollectionStatus.UNCONFIGURED,
                    error=reason,
                )
            ]
            return [], channel_results, 0, [reason], False

        from app.telegram.collector import collect_from_channels

        raw_records, channel_results, docs_downloaded, warnings = await collect_from_channels(
            hearing_date=hearing_date,
            channels=channels,
            progress_cb=progress_cb,
        )
        return raw_records, channel_results, docs_downloaded, warnings, False

    async def fetch_for_date(
        self,
        hearing_date: str,
        channel_ids: Optional[List[str]] = None,
        use_demo_if_unconfigured: bool = True,
        progress_cb: Optional[ProgressCallback] = None,
        source: str = "telegram",
        complex_key: str = "all",
        full_scan: bool = False,
        resume: bool = True,
    ) -> FetchCauseListResponse:
        def _emit(pct: int, stage: str, detail: str, done: int = 0, total: int = 0, recs: int = 0) -> None:
            if progress_cb is not None:
                progress_cb(pct, stage, detail, done, total, recs)

        _emit(5, "Preparing collection", f"Starting {source} collection for {hearing_date}...", 0, 0, 0)

        raw_records: List[CauseListRecord] = []
        channel_results: List[ChannelResult] = []
        docs_downloaded = 0
        warnings: List[str] = []
        is_demo = False

        if source in ("ecourts", "auto", "both"):
            ec_records: List[CauseListRecord] = []
            ec_results: List[ChannelResult] = []
            ec_docs = 0
            ec_warnings: List[str] = []
            ec_failed = False

            try:
                ec_records, ec_results, ec_docs, ec_warnings = await collect_from_ecourts(
                    hearing_date=hearing_date,
                    complex_key=complex_key,
                    full_scan=full_scan,
                    resume=resume,
                    progress_cb=progress_cb,
                )
            except Exception as exc:
                ec_failed = True
                logger.exception("eCourts web scrape failed for %s", hearing_date)
                ec_warnings.append(f"eCourts web scraper failed: {exc}")
                ec_results = [
                    ChannelResult(
                        channel_id="ecourts_scraper",
                        channel_name="eCourts Web Scraper",
                        district="Bengaluru",
                        status=ChannelCollectionStatus.FAILED,
                        error=str(exc),
                    )
                ]

            raw_records.extend(ec_records)
            channel_results.extend(ec_results)
            docs_downloaded += ec_docs
            warnings.extend(ec_warnings)

            should_run_telegram = (
                source == "both"
                or (source == "auto" and (ec_failed or len(ec_records) == 0))
            )
            if should_run_telegram:
                if source == "auto":
                    _emit(
                        65,
                        "Falling back to Telegram",
                        "eCourts returned no records; checking Telegram backup channels...",
                        0,
                        0,
                        len(raw_records),
                    )
                    warnings.append("eCourts returned 0 records — fell back to Telegram backup.")
                tg_records, tg_results, tg_docs, tg_warnings, tg_demo = await self._collect_telegram(
                    hearing_date=hearing_date,
                    channel_ids=channel_ids,
                    use_demo_if_unconfigured=use_demo_if_unconfigured,
                    progress_cb=progress_cb,
                    emit_fn=_emit,
                )
                raw_records.extend(tg_records)
                channel_results.extend(tg_results)
                docs_downloaded += tg_docs
                warnings.extend(tg_warnings)
                is_demo = is_demo or tg_demo
        else:
            tg_records, tg_results, tg_docs, tg_warnings, tg_demo = await self._collect_telegram(
                hearing_date=hearing_date,
                channel_ids=channel_ids,
                use_demo_if_unconfigured=use_demo_if_unconfigured,
                progress_cb=progress_cb,
                emit_fn=_emit,
            )
            raw_records.extend(tg_records)
            channel_results.extend(tg_results)
            docs_downloaded += tg_docs
            warnings.extend(tg_warnings)
            is_demo = tg_demo

        if is_demo and source == "telegram":
            records = raw_records
        else:
            _emit(
                90,
                "Deduplicating records",
                f"Normalizing & merging {len(raw_records)} extracted rows...",
                docs_downloaded,
                docs_downloaded,
                len(raw_records),
            )
            records = deduplicate_records(raw_records)

        successful = sum(1 for c in channel_results if c.status == ChannelCollectionStatus.SUCCESS)
        empty = sum(1 for c in channel_results if c.status == ChannelCollectionStatus.EMPTY)
        failed = sum(
            1
            for c in channel_results
            if c.status in (ChannelCollectionStatus.FAILED, ChannelCollectionStatus.UNCONFIGURED)
        )
        needs_verif = sum(1 for r in records if r.needs_verification)

        response = FetchCauseListResponse(
            hearing_date=hearing_date,
            is_complete=(failed == 0 and len(channel_results) > 0),
            is_demo_data=is_demo,
            total_channels_checked=len(channel_results),
            successful_channels=successful,
            empty_channels=empty,
            failed_channels=failed,
            documents_downloaded=docs_downloaded,
            records_extracted=len(records),
            records_requiring_verification=needs_verif,
            channel_results=channel_results,
            records=records,
            warnings=warnings,
        )
        _emit(
            94,
            "Saving to PostgreSQL",
            f"Upserting {len(records)} deduplicated cases...",
            docs_downloaded,
            docs_downloaded,
            len(records),
        )
        save_collection(response, event_type=f"fetch_{source}")
        _emit(
            100,
            "Fetch complete",
            f"Collected {len(records)} cases across {docs_downloaded} files/boards",
            docs_downloaded,
            docs_downloaded,
            len(records),
        )
        return response

    def import_ecourts_cached(
        self,
        hearing_date: str,
        complex_key: str = "all",
    ) -> FetchCauseListResponse:
        """Import already-scraped entries for hearing_date from PostgreSQL causelist_entries into causelist_records."""
        from app.ecourts.adapter import load_ecourts_records_from_sqlite

        raw_records, channel_results, docs_downloaded, warnings = load_ecourts_records_from_sqlite(
            hearing_date=hearing_date,
            complex_key=complex_key,
        )
        records = deduplicate_records(raw_records)
        successful = sum(1 for c in channel_results if c.status == ChannelCollectionStatus.SUCCESS)
        empty = sum(1 for c in channel_results if c.status == ChannelCollectionStatus.EMPTY)
        failed = sum(
            1
            for c in channel_results
            if c.status in (ChannelCollectionStatus.FAILED, ChannelCollectionStatus.UNCONFIGURED)
        )
        needs_verif = sum(1 for r in records if r.needs_verification)

        response = FetchCauseListResponse(
            hearing_date=hearing_date,
            is_complete=(failed == 0 and len(channel_results) > 0),
            is_demo_data=False,
            total_channels_checked=len(channel_results),
            successful_channels=successful,
            empty_channels=empty,
            failed_channels=failed,
            documents_downloaded=docs_downloaded,
            records_extracted=len(records),
            records_requiring_verification=needs_verif,
            channel_results=channel_results,
            records=records,
            warnings=warnings,
        )
        save_collection(
            response,
            event_type="import_ecourts_cache",
            audit_summary=f"Imported {len(records)} cached eCourts cases for {hearing_date}",
        )
        return response

    def start_fetch_job(
        self,
        hearing_date: str,
        channel_ids: Optional[List[str]] = None,
        use_demo_if_unconfigured: bool = True,
        source: str = "telegram",
        complex_key: str = "all",
        full_scan: bool = False,
        resume: bool = True,
    ) -> FetchJobStatusResponse:
        job_id = uuid.uuid4().hex[:12]
        job = FetchJobStatusResponse(
            job_id=job_id,
            hearing_date=hearing_date,
            status="running",
            percent=2,
            stage="Starting fetch job",
            detail=f"Preparing {source} collection for {hearing_date}...",
        )
        upsert_fetch_job_db(job)

        last_persist_pct = 2
        last_persist_done = 0

        def _update_progress(
            pct: int, stage: str, detail: str, done: int, total: int, recs: int
        ) -> None:
            nonlocal last_persist_pct, last_persist_done
            bounded_pct = max(2, min(100, pct))
            # Persist on meaningful progress steps so polling sees live state without DB spam
            if bounded_pct != last_persist_pct or done != last_persist_done or bounded_pct >= 90:
                last_persist_pct = bounded_pct
                last_persist_done = done
                upsert_fetch_job_db(
                    FetchJobStatusResponse(
                        job_id=job_id,
                        hearing_date=hearing_date,
                        status="running",
                        percent=bounded_pct,
                        stage=stage,
                        detail=detail,
                        completed_items=done,
                        total_items=total,
                        records_found=recs,
                    )
                )

        async def _runner() -> None:
            try:
                res = await self.fetch_for_date(
                    hearing_date=hearing_date,
                    channel_ids=channel_ids,
                    use_demo_if_unconfigured=use_demo_if_unconfigured,
                    progress_cb=_update_progress,
                    source=source,
                    complex_key=complex_key,
                    full_scan=full_scan,
                    resume=resume,
                )
                upsert_fetch_job_db(
                    FetchJobStatusResponse(
                        job_id=job_id,
                        hearing_date=hearing_date,
                        status="completed",
                        percent=100,
                        stage="Fetch complete",
                        detail=f"Indexed {res.records_extracted} cases from {res.documents_downloaded} files",
                        completed_items=res.documents_downloaded,
                        total_items=res.documents_downloaded,
                        records_found=res.records_extracted,
                    )
                )
            except Exception as exc:
                logger.exception("Background fetch job %s failed for %s", job_id, hearing_date)
                err_msg = str(exc) or type(exc).__name__
                upsert_fetch_job_db(
                    FetchJobStatusResponse(
                        job_id=job_id,
                        hearing_date=hearing_date,
                        status="failed",
                        percent=last_persist_pct,
                        stage="Fetch failed",
                        detail=err_msg,
                        error=err_msg,
                    )
                )

        asyncio.create_task(_runner())
        return job

    def get_fetch_job(self, job_id: str) -> Optional[FetchJobStatusResponse]:
        return get_fetch_job_db(job_id)

    def add_manual_records(
        self, hearing_date: str, new_records: List[CauseListRecord], warnings: List[str]
    ) -> FetchCauseListResponse:
        existing = self.get_collection(hearing_date)
        base_records = existing.records if existing else []
        merged = deduplicate_records(base_records + new_records)
        channel_results = existing.channel_results if existing else []
        all_warnings = (existing.warnings if existing else []) + warnings
        docs = (existing.documents_downloaded if existing else 0) + 1

        response = FetchCauseListResponse(
            hearing_date=hearing_date,
            is_complete=existing.is_complete if existing else True,
            is_demo_data=existing.is_demo_data if existing else False,
            total_channels_checked=len(channel_results),
            successful_channels=sum(1 for c in channel_results if c.status == ChannelCollectionStatus.SUCCESS),
            empty_channels=sum(1 for c in channel_results if c.status == ChannelCollectionStatus.EMPTY),
            failed_channels=sum(
                1
                for c in channel_results
                if c.status in (ChannelCollectionStatus.FAILED, ChannelCollectionStatus.UNCONFIGURED)
            ),
            documents_downloaded=docs,
            records_extracted=len(merged),
            records_requiring_verification=sum(1 for r in merged if r.needs_verification),
            channel_results=channel_results,
            records=merged,
            warnings=all_warnings,
        )
        save_collection(
            response,
            event_type="manual_upload",
            audit_summary=f"Manual upload merged {len(new_records)} records into {hearing_date} (total {len(merged)})",
        )
        return response

    def get_collection(self, hearing_date: str) -> Optional[FetchCauseListResponse]:
        return load_collection(hearing_date)

    def get_records(
        self,
        hearing_date: str,
        district: Optional[str] = None,
        court_name: Optional[str] = None,
    ) -> List[CauseListRecord]:
        return load_records(hearing_date, district=district, court_name=court_name)

    def search_records(
        self,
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
    ):
        return search_records_paginated(
            hearing_date,
            lawyer_name=lawyer_name,
            court_hall=court_hall,
            district=district,
            court_name=court_name,
            query=query,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
        )

    def get_stored_dates(self) -> List[str]:
        return list_stored_dates()

    def get_summary(self, hearing_date: str) -> Optional[DailySummaryResponse]:
        stored = self.get_collection(hearing_date)
        if not stored:
            return None
        lawyers = {r.lawyer_name for r in stored.records if r.lawyer_name}
        halls = {r.court_hall for r in stored.records if r.court_hall}
        districts = {r.district for r in stored.records if r.district}
        return DailySummaryResponse(
            hearing_date=stored.hearing_date,
            is_complete=stored.is_complete,
            is_demo_data=stored.is_demo_data,
            total_channels_checked=stored.total_channels_checked,
            successful_channels=stored.successful_channels,
            empty_channels=stored.empty_channels,
            failed_channels=stored.failed_channels,
            documents_downloaded=stored.documents_downloaded,
            total_records=len(stored.records),
            records_requiring_verification=stored.records_requiring_verification,
            unique_lawyers=len(lawyers),
            unique_court_halls=len(halls),
            unique_districts=len(districts),
            channel_results=stored.channel_results,
            warnings=stored.warnings,
        )


causelist_service = CauseListService()
