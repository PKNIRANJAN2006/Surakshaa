"""Phone number normalisation to E.164 (+<country><number>)."""
from __future__ import annotations

import re

from config import settings

_E164 = re.compile(r"^\+[1-9]\d{7,14}$")


def to_e164(raw: str, default_country_code: str | None = None) -> str | None:
    """Return the number in E.164 form, or None if it can't be a valid number."""
    cc = default_country_code or settings.default_country_code
    cleaned = re.sub(r"[\s\-().]", "", raw or "")
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    if cleaned.startswith("+"):
        candidate = cleaned
    else:
        if not cleaned.isdigit():
            return None
        local = cleaned.lstrip("0") if cleaned.startswith("0") and len(cleaned) == 11 else cleaned
        # A bare 10-digit number is taken to be local to the default country.
        candidate = f"{cc}{local}" if len(local) == 10 else None
        if candidate is None:
            return None
    return candidate if _E164.match(candidate) else None
