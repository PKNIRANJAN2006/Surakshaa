"""Request validation models.

Nothing from the client reaches the database without passing through one of
these. Auth models reject unknown fields; the others quietly ignore them, so
extra keys the frontend happens to send can never be stored.
"""
from __future__ import annotations

import re
from typing import Annotated, Literal, Optional

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from phones import to_e164
from security import validate_password_strength

TransportMode = Literal["walking", "cab", "scooter", "cycling", "transit"]
MODE_LABELS = {
    "walking": "Walking",
    "cab": "Cab / Taxi",
    "scooter": "Bike / Scooter",
    "cycling": "Cycling",
    "transit": "Public Transport",
}
RiskLevel = Literal["Low", "Moderate", "Elevated"]

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PHONE_ALLOWED = re.compile(r"^\+?[0-9][0-9\s\-()]{8,22}$")
_ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
_PREF_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,49}$")


# ---- reusable field types -------------------------------------------------
def _clean_text(value: str) -> str:
    value = value.strip()
    if _CONTROL_CHARS.search(value):
        raise ValueError("contains invalid characters")
    return value


def _no_markup(value: str) -> str:
    value = _clean_text(value)
    if "<" in value or ">" in value:
        raise ValueError("must not contain < or > characters")
    return value


def _phone(value: str) -> str:
    value = value.strip()
    if not _PHONE_ALLOWED.match(value) or not 10 <= sum(c.isdigit() for c in value) <= 15:
        raise ValueError("must be a valid phone number (10-15 digits)")
    return value


def _blank_to_none(value):
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _lower_email(value: str) -> str:
    return value.strip().lower()


SafeName = Annotated[str, Field(min_length=2, max_length=100), AfterValidator(_no_markup)]
SafeShort = Annotated[str, Field(min_length=1, max_length=50), AfterValidator(_no_markup)]
SafeLocation = Annotated[str, Field(min_length=2, max_length=200), AfterValidator(_no_markup)]
SafeNote = Annotated[str, Field(max_length=500), AfterValidator(_clean_text)]
Phone = Annotated[str, Field(min_length=10, max_length=25), AfterValidator(_phone)]
def _safe_id(value: str) -> str:
    if not _ID_PATTERN.match(value):
        raise ValueError("invalid id")
    return value


SafeId = Annotated[str, Field(min_length=1, max_length=64), AfterValidator(_safe_id)]
Email = Annotated[EmailStr, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v)]


def _check_prefs(value: dict[str, bool]) -> dict[str, bool]:
    if len(value) > 20:
        raise ValueError("too many preference keys")
    for key in value:
        if not _PREF_KEY.match(key):
            raise ValueError("invalid preference name")
    return value


Prefs = Annotated[dict[str, bool], AfterValidator(_check_prefs)]


def _check_latlon(value: list[float]) -> list[float]:
    lat, lon = value
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("coordinates out of range")
    return [float(lat), float(lon)]


LatLon = Annotated[list[float], Field(min_length=2, max_length=2), AfterValidator(_check_latlon)]


# ---- auth ----------------------------------------------------------------
class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fullName: SafeName
    email: Email
    phone: Phone
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, value: str) -> str:
        return _lower_email(str(value))

    @model_validator(mode="after")
    def _check_password(self):
        validate_password_strength(self.password, str(self.email))
        return self


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, value: str) -> str:
        return _lower_email(str(value))


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currentPassword: str = Field(min_length=1, max_length=128)
    newPassword: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def _check_new_password(self):
        validate_password_strength(self.newPassword)
        if self.newPassword == self.currentPassword:
            raise ValueError("New password must be different from the current one")
        return self


class DeleteAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=128)


# ---- routes & journeys ---------------------------------------------------
class RouteRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    source: SafeLocation
    destination: SafeLocation
    transport: TransportMode = Field(alias="mode")
    travelDateTime: Optional[str] = Field(default=None, max_length=40)
    maxExtraMinutes: Optional[int] = Field(default=None, ge=0, le=120)
    # Filled in when the user picked a suggestion, so no name lookup is needed.
    sourceCoords: Optional[LatLon] = None
    destinationCoords: Optional[LatLon] = None


class JourneyStart(BaseModel):
    model_config = ConfigDict(extra="ignore")

    routeId: Optional[SafeId] = None
    routeName: Optional[SafeLocation] = None
    source: SafeLocation
    destination: SafeLocation
    mode: TransportMode
    distanceKm: Optional[float] = Field(default=None, ge=0, le=5000)
    durationMin: Optional[float] = Field(default=None, ge=0, le=10000)
    additionalMinutes: Optional[float] = Field(default=None, ge=0, le=1000)
    estimatedSafetyScore: Optional[int] = Field(default=None, ge=0, le=100)
    riskLevel: Optional[RiskLevel] = None
    # The planned path, used to notice when the traveller leaves it.
    waypoints: Optional[Annotated[list[LatLon], Field(max_length=1500)]] = None
    notifyContacts: bool = True

    @field_validator("riskLevel", mode="before")
    @classmethod
    def _risk_case(cls, value):
        # The demo route data uses lower-case words such as "high".
        if isinstance(value, str):
            mapped = {"low": "Low", "moderate": "Moderate", "elevated": "Elevated", "high": "Elevated"}
            return mapped.get(value.strip().lower(), value)
        return value


class JourneyComplete(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: SafeId


class JourneyReport(BaseModel):
    model_config = ConfigDict(extra="ignore")

    category: SafeShort
    note: Annotated[str, Field(max_length=500), AfterValidator(_clean_text)] = ""
    coords: Optional[list[float]] = Field(default=None, min_length=2, max_length=2)

    @field_validator("coords")
    @classmethod
    def _check_coords(cls, value):
        if value is None:
            return value
        lat, lon = value
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("coordinates out of range")
        return value


# ---- profile -------------------------------------------------------------
class ProfileData(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: Optional[str] = Field(default=None, max_length=64)  # ignored; the server uses the token's user
    fullName: SafeName
    email: Email
    phone: Phone
    # A new account has no city yet, so an empty value must be allowed or the
    # profile (and trusted contacts, which are saved together with it) couldn't be saved.
    city: Annotated[str, Field(max_length=100), AfterValidator(_no_markup)] = ""
    emergencyNote: SafeNote = ""
    preferredMode: TransportMode
    maxAdditionalMinutes: int = Field(ge=0, le=120)
    safetyPreferences: Prefs = Field(default_factory=dict)
    notificationPreferences: Prefs = Field(default_factory=dict)
    privacyPreferences: Prefs = Field(default_factory=dict)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, value: str) -> str:
        return _lower_email(str(value))


class TrustedContact(BaseModel):
    model_config = ConfigDict(extra="ignore")  # "verified" can't be set by the client

    id: SafeId
    name: SafeName
    relationship: SafeShort
    phone: Phone
    email: Annotated[Optional[EmailStr], BeforeValidator(_blank_to_none)] = None
    notifyOnStart: bool = True
    notifyOnDeviation: bool = True
    emergencyPriority: Literal["Primary", "Secondary"] = "Secondary"

    @field_validator("phone")
    @classmethod
    def _phone_must_be_dialable(cls, value: str) -> str:
        if to_e164(value) is None:
            raise ValueError("must be a full mobile number, e.g. +91 98450 11234")
        return value


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    profile: ProfileData
    contacts: list[TrustedContact] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _unique_contact_ids(self):
        ids = [c.id for c in self.contacts]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate contact ids")
        return self


# ---- live tracking, SOS, contact verification ----------------------------
class LocationUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy: Optional[float] = Field(default=None, ge=0, le=100000)
    speed: Optional[float] = Field(default=None, ge=0, le=100)


class SosRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def _both_or_neither(self):
        if (self.lat is None) != (self.lon is None):
            raise ValueError("send both lat and lon, or neither")
        return self


class VerifyContactRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^\d{6}$")
