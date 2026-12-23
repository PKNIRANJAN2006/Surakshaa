"""Live tracking: location updates, the public tracking link, and SOS."""
from __future__ import annotations

import json
import logging
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path

from alerts import (
    EMERGENCY_NUMBER,
    active_share_token,
    create_share,
    hash_token,
    notify_journey_event,
    tracking_url,
    _token_for,
)
from common import db, now_iso, per_user_limit, utcnow
from config import settings
from geo import distance_to_polyline_m
from schemas import MODE_LABELS, LocationUpdate, SosRequest
from security import get_current_user, limiter, rate_limit, raise_too_many
from sms import sms_safe_text

log = logging.getLogger("suraksha.live")
router = APIRouter()

JOURNEY_ID = r"^[A-Za-z0-9_\-]{1,64}$"
TOKEN_PATTERN = r"^[A-Za-z0-9_\-]{20,100}$"
MAX_TRAIL_POINTS = 1000
OFF_ROUTE_UPDATES_NEEDED = 3     # consecutive bad readings before we call it a deviation
DEVIATION_ALERT_GAP_MINUTES = 10  # at most one deviation SMS per this period


def _own_journey(conn, journey_id: str, user_id: str):
    row = conn.execute("SELECT * FROM journeys WHERE id = ? AND user_id = ?", (journey_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Journey not found")
    return row


def ensure_share(conn, journey_id: str, user_id: str) -> str:
    """Return a working tracking token, creating or renewing the link if needed."""
    token = active_share_token(conn, journey_id)
    if token:
        return token
    existing = conn.execute("SELECT 1 FROM journey_shares WHERE journey_id = ?", (journey_id,)).fetchone()
    if existing is None:
        return create_share(conn, journey_id, user_id)
    # Renew: a new nonce gives a new token, so any previously stopped link stays dead.
    nonce = secrets.token_hex(16)
    token = _token_for(journey_id, nonce)
    expires = utcnow() + timedelta(hours=settings.share_link_max_hours)
    conn.execute(
        "UPDATE journey_shares SET token_hash = ?, nonce = ?, expires_at = ?, revoked_at = NULL WHERE journey_id = ?",
        (hash_token(token), nonce, expires.isoformat(), journey_id),
    )
    return token


# ---------------------------------------------------------------------------
# Location updates (the traveller's phone)
# ---------------------------------------------------------------------------
@router.post("/api/journeys/{journey_id}/location")
def update_location(
    payload: LocationUpdate,
    background: BackgroundTasks,
    journey_id: str = Path(pattern=JOURNEY_ID),
    current_user: dict = Depends(get_current_user),
):
    user_id = current_user["id"]
    retry = limiter.hit(f"loc:{journey_id}", 30, 60)
    if retry:
        raise_too_many(retry)

    now = now_iso()
    threshold = settings.deviation_threshold_m
    alert = False
    distance = None
    off_route = False

    with db() as conn:
        journey = _own_journey(conn, journey_id, user_id)
        if journey["status"] != "In Progress":
            raise HTTPException(status_code=409, detail="This journey has already ended.")

        conn.execute(
            "INSERT INTO journey_locations (journey_id, lat, lon, accuracy_m, speed_mps, recorded_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (journey_id, payload.lat, payload.lon, payload.accuracy, payload.speed, now),
        )
        conn.execute(
            "DELETE FROM journey_locations WHERE journey_id = ? AND id <= "
            "(SELECT MAX(id) FROM journey_locations WHERE journey_id = ?) - ?",
            (journey_id, journey_id, MAX_TRAIL_POINTS),
        )

        count = journey["off_route_count"]
        last_alert = journey["last_deviation_alert_at"]
        if journey["route_json"]:
            distance = distance_to_polyline_m((payload.lat, payload.lon), json.loads(journey["route_json"]))
            # A vague GPS fix (big accuracy radius) must not trigger or clear an alert.
            reliable = payload.accuracy is None or payload.accuracy <= max(50, threshold / 2)
            if distance is not None and reliable:
                count = count + 1 if distance > threshold else 0
            off_route = count >= OFF_ROUTE_UPDATES_NEEDED
            quiet_for = None if not last_alert else utcnow() - datetime.fromisoformat(last_alert)
            if off_route and (quiet_for is None or quiet_for > timedelta(minutes=DEVIATION_ALERT_GAP_MINUTES)):
                alert = True
                last_alert = now

        conn.execute(
            "UPDATE journeys SET last_lat = ?, last_lon = ?, last_accuracy_m = ?, last_location_at = ?, "
            "off_route_count = ?, last_deviation_alert_at = ?, silent_alert_at = NULL WHERE id = ?",
            (payload.lat, payload.lon, payload.accuracy, now, count, last_alert, journey_id),
        )
        conn.commit()

    if alert:
        log.warning("deviation detected journey=%s distance=%sm", journey_id, round(distance or 0))
        background.add_task(notify_journey_event, user_id, journey_id, "deviation", payload.lat, payload.lon)

    return {
        "recorded": True,
        "distanceFromRouteM": None if distance is None else round(distance),
        "offRoute": off_route,
        "deviationAlertSent": alert,
    }


# ---------------------------------------------------------------------------
# Sharing controls (the traveller)
# ---------------------------------------------------------------------------
@router.post("/api/journeys/{journey_id}/share")
def start_sharing(journey_id: str = Path(pattern=JOURNEY_ID), current_user: dict = Depends(get_current_user)):
    user_id = current_user["id"]
    per_user_limit("share", user_id, 20, 3600)
    with db() as conn:
        journey = _own_journey(conn, journey_id, user_id)
        if journey["status"] != "In Progress":
            raise HTTPException(status_code=409, detail="This journey has already ended.")
        token = ensure_share(conn, journey_id, user_id)
        conn.commit()
    return {"sharing": True, "trackingUrl": tracking_url(token)}


@router.delete("/api/journeys/{journey_id}/share")
def stop_sharing(journey_id: str = Path(pattern=JOURNEY_ID), current_user: dict = Depends(get_current_user)):
    with db() as conn:
        _own_journey(conn, journey_id, current_user["id"])
        conn.execute("UPDATE journey_shares SET revoked_at = ? WHERE journey_id = ?", (now_iso(), journey_id))
        conn.commit()
    return {"sharing": False}


# ---------------------------------------------------------------------------
# SOS
# ---------------------------------------------------------------------------
@router.post("/api/journeys/{journey_id}/sos")
def trigger_sos(
    payload: SosRequest,
    background: BackgroundTasks,
    journey_id: str = Path(pattern=JOURNEY_ID),
    current_user: dict = Depends(get_current_user),
):
    """Texts every verified trusted contact. It does NOT contact police or ambulance services."""
    user_id = current_user["id"]
    per_user_limit("sos", user_id, 10, 3600)

    with db() as conn:
        journey = _own_journey(conn, journey_id, user_id)
        if journey["status"] != "In Progress":
            raise HTTPException(
                status_code=409,
                detail=f"This journey has already ended. If you need help, call {EMERGENCY_NUMBER}.",
            )

        lat, lon = payload.lat, payload.lon
        if lat is None:  # fall back to the last position we know
            lat, lon = journey["last_lat"], journey["last_lon"]
        else:
            conn.execute(
                "INSERT INTO journey_locations (journey_id, lat, lon, recorded_at) VALUES (?, ?, ?, ?)",
                (journey_id, lat, lon, now_iso()),
            )
            conn.execute(
                "UPDATE journeys SET last_lat = ?, last_lon = ?, last_location_at = ? WHERE id = ?",
                (lat, lon, now_iso(), journey_id),
            )

        ensure_share(conn, journey_id, user_id)  # so the SMS can carry a live link
        conn.execute("UPDATE journeys SET sos_at = ? WHERE id = ?", (now_iso(), journey_id))
        contacts = conn.execute(
            "SELECT verified FROM trusted_contacts WHERE user_id = ?", (user_id,)
        ).fetchall()
        conn.commit()

    verified = sum(1 for c in contacts if c["verified"])
    log.warning("SOS triggered user=%s journey=%s contacts=%d", user_id, journey_id, verified)
    if verified:
        background.add_task(notify_journey_event, user_id, journey_id, "sos", lat, lon)

    return {
        "alerting": verified,
        "unverifiedContacts": len(contacts) - verified,
        "emergencyNumber": EMERGENCY_NUMBER,
        "notice": (
            f"Your trusted contacts are being texted. This does not contact the police or an ambulance: "
            f"call {EMERGENCY_NUMBER} if you are in danger."
        ),
    }


@router.get("/api/journeys/{journey_id}/alerts")
def journey_alerts(journey_id: str = Path(pattern=JOURNEY_ID), current_user: dict = Depends(get_current_user)):
    """What was texted for this journey and whether it went through (message text is never stored)."""
    with db() as conn:
        _own_journey(conn, journey_id, current_user["id"])
        rows = conn.execute(
            "SELECT s.kind, s.status, s.created_at, c.name AS contact_name FROM sms_log s "
            "LEFT JOIN trusted_contacts c ON c.user_id = s.user_id AND c.id = s.contact_id "
            "WHERE s.journey_id = ? AND s.user_id = ? ORDER BY s.created_at DESC LIMIT 50",
            (journey_id, current_user["id"]),
        ).fetchall()
    return {
        "alerts": [
            {"kind": r["kind"], "status": r["status"], "contact": r["contact_name"], "at": r["created_at"]}
            for r in rows
        ]
    }


# ---------------------------------------------------------------------------
# Public tracking link (what a trusted contact opens)
# ---------------------------------------------------------------------------
@router.get("/api/track/{token}", dependencies=[Depends(rate_limit("track", 60, 60))])
def track_journey(token: str = Path(pattern=TOKEN_PATTERN)):
    not_found = HTTPException(status_code=404, detail="This tracking link is not valid or has expired.")
    with db() as conn:
        share = conn.execute("SELECT * FROM journey_shares WHERE token_hash = ?", (hash_token(token),)).fetchone()
        if share is None or share["revoked_at"] or share["expires_at"] <= now_iso():
            raise not_found

        journey = conn.execute("SELECT * FROM journeys WHERE id = ?", (share["journey_id"],)).fetchone()
        user = conn.execute("SELECT full_name FROM users WHERE id = ?", (share["user_id"],)).fetchone()
        if journey is None or user is None:
            raise not_found

        profile = conn.execute("SELECT profile_json FROM user_profile WHERE id = ?", (share["user_id"],)).fetchone()
        masked = bool(profile and json.loads(profile["profile_json"]).get("privacyPreferences", {}).get("maskHomeAddressInLinks"))

        trail = []
        if not masked:
            rows = conn.execute(
                "SELECT lat, lon FROM journey_locations WHERE journey_id = ? ORDER BY id DESC LIMIT 40",
                (journey["id"],),
            ).fetchall()
            trail = [[r["lat"], r["lon"]] for r in reversed(rows)]

    in_progress = journey["status"] == "In Progress"
    last = None
    if journey["last_lat"] is not None:
        last = {
            "lat": journey["last_lat"],
            "lon": journey["last_lon"],
            "accuracyM": journey["last_accuracy_m"],
            "recordedAt": journey["last_location_at"],
        }
    # With "mask home address" on, the contact only sees the current dot: no planned
    # route, no trail and no destination name, any of which would reveal where the trip began.
    return {
        "traveller": sms_safe_text(user["full_name"].split()[0] if user["full_name"].split() else "Traveller", 30),
        "status": journey["status"],
        "ended": not in_progress,
        "mode": journey["mode"],
        "modeLabel": MODE_LABELS.get(journey["mode"], ""),
        "destination": None if masked else journey["destination"],
        "startedAt": journey["started_at"],
        "completedAt": journey["completed_at"],
        "lastLocation": last,
        "route": None if masked or not journey["route_json"] else json.loads(journey["route_json"]),
        "trail": trail,
        "sosActive": bool(journey["sos_at"]) and in_progress,
        "emergencyNumber": EMERGENCY_NUMBER,
        "updatedAt": now_iso(),
    }


# ---------------------------------------------------------------------------
# "Gone quiet" watchdog
# ---------------------------------------------------------------------------
SILENT_AFTER_MINUTES = 10
WATCHDOG_INTERVAL_SECONDS = 60


def check_silent_journeys() -> int:
    """Text contacts once if a journey in progress has sent no location for a while.

    A web page cannot always keep tracking in the background (phone locked, tab closed,
    no signal), so contacts are told instead of being left to assume all is well.
    Returns how many journeys were flagged.
    """
    cutoff = (utcnow() - timedelta(minutes=SILENT_AFTER_MINUTES)).isoformat()
    # Only journeys that actually started sharing a position, and are not also a fresh start.
    with db() as conn:
        rows = conn.execute(
            "SELECT id, user_id, last_lat, last_lon FROM journeys "
            "WHERE status = 'In Progress' AND silent_alert_at IS NULL AND last_location_at IS NOT NULL "
            "AND last_location_at < ? AND started_at < ?",
            (cutoff, cutoff),
        ).fetchall()
        for r in rows:
            conn.execute("UPDATE journeys SET silent_alert_at = ? WHERE id = ?", (now_iso(), r["id"]))
        conn.commit()
    for r in rows:
        log.warning("journey went silent journey=%s", r["id"])
        notify_journey_event(r["user_id"], r["id"], "silent", r["last_lat"], r["last_lon"])
    return len(rows)


async def watchdog_loop() -> None:
    import asyncio

    while True:
        await asyncio.sleep(WATCHDOG_INTERVAL_SECONDS)
        try:
            await asyncio.to_thread(check_silent_journeys)
        except Exception:
            log.exception("watchdog run failed")
