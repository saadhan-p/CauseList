import base64
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from typing import Deque, Dict, List, Optional, Tuple
from fastapi import Header, HTTPException, Request, status
from sqlalchemy import select
from app.config import settings

TOKEN_TTL_SECONDS = 60 * 60 * 12  # 12 hours
_MEM_LOCK = threading.Lock()
_MEM_FAILURES: Dict[str, List[float]] = {}
_REVOKED_LOCK = threading.Lock()
_REVOKED_TOKENS: Dict[str, float] = {}
_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]+")


def constant_time_equals(a: str, b: str) -> bool:
    """Compare two strings in constant time without leaking length."""
    da = hashlib.sha256(a.encode("utf-8")).digest()
    db = hashlib.sha256(b.encode("utf-8")).digest()
    return hmac.compare_digest(da, db)


def sanitize_log_text(raw: str, max_len: int = 64) -> str:
    """Strip control characters and bound length before persisting to audit logs."""
    cleaned = _CTRL_RE.sub(" ", (raw or "")).strip()
    return cleaned[:max_len]


def _signing_key() -> bytes:
    secret = settings.auth_secret.strip() or settings.admin_password.strip()
    return hashlib.sha256(f"easycourts-admin:{secret}".encode("utf-8")).digest()


def _prune_revoked_tokens(now_ts: float) -> None:
    expired = [jti for jti, exp in _REVOKED_TOKENS.items() if exp <= now_ts]
    for jti in expired:
        _REVOKED_TOKENS.pop(jti, None)


def create_admin_token() -> str:
    now_ts = int(time.time())
    payload = {
        "sub": "admin",
        "iat": now_ts,
        "exp": now_ts + TOKEN_TTL_SECONDS,
        "jti": secrets.token_hex(16),
    }
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii").rstrip("=")
    sig = hmac.new(_signing_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def _decode_verified_payload(token: str) -> Optional[dict]:
    if not token or "." not in token or len(token) > 2048:
        return None
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(_signing_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        now_ts = int(time.time())
        if payload.get("sub") != "admin" or int(payload.get("exp", 0)) <= now_ts:
            return None
        jti = str(payload.get("jti") or "")
        if jti:
            with _REVOKED_LOCK:
                _prune_revoked_tokens(now_ts)
                if jti in _REVOKED_TOKENS:
                    return None
        return payload
    except Exception:
        return None


def verify_admin_token(token: str) -> bool:
    return _decode_verified_payload(token) is not None


def revoke_admin_token(token: str) -> bool:
    """Revoke an active admin token on sign-out so it cannot be replayed."""
    payload = _decode_verified_payload(token)
    if not payload:
        return False
    jti = str(payload.get("jti") or "")
    exp = float(payload.get("exp") or (time.time() + TOKEN_TTL_SECONDS))
    if not jti:
        return False
    with _REVOKED_LOCK:
        _prune_revoked_tokens(time.time())
        _REVOKED_TOKENS[jti] = exp
    return True


def is_admin_authenticated(
    authorization: Optional[str] = None,
    x_admin_key: Optional[str] = None,
) -> bool:
    if not settings.admin_auth_enabled:
        return not settings.is_production
    if x_admin_key and constant_time_equals(x_admin_key, settings.admin_password.strip()):
        return True
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        return verify_admin_token(token)
    return False


def require_admin(
    authorization: Optional[str] = Header(default=None),
    x_admin_key: Optional[str] = Header(default=None),
) -> None:
    if settings.is_production and not settings.admin_auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin authentication is not configured for production.",
        )
    if not is_admin_authenticated(authorization=authorization, x_admin_key=x_admin_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_client_ip(request: Optional[Request]) -> str:
    """Resolve client IP safely (only trusting proxy headers when configured)."""
    if request is None:
        return "unknown"
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "").strip()
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first[:64]
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            return real_ip[:64]
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, max_requests: int, window_seconds: int):
    """FastAPI dependency enforcing an in-memory sliding-window IP rate limit."""

    def _dependency(request: Request) -> None:
        client_ip = get_client_ip(request)
        now = time.monotonic()
        key = (bucket, client_ip)
        with _RATE_LOCK:
            dq = _RATE_BUCKETS[key]
            cutoff = now - window_seconds
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded. Try again in {retry_after}s.",
                    headers={"Retry-After": str(retry_after)},
                )
            dq.append(now)

    return _dependency


def _evaluate_failures(
    failure_timestamps: List[float],
    now_ts: float,
    limit: Optional[int] = None,
) -> Tuple[bool, int, int]:
    max_attempts = max(1, limit if limit is not None else settings.admin_max_login_attempts)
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
    """Return (is_locked, retry_after_seconds, remaining_attempts) for a client IP + global cap."""
    if not settings.admin_auth_enabled:
        return (False, 0, max(1, settings.admin_max_login_attempts))

    now = datetime.now(timezone.utc)
    now_ts = now.timestamp()
    lockout_secs = max(30, settings.admin_login_lockout_seconds)
    cutoff = now - timedelta(seconds=lockout_secs)
    global_cap = max(10, settings.admin_max_login_attempts * 3)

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
                    .limit(150)
                )
                .scalars()
                .all()
            )
        ip_failures: List[float] = []
        global_failures: List[float] = []
        ip_stopped = False
        global_stopped = False
        for row in rows:
            details = json.loads(row.details_json or "{}")
            dt = row.created_at or now
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            ts = dt.timestamp()

            if not global_stopped:
                if row.event_type == "admin_login_success":
                    global_stopped = True
                else:
                    global_failures.append(ts)

            if not ip_stopped and details.get("client_ip") == client_ip:
                if row.event_type == "admin_login_success":
                    ip_stopped = True
                else:
                    ip_failures.append(ts)

        ip_locked, ip_retry, ip_rem = _evaluate_failures(ip_failures, now_ts)
        glob_locked, glob_retry, glob_rem = _evaluate_failures(
            global_failures, now_ts, limit=global_cap
        )
        if ip_locked or glob_locked:
            return (True, max(ip_retry, glob_retry), 0)
        return (False, 0, min(ip_rem, glob_rem))
    except Exception:
        with _MEM_LOCK:
            return _evaluate_failures(_MEM_FAILURES.get(client_ip, []), now_ts)


def record_login_failure(client_ip: str, username: str) -> Tuple[bool, int, int]:
    """Record a failed admin login attempt and return updated lockout state."""
    safe_user = sanitize_log_text(username)
    try:
        from app.db import record_audit_log

        record_audit_log(
            event_type="admin_login_failed",
            summary=f"Failed admin sign-in attempt for '{safe_user or 'unknown'}' from {client_ip}",
            details={"client_ip": client_ip, "username": safe_user},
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
    safe_user = sanitize_log_text(username)
    with _MEM_LOCK:
        _MEM_FAILURES.pop(client_ip, None)
    try:
        from app.db import record_audit_log

        record_audit_log(
            event_type="admin_login_success",
            summary=f"Successful admin sign-in for '{safe_user or 'admin'}' from {client_ip}",
            details={"client_ip": client_ip, "username": safe_user},
        )
    except Exception:
        pass
