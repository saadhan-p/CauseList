import re
from typing import List
from app.config import settings
from app.db import delete_channel_db, list_channels_db, seed_channels_db, upsert_channel_db
from app.models import ChannelAccessType, ChannelConfig


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_") or "channel"


class ChannelRegistry:
    """Database-backed registry of configured Telegram channels, seeded from .env."""

    def __init__(self) -> None:
        self._seeded_urls: set[str] = set()

    def _ensure_seeded(self) -> None:
        from app.db import get_database_url

        db_url = get_database_url()
        if db_url in self._seeded_urls:
            return
        seed_items: List[ChannelConfig] = []
        for idx, raw in enumerate(settings.configured_channels, start=1):
            cid = f"ch_{idx}_{_slugify(raw)[:24]}"
            access = (
                ChannelAccessType.PRIVATE
                if ("+" in raw or "joinchat" in raw.lower())
                else ChannelAccessType.PUBLIC
            )
            seed_items.append(
                ChannelConfig(
                    id=cid,
                    name=raw,
                    username_or_link=raw,
                    access_type=access,
                    enabled=True,
                )
            )
        seed_channels_db(seed_items)
        self._seeded_urls.add(db_url)

    def list_channels(self, enabled_only: bool = False) -> List[ChannelConfig]:
        self._ensure_seeded()
        return list_channels_db(enabled_only=enabled_only)

    def add_channel(self, channel: ChannelConfig) -> ChannelConfig:
        self._ensure_seeded()
        return upsert_channel_db(channel)

    def remove_channel(self, channel_id: str) -> bool:
        self._ensure_seeded()
        return delete_channel_db(channel_id)


channel_registry = ChannelRegistry()
