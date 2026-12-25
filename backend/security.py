"""Authentication, password hashing (scrypt), session tokens, CSRF guard, rate limiting, and CSV sanitization."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from fastapi import Depends, Request, Response

from backend.config import AppConfig
from backend.db import Database, utc_now_iso
from backend.errors import AppError

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
CSRF_HEADER_NAME = "X-Requested-With"
CSRF_HEADER_VALUE = "PantryBridge"
CSRF_EXEMPT_PATHS = frozenset(
    {
        "/api/webhooks/payments",
        "/api/auth/login",
        "/api/auth/register",
    }
)
MUTATING_METHODS = frozenset({"POST", "PATCH", "PUT", "DELETE"})


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted hashlib.scrypt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(derived).decode("ascii")
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    if not password or not stored_hash:
        return False
    try:
        scheme, n_str, r_str, p_str, salt_b64, hash_b64 = stored_hash.split("$", 5)
        if scheme != "scrypt":
            return False
        n = int(n_str)
        r = int(r_str)
        p = int(p_str)
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected = base64.b64decode(hash_b64.encode("ascii"))
        computed = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
        return hmac.compare_digest(computed, expected)
    except Exception:
        return False


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_session(
    conn: sqlite3.Connection,
    user_id: int,
    ttl_hours: int,
    user_agent: str = "",
) -> tuple[str, str]:
    """Create a DB session row and return (raw_token, expires_at_iso)."""
    raw_token = generate_session_token()
    token_hash = hash_session_token(raw_token)
    now = utc_now_iso()
    expires_at = (datetime.now(UTC) + timedelta(hours=ttl_hours)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    conn.execute(
        """
        INSERT INTO sessions (user_id, token_hash, expires_at, created_at, last_seen_at, user_agent)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (user_id, token_hash, expires_at, now, now, (user_agent or "")[:255]),
    )
    return raw_token, expires_at


def set_session_cookie(response: Response, config: AppConfig, raw_token: str) -> None:
    response.set_cookie(
        key=config.cookie_name,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=config.cookie_secure,
        path="/",
        max_age=config.session_ttl_hours * 3600,
    )


def clear_session_cookie(response: Response, config: AppConfig) -> None:
    response.delete_cookie(
        key=config.cookie_name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=config.cookie_secure,
    )


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection characters at start of a CSV cell."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client+route."""

    def __init__(self, max_requests: int = 30, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> tuple[bool, int]:
        """Record a hit and return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


@dataclass
class AuthUser:
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    restaurant_id: int | None = None
    supplier_id: int | None = None
    business_name: str | None = None
    verification_status: str | None = None


def _extract_host(url_value: str) -> str:
    parsed = urlparse(url_value)
    return (parsed.netloc or "").lower()


def verify_csrf(request: Request, config: AppConfig) -> None:
    """Enforce CSRF header and Origin/Referer host check for cookie-authenticated mutations."""
    if request.method.upper() not in MUTATING_METHODS:
        return
    if request.url.path in CSRF_EXEMPT_PATHS:
        return
    if config.cookie_name not in request.cookies:
        return

    header_val = request.headers.get(CSRF_HEADER_NAME, "")
    if header_val != CSRF_HEADER_VALUE:
        raise AppError(
            status_code=403,
            code="CSRF_FAILED",
            message=f"Missing or invalid {CSRF_HEADER_NAME} header.",
        )

    origin = request.headers.get("Origin")
    if origin:
        origin_host = _extract_host(origin)
        request_host = (request.headers.get("Host") or "").lower()
        allowed_hosts = {_extract_host(o) for o in config.allowed_origins}
        if origin_host and origin_host != request_host and origin_host not in allowed_hosts:
            raise AppError(
                status_code=403,
                code="CSRF_ORIGIN_MISMATCH",
                message="Cross-origin mutation rejected.",
            )
    else:
        referer = request.headers.get("Referer")
        if referer:
            ref_host = _extract_host(referer)
            request_host = (request.headers.get("Host") or "").lower()
            allowed_hosts = {_extract_host(o) for o in config.allowed_origins}
            if ref_host and ref_host != request_host and ref_host not in allowed_hosts:
                raise AppError(
                    status_code=403,
                    code="CSRF_ORIGIN_MISMATCH",
                    message="Cross-origin mutation rejected.",
                )


def _load_user_from_token(conn: sqlite3.Connection, raw_token: str) -> AuthUser | None:
    token_hash = hash_session_token(raw_token)
    now = utc_now_iso()
    row = conn.execute(
        """
        SELECT
            s.id AS session_id,
            s.expires_at,
            u.id,
            u.email,
            u.full_name,
            u.role,
            u.is_active,
            r.id AS restaurant_id,
            r.business_name AS restaurant_name,
            r.verification_status AS restaurant_verification,
            sup.id AS supplier_id,
            sup.business_name AS supplier_name,
            sup.verification_status AS supplier_verification
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        LEFT JOIN restaurants r ON r.user_id = u.id
        LEFT JOIN suppliers sup ON sup.user_id = u.id
        WHERE s.token_hash = ?;
        """,
        (token_hash,),
    ).fetchone()
    if not row:
        return None
    if row["expires_at"] <= now or not row["is_active"]:
        return None

    business_name = None
    verification_status = None
    if row["role"] == "restaurant":
        business_name = row["restaurant_name"]
        verification_status = row["restaurant_verification"]
    elif row["role"] == "supplier":
        business_name = row["supplier_name"]
        verification_status = row["supplier_verification"]

    return AuthUser(
        id=int(row["id"]),
        email=row["email"],
        full_name=row["full_name"],
        role=row["role"],
        is_active=bool(row["is_active"]),
        restaurant_id=int(row["restaurant_id"]) if row["restaurant_id"] is not None else None,
        supplier_id=int(row["supplier_id"]) if row["supplier_id"] is not None else None,
        business_name=business_name,
        verification_status=verification_status,
    )


def get_optional_user(request: Request) -> AuthUser | None:
    config: AppConfig = request.app.state.config
    raw_token = request.cookies.get(config.cookie_name)
    if not raw_token:
        return None
    db: Database = request.app.state.db
    with db.read() as conn:
        return _load_user_from_token(conn, raw_token)


def get_current_user(request: Request) -> AuthUser:
    config: AppConfig = request.app.state.config
    raw_token = request.cookies.get(config.cookie_name)
    if not raw_token:
        raise AppError(401, "UNAUTHENTICATED", "Authentication required.")
    db: Database = request.app.state.db
    with db.read() as conn:
        user = _load_user_from_token(conn, raw_token)
    if not user:
        raise AppError(401, "INVALID_SESSION", "Your session has expired or is invalid.")
    verify_csrf(request, config)
    return user


def require_role(*roles: str) -> Callable[..., AuthUser]:
    allowed = frozenset(roles)

    def _dependency(user: AuthUser = Depends(get_current_user)) -> AuthUser:
        if user.role not in allowed:
            raise AppError(
                403,
                "FORBIDDEN",
                "You do not have permission to perform this action.",
                {"required_roles": sorted(allowed)},
            )
        return user

    return _dependency


def enforce_auth_rate_limit(request: Request, action: str) -> None:
    limiter: SlidingWindowRateLimiter = request.app.state.auth_rate_limiter
    client_host = request.client.host if request.client else "unknown"
    allowed, retry_after = limiter.check(f"{action}:{client_host}")
    if not allowed:
        raise AppError(
            429,
            "RATE_LIMITED",
            "Too many authentication attempts. Please try again shortly.",
            {"retry_after_seconds": retry_after},
        )
