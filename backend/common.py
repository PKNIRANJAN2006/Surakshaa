"""Small helpers shared by main.py and the routers."""
from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime, timezone

from database import get_connection
from security import limiter, raise_too_many

security_log = logging.getLogger("suraksha.security")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return utcnow().isoformat()


@contextmanager
def db():
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}"


def mask_phone(phone: str) -> str:
    return f"{phone[:3]}******{phone[-2:]}" if len(phone) > 6 else "***"


def per_user_limit(scope: str, user_id: str, limit: int, window_seconds: int) -> None:
    retry_after = limiter.hit(f"{scope}:{user_id}", limit, window_seconds)
    if retry_after:
        security_log.warning("rate limit hit scope=%s user=%s", scope, user_id)
        raise_too_many(retry_after)
