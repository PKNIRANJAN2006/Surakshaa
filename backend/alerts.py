"""Tracking links and SMS alerts to trusted contacts.

Rules that keep this from being abused:
* only contacts who confirmed a one-time code ("verified") are ever texted;
* every message is logged (without its text) and counted against a daily cap;
* text typed by users (names, destinations) is stripped of links before it is
  placed in a message sent from our number.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import uuid
from datetime import timedelta

from common import db, mask_phone, now_iso, utcnow
from config import settings
from sms import SmsResult, get_provider, sms_safe_text

log = logging.getLogger("suraksha.alerts")

EMERGENCY_NUMBER = "112"  # India's single emergency number


# ---------------------------------------------------------------------------
# Tracking links
# ---------------------------------------------------------------------------
def _token_for(journey_id: str, nonce: str) -> str:
    digest = hmac.new(
        settings.secret_key.encode(), f"share:{journey_id}:{nonce}".encode(), hashlib.sha256
    ).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def tracking_url(token: str) -> str:
    return f"{settings.frontend_base_url}/track/{token}"


def create_share(conn, journey_id: str, user_id: str) -> str:
    """Create the private tracking link for a journey and return its token."""
    nonce = secrets.token_hex(16)
    token = _token_for(journey_id, nonce)
    expires = utcnow() + timedelta(hours=settings.share_link_max_hours)
    conn.execute(
        "INSERT INTO journey_shares (token_hash, journey_id, user_id, nonce, expires_at, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (hash_token(token), journey_id, user_id, nonce, expires.isoformat(), now_iso()),
    )
    return token


def active_share_token(conn, journey_id: str) -> str | None:
    """Rebuild the token for the owner's own view. None if sharing was stopped or expired."""
    row = conn.execute(
        "SELECT nonce, expires_at, revoked_at FROM journey_shares WHERE journey_id = ?", (journey_id,)
    ).fetchone()
    if row is None or row["revoked_at"] or row["expires_at"] <= now_iso():
        return None
    return _token_for(journey_id, row["nonce"])


def end_sharing_soon(conn, journey_id: str, grace_minutes: int = 30) -> None:
    """After arrival contacts can still see 'arrived' for a little while, then the link dies."""
    soon = (utcnow() + timedelta(minutes=grace_minutes)).isoformat()
    conn.execute(
        "UPDATE journey_shares SET expires_at = ? WHERE journey_id = ? AND expires_at > ?",
        (soon, journey_id, soon),
    )


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------
def _sent_last_day(conn, user_id: str) -> int:
    since = (utcnow() - timedelta(days=1)).isoformat()
    return conn.execute(
        "SELECT COUNT(*) FROM sms_log WHERE user_id = ? AND created_at > ? AND status IN ('sent', 'failed')",
        (user_id, since),
    ).fetchone()[0]


def _log_sms(conn, user_id, journey_id, contact_id, kind, status, provider_id=None, error=None) -> None:
    conn.execute(
        "INSERT INTO sms_log (id, user_id, journey_id, contact_id, kind, status, provider_id, error, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), user_id, journey_id, contact_id, kind, status, provider_id, error, now_iso()),
    )


def send_sms(
    user_id: str,
    to_e164: str,
    body: str,
    kind: str,
    contact_id: str | None = None,
    journey_id: str | None = None,
    respect_cap: bool = True,
) -> SmsResult:
    """Send one SMS, enforcing the per-user daily cap and recording the attempt."""
    with db() as conn:
        if respect_cap and _sent_last_day(conn, user_id) >= settings.sms_daily_limit_per_user:
            _log_sms(conn, user_id, journey_id, contact_id, kind, "skipped_cap")
            conn.commit()
            log.warning("SMS daily cap reached user=%s kind=%s", user_id, kind)
            return SmsResult(ok=False, error="daily SMS limit reached")

    result = get_provider().send(to_e164, body)

    with db() as conn:
        _log_sms(
            conn, user_id, journey_id, contact_id, kind,
            "sent" if result.ok else "failed", result.provider_id, result.error,
        )
        conn.commit()
    log.info("SMS %s kind=%s user=%s to=%s", "sent" if result.ok else "FAILED", kind, user_id, mask_phone(to_e164))
    return result


# ---------------------------------------------------------------------------
# Message text
# ---------------------------------------------------------------------------
def _first_name(full_name: str) -> str:
    return sms_safe_text(full_name.split()[0] if full_name.split() else "Someone", 30) or "Someone"


def verification_message(user_name: str, code: str) -> str:
    name = _first_name(user_name)
    return (
        f"SurakshaRoute: {name} wants to add you as a trusted contact. "
        f"Your code is {code}. Only share it if you know {name}. Reply STOP to opt out."
    )


def _build_message(kind: str, name: str, destination: str, mode_label: str, url: str | None,
                   lat: float | None, lon: float | None) -> str:
    to = f" to {destination}" if destination else ""
    at = f" at {destination}" if destination else ""
    link = f" Follow live: {url}" if url else ""
    if kind == "start":
        return f"SurakshaRoute: {name} started a {mode_label.lower()} journey{to}.{link}"
    if kind == "deviation":
        return (
            f"SurakshaRoute ALERT: {name} appears to be off the planned route{to}. "
            f"Please check on them.{link}"
        )
    if kind == "silent":
        where = ""
        if lat is not None and lon is not None:
            where = f" Last known location: https://www.openstreetmap.org/?mlat={lat:.5f}&mlon={lon:.5f}#map=17/{lat:.5f}/{lon:.5f}."
        return (
            f"SurakshaRoute: no location update from {name}{to} for several minutes. Their phone may be off, "
            f"out of signal or the app was closed. Please try calling them.{where}{link}"
        )
    if kind == "arrival":
        return f"SurakshaRoute: {name} has arrived{at} safely."
    if kind == "sos":
        where = ""
        if lat is not None and lon is not None:
            where = f" Last location: https://www.openstreetmap.org/?mlat={lat:.5f}&mlon={lon:.5f}#map=17/{lat:.5f}/{lon:.5f}."
        return (
            f"SurakshaRoute SOS: {name} pressed the emergency button. Try calling them now."
            f"{where}{link} If you cannot reach them, call {EMERGENCY_NUMBER}."
        )
    raise ValueError(f"unknown alert kind {kind}")


# ---------------------------------------------------------------------------
# Journey events
# ---------------------------------------------------------------------------
def notify_journey_event(user_id: str, journey_id: str, kind: str,
                         lat: float | None = None, lon: float | None = None) -> dict:
    """Text the right trusted contacts about a journey event.

    Safe to run in a background task: it never raises.
    Returns counts: sent, failed, skipped (cap/duplicate) and unverified contacts.
    """
    summary = {"sent": 0, "failed": 0, "skipped": 0, "unverified": 0}
    try:
        with db() as conn:
            user = conn.execute("SELECT full_name FROM users WHERE id = ?", (user_id,)).fetchone()
            journey = conn.execute(
                "SELECT destination, mode FROM journeys WHERE id = ? AND user_id = ?", (journey_id, user_id)
            ).fetchone()
            if user is None or journey is None:
                return summary

            profile_row = conn.execute("SELECT profile_json FROM user_profile WHERE id = ?", (user_id,)).fetchone()
            mask_destination = False
            if profile_row:
                prefs = json.loads(profile_row["profile_json"]).get("privacyPreferences", {})
                mask_destination = bool(prefs.get("maskHomeAddressInLinks"))

            contacts = conn.execute(
                "SELECT * FROM trusted_contacts WHERE user_id = ? ORDER BY "
                "CASE emergency_priority WHEN 'Primary' THEN 0 ELSE 1 END, rowid",
                (user_id,),
            ).fetchall()
            token = active_share_token(conn, journey_id)

            already = {
                r["contact_id"]
                for r in conn.execute(
                    "SELECT contact_id FROM sms_log WHERE journey_id = ? AND kind = ? AND status = 'sent'",
                    (journey_id, kind),
                )
            }
            told_start = {
                r["contact_id"]
                for r in conn.execute(
                    "SELECT contact_id FROM sms_log WHERE journey_id = ? AND kind = 'start' AND status = 'sent'",
                    (journey_id,),
                )
            }

        from schemas import MODE_LABELS  # local import avoids a circular import at start-up

        name = _first_name(user["full_name"])
        destination = "" if mask_destination else sms_safe_text(journey["destination"], 60)
        mode_label = MODE_LABELS.get(journey["mode"], "")
        url = tracking_url(token) if token else None
        body = _build_message(kind, name, destination, mode_label, url, lat, lon)

        for contact in contacts:
            if not contact["verified"] or not contact["phone_e164"]:
                summary["unverified"] += 1
                continue
            if kind == "start" and not contact["notify_on_start"]:
                continue
            if kind in ("deviation", "silent") and not contact["notify_on_deviation"]:
                continue
            if kind == "arrival" and contact["id"] not in told_start:
                continue
            if kind in ("start", "arrival") and contact["id"] in already:
                summary["skipped"] += 1
                continue

            result = send_sms(
                user_id, contact["phone_e164"], body, kind,
                contact_id=contact["id"], journey_id=journey_id,
                respect_cap=(kind != "sos"),  # an emergency must never be blocked by a quota
            )
            if result.ok:
                summary["sent"] += 1
            elif result.error == "daily SMS limit reached":
                summary["skipped"] += 1
            else:
                summary["failed"] += 1
    except Exception:  # background task: log and carry on
        log.exception("Failed to send %s alerts for journey %s", kind, journey_id)
    return summary
