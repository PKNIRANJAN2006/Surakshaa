"""Trusted-contact verification.

A contact only ever receives alerts after they confirm a one-time code sent to
their own phone. That stops the app from being used to text strangers.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Path

from alerts import send_sms, verification_message
from common import db, now_iso, per_user_limit, utcnow
from config import settings
from phones import to_e164
from schemas import VerifyContactRequest
from security import get_current_user, limiter, raise_too_many

log = logging.getLogger("suraksha.security")
router = APIRouter()

CODE_TTL_MINUTES = 10
MAX_CODE_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
ID_PATTERN = r"^[A-Za-z0-9_\-]{1,64}$"


def _code_hash(user_id: str, contact_id: str, e164: str, code: str) -> str:
    return hmac.new(
        settings.secret_key.encode(), f"verify:{user_id}:{contact_id}:{e164}:{code}".encode(), hashlib.sha256
    ).hexdigest()


@router.post("/api/contacts/{contact_id}/verification")
def send_verification(
    contact_id: str = Path(pattern=ID_PATTERN),
    current_user: dict = Depends(get_current_user),
):
    user_id = current_user["id"]
    per_user_limit("verify-send", user_id, 5, 3600)

    with db() as conn:
        contact = conn.execute(
            "SELECT * FROM trusted_contacts WHERE user_id = ? AND id = ?", (user_id, contact_id)
        ).fetchone()
        if contact is None:
            raise HTTPException(status_code=404, detail="Contact not found. Save your contacts first.")

        e164 = to_e164(contact["phone"])
        if e164 is None:
            raise HTTPException(status_code=422, detail="This phone number is not valid.")
        if contact["verified"] and contact["phone_e164"] == e164:
            return {"status": "already_verified"}

        existing = conn.execute(
            "SELECT created_at FROM contact_verifications WHERE user_id = ? AND contact_id = ?",
            (user_id, contact_id),
        ).fetchone()
        if existing:
            age = (utcnow() - datetime.fromisoformat(existing["created_at"])).total_seconds()
            if age < RESEND_COOLDOWN_SECONDS:
                raise_too_many(int(RESEND_COOLDOWN_SECONDS - age) + 1)

        # Limit per destination number across ALL users, so nobody can use us to spam one phone.
        retry = limiter.hit(f"verify-phone:{e164}", 3, 3600)
        if retry:
            raise_too_many(retry)

        code = f"{secrets.randbelow(1_000_000):06d}"
        conn.execute(
            "INSERT OR REPLACE INTO contact_verifications "
            "(user_id, contact_id, phone_e164, code_hash, expires_at, attempts, created_at) "
            "VALUES (?, ?, ?, ?, ?, 0, ?)",
            (
                user_id, contact_id, e164, _code_hash(user_id, contact_id, e164, code),
                (utcnow() + timedelta(minutes=CODE_TTL_MINUTES)).isoformat(), now_iso(),
            ),
        )
        conn.commit()

    result = send_sms(
        user_id, e164, verification_message(current_user["full_name"], code), "verify", contact_id=contact_id
    )
    if not result.ok:
        with db() as conn:
            conn.execute(
                "DELETE FROM contact_verifications WHERE user_id = ? AND contact_id = ?", (user_id, contact_id)
            )
            conn.commit()
        raise HTTPException(
            status_code=502, detail="Could not send the verification code. Check the number and try again."
        )
    return {"status": "sent", "expiresInSeconds": CODE_TTL_MINUTES * 60}


@router.post("/api/contacts/{contact_id}/verification/confirm")
def confirm_verification(
    payload: VerifyContactRequest,
    contact_id: str = Path(pattern=ID_PATTERN),
    current_user: dict = Depends(get_current_user),
):
    user_id = current_user["id"]
    per_user_limit("verify-confirm", user_id, 20, 3600)
    invalid = HTTPException(status_code=400, detail="That code is not valid or has expired.")

    with db() as conn:
        row = conn.execute(
            "SELECT * FROM contact_verifications WHERE user_id = ? AND contact_id = ?", (user_id, contact_id)
        ).fetchone()
        if row is None:
            raise invalid
        if row["expires_at"] <= now_iso():
            conn.execute("DELETE FROM contact_verifications WHERE user_id = ? AND contact_id = ?", (user_id, contact_id))
            conn.commit()
            raise invalid
        if row["attempts"] >= MAX_CODE_ATTEMPTS:
            conn.execute("DELETE FROM contact_verifications WHERE user_id = ? AND contact_id = ?", (user_id, contact_id))
            conn.commit()
            raise HTTPException(status_code=429, detail="Too many wrong codes. Please request a new code.")

        contact = conn.execute(
            "SELECT phone FROM trusted_contacts WHERE user_id = ? AND id = ?", (user_id, contact_id)
        ).fetchone()
        if contact is None or to_e164(contact["phone"]) != row["phone_e164"]:
            # The number was edited after the code was sent; the code no longer applies.
            conn.execute("DELETE FROM contact_verifications WHERE user_id = ? AND contact_id = ?", (user_id, contact_id))
            conn.commit()
            raise invalid

        expected = _code_hash(user_id, contact_id, row["phone_e164"], payload.code)
        if not hmac.compare_digest(expected, row["code_hash"]):
            conn.execute(
                "UPDATE contact_verifications SET attempts = attempts + 1 WHERE user_id = ? AND contact_id = ?",
                (user_id, contact_id),
            )
            conn.commit()
            log.warning("wrong verification code user=%s contact=%s", user_id, contact_id)
            raise invalid

        conn.execute(
            "UPDATE trusted_contacts SET verified = 1, verified_at = ?, phone_e164 = ? WHERE user_id = ? AND id = ?",
            (now_iso(), row["phone_e164"], user_id, contact_id),
        )
        conn.execute("DELETE FROM contact_verifications WHERE user_id = ? AND contact_id = ?", (user_id, contact_id))
        conn.commit()

    log.info("contact verified user=%s contact=%s", user_id, contact_id)
    return {"verified": True}
