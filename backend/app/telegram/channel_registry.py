import re
from typing import Dict, List
from app.config import settings
from app.models import ChannelAccessType, ChannelConfig


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_") or "channel"


class ChannelRegistry:
    """In-memory registry of configured Telegram channels, seeded from .env."""

    def __init__(self) -> None:
        self._channels: Dict[str, ChannelConfig] = {}
        for idx, raw in enumerate(settings.configured_channels, start=1):
            cid = f"ch_{idx}_{_slugify(raw)[:24]}"
            access = (
                ChannelAccessType.PRIVATE
                if ("+" in raw or "joinchat" in raw.lower())
                else ChannelAccessType.PUBLIC
            )
            self._channels[cid] = ChannelConfig(
                id=cid,
                name=raw,
                username_or_link=raw,
                access_type=access,
                enabled=True,
            )

    def list_channels(self, enabled_only: bool = False) -> List[ChannelConfig]:
        items = list(self._channels.values())
        if enabled_only:
            return [c for c in items if c.enabled]
        return items

    def add_channel(self, channel: ChannelConfig) -> ChannelConfig:
        self._channels[channel.id] = channel
        return channel

    def remove_channel(self, channel_id: str) -> bool:
        return self._channels.pop(channel_id, None) is not None


channel_registry = ChannelRegistry()

