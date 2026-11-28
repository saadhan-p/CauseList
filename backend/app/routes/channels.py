from typing import List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.models import ChannelAccessType, ChannelConfig
from app.parser.normalizer import KARNATAKA_DISTRICTS
from app.telegram.channel_registry import _slugify, channel_registry

router = APIRouter(prefix="/api", tags=["channels"])


class CreateChannelRequest(BaseModel):
    name: str
    username_or_link: str
    district: str = ""
    court_name: str = ""
    access_type: ChannelAccessType = ChannelAccessType.PUBLIC


@router.get("/channels", response_model=List[ChannelConfig])
def list_channels():
    return channel_registry.list_channels()


@router.post("/channels", response_model=ChannelConfig)
def add_channel(payload: CreateChannelRequest):
    cid = f"ch_{_slugify(payload.username_or_link)[:28]}"
    channel = ChannelConfig(
        id=cid,
        name=payload.name,
        username_or_link=payload.username_or_link,
        district=payload.district,
        court_name=payload.court_name,
        access_type=payload.access_type,
        enabled=True,
    )
    return channel_registry.add_channel(channel)


@router.delete("/channels/{channel_id}")
def delete_channel(channel_id: str):
    removed = channel_registry.remove_channel(channel_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Channel not found")
    return {"deleted": True, "channel_id": channel_id}


@router.get("/districts", response_model=List[str])
def list_districts():
    return KARNATAKA_DISTRICTS

