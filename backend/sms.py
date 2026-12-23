"""SMS delivery.

``LogProvider`` (default) only writes to the server log, so development never
texts anyone by accident. ``TwilioProvider`` sends real messages.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Protocol

import httpx

from config import settings

log = logging.getLogger("suraksha.sms")


@dataclass
class SmsResult:
    ok: bool
    provider_id: str | None = None
    error: str | None = None


class SmsProvider(Protocol):
    def send(self, to_e164: str, body: str) -> SmsResult: ...


class LogProvider:
    """Records messages instead of sending them. ``outbox`` is used by the tests."""

    def __init__(self) -> None:
        self.outbox: list[tuple[str, str]] = []

    def send(self, to_e164: str, body: str) -> SmsResult:
        self.outbox.append((to_e164, body))
        del self.outbox[:-200]  # keep memory bounded
        masked = f"{to_e164[:3]}******{to_e164[-2:]}"
        if settings.is_production:
            log.info("SMS (log provider) to %s, %d chars", masked, len(body))
        else:
            log.info("SMS (log provider) to %s: %s", masked, body)
        return SmsResult(ok=True, provider_id="log")


class TwilioProvider:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(
            base_url="https://api.twilio.com",
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            timeout=httpx.Timeout(10.0),
            transport=transport,
        )

    def send(self, to_e164: str, body: str) -> SmsResult:
        data = {"To": to_e164, "Body": body}
        if settings.twilio_messaging_service_sid:
            data["MessagingServiceSid"] = settings.twilio_messaging_service_sid
        else:
            data["From"] = settings.twilio_from_number

        url = f"/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json"
        last_error = "unknown error"
        for attempt in range(2):  # one retry for network trouble or a 5xx
            try:
                response = self._client.post(url, data=data)
            except httpx.HTTPError as exc:
                last_error = f"network error: {type(exc).__name__}"
                continue
            if response.status_code in (200, 201):
                return SmsResult(ok=True, provider_id=response.json().get("sid"))
            try:
                payload = response.json()
                last_error = f"twilio {payload.get('code')}: {str(payload.get('message', ''))[:120]}"
            except ValueError:
                last_error = f"twilio http {response.status_code}"
            if response.status_code < 500:
                break  # the request itself was refused; retrying won't help
        log.warning("SMS send failed: %s", last_error)
        return SmsResult(ok=False, error=last_error)


_provider: SmsProvider | None = None


def get_provider() -> SmsProvider:
    global _provider
    if _provider is None:
        _provider = TwilioProvider() if settings.sms_provider == "twilio" else LogProvider()
    return _provider


def set_provider(provider: SmsProvider | None) -> None:
    """Swap the provider (used by tests)."""
    global _provider
    _provider = provider


# ---- keeping user-controlled text from turning our SMS into a phishing channel
_ALLOWED = re.compile(r"[^\w\s,.'&()\-]", re.UNICODE)
_DOMAINISH = re.compile(r"\S*\w\.[A-Za-z]{2,}\S*")


def sms_safe_text(text: str | None, max_len: int = 60) -> str:
    """Strip URLs, domain names and odd symbols from text a user typed."""
    if not text:
        return ""
    cleaned = _ALLOWED.sub(" ", text)
    cleaned = _DOMAINISH.sub(" ", cleaned)
    cleaned = re.sub(r"\d{6,}", " ", cleaned)  # long digit runs look like phone numbers or codes
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len].strip()
