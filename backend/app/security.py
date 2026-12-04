import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import threading
import time
from typing import Dict, List, Optional, Tuple
from fastapi import Header, HTTPException, Request, status
from sqlalchemy import select
from app.config import settings

TOKEN_TTL_SECONDS = 60 * 60 * 24  # 24 hours
_MEM_LOCK = threading.Lock()
_MEM_FAILURES: Dict[str, List[float]] = {}


def _signing_key() -> bytes:
    secret = settings.auth_secret.strip() or settings.admin_password.strip()
    return hashlib.sha256(f"causelist-admin:{secret}".encode("utf-8")).digest()


def create_admin_token() -> str:
    payload = {"sub": "admin", "exp": int(time.time()) + TOKEN_TTL_SECONDS}
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii").rstrip("=")
    sig = hmac.new(_signing_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def verify_admin_token(token: str) -> bool:
    if not token or "." not in token:
        return False
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(_signing_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return False
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        return payload.get("sub") == "admin" and int(payload.get("exp", 0)) > int(time.time())
    except Exception:
        return False


def is_admin_authenticated(
    authorization: Optional[str] = None,
    x_admin_key: Optional[str] = None,
) -> bool:
    if not settings.admin_auth_enabled:
        return True
    if x_admin_key and hmac.compare_digest(x_admin_key, settings.admin_password.strip()):
        return True
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        return verify_admin_token(token)
    return False


def require_admin(
    authorization: Optional[str] = Header(default=None),
    x_admin_key: Optional[str] = Header(default=None),
) -> None:
    if not is_admin_authenticated(authorization=authorization, x_admin_key=x_admin_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_client_ip(request: Optional[Request]) -> str:
    """Resolve client IP address for login rate-limiting."""
    if request is None:
        return "unknown"
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def _evaluate_failures(
    failure_timestamps: List[float],
    now_ts: float,
) -> Tuple[bool, int, int]:
    max_attempts = max(1, settings.admin_max_login_attempts)
    lockout_secs = max(30, settings.admin_login_lockout_seconds)
    recent = [ts for ts in failure_timestamps if (now_ts - ts) <= lockout_secs]
    if len(recent) >= max_attempts:
        unlock_ts = max(recent) + lockout_secs
        if now_ts < unlock_ts:
            retry_after = max(1, int(unlock_ts - now_ts) + 1)
            return (True, retry_after, 0)
    remaining = max(0, max_attempts - len(recent))
    return (False, 0, remaining)


def get_login_lockout_state(client_ip: str) -> Tuple[bool, int, int]:
    """Return (is_locked, retry_after_seconds, remaining_attempts) for a client IP."""
    if not settings.admin_auth_enabled:
        return (False, 0, max(1, settings.admin_max_login_attempts))

    now = datetime.now(timezone.utc)
    now_ts = now.timestamp()
    lockout_secs = max(30, settings.admin_login_lockout_seconds)
    cutoff = now - timedelta(seconds=lockout_secs)

    try:
        from app.db import get_session
        from app.orm_models import AuditLogModel

        with get_session() as session:
            rows = (
                session.execute(
                    select(AuditLogModel)
                    .where(
                        AuditLogModel.event_type.in_(["admin_login_failed", "admin_login_success"]),
                        AuditLogModel.created_at >= cutoff,
                    )
                    .order_by(AuditLogModel.id.desc())
                    .limit(100)
                )
                .scalars()
                .all()
            )
        failures: List[float] = []
        for row in rows:
            details = json.loads(row.details_json or "{}")
            if details.get("client_ip") != client_ip:
                continue
            if row.event_type == "admin_login_success":
                break
            dt = row.created_at or now
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            failures.append(dt.timestamp())
        return _evaluate_failures(failures, now_ts)
    except Exception:
        with _MEM_LOCK:
            return _evaluate_failures(_MEM_FAILURES.get(client_ip, []), now_ts)


def record_login_failure(client_ip: str, username: str) -> Tuple[bool, int, int]:
    """Record a failed admin login attempt and return updated lockout state."""
    try:
        from app.db import record_audit_log

        record_audit_log(
            event_type="admin_login_failed",
            summary=f"Failed admin sign-in attempt for '{username or 'unknown'}' from {client_ip}",
            details={"client_ip": client_ip, "username": username},
        )
    except Exception:
        with _MEM_LOCK:
            now_ts = time.time()
            lockout_secs = max(30, settings.admin_login_lockout_seconds)
            entries = [ts for ts in _MEM_FAILURES.get(client_ip, []) if (now_ts - ts) <= lockout_secs]
            entries.append(now_ts)
            _MEM_FAILURES[client_ip] = entries
    return get_login_lockout_state(client_ip)


def record_login_success(client_ip: str, username: str) -> None:
    """Record a successful admin sign-in and reset consecutive failure count."""
    with _MEM_LOCK:
        _MEM_FAILURES.pop(client_ip, None)
    try:
        from app.db import record_audit_log

        record_audit_log(
            event_type="admin_login_success",
            summary=f"Successful admin sign-in for '{username}' from {client_ip}",
            details={"client_ip": client_ip, "username": username},
        )
    except Exception:
        pass
