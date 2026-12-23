from datetime import datetime, timedelta
import hashlib
import re
from typing import Dict, List, Optional
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.config import settings
from app.db import get_engine, get_session
from app.orm_models import MakeListFetchModel, PageViewModel
from app.security import get_client_ip, rate_limit, require_admin

router = APIRouter(prefix="/api", tags=["analytics"])

_IST = ZoneInfo("Asia/Kolkata")
_ALLOWED_PUBLIC_PATHS = {
    "/": "Cause List Roster",
    "/excel-filler": "Bulk Excel Filler",
    "/reports": "Analytics & Reports",
}
_BOT_UA_RE = re.compile(
    r"(bot|crawl|spider|slurp|mediapartners|facebookexternalhit|whatsapp|telegrambot|curl/|wget/|python-requests|httpx|lighthouse|pagespeed)",
    re.IGNORECASE,
)


class PageVisitRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=128)
    referrer: Optional[str] = Field(default=None, max_length=512)


def _normalize_public_path(raw_path: str) -> Optional[str]:
    clean = (raw_path or "").strip().split("?", 1)[0].split("#", 1)[0]
    if not clean.startswith("/"):
        clean = "/" + clean
    if clean != "/":
        clean = clean.rstrip("/")
    if clean.startswith("/admin") or clean.startswith("/api"):
        return None
    if clean in _ALLOWED_PUBLIC_PATHS:
        return clean
    return clean[:128]


def _extract_referrer_host(referrer: Optional[str], current_host: str) -> str:
    if not referrer:
        return "direct"
    raw = referrer.strip()
    if not raw:
        return "direct"
    try:
        parsed = urlparse(raw)
        host = (parsed.hostname or "").lower().strip()
        if not host:
            return "direct"
        if current_host and host == current_host.split(":")[0].lower():
            return "direct"
        return host[:120]
    except Exception:
        return "direct"


def _detect_device(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if "ipad" in ua or "tablet" in ua:
        return "tablet"
    if "mobile" in ua or "android" in ua or "iphone" in ua:
        return "mobile"
    return "desktop"


def _compute_visitor_hash(client_ip: str, user_agent: str, date_ist: str) -> str:
    salt = settings.auth_secret.strip() or settings.admin_password.strip() or "easycourts-analytics"
    material = f"{salt}|{date_ist}|{client_ip}|{user_agent[:120]}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:24]


@router.post("/analytics/visit", dependencies=[Depends(rate_limit("analytics_visit", 60, 60))])
def track_page_visit(payload: PageVisitRequest, request: Request):
    """Record an anonymized public page view without storing cookies or raw IP addresses."""
    user_agent = request.headers.get("user-agent", "")
    if _BOT_UA_RE.search(user_agent):
        return {"recorded": False, "reason": "bot_ignored"}

    norm_path = _normalize_public_path(payload.path)
    if norm_path is None:
        return {"recorded": False, "reason": "non_public_path"}

    now_ist = datetime.now(_IST)
    date_ist = now_ist.strftime("%Y-%m-%d")
    client_ip = get_client_ip(request)
    visitor_hash = _compute_visitor_hash(client_ip, user_agent, date_ist)
    referrer_host = _extract_referrer_host(payload.referrer, request.headers.get("host", ""))
    device_type = _detect_device(user_agent)

    with get_session() as session:
        MakeListFetchModel.__table__.create(bind=get_engine(), checkfirst=True)
        session.add(
            PageViewModel(
                path=norm_path,
                visitor_hash=visitor_hash,
                referrer_host=referrer_host,
                device_type=device_type,
                date_ist=date_ist,
            )
        )

    return {"recorded": True, "path": norm_path, "date_ist": date_ist}


@router.get("/admin/analytics/traffic", dependencies=[Depends(require_admin)])
def get_traffic_analytics(days: int = Query(14, ge=1, le=90)):
    """Return aggregated public site traffic and visitor metrics for EasyCourts Admin."""
    today_ist = datetime.now(_IST).date()
    today_str = today_ist.strftime("%Y-%m-%d")
    week_start_str = (today_ist - timedelta(days=6)).strftime("%Y-%m-%d")
    period_start = today_ist - timedelta(days=days - 1)
    period_start_str = period_start.strftime("%Y-%m-%d")

    with get_session() as session:
        today_views, today_unique = session.execute(
            select(
                func.count(PageViewModel.id),
                func.count(func.distinct(PageViewModel.visitor_hash)),
            ).where(PageViewModel.date_ist == today_str)
        ).one()

        week_views, week_unique = session.execute(
            select(
                func.count(PageViewModel.id),
                func.count(func.distinct(PageViewModel.visitor_hash)),
            ).where(PageViewModel.date_ist >= week_start_str)
        ).one()

        period_views, period_unique = session.execute(
            select(
                func.count(PageViewModel.id),
                func.count(func.distinct(PageViewModel.visitor_hash)),
            ).where(PageViewModel.date_ist >= period_start_str)
        ).one()

        all_time_views, all_time_unique = session.execute(
            select(
                func.count(PageViewModel.id),
                func.count(func.distinct(PageViewModel.visitor_hash)),
            )
        ).one()

        daily_rows = session.execute(
            select(
                PageViewModel.date_ist,
                func.count(PageViewModel.id),
                func.count(func.distinct(PageViewModel.visitor_hash)),
            )
            .where(PageViewModel.date_ist >= period_start_str)
            .group_by(PageViewModel.date_ist)
            .order_by(PageViewModel.date_ist.asc())
        ).all()
        daily_map: Dict[str, tuple[int, int]] = {
            row[0]: (int(row[1]), int(row[2])) for row in daily_rows
        }

        daily_series: List[dict] = []
        for offset in range(days):
            d_str = (period_start + timedelta(days=offset)).strftime("%Y-%m-%d")
            v_cnt, u_cnt = daily_map.get(d_str, (0, 0))
            daily_series.append({"date": d_str, "views": v_cnt, "unique_visitors": u_cnt})

        top_page_rows = session.execute(
            select(
                PageViewModel.path,
                func.count(PageViewModel.id),
                func.count(func.distinct(PageViewModel.visitor_hash)),
            )
            .where(PageViewModel.date_ist >= period_start_str)
            .group_by(PageViewModel.path)
            .order_by(func.count(PageViewModel.id).desc())
            .limit(10)
        ).all()
        top_pages = [
            {
                "path": row[0],
                "label": _ALLOWED_PUBLIC_PATHS.get(row[0], row[0]),
                "views": int(row[1]),
                "unique_visitors": int(row[2]),
            }
            for row in top_page_rows
        ]

        device_rows = session.execute(
            select(PageViewModel.device_type, func.count(PageViewModel.id))
            .where(PageViewModel.date_ist >= period_start_str)
            .group_by(PageViewModel.device_type)
            .order_by(func.count(PageViewModel.id).desc())
        ).all()
        total_dev_views = sum(int(r[1]) for r in device_rows) or 1
        device_breakdown = [
            {
                "device": row[0],
                "views": int(row[1]),
                "share_percent": round((int(row[1]) / total_dev_views) * 100, 1),
            }
            for row in device_rows
        ]

        ref_rows = session.execute(
            select(PageViewModel.referrer_host, func.count(PageViewModel.id))
            .where(PageViewModel.date_ist >= period_start_str)
            .group_by(PageViewModel.referrer_host)
            .order_by(func.count(PageViewModel.id).desc())
            .limit(8)
        ).all()
        top_referrers = [{"referrer": row[0], "views": int(row[1])} for row in ref_rows]

    return {
        "days": days,
        "today_ist": today_str,
        "today_views": int(today_views or 0),
        "today_unique_visitors": int(today_unique or 0),
        "week_views": int(week_views or 0),
        "week_unique_visitors": int(week_unique or 0),
        "period_views": int(period_views or 0),
        "period_unique_visitors": int(period_unique or 0),
        "all_time_views": int(all_time_views or 0),
        "all_time_unique_visitors": int(all_time_unique or 0),
        "daily_series": daily_series,
        "top_pages": top_pages,
        "device_breakdown": device_breakdown,
        "top_referrers": top_referrers,
    }


class MakeListFetchRequest(BaseModel):
    lawyer_names: List[str] = Field(default_factory=list)


@router.post("/analytics/makelist-fetch", dependencies=[Depends(rate_limit("analytics_makelist", 60, 60))])
def track_makelist_fetch(payload: MakeListFetchRequest, request: Request):
    """Record a Make List generate fetch with lawyer name(s), timestamp, and device."""
    cleaned = [n.strip() for n in payload.lawyer_names if n and n.strip()]
    if not cleaned:
        return {"recorded": False}
    user_agent = request.headers.get("user-agent", "")
    if _BOT_UA_RE.search(user_agent):
        return {"recorded": False}

    now_ist = datetime.now(_IST)
    date_ist = now_ist.strftime("%Y-%m-%d")
    device_type = _detect_device(user_agent)

    try:
        with get_session() as session:
            MakeListFetchModel.__table__.create(bind=get_engine(), checkfirst=True)
            session.add(
                MakeListFetchModel(
                    lawyer_names=", ".join(cleaned),
                    device_type=device_type,
                    date_ist=date_ist,
                )
            )
        return {"recorded": True}
    except Exception as exc:
        return {"recorded": False, "error": str(exc)}


@router.get("/admin/analytics/makelist-fetches", dependencies=[Depends(require_admin)])
def get_makelist_fetches(days: int = Query(7, ge=1, le=30)):
    """Return recent Make List fetches from the last N days (default 7 days)."""
    today_ist = datetime.now(_IST).date()
    start_str = (today_ist - timedelta(days=days - 1)).strftime("%Y-%m-%d")

    with get_session() as session:
        MakeListFetchModel.__table__.create(bind=get_engine(), checkfirst=True)
        rows = session.execute(
            select(MakeListFetchModel)
            .where(MakeListFetchModel.date_ist >= start_str)
            .order_by(MakeListFetchModel.created_at.desc())
            .limit(200)
        ).scalars().all()

        items = [
            {
                "id": r.id,
                "lawyer_names": r.lawyer_names,
                "device_type": r.device_type,
                "date_ist": r.date_ist,
                "created_at": r.created_at.astimezone(_IST).strftime("%d-%m-%Y %I:%M %p")
                if r.created_at
                else r.date_ist,
            }
            for r in rows
        ]

    return {"days": days, "total": len(items), "items": items}
