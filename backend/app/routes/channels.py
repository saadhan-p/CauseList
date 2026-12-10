import re
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.models import ChannelAccessType, ChannelConfig
from app.parser.normalizer import KARNATAKA_DISTRICTS
from app.security import require_admin
from app.telegram.channel_registry import _slugify, channel_registry

router = APIRouter(prefix="/api", tags=["channels"])


class CreateChannelRequest(BaseModel):
    name: str = Field(..., max_length=120)
    username_or_link: str = Field(..., max_length=256)
    district: str = Field(default="", max_length=80)
    court_name: str = Field(default="", max_length=160)
    access_type: ChannelAccessType = ChannelAccessType.PUBLIC


def _normalize_channel_link(raw: str) -> str:
    """Extract a clean Telegram link or @username even if bio text was pasted alongside it."""
    cleaned = (raw or "").strip()
    tg_links = re.findall(r"(https?://(?:t\.me|telegram\.me)/[^\s,;]+)", cleaned, flags=re.IGNORECASE)
    if tg_links:
        return tg_links[-1].rstrip(").,;")
    handles = re.findall(r"(@[A-Za-z0-9_]{3,})", cleaned)
    if handles:
        return handles[-1]
    return cleaned


@router.get("/channels", response_model=List[ChannelConfig], dependencies=[Depends(require_admin)])
def list_channels():
    return channel_registry.list_channels()


@router.post("/channels", response_model=ChannelConfig, dependencies=[Depends(require_admin)])
def add_channel(payload: CreateChannelRequest):
    normalized_link = _normalize_channel_link(payload.username_or_link)
    if not normalized_link or " " in normalized_link:
        raise HTTPException(
            status_code=422,
            detail="Please enter a valid Telegram channel @username or https://t.me/... link.",
        )
    cid = f"ch_{_slugify(normalized_link)[:28]}"
    channel = ChannelConfig(
        id=cid,
        name=payload.name.strip() or normalized_link,
        username_or_link=normalized_link,
        district=payload.district.strip(),
        court_name=payload.court_name.strip(),
        access_type=payload.access_type,
        enabled=True,
    )
    return channel_registry.add_channel(channel)


@router.delete("/channels/{channel_id}", dependencies=[Depends(require_admin)])
def delete_channel(channel_id: str):
    removed = channel_registry.remove_channel(channel_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Channel not found")
    return {"deleted": True, "channel_id": channel_id}


@router.get("/districts", response_model=List[str])
def list_districts():
    return KARNATAKA_DISTRICTS
