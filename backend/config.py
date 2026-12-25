"""Application settings.

Everything is read from environment variables. For local development you can
put them in ``backend/.env`` (copy ``backend/.env.example``); real environment
variables always win over the file. Nothing secret should ever be committed.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# SHA-256 of a SECRET_KEY that was once committed to the repository. The app
# refuses to start with it so a leaked key can never be used by accident.
_COMPROMISED_KEY_HASHES = {
    "1966747ab95581a82c1a6d3c0fcdef530637d526d67ace06986360241cfc1eb8",
}
_PLACEHOLDER_KEYS = {"change-me", "changeme", "secret", "your-secret-key", "replace-me"}


def _load_dotenv(path: Path) -> None:
    """Tiny .env loader (KEY=VALUE lines). Existing environment variables win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return [item.strip() for item in raw.split(",") if item.strip()]


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise RuntimeError(f"{name} must be between {minimum} and {maximum}")
    return value


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    environment: str
    secret_key: str
    algorithm: str
    access_token_expire_minutes: int
    max_session_hours: int
    jwt_issuer: str
    jwt_audience: str
    database_path: str
    cors_origins: list[str]
    allowed_hosts: list[str]
    trust_proxy_headers: bool
    max_body_bytes: int
    max_failed_logins: int
    lockout_minutes: int
    # maps (OpenRouteService)
    ors_api_key: str
    ors_base_url: str
    ors_geocode_url: str
    ors_country: str
    # live map-data safety signals (OpenStreetMap via Overpass)
    safety_data_enabled: bool
    overpass_url: str
    weather_enabled: bool
    weather_url: str
    local_utc_offset_minutes: int
    # SMS
    sms_provider: str
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_from_number: str
    twilio_messaging_service_sid: str
    sms_daily_limit_per_user: int
    default_country_code: str
    # tracking
    frontend_base_url: str
    deviation_threshold_m: int
    share_link_max_hours: int

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def docs_enabled(self) -> bool:
        return not self.is_production


def load_settings() -> Settings:
    _load_dotenv(BASE_DIR / ".env")

    # Secure by default: anything that is not explicitly "development" or
    # "test" is treated as production.
    environment = os.getenv("ENVIRONMENT", "production").strip().lower()
    if environment not in {"development", "production", "test"}:
        raise RuntimeError("ENVIRONMENT must be development, production or test")

    secret_key = os.getenv("SECRET_KEY", "")
    if not secret_key:
        raise RuntimeError(
            "SECRET_KEY is missing. Generate one with:\n"
            '  python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )
    if len(secret_key) < 32:
        raise RuntimeError("SECRET_KEY must be at least 32 characters long")
    if secret_key.lower() in _PLACEHOLDER_KEYS:
        raise RuntimeError("SECRET_KEY is still a placeholder value")
    if hashlib.sha256(secret_key.encode()).hexdigest() in _COMPROMISED_KEY_HASHES:
        raise RuntimeError(
            "This SECRET_KEY was exposed in the repository history. "
            "Generate a new one and never commit it."
        )

    dev_like = environment in {"development", "test"}
    default_origins = (
        ["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:3000"]
        if dev_like
        else []
    )
    default_hosts = ["localhost", "127.0.0.1", "testserver"] if dev_like else []

    cors_origins = _env_list("CORS_ORIGINS", default_origins)
    allowed_hosts = _env_list("ALLOWED_HOSTS", default_hosts)

    if "*" in cors_origins:
        raise RuntimeError("CORS_ORIGINS must list explicit origins, not '*'")
    if environment == "production":
        if not cors_origins:
            raise RuntimeError("CORS_ORIGINS must be set in production")
        if not allowed_hosts or "*" in allowed_hosts:
            raise RuntimeError("ALLOWED_HOSTS must list explicit hostnames in production")

    sms_provider = os.getenv("SMS_PROVIDER", "log").strip().lower()
    if sms_provider not in {"log", "twilio"}:
        raise RuntimeError("SMS_PROVIDER must be 'log' or 'twilio'")
    twilio_sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    twilio_token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    twilio_from = os.getenv("TWILIO_FROM_NUMBER", "").strip()
    twilio_service = os.getenv("TWILIO_MESSAGING_SERVICE_SID", "").strip()
    if sms_provider == "twilio" and not (twilio_sid and twilio_token and (twilio_from or twilio_service)):
        raise RuntimeError(
            "SMS_PROVIDER=twilio needs TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and "
            "TWILIO_FROM_NUMBER (or TWILIO_MESSAGING_SERVICE_SID)"
        )
    if environment == "production" and sms_provider == "log":
        # Not fatal (SMS is optional), but alerts would silently go nowhere.
        import logging

        logging.getLogger("suraksha.api").warning(
            "SMS_PROVIDER=log in production: no real SMS will be sent"
        )

    frontend_base_url = os.getenv(
        "FRONTEND_BASE_URL", "http://localhost:3000" if dev_like else ""
    ).strip().rstrip("/")
    if environment == "production" and not frontend_base_url.startswith("https://"):
        raise RuntimeError("FRONTEND_BASE_URL must be an https:// URL in production")

    country_code = os.getenv("DEFAULT_COUNTRY_CODE", "+91").strip()
    if not country_code.startswith("+") or not country_code[1:].isdigit():
        raise RuntimeError("DEFAULT_COUNTRY_CODE must look like +91")

    default_db = str(BASE_DIR / "suraksha.db")

    return Settings(
        environment=environment,
        secret_key=secret_key,
        algorithm="HS256",
        access_token_expire_minutes=_env_int("ACCESS_TOKEN_EXPIRE_MINUTES", 30, 5, 1440),
        max_session_hours=_env_int("MAX_SESSION_HOURS", 12, 1, 168),
        jwt_issuer=os.getenv("JWT_ISSUER", "suraksha-api"),
        jwt_audience=os.getenv("JWT_AUDIENCE", "suraksha-app"),
        database_path=os.getenv("DATABASE_PATH", default_db),
        cors_origins=cors_origins,
        allowed_hosts=allowed_hosts,
        trust_proxy_headers=_env_bool("TRUST_PROXY_HEADERS", False),
        max_body_bytes=_env_int("MAX_BODY_BYTES", 65536, 1024, 5_000_000),
        max_failed_logins=_env_int("MAX_FAILED_LOGINS", 5, 3, 20),
        lockout_minutes=_env_int("LOCKOUT_MINUTES", 15, 1, 1440),
        ors_api_key=os.getenv("ORS_API_KEY", "").strip(),
        ors_base_url=os.getenv("ORS_BASE_URL", "https://api.heigit.org/openrouteservice").strip().rstrip("/"),
        ors_geocode_url=os.getenv("ORS_GEOCODE_URL", "https://api.heigit.org/pelias/v1").strip().rstrip("/"),
        ors_country=os.getenv("ORS_COUNTRY", "IN").strip(),
        safety_data_enabled=os.getenv("SAFETY_DATA_ENABLED", "true").strip().lower() not in ("0", "false", "no"),
        overpass_url=os.getenv("OVERPASS_URL", "https://overpass-api.de/api/interpreter,https://overpass.kumi.systems/api/interpreter").strip(),
        weather_enabled=os.getenv("WEATHER_ENABLED", "true").strip().lower() not in ("0", "false", "no"),
        weather_url=os.getenv("WEATHER_URL", "https://api.open-meteo.com/v1/forecast").strip(),
        local_utc_offset_minutes=_env_int("LOCAL_UTC_OFFSET_MINUTES", 330, -720, 840),
        sms_provider=sms_provider,
        twilio_account_sid=twilio_sid,
        twilio_auth_token=twilio_token,
        twilio_from_number=twilio_from,
        twilio_messaging_service_sid=twilio_service,
        sms_daily_limit_per_user=_env_int("SMS_DAILY_LIMIT_PER_USER", 40, 1, 1000),
        default_country_code=country_code,
        frontend_base_url=frontend_base_url,
        deviation_threshold_m=_env_int("DEVIATION_THRESHOLD_METERS", 200, 50, 5000),
        share_link_max_hours=_env_int("SHARE_LINK_MAX_HOURS", 12, 1, 72),
    )


settings = load_settings()