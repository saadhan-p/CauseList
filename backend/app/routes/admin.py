import re
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from app.config import settings
from app.db import (
    delete_day_db,
    get_db_stats,
    get_engine,
    init_db,
    list_audit_logs,
    purge_days_older_than_db,
    query_table,
    run_db_maintenance,
)
from app.services.live_push_service import normalize_pg_url, parse_target_date, push_dates_to_live
from app.security import (
    TOKEN_TTL_SECONDS,
    constant_time_equals,
    create_admin_token,
    get_client_ip,
    get_login_lockout_state,
    is_admin_authenticated,
    rate_limit,
    record_login_failure,
    record_login_success,
    require_admin,
    revoke_admin_token,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class AdminLoginRequest(BaseModel):
    username: str = Field(default="admin", max_length=128)
    password: str = Field(default="", max_length=128)


class LivePushRequest(BaseModel):
    hearing_date: str = Field(..., max_length=16)
    keep_days: int = Field(default=4, ge=0, le=30)


def _format_wait(seconds: int) -> str:
    mins, secs = divmod(max(1, seconds), 60)
    if mins > 0 and secs > 0:
        return f"{mins}m {secs}s"
    if mins > 0:
        return f"{mins} minute(s)"
    return f"{secs} second(s)"


@router.get("/auth/status")
def auth_status(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_admin_key: Optional[str] = Header(default=None),
):
    """Report whether admin auth is enabled, authenticated, or temporarily locked out."""
    client_ip = get_client_ip(request)
    is_locked, retry_after, remaining = get_login_lockout_state(client_ip)
    auth_required = settings.admin_auth_enabled or settings.is_production
    return {
        "auth_required": auth_required,
        "authenticated": is_admin_authenticated(authorization=authorization, x_admin_key=x_admin_key),
        "locked": is_locked,
        "retry_after_seconds": retry_after,
        "remaining_attempts": remaining,
        "max_attempts": settings.admin_max_login_attempts,
    }


@router.post("/auth/login", dependencies=[Depends(rate_limit("admin_login", 20, 60))])
def admin_login(payload: AdminLoginRequest, request: Request):
    """Authenticate an administrator with brute-force lockout protection."""
    if settings.is_production and not settings.admin_auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin authentication is not configured for production.",
        )

    client_ip = get_client_ip(request)
    if settings.admin_auth_enabled:
        is_locked, retry_after, _ = get_login_lockout_state(client_ip)
        if is_locked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts. Try again in {_format_wait(retry_after)}.",
                headers={"Retry-After": str(retry_after)},
            )

        expected_user = settings.admin_username.strip() or "admin"
        user_ok = constant_time_equals(payload.username.strip(), expected_user)
        pass_ok = constant_time_equals(payload.password, settings.admin_password.strip())
        if not (user_ok and pass_ok):
            locked_now, lock_secs, remaining = record_login_failure(client_ip, payload.username.strip())
            if locked_now:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many failed login attempts. Try again in {_format_wait(lock_secs)}.",
                    headers={"Retry-After": str(lock_secs)},
                )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=(
                    f"Invalid admin username or password. "
                    f"{remaining} attempt(s) remaining before temporary lockout."
                ),
            )
        record_login_success(client_ip, payload.username.strip() or expected_user)

    return {
        "access_token": create_admin_token(),
        "token_type": "bearer",
        "expires_in": TOKEN_TTL_SECONDS,
    }


@router.post("/auth/logout")
def admin_logout(authorization: Optional[str] = Header(default=None)):
    """Revoke the current bearer token on sign-out."""
    revoked = False
    if authorization and authorization.lower().startswith("bearer "):
        revoked = revoke_admin_token(authorization[7:].strip())
    return {"logged_out": True, "revoked": revoked}


@router.get("/db/stats", dependencies=[Depends(require_admin)])
def db_stats():
    """Returns PostgreSQL engine details, table row counts, and date breakdowns."""
    return get_db_stats()


@router.get("/db/table", dependencies=[Depends(require_admin)])
def db_table_data(
    table_name: str = Query("causelist_records"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = Query(None),
    hearing_date: Optional[str] = Query(None),
    needs_verification: Optional[bool] = Query(None),
):
    """Paginated raw table viewer for verification."""
    offset = (page - 1) * page_size
    return query_table(
        table_name=table_name,
        limit=page_size,
        offset=offset,
        search=search,
        hearing_date=hearing_date,
        needs_verification=needs_verification,
    )


@router.post("/db/compact", dependencies=[Depends(require_admin)])
def compact_db():
    """Runs PostgreSQL VACUUM (ANALYZE) to reclaim dead tuples and refresh planner stats."""
    return run_db_maintenance()


@router.delete("/days/{hearing_date}", dependencies=[Depends(require_admin)])
def delete_day(hearing_date: str):
    """Delete all stored cause list records and metadata for a single hearing date."""
    if not _DATE_RE.match(hearing_date):
        raise HTTPException(status_code=400, detail="hearing_date must be YYYY-MM-DD")
    result = delete_day_db(hearing_date)
    from app.ecourts.adapter import to_ecourts_date
    from app.ecourts.storage import delete_causelist_snapshots

    try:
        result["deleted_snapshots"] = delete_causelist_snapshots(
            to_ecourts_date(hearing_date)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not any(
        result[key] > 0
        for key in ("deleted_records", "deleted_ecourts_records", "deleted_sync_boards", "deleted_snapshots")
    ) and not result["deleted_collection"]:
        raise HTTPException(status_code=404, detail=f"No data found for {hearing_date}")
    return result


@router.post("/days/purge", dependencies=[Depends(require_admin)])
def purge_old_days(keep_days: int = Query(3, ge=0, le=365)):
    """Delete all stored hearing dates older than `keep_days` days."""
    return purge_days_older_than_db(keep_days=keep_days)


@router.get("/audit-logs", dependencies=[Depends(require_admin)])
def get_audit_logs(limit: int = Query(50, ge=1, le=200)):
    """Return persisted operational audit log entries."""
    return list_audit_logs(limit=limit)


@router.get("/live-push/status", dependencies=[Depends(require_admin)])
def live_push_status():
    """Report whether LIVE_DATABASE_URL is configured on this local backend (without exposing credentials)."""
    return {
        "configured": bool(settings.live_database_url.strip()),
        "is_production": settings.is_production,
    }


@router.post("/live-push", dependencies=[Depends(require_admin)])
def trigger_live_push(payload: LivePushRequest):
    """Push one locally stored hearing_date to LIVE_DATABASE_URL (Prisma Postgres)."""
    if settings.is_production:
        raise HTTPException(
            status_code=400,
            detail="Push to Live DB is only available from your local Admin Console.",
        )

    try:
        iso_date = parse_target_date(payload.hearing_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    raw_live = settings.live_database_url.strip()
    if not raw_live:
        raise HTTPException(
            status_code=400,
            detail="LIVE_DATABASE_URL is not set in backend/.env. Add your Prisma Direct TCP URL there first.",
        )

    try:
        target_url = normalize_pg_url(raw_live)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if target_url == settings.resolved_database_url:
        raise HTTPException(
            status_code=400,
            detail="LIVE_DATABASE_URL matches local DATABASE_URL; refusing to push DB to itself.",
        )

    init_db()
    target_engine = create_engine(target_url, pool_pre_ping=True, future=True)
    try:
        summary = push_dates_to_live(
            get_engine(),
            target_engine,
            [iso_date],
            keep_days=payload.keep_days,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=502,
            detail="Failed to connect or write to LIVE_DATABASE_URL. Verify your Prisma Postgres URL and network access.",
        ) from exc
    finally:
        target_engine.dispose()

    if not summary["pushed"]:
        raise HTTPException(
            status_code=400,
            detail=f"No local cases saved for {iso_date}. Fetch or load {iso_date} locally first.",
        )
    return summary
