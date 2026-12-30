"""SurakshaRoute API.

Run from the ``backend`` folder:

    uvicorn main:app --reload

Required environment: SECRET_KEY (see .env.example).
"""
from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware

import maps
import safety_data
import weather
from concurrent.futures import ThreadPoolExecutor
from alerts import active_share_token, end_sharing_soon, notify_journey_event, tracking_url
from contacts import router as contacts_router
from live import ensure_share, router as live_router, watchdog_loop
from config import settings
from database import create_tables, get_connection
from schemas import (
    MODE_LABELS,
    ChangePasswordRequest,
    DeleteAccountRequest,
    JourneyComplete,
    JourneyReport,
    JourneyStart,
    LoginRequest,
    ProfileUpdate,
    RegisterRequest,
    RouteRequest,
)
from phones import to_e164
from security import (
    DUMMY_HASH,
    client_ip,
    create_access_token,
    get_current_user,
    hash_password,
    limiter,
    password_hash,
    raise_too_many,
    rate_limit,
)

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
log = logging.getLogger("suraksha.api")
security_log = logging.getLogger("suraksha.security")

JOURNEY_ID_PATTERN = r"^[A-Za-z0-9_\-]{1,64}$"


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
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


def user_payload(row) -> dict:
    return {
        "id": row["id"],
        "fullName": row["full_name"],
        "email": row["email"],
        "phone": row["phone"],
    }


def token_response(user_id: str, token_version: int, auth_time: datetime | None = None) -> dict:
    return {
        "access_token": create_access_token(user_id, token_version, auth_time),
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
    }


def journey_to_api(row) -> dict:
    """Database row -> the camelCase shape the React frontend expects."""
    mode = row["mode"]
    return {
        "id": row["id"],
        "source": row["source"],
        "destination": row["destination"],
        "routeId": row["route_id"],
        "routeName": row["route_name"] or "Selected route",
        "mode": mode,
        "modeLabel": MODE_LABELS.get(mode, mode or "Unknown"),
        "status": row["status"],
        "dateTime": row["started_at"],
        "startedAt": row["started_at"],
        "completedAt": row["completed_at"],
        "distanceKm": row["distance_km"],
        "durationMin": row["duration_min"],
        "additionalMinutes": row["additional_minutes"],
        "estimatedSafetyScore": row["estimated_safety_score"],
        "riskLevel": row["risk_level"],
        "trustedNotified": [],
        "notes": "",
        "highlights": [],
    }


def contact_to_api(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "relationship": row["relationship"],
        "phone": row["phone"],
        "email": row["email"] or "",
        "notifyOnStart": bool(row["notify_on_start"]),
        "notifyOnDeviation": bool(row["notify_on_deviation"]),
        "emergencyPriority": row["emergency_priority"],
        "verified": bool(row["verified"]),
    }


def per_user_limit(scope: str, user_id: str, limit: int, window_seconds: int) -> None:
    retry_after = limiter.hit(f"{scope}:{user_id}", limit, window_seconds)
    if retry_after:
        security_log.warning("rate limit hit scope=%s user=%s", scope, user_id)
        raise_too_many(retry_after)


# --------------------------------------------------------------------------
# Middleware
# --------------------------------------------------------------------------
class SecurityHeadersMiddleware:
    """Adds defensive headers to every response."""

    DOC_PATHS = ("/docs", "/redoc", "/openapi.json")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        is_doc = path.startswith(self.DOC_PATHS)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
                headers["Cross-Origin-Resource-Policy"] = "same-site"
                if not is_doc:
                    # This is a JSON API: it never needs to load anything.
                    headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
                if path.startswith("/api/"):
                    # Responses hold personal data; don't let anything cache them.
                    headers["Cache-Control"] = "no-store"
                    headers["Pragma"] = "no-cache"
                if settings.is_production:
                    headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodyTooLarge(HTTPException):
    def __init__(self) -> None:
        super().__init__(status_code=413, detail="Request body too large")


class BodyLimitMiddleware:
    """Rejects request bodies larger than MAX_BODY_BYTES (declared or streamed)."""

    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = dict(scope.get("headers", [])).get(b"content-length")
        if declared is not None:
            try:
                too_large = int(declared) > self.max_bytes
            except ValueError:
                too_large = True
            if too_large:
                response = JSONResponse({"detail": "Request body too large"}, status_code=413)
                await response(scope, receive, send)
                return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise BodyTooLarge()
            return message

        await self.app(scope, limited_receive, send)


# --------------------------------------------------------------------------
# App
# --------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(_: FastAPI):
    create_tables()
    log.info("SurakshaRoute API started (environment=%s)", settings.environment)
    import asyncio

    watchdog = asyncio.create_task(watchdog_loop()) if settings.environment != "test" else None
    try:
        yield
    finally:
        if watchdog:
            watchdog.cancel()


app = FastAPI(
    title="SurakshaRoute API",
    lifespan=lifespan,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
    dependencies=[Depends(rate_limit("global", 300, 60))],
)

# Added first = innermost. Request path: TrustedHost -> SecurityHeaders -> CORS -> BodyLimit -> app.
app.include_router(contacts_router)
app.include_router(live_router)
app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_body_bytes)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    # Local development only: accept the site on any port of localhost or a home-network (private) address, so a busy
    # port 3000 (Vite then uses 3001) does not silently break sign-up. Never enabled in production.
    allow_origin_regex=None if settings.is_production
    else (
        r"^http://(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]"
        r"|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
        r"|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(:\d{1,5})?$"
    ),
    # Auth uses an Authorization header, not cookies, so credentials are not needed.
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)
app.add_middleware(SecurityHeadersMiddleware)
# No path is exempt from the Host check. The platform health probe must send an allowed Host
# header (backend/fly.toml sets one), so ALLOWED_HOSTS has to include the public API hostname.
if settings.allowed_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    """Readable 422s that never echo the submitted values back (they may be passwords)."""
    errors = []
    for err in exc.errors():
        parts = [str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path")]
        message = str(err.get("msg", "Invalid value")).removeprefix("Value error, ")
        errors.append({"field": ".".join(parts), "message": message})
    first = errors[0] if errors else {"field": "", "message": "Invalid request"}
    detail = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
    return JSONResponse(status_code=422, content={"detail": detail, "errors": errors})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# --------------------------------------------------------------------------
# Health
# --------------------------------------------------------------------------
@app.get("/")
def home():
    return {"message": "SurakshaRoute backend is running"}


@app.get("/health")
def health():
    return {"status": "ok"}


# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------
@app.post(
    "/api/auth/register",
    status_code=201,
    dependencies=[Depends(rate_limit("register", 5, 3600))],
)
def register_user(payload: RegisterRequest, request: Request):
    user_id = str(uuid.uuid4())
    hashed_password = hash_password(payload.password)

    with db() as conn:
        try:
            conn.execute(
                """
                INSERT INTO users (id, full_name, email, phone, password_hash, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, payload.fullName, payload.email, payload.phone, hashed_password, now_iso()),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            # The UNIQUE constraint is what really prevents duplicates, even if two
            # sign-ups for the same email arrive at the same moment.
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

    security_log.info("register ok user=%s ip=%s", user_id, client_ip(request))
    return {
        "message": "Registration successful",
        "user": {
            "id": user_id,
            "fullName": payload.fullName,
            "email": payload.email,
            "phone": payload.phone,
        },
    }


@app.post("/api/auth/login", dependencies=[Depends(rate_limit("login", 30, 300))])
def login_user(payload: LoginRequest, request: Request):
    ip = client_ip(request)
    pair_key = f"login-pair:{ip}:{payload.email}"
    retry_after = limiter.hit(pair_key, 10, 900)
    if retry_after:
        security_log.warning("login throttled ip=%s email=%s", ip, mask_email(payload.email))
        raise_too_many(retry_after)

    now = utcnow()
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (payload.email,)).fetchone()

        if user and user["locked_until"]:
            locked_until = datetime.fromisoformat(user["locked_until"])
            if locked_until > now:
                security_log.warning("login blocked (locked) user=%s ip=%s", user["id"], ip)
                raise_too_many(int((locked_until - now).total_seconds()) + 1)

        # Always verify against *something* so unknown emails cost the same time.
        valid, upgraded_hash = password_hash.verify_and_update(
            payload.password, user["password_hash"] if user else DUMMY_HASH
        )

        if not user or not valid:
            if user:
                attempts = user["failed_login_attempts"] + 1
                if attempts >= settings.max_failed_logins:
                    locked_until = now + timedelta(minutes=settings.lockout_minutes)
                    conn.execute(
                        "UPDATE users SET failed_login_attempts = 0, locked_until = ? WHERE id = ?",
                        (locked_until.isoformat(), user["id"]),
                    )
                    security_log.warning(
                        "account locked user=%s ip=%s for %s min", user["id"], ip, settings.lockout_minutes
                    )
                else:
                    conn.execute(
                        "UPDATE users SET failed_login_attempts = ? WHERE id = ?",
                        (attempts, user["id"]),
                    )
                conn.commit()
            security_log.warning("login failed ip=%s email=%s", ip, mask_email(payload.email))
            raise HTTPException(status_code=401, detail="Invalid email or password")

        conn.execute(
            """
            UPDATE users
            SET failed_login_attempts = 0, locked_until = NULL, last_login_at = ?,
                password_hash = COALESCE(?, password_hash)
            WHERE id = ?
            """,
            (now.isoformat(), upgraded_hash, user["id"]),
        )
        conn.commit()

    limiter.reset(pair_key)
    security_log.info("login ok user=%s ip=%s", user["id"], ip)
    return {
        "message": "Login successful",
        **token_response(user["id"], user["token_version"], now),
        "user": user_payload(user),
    }


@app.post("/api/auth/refresh", dependencies=[Depends(rate_limit("refresh", 60, 3600))])
def refresh_token(current_user: dict = Depends(get_current_user)):
    """Swap a still-valid token for a fresh one, up to MAX_SESSION_HOURS after sign-in."""
    claims = current_user["_token_payload"]
    auth_time = datetime.fromtimestamp(claims.get("auth_time", claims["iat"]), tz=timezone.utc)
    if utcnow() - auth_time > timedelta(hours=settings.max_session_hours):
        raise HTTPException(
            status_code=401,
            detail="Session expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return token_response(current_user["id"], current_user["token_version"], auth_time)


@app.post("/api/auth/logout")
def logout(request: Request, current_user: dict = Depends(get_current_user)):
    """Signs the user out everywhere by invalidating every token issued so far."""
    with db() as conn:
        conn.execute("UPDATE users SET token_version = token_version + 1 WHERE id = ?", (current_user["id"],))
        conn.commit()
    security_log.info("logout user=%s ip=%s", current_user["id"], client_ip(request))
    return {"message": "Signed out"}


@app.get("/api/auth/me")
def get_my_account(current_user: dict = Depends(get_current_user)):
    return {
        "message": "Authentication successful",
        "user": {
            "id": current_user["id"],
            "fullName": current_user["full_name"],
            "email": current_user["email"],
            "phone": current_user["phone"],
        },
    }


@app.post("/api/auth/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    user_id = current_user["id"]
    per_user_limit("pw-check", user_id, 5, 900)

    with db() as conn:
        row = conn.execute(
            "SELECT password_hash, token_version FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        valid, _ = password_hash.verify_and_update(payload.currentPassword, row["password_hash"])
        if not valid:
            security_log.warning("change-password wrong current password user=%s", user_id)
            raise HTTPException(status_code=403, detail="Current password is incorrect")

        new_version = row["token_version"] + 1  # signs out every other device
        conn.execute(
            "UPDATE users SET password_hash = ?, token_version = ?, failed_login_attempts = 0, "
            "locked_until = NULL WHERE id = ?",
            (hash_password(payload.newPassword), new_version, user_id),
        )
        conn.commit()

    security_log.info("password changed user=%s ip=%s", user_id, client_ip(request))
    claims = current_user["_token_payload"]
    auth_time = datetime.fromtimestamp(claims.get("auth_time", claims["iat"]), tz=timezone.utc)
    return {"message": "Password changed", **token_response(user_id, new_version, auth_time)}


# --------------------------------------------------------------------------
# Routes (OpenRouteService when configured, clearly-labelled demo otherwise)
# --------------------------------------------------------------------------
def _demo_routes(request: RouteRequest) -> dict:
    # DEMO COORDINATES ONLY. These are not real routes or geocoded locations.
    source_coords = [12.9716, 77.5946]
    destination_coords = [12.9352, 77.6245]
    mode = request.transport
    return {
        "source": {"label": request.source, "area": "Demo location", "coords": source_coords},
        "destination": {"label": request.destination, "area": "Demo location", "coords": destination_coords},
        "transport": mode,
        "mode": mode,
        "modeLabel": MODE_LABELS[mode],
        "isDemo": True,
        "routes": [
            {
                "id": "route-fastest", "name": "Fastest Route", "type": "fastest", "mode": mode,
                "modeLabel": MODE_LABELS[mode],
                "waypoints": [source_coords, [12.9600, 77.6050], destination_coords],
                "distanceKm": 4.5, "durationMin": 18, "estimatedSafetyScore": 65,
                "isRecommended": False, "riskLevel": "Elevated", "additionalMinutes": 0,
                "scoreBasis": "demo",
                "advantages": ["Shorter estimated travel time"],
                "cautionNotes": ["Demo data: this is not a real route. Add an OpenRouteService key to get real routes."],
            },
            {
                "id": "route-safest", "name": "Safety Prioritized Route", "type": "safest", "mode": mode,
                "modeLabel": MODE_LABELS[mode],
                "waypoints": [source_coords, [12.9580, 77.5900], [12.9460, 77.6100], destination_coords],
                "distanceKm": 5.0, "durationMin": 22, "estimatedSafetyScore": 85,
                "isRecommended": True, "riskLevel": "Moderate", "additionalMinutes": 4,
                "scoreBasis": "demo",
                "advantages": ["Higher sample safety score"],
                "cautionNotes": ["Demo data: this is not a real route."],
            },
        ],
    }


@app.post("/api/routes/search")
def search_routes(request: RouteRequest, current_user: dict = Depends(get_current_user)):
    if not maps.maps_enabled():
        return _demo_routes(request)

    per_user_limit("route-search", current_user["id"], 20, 60)
    mode = request.transport
    client = maps.get_client()
    try:
        # A typed name is looked up near the other end of the trip when that end is known.
        # A typed name is matched on its own. It is not biased towards the other end of the trip: that
        # pulled names to the wrong place on longer trips (a start in one city, an end in another).
        start = client.resolve(request.source, request.sourceCoords)
        end = client.resolve(request.destination, request.destinationCoords)
        options = client.route_options(mode, start, end)
    except maps.MapsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    night = safety_data.is_dark(request.travelDateTime, start.lat, start.lon)
    depart = safety_data.parse_local_time(request.travelDateTime)
    # Which stretches of each route fall after dark, at the time you would actually be there.
    profiles = [safety_data.darkness_profile(o["points"], request.travelDateTime, o["duration_s"]) for o in options]

    def look_up(i: int):
        """Map data and weather for route i. Each part fails on its own without failing the search."""
        o = options[i]
        ctx = safety_data.get_client().route_context(o["points"]) if settings.safety_data_enabled else None
        wx = None
        if settings.weather_enabled:
            wx = weather.assess(weather.get_client().along_route(o["points"], depart, o["duration_s"]), mode)
        return ctx, wx

    # One lookup per candidate route, in parallel, so it adds one wait and not one per route.
    with ThreadPoolExecutor(max_workers=4) as pool:
        looked = list(pool.map(look_up, range(len(options))))
    contexts = [c for c, _ in looked] if settings.safety_data_enabled else None
    weathers = [w for _, w in looked] if settings.weather_enabled else None
    routes = maps.build_route_response(options, mode, MODE_LABELS[mode], night, contexts,
                                       dark_profiles=profiles, weather=weathers, depart_utc=depart)
    return {
        "source": {"label": request.source, "area": start.label, "coords": [start.lat, start.lon], "matched": start.matched},
        "destination": {"label": request.destination, "area": end.label, "coords": [end.lat, end.lon], "matched": end.matched},
        "transport": mode,
        "mode": mode,
        "modeLabel": MODE_LABELS[mode],
        "isDemo": False,
        "routes": routes,
    }


@app.get("/api/places/search")
def search_places(
    q: str = Query(min_length=2, max_length=100),
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lon: Optional[float] = Query(default=None, ge=-180, le=180),
    current_user: dict = Depends(get_current_user),
):
    """Place suggestions for the source/destination boxes, nearest to (lat, lon) when given."""
    if not maps.maps_enabled():
        return {"places": [], "enabled": False}
    per_user_limit("place-search", current_user["id"], 40, 60)
    near = (lat, lon) if lat is not None and lon is not None else None
    try:
        places = maps.get_client().search_places(q.strip(), size=5, near=near)
    except maps.MapsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return {"places": [p.as_dict() for p in places], "enabled": True}


# --------------------------------------------------------------------------
# Journeys
# --------------------------------------------------------------------------
@app.post("/api/journeys/start", status_code=201)
def start_journey(payload: JourneyStart, background: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    user_id = current_user["id"]
    per_user_limit("journey-start", user_id, 30, 3600)

    journey_id = str(uuid.uuid4())
    with db() as conn:
        conn.execute(
            """
            INSERT INTO journeys
              (id, user_id, source, destination, route_id, route_name, mode,
               distance_km, duration_min, additional_minutes, estimated_safety_score,
               risk_level, status, started_at, route_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                journey_id,
                user_id,
                payload.source,
                payload.destination,
                payload.routeId,
                payload.routeName,
                payload.mode,
                payload.distanceKm,
                payload.durationMin,
                payload.additionalMinutes,
                payload.estimatedSafetyScore,
                payload.riskLevel,
                "In Progress",
                now_iso(),
                json.dumps(payload.waypoints) if payload.waypoints else None,
            ),
        )
        token = ensure_share(conn, journey_id, user_id)
        conn.commit()
        row = conn.execute("SELECT * FROM journeys WHERE id = ?", (journey_id,)).fetchone()
        contacts = conn.execute(
            "SELECT verified FROM trusted_contacts WHERE user_id = ?", (user_id,)
        ).fetchall()

    if payload.notifyContacts:
        background.add_task(notify_journey_event, user_id, journey_id, "start")

    data = journey_to_api(row)
    data["trackingUrl"] = tracking_url(token)
    return {
        "journey": data,
        "isDemo": False,
        "contactsVerified": sum(1 for c in contacts if c["verified"]),
        "contactsUnverified": sum(1 for c in contacts if not c["verified"]),
    }


@app.post("/api/journeys/complete")
def complete_journey(payload: JourneyComplete, background: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    with db() as conn:
        # Scoped to the signed-in user, so nobody can complete someone else's journey.
        cursor = conn.execute(
            "UPDATE journeys SET status = 'Completed', completed_at = ? "
            "WHERE id = ? AND user_id = ? AND status = 'In Progress'",
            (now_iso(), payload.id, current_user["id"]),
        )
        if cursor.rowcount == 0:
            exists = conn.execute(
                "SELECT 1 FROM journeys WHERE id = ? AND user_id = ?", (payload.id, current_user["id"])
            ).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Journey not found")
            # Already completed: idempotent, no second arrival SMS.
            row = conn.execute("SELECT * FROM journeys WHERE id = ?", (payload.id,)).fetchone()
            return {"journey": journey_to_api(row), "isDemo": False}
        end_sharing_soon(conn, payload.id)
        conn.commit()
        row = conn.execute("SELECT * FROM journeys WHERE id = ?", (payload.id,)).fetchone()

    background.add_task(notify_journey_event, current_user["id"], payload.id, "arrival")
    return {"journey": journey_to_api(row), "isDemo": False}


ACTIVE_JOURNEY_MAX_AGE_HOURS = 24   # a journey left "In Progress" for longer is treated as abandoned


@app.get("/api/journeys/active")
def get_active_journey(current_user: dict = Depends(get_current_user)):
    """The signed-in user's journey that is still running, so a refreshed page can pick it up again.

    Returns {"journey": null} when nothing is running. The route's waypoints are included so the
    live page can draw the route again.
    """
    since = (utcnow() - timedelta(hours=ACTIVE_JOURNEY_MAX_AGE_HOURS)).isoformat()
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM journeys WHERE user_id = ? AND status = 'In Progress' AND started_at >= ? "
            "ORDER BY started_at DESC LIMIT 1",
            (current_user["id"], since),
        ).fetchone()
        if row is None:
            return {"journey": None}
        token = active_share_token(conn, row["id"])
    data = journey_to_api(row)
    try:
        data["waypoints"] = json.loads(row["route_json"]) if row["route_json"] else []
    except ValueError:
        data["waypoints"] = []
    data["trackingUrl"] = tracking_url(token) if token else None
    return {"journey": data}


@app.get("/api/journeys")
def get_journeys(
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0, le=100000),
    current_user: dict = Depends(get_current_user),
):
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM journeys WHERE user_id = ? ORDER BY started_at DESC LIMIT ? OFFSET ?",
            (current_user["id"], limit, offset),
        ).fetchall()
    journeys = [journey_to_api(r) for r in rows]
    return {"journeys": journeys, "count": len(journeys)}


@app.get("/api/journeys/{journey_id}")
def get_journey(
    journey_id: str = Path(pattern=JOURNEY_ID_PATTERN),
    current_user: dict = Depends(get_current_user),
):
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM journeys WHERE id = ? AND user_id = ?", (journey_id, current_user["id"])
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Journey not found")
        token = active_share_token(conn, journey_id)
    data = journey_to_api(row)
    data["trackingUrl"] = tracking_url(token) if token and row["status"] == "In Progress" else None
    return {"journey": data}


@app.post("/api/journeys/{journey_id}/report", status_code=201)
def report_journey_issue(
    payload: JourneyReport,
    journey_id: str = Path(pattern=JOURNEY_ID_PATTERN),
    current_user: dict = Depends(get_current_user),
):
    user_id = current_user["id"]
    per_user_limit("journey-report", user_id, 20, 3600)

    report_id = str(uuid.uuid4())
    created_at = now_iso()
    lat, lon = payload.coords if payload.coords else (None, None)

    with db() as conn:
        owns = conn.execute(
            "SELECT 1 FROM journeys WHERE id = ? AND user_id = ?", (journey_id, user_id)
        ).fetchone()
        if owns is None:
            raise HTTPException(status_code=404, detail="Journey not found")
        conn.execute(
            """
            INSERT INTO journey_reports (id, journey_id, user_id, category, note, latitude, longitude, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (report_id, journey_id, user_id, payload.category, payload.note, lat, lon, created_at),
        )
        conn.commit()

    return {
        "reportId": report_id,
        "journeyId": journey_id,
        "receivedAt": created_at,
        "status": "Received",
    }


# --------------------------------------------------------------------------
# Profile & account
# --------------------------------------------------------------------------
@app.get("/api/user/profile")
def get_user_profile(current_user: dict = Depends(get_current_user)):
    user_id = current_user["id"]
    with db() as conn:
        row = conn.execute("SELECT profile_json FROM user_profile WHERE id = ?", (user_id,)).fetchone()
        contacts = conn.execute(
            "SELECT * FROM trusted_contacts WHERE user_id = ? ORDER BY rowid", (user_id,)
        ).fetchall()

    if row:
        profile = json.loads(row["profile_json"])
    else:
        profile = {
            "id": user_id,
            "fullName": current_user["full_name"],
            "email": current_user["email"],
            "phone": current_user["phone"],
            "city": "",
            "emergencyNote": "",
            "preferredMode": "walking",
            "maxAdditionalMinutes": 15,
            "safetyPreferences": {},
            "notificationPreferences": {},
            "privacyPreferences": {},
        }

    return {"profile": profile, "contacts": [contact_to_api(c) for c in contacts], "isDemo": False}


@app.put("/api/user/profile")
def update_user_profile(payload: ProfileUpdate, current_user: dict = Depends(get_current_user)):
    user_id = current_user["id"]

    profile = payload.profile.model_dump()
    profile["id"] = user_id  # never trust an id sent by the client

    with db() as conn:
        try:
            conn.execute(
                "INSERT OR REPLACE INTO user_profile (id, profile_json, updated_at) VALUES (?, ?, ?)",
                (user_id, json.dumps(profile, ensure_ascii=False), now_iso()),
            )
            # Keep verification only for contacts whose number has not changed. The client can
            # never set "verified" itself.
            old = {
                r["id"]: r
                for r in conn.execute("SELECT * FROM trusted_contacts WHERE user_id = ?", (user_id,))
            }
            conn.execute("DELETE FROM trusted_contacts WHERE user_id = ?", (user_id,))
            conn.execute(
                "DELETE FROM contact_verifications WHERE user_id = ? AND contact_id NOT IN (%s)"
                % ",".join("?" * len(payload.contacts)) if payload.contacts else
                "DELETE FROM contact_verifications WHERE user_id = ?",
                (user_id, *[c.id for c in payload.contacts]) if payload.contacts else (user_id,),
            )
            verified_ids = {}
            for c in payload.contacts:
                e164 = to_e164(c.phone, settings.default_country_code)
                prev = old.get(c.id)
                keep = bool(prev and prev["verified"] and prev["phone_e164"] == e164)
                verified_ids[c.id] = keep
                conn.execute(
                    "DELETE FROM contact_verifications WHERE user_id = ? AND contact_id = ? AND phone_e164 != ?",
                    (user_id, c.id, e164),
                )
                conn.execute(
                    """
                    INSERT INTO trusted_contacts
                      (id, user_id, name, relationship, phone, email,
                       notify_on_start, notify_on_deviation, emergency_priority,
                       phone_e164, verified, verified_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        c.id,
                        user_id,
                        c.name,
                        c.relationship,
                        c.phone,
                        str(c.email) if c.email else None,
                        int(c.notifyOnStart),
                        int(c.notifyOnDeviation),
                        c.emergencyPriority,
                        e164,
                        int(keep),
                        (prev["verified_at"] if keep else None),
                    ),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    return {
        "message": "Profile updated successfully",
        "profile": profile,
        "contacts": [
            {**c.model_dump(), "email": str(c.email) if c.email else "", "verified": verified_ids[c.id]}
            for c in payload.contacts
        ],
        "isDemo": False,
    }


@app.delete("/api/user/account")
def delete_account(
    payload: DeleteAccountRequest,
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    """Permanently deletes the account and everything stored for it."""
    user_id = current_user["id"]
    per_user_limit("pw-check", user_id, 5, 900)

    with db() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        valid, _ = password_hash.verify_and_update(payload.password, row["password_hash"])
        if not valid:
            security_log.warning("delete-account wrong password user=%s", user_id)
            raise HTTPException(status_code=403, detail="Password is incorrect")
        # ON DELETE CASCADE removes the profile, contacts, journeys and reports.
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()

    security_log.info("account deleted user=%s ip=%s", user_id, client_ip(request))
    return {"message": "Account deleted"}