"""Authentication and abuse-protection helpers.

* Password hashing (Argon2 via pwdlib) and a password-strength policy.
* JWT access tokens that carry issuer, audience, expiry, a unique id and a
  per-user ``token_version`` so every token can be revoked at once.
* ``get_current_user`` FastAPI dependency.
* A small in-memory rate limiter.
"""
from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

from config import settings
from database import get_connection

security_log = logging.getLogger("suraksha.security")

# --------------------------------------------------------------------------
# Passwords
# --------------------------------------------------------------------------
password_hash = PasswordHash.recommended()  # Argon2id

# Verified against when the email is unknown, so "no such user" and "wrong
# password" take the same time and can't be told apart by timing.
DUMMY_HASH = password_hash.hash("suraksha-timing-equaliser-not-a-real-password")

_COMMON_PASSWORDS = {
    "password", "password1", "password123", "passw0rd", "12345678", "123456789",
    "1234567890", "qwerty123", "qwertyuiop", "iloveyou1", "admin123", "welcome1",
    "welcome123", "letmein123", "abc12345", "abcd1234", "11111111", "00000000",
    "suraksha123", "suraksha@123", "demo-pass-123",
}


def validate_password_strength(password: str, email: str | None = None) -> str:
    """Raise ValueError with a user-friendly message if the password is weak."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if len(password) > 128:
        raise ValueError("Password must be at most 128 characters long")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must contain at least one letter and one number")
    if password.lower() in _COMMON_PASSWORDS:
        raise ValueError("That password is too common. Please choose another one")
    if email:
        local_part = email.split("@", 1)[0].lower()
        if len(local_part) >= 4 and local_part in password.lower():
            raise ValueError("Password must not contain your email address")
    return password


def hash_password(password: str) -> str:
    return password_hash.hash(password)


# --------------------------------------------------------------------------
# JWT
# --------------------------------------------------------------------------
def create_access_token(user_id: str, token_version: int, auth_time: datetime | None = None) -> str:
    now = datetime.now(timezone.utc)
    auth_time = auth_time or now
    payload = {
        "sub": user_id,
        "ver": token_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "jti": uuid.uuid4().hex,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        # When the user actually typed their password. Refreshing a token keeps
        # this value, which is how the absolute session limit is enforced.
        "auth_time": int(auth_time.timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        settings.secret_key,
        algorithms=[settings.algorithm],  # never trust the algorithm named in the token
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
        options={"require": ["exp", "iat", "sub", "ver", "aud", "iss"]},
    )


_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str = "Invalid or expired token") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Authentication required")

    try:
        payload = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise _unauthorized()

    user_id = payload.get("sub")
    if not isinstance(user_id, str) or not user_id:
        raise _unauthorized()

    conn = get_connection()
    try:
        user = conn.execute(
            "SELECT id, full_name, email, phone, token_version FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()

    # A missing user and a revoked token (logout / password change) look the same.
    if user is None or user["token_version"] != payload.get("ver"):
        raise _unauthorized()

    current = dict(user)
    current["_token_payload"] = payload
    request.state.user_id = user_id
    return current


# --------------------------------------------------------------------------
# Rate limiting (in memory, per process)
# --------------------------------------------------------------------------
class RateLimiter:
    """Sliding-window limiter. Fine for one process; use Redis if you scale out."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_cleanup = time.monotonic()

    def hit(self, key: str, limit: int, window_seconds: int) -> int:
        """Record a hit. Returns 0 if allowed, otherwise seconds until retry."""
        now = time.monotonic()
        with self._lock:
            self._maybe_cleanup(now, window_seconds)
            hits = self._hits[key]
            while hits and now - hits[0] >= window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return max(1, int(window_seconds - (now - hits[0])) + 1)
            hits.append(now)
            return 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()

    def _maybe_cleanup(self, now: float, window_seconds: int) -> None:
        # Drop empty/stale keys now and then so memory can't grow without bound.
        if now - self._last_cleanup < 300:
            return
        self._last_cleanup = now
        stale = [k for k, v in self._hits.items() if not v or now - v[-1] > max(window_seconds, 3600)]
        for k in stale:
            del self._hits[k]


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    if settings.trust_proxy_headers:
        # Only enable TRUST_PROXY_HEADERS when a proxy you control sits in front
        # of the app. The right-most entry is the one that proxy added itself.
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def raise_too_many(retry_after: int) -> None:
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many requests. Please try again later.",
        headers={"Retry-After": str(retry_after)},
    )


def rate_limit(scope: str, limit: int, window_seconds: int):
    """FastAPI dependency: limit calls to a route per client IP."""

    def dependency(request: Request) -> None:
        retry_after = limiter.hit(f"{scope}:{client_ip(request)}", limit, window_seconds)
        if retry_after:
            security_log.warning("rate limit hit scope=%s ip=%s", scope, client_ip(request))
            raise_too_many(retry_after)

    return dependency
