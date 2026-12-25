"""Weather along a route, from Open-Meteo (free, no API key, non-commercial use).

For each route a few points are sampled and the forecast for the hour you would reach each
one is read. Heavy rain, thunderstorms, fog and strong gusts lower the safety estimate, more
for modes where you are exposed (walking, cycling, scooter) than in a cab.

A weather failure, or a date outside the forecast window, never fails the search: the route
is simply scored without weather and says so.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

import httpx

from config import settings

log = logging.getLogger("suraksha.weather")

SAMPLES = 4
FORECAST_DAYS = 15
# How exposed each mode is to bad weather.
MODE_EXPOSURE = {"walking": 1.0, "cycling": 1.5, "scooter": 1.5, "transit": 0.8, "cab": 0.6}
MAX_WEATHER_PENALTY = 14

_CODE_TEXT = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
    80: "Rain showers", 81: "Rain showers", 82: "Violent showers", 95: "Thunderstorm", 96: "Thunderstorm with hail",
    99: "Thunderstorm with hail",
}


def code_text(code: int | None) -> str:
    if code is None:
        return "Unknown"
    if code in _CODE_TEXT:
        return _CODE_TEXT[code]
    return "Rain" if 51 <= code <= 82 else "Thunderstorm" if code >= 95 else "Snow" if 71 <= code <= 77 else "Cloudy"


class WeatherClient:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(transport=transport, timeout=httpx.Timeout(8.0, connect=4.0),
                                    headers={"User-Agent": "SurakshaRoute/1.0"})
        self._cache: dict[tuple, tuple[float, list[dict]]] = {}

    def along_route(self, points: list[list[float]], depart_utc: datetime, duration_s: float) -> list[dict] | None:
        """Forecast at SAMPLES points, for the hour you reach each. None if unavailable."""
        now = datetime.now(timezone.utc)
        if not points or depart_utc < now - timedelta(hours=24) or depart_utc > now + timedelta(days=FORECAST_DAYS - 1):
            return None
        fracs = [(k + 0.5) / SAMPLES for k in range(SAMPLES)]
        spots = [points[min(len(points) - 1, int(f * len(points)))] for f in fracs]
        times = [depart_utc + timedelta(seconds=duration_s * f) for f in fracs]
        key = (tuple((round(p[0], 2), round(p[1], 2)) for p in spots), depart_utc.strftime("%Y-%m-%dT%H"), int(duration_s // 900))
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < 1800:
            return hit[1]

        params = {
            "latitude": ",".join(f"{p[0]:.3f}" for p in spots),
            "longitude": ",".join(f"{p[1]:.3f}" for p in spots),
            "hourly": "precipitation,weather_code,visibility,wind_gusts_10m",
            "timezone": "UTC",
            "start_date": min(times).strftime("%Y-%m-%d"),
            "end_date": max(times).strftime("%Y-%m-%d"),
        }
        try:
            response = self._client.get(settings.weather_url, params=params)
            if response.status_code != 200:
                raise httpx.HTTPError(f"HTTP {response.status_code}")
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Weather lookup failed: %s", type(exc).__name__)
            return None
        blocks = data if isinstance(data, list) else [data]
        out = []
        for f, when, block in zip(fracs, times, blocks):
            try:
                hourly = block["hourly"]
                idx = hourly["time"].index(when.strftime("%Y-%m-%dT%H:00"))
                out.append({
                    "frac": f,
                    "precip_mm": hourly["precipitation"][idx] or 0.0,
                    "code": hourly["weather_code"][idx],
                    "visibility_m": hourly["visibility"][idx],
                    "gust_kmh": hourly["wind_gusts_10m"][idx] or 0.0,
                })
            except (KeyError, ValueError, IndexError, TypeError):
                continue
        if not out:
            return None
        if len(self._cache) > 200:
            self._cache.clear()
        self._cache[key] = (time.monotonic(), out)
        return out


def assess(samples: list[dict] | None, mode: str) -> dict:
    """Turn forecast samples into score factors and a short summary for the route card."""
    if not samples:
        return {"available": False, "factors": [], "summary": None,
                "note": "Weather could not be checked for this time, so the score has no weather in it."}
    w = MODE_EXPOSURE.get(mode, 1.0)
    rain = max(s["precip_mm"] for s in samples)
    gust = max(s["gust_kmh"] for s in samples)
    vis_vals = [s["visibility_m"] for s in samples if s["visibility_m"] is not None]
    vis = min(vis_vals) if vis_vals else None
    worst = max(samples, key=lambda s: (s["code"] or 0) if (s["code"] or 0) >= 45 else -1) if any(
        (s["code"] or 0) >= 45 for s in samples) else samples[0]
    storm = any((s["code"] or 0) >= 95 for s in samples)
    fog = any(s["code"] in (45, 48) for s in samples) or (vis is not None and vis < 1000)

    factors = []

    def add(label, pts, detail):
        pts = -round(pts * w)
        if pts:
            factors.append({"label": label, "points": pts, "detail": detail})

    if storm:
        add("Thunderstorm", 6, "A thunderstorm is forecast on part of the trip.")
    elif rain >= 7.5:
        add("Heavy rain", 6, f"Up to {rain:.0f} mm of rain per hour is forecast.")
    elif rain >= 2.5:
        add("Rain", 3, f"Up to {rain:.1f} mm of rain per hour is forecast.")
    elif rain >= 0.5:
        add("Light rain", 1, f"Up to {rain:.1f} mm of rain per hour is forecast.")
    if fog:
        add("Fog or low visibility", 5, f"Visibility may drop to about {(vis or 0) / 1000:.1f} km.")
    elif vis is not None and vis < 4000:
        add("Reduced visibility", 2, f"Visibility may drop to about {vis / 1000:.1f} km.")
    if gust >= 60:
        add("Strong wind gusts", 4, f"Gusts up to {gust:.0f} km/h.")
    elif gust >= 40:
        add("Gusty wind", 2, f"Gusts up to {gust:.0f} km/h.")

    total = sum(f["points"] for f in factors)
    if total < -MAX_WEATHER_PENALTY:
        scale = MAX_WEATHER_PENALTY / -total
        for f in factors:
            f["points"] = -max(1, round(-f["points"] * scale))
        total = sum(f["points"] for f in factors)
    summary = {
        "label": "Thunderstorm" if storm else "Fog" if fog else code_text(worst["code"]),
        "maxRainMmPerHour": round(rain, 1),
        "maxGustKmh": round(gust),
        "minVisibilityKm": round(vis / 1000, 1) if vis is not None else None,
        "impactPoints": total,
    }
    return {"available": True, "factors": factors, "summary": summary, "note": None}


_client: WeatherClient | None = None


def get_client() -> WeatherClient:
    global _client
    if _client is None:
        _client = WeatherClient()
    return _client


def set_client(client: WeatherClient | None) -> None:
    global _client
    _client = client