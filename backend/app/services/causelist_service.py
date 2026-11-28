from typing import Dict, List, Optional
from app.config import settings
from app.db import list_stored_dates, load_collection, load_records, save_collection
from app.models import (
    CauseListRecord,
    ChannelCollectionStatus,
    ChannelConfig,
    ChannelResult,
    DailySummaryResponse,
    FetchCauseListResponse,
)
from app.parser.normalizer import deduplicate_records
from app.services.demo_data import get_demo_causelist
from app.telegram.channel_registry import channel_registry
from app.telegram.collector import collect_from_channels


class CauseListService:
    """Manages daily cause list collection, caching, deduplication, and summaries."""

    def __init__(self) -> None:
        self._cache: Dict[str, FetchCauseListResponse] = {}

    async def fetch_for_date(
        self,
        hearing_date: str,
        channel_ids: Optional[List[str]] = None,
        use_demo_if_unconfigured: bool = True,
    ) -> FetchCauseListResponse:
        channels = channel_registry.list_channels(enabled_only=True)
        if channel_ids:
            id_set = set(channel_ids)
            channels = [c for c in channels if c.id in id_set or c.username_or_link in id_set]

        is_demo = False
        if not settings.telegram_configured or not channels:
            if use_demo_if_unconfigured and settings.enable_demo_data:
                records, channel_results, docs_downloaded, warnings = get_demo_causelist(hearing_date)
                is_demo = True
            else:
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
                records = []
                docs_downloaded = 0
                warnings = [reason]
        else:
            raw_records, channel_results, docs_downloaded, warnings = await collect_from_channels(
                hearing_date=hearing_date,
                channels=channels,
            )
            records = deduplicate_records(raw_records)

        successful = sum(1 for c in channel_results if c.status == ChannelCollectionStatus.SUCCESS)
        empty = sum(1 for c in channel_results if c.status == ChannelCollectionStatus.EMPTY)
        failed = sum(1 for c in channel_results if c.status in (ChannelCollectionStatus.FAILED, ChannelCollectionStatus.UNCONFIGURED))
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
        self._cache[hearing_date] = response
        save_collection(response)
        return response

    def add_manual_records(self, hearing_date: str, new_records: List[CauseListRecord], warnings: List[str]) -> FetchCauseListResponse:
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
            failed_channels=sum(1 for c in channel_results if c.status in (ChannelCollectionStatus.FAILED, ChannelCollectionStatus.UNCONFIGURED)),
            documents_downloaded=docs,
            records_extracted=len(merged),
            records_requiring_verification=sum(1 for r in merged if r.needs_verification),
            channel_results=channel_results,
            records=merged,
            warnings=all_warnings,
        )
        self._cache[hearing_date] = response
        save_collection(response)
        return response

    def get_collection(self, hearing_date: str) -> Optional[FetchCauseListResponse]:
        cached = self._cache.get(hearing_date)
        if cached:
            return cached
        stored = load_collection(hearing_date)
        if stored:
            self._cache[hearing_date] = stored
        return stored

    def get_records(self, hearing_date: str) -> List[CauseListRecord]:
        cached = self._cache.get(hearing_date)
        if cached:
            return cached.records
        return load_records(hearing_date)

    def get_stored_dates(self) -> List[str]:
        return list_stored_dates()

    def get_summary(self, hearing_date: str) -> Optional[DailySummaryResponse]:
        cached = self.get_collection(hearing_date)
        if not cached:
            return None
        lawyers = {r.lawyer_name for r in cached.records if r.lawyer_name}
        halls = {r.court_hall for r in cached.records if r.court_hall}
        districts = {r.district for r in cached.records if r.district}
        return DailySummaryResponse(
            hearing_date=cached.hearing_date,
            is_complete=cached.is_complete,
            is_demo_data=cached.is_demo_data,
            total_channels_checked=cached.total_channels_checked,
            successful_channels=cached.successful_channels,
            empty_channels=cached.empty_channels,
            failed_channels=cached.failed_channels,
            documents_downloaded=cached.documents_downloaded,
            total_records=len(cached.records),
            records_requiring_verification=cached.records_requiring_verification,
            unique_lawyers=len(lawyers),
            unique_court_halls=len(halls),
            unique_districts=len(districts),
            channel_results=cached.channel_results,
            warnings=cached.warnings,
        )


causelist_service = CauseListService()

