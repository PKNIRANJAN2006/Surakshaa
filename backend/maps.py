"""Place search and routing through OpenRouteService (https://openrouteservice.org).

The API key stays on the server. The browser only ever talks to our own API.
"""
from __future__ import annotations

import logging
import threading
import math
import time
from datetime import timedelta
from dataclasses import dataclass

import httpx

from config import settings
from geo import simplify_polyline

log = logging.getLogger("suraksha.maps")

# OpenRouteService has no public-transport or scooter profile. Scooters use the
# car network and "transit" is approximated the same way (flagged in the response).
PROFILE_BY_MODE = {
    "walking": "foot-walking",
    "cab": "driving-car",
    "scooter": "driving-car",
    "cycling": "cycling-regular",
    "transit": "driving-car",
}
MODE_NOTES = {
    "scooter": "Bike/scooter routes use the road network for cars.",
    "transit": "Public-transport schedules are not available, so this uses road routing as an approximation.",
}

# ORS "waytype" codes
_MAIN_ROADS = {1, 2, 3}      # state road, road, street
_ISOLATED = {4, 5}           # path, track


# The GeoJSON directions endpoint refuses a plain 'application/json' Accept header (HTTP 406).
_GEOJSON_ACCEPT = {"Accept": "application/geo+json, application/json;charset=UTF-8"}


class MapsError(Exception):
    """An error with a message that is safe to show to the user."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class Place:
    label: str
    lat: float
    lon: float
    matched: bool = False   # True when we found the point from typed text, not from a picked suggestion

    def as_dict(self) -> dict:
        return {"label": self.label, "lat": self.lat, "lon": self.lon}


class _TTLCache:
    def __init__(self, ttl_seconds: int, max_items: int = 500) -> None:
        self.ttl, self.max_items = ttl_seconds, max_items
        self._data: dict = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            hit = self._data.get(key)
            if hit and time.monotonic() - hit[0] < self.ttl:
                return hit[1]
            self._data.pop(key, None)
            return None

    def set(self, key, value) -> None:
        with self._lock:
            if len(self._data) >= self.max_items:
                self._data.pop(next(iter(self._data)))
            self._data[key] = (time.monotonic(), value)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


class MapsClient:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(
            base_url=settings.ors_base_url,
            headers={"Authorization": settings.ors_api_key, "Accept": "application/json"},
            timeout=httpx.Timeout(12.0, connect=5.0),
            transport=transport,
        )
        self._geocode_cache = _TTLCache(24 * 3600)
        self._route_cache = _TTLCache(10 * 60)

    # ---------------------------------------------------------------- helpers
    def _request(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.TimeoutException:
            raise MapsError("The map service took too long to respond. Please try again.", 504)
        except httpx.HTTPError:
            raise MapsError("The map service is unreachable right now. Please try again.", 502)

        if response.status_code == 200:
            return response.json()
        if response.status_code in (401, 403):
            log.error("OpenRouteService rejected our API key (HTTP %s)", response.status_code)
            raise MapsError("Maps are not configured correctly on the server.", 502)
        if response.status_code == 429:
            raise MapsError("The map service is busy. Please try again in a minute.", 503)
        if response.status_code in (400, 404):
            code = None
            try:
                code = response.json().get("error", {}).get("code")
            except (ValueError, AttributeError):
                pass
            # Log what the map service said (never the API key) so a failing search can be diagnosed.
            log.warning("OpenRouteService HTTP %s for %s %s: %s", response.status_code, method, path,
                        response.text[:300].replace("\n", " "))
            # 2010: no road near a point, 2009: route not found, 2004: too long
            if code in (2009, 2010):
                raise MapsError("No route found between those places for this travel mode.", 422)
            # 2004 (limit exceeded) is raised as a bad request too, so route_options can retry
            # with a single route: the "alternatives" feature has a lower distance limit (100 km).
            raise _BadRequest(code)
        log.error("OpenRouteService error HTTP %s", response.status_code)
        raise MapsError("The map service had a problem. Please try again.", 502)

    # ----------------------------------------------------------------- places
    def search_places(self, text: str, size: int = 5, near: tuple[float, float] | None = None) -> list[Place]:
        key = (text.strip().lower(), size, near and (round(near[0], 2), round(near[1], 2)))
        cached = self._geocode_cache.get(key)
        if cached is not None:
            return cached

        params: dict = {"text": text, "size": size}
        if settings.ors_country:
            params["boundary.country"] = settings.ors_country
        if near:
            params["focus.point.lat"], params["focus.point.lon"] = near
        try:
            data = self._request("GET", f"{settings.ors_geocode_url}/search", params=params)
        except _BadRequest:
            raise MapsError("That place could not be searched.", 422)

        places = []
        for feature in data.get("features", []):
            try:
                lon, lat = feature["geometry"]["coordinates"][:2]
                label = str(feature["properties"].get("label") or feature["properties"].get("name") or "")
            except (KeyError, TypeError, ValueError):
                continue
            if label:
                places.append(Place(label[:200], float(lat), float(lon)))
        self._geocode_cache.set(key, places)
        return places

    def resolve(self, label: str, coords: list[float] | None, near: tuple[float, float] | None = None) -> Place:
        """Use coordinates if the client already has them, otherwise look the name up.

        `near` makes the lookup prefer places close to that point, so a name that exists in
        several cities resolves to the one the traveller means.
        """
        if coords:
            return Place(label, coords[0], coords[1])
        found = self.search_places(label, size=1, near=near)
        if not found:
            raise MapsError(f"Couldn't find '{label[:60]}'. Try adding the area or city.", 422)
        # Keep the full address we matched, so the traveller can see where the pin really is.
        return Place(found[0].label, found[0].lat, found[0].lon, matched=True)

    # ----------------------------------------------------------------- routes
    def route_options(self, mode: str, start: Place, end: Place) -> list[dict]:
        """Return up to three candidate routes as dicts with geometry, distance and way types."""
        profile = PROFILE_BY_MODE[mode]
        key = (profile, round(start.lat, 5), round(start.lon, 5), round(end.lat, 5), round(end.lon, 5))
        cached = self._route_cache.get(key)
        if cached is not None:
            return cached

        body = {
            "coordinates": [[start.lon, start.lat], [end.lon, end.lat]],
            "preference": "fastest",
            "instructions": False,
            "extra_info": ["waytype", "surface"],
        }
        alternatives = {"alternative_routes": {"target_count": 3, "weight_factor": 1.6, "share_factor": 0.6}}
        try:
            routes = self._directions(profile, {**body, **alternatives})
        except _BadRequest:
            # Alternatives are not allowed for every distance or profile; retry with one route.
            try:
                routes = self._directions(profile, body)
            except _BadRequest as exc:
                if exc.code == 2004:
                    raise MapsError("Those places are too far apart for this travel mode.", 422)
                raise MapsError("A route could not be calculated for those places.", 422)
        if not routes:
            raise MapsError("No route found between those places for this travel mode.", 422)

        # Long trips (or quiet areas) often come back with one route. Ask for differently
        # tuned routes so there is still something to compare. A failure here is never fatal.
        if len(routes) < MAX_CANDIDATES:
            fastest_s = min(r["duration_s"] for r in routes)
            fastest_m = min(r["distance_m"] for r in routes)
            asked = 0
            for label, extra in _extra_variants(profile, start, end):
                if len(routes) >= MAX_CANDIDATES or asked >= MAX_EXTRA_REQUESTS:
                    break
                asked += 1
                try:
                    found = self._directions(profile, {**body, **extra})
                except (_BadRequest, MapsError):
                    continue
                for cand in found:
                    if label.startswith("via") and (cand["duration_s"] > MAX_DETOUR * fastest_s
                                                    or cand["distance_m"] > MAX_DETOUR * max(fastest_m, 1)):
                        continue  # a silly detour is not a useful alternative
                    if not any(_same_route(cand, have) for have in routes):
                        cand["variant"] = label
                        routes.append(cand)
                        break
        self._route_cache.set(key, routes)
        return routes

    def _directions(self, profile: str, body: dict) -> list[dict]:
        data = self._request("POST", f"/v2/directions/{profile}/geojson", json=body, headers=_GEOJSON_ACCEPT)
        routes = []
        for feature in data.get("features", []):
            try:
                coords = feature["geometry"]["coordinates"]
                summary = feature["properties"]["summary"]
                points = [[c[1], c[0]] for c in coords]  # ORS is [lon, lat]; we use [lat, lon]
                routes.append(
                    {
                        "points": points,
                        "distance_m": float(summary["distance"]),
                        "duration_s": float(summary["duration"]),
                        "waytypes": feature["properties"].get("extras", {}).get("waytype", {}).get("values", []),
                        "surface": feature["properties"].get("extras", {}).get("surface", {}).get("values", []),
                    }
                )
            except (KeyError, TypeError, ValueError, IndexError):
                continue
        return routes


MAX_CANDIDATES = 6
MAX_EXTRA_REQUESTS = 5
MAX_DETOUR = 1.7   # a detour route may not be more than this many times the fastest one


def _extra_variants(profile: str, start=None, end=None) -> list[tuple[str, dict]]:
    """Other ways to ask for a route between the same two places.

    Besides differently tuned routes (shortest, recommended, no highways, no tolls) it asks for
    routes through a point to the left and to the right of the straight line, which finds
    genuinely different roads, not only small variations of the fastest one.
    """
    variants: list[tuple[str, dict]] = [("shortest", {"preference": "shortest"})]
    if start is not None and end is not None:
        for label, side in (("via-left", 1), ("via-right", -1)):
            via = _side_point(start, end, side)
            variants.append((label, {"coordinates": [[start.lon, start.lat], [via[1], via[0]], [end.lon, end.lat]],
                                     "radiuses": [-1, 2000, -1]}))
    variants.append(("recommended", {"preference": "recommended"}))
    if profile == "driving-car":
        variants.append(("no-highways", {"options": {"avoid_features": ["highways"]}}))
        variants.append(("no-tolls", {"options": {"avoid_features": ["tollways"]}}))
    return variants


def _side_point(start, end, side: int, fraction: float = 0.14) -> tuple[float, float]:
    """A point beside the middle of the straight line start-end, ``fraction`` of its length away."""
    mid_lat, mid_lon = (start.lat + end.lat) / 2, (start.lon + end.lon) / 2
    scale = math.cos(math.radians(mid_lat)) or 1.0
    dy, dx = end.lat - start.lat, (end.lon - start.lon) * scale     # the line, in equal-scale units
    # Perpendicular to (dx, dy) is (-dy, dx); convert the sideways step back to degrees.
    return (mid_lat + side * fraction * dx, mid_lon + side * fraction * (-dy) / scale)


def _same_route(a: dict, b: dict) -> bool:
    """True when two routes follow (almost) the same roads."""
    from geo import distance_to_polyline_m
    pts = a["points"]
    step = max(1, len(pts) // 12)
    sample = pts[::step]
    near = sum(1 for p in sample if (distance_to_polyline_m((p[0], p[1]), b["points"]) or 0) <= 300)
    return near / len(sample) >= 0.9


class _BadRequest(Exception):
    def __init__(self, code):
        self.code = code


# ---------------------------------------------------------------------------
# Safety estimate. This is a transparent heuristic, NOT measured safety data.
# ---------------------------------------------------------------------------
def way_shares(waytypes: list, total_points: int) -> tuple[float, float]:
    """Fraction of the route on main roads and on isolated paths/tracks."""
    covered = main = isolated = 0
    for item in waytypes:
        try:
            start, end, kind = int(item[0]), int(item[1]), int(item[2])
        except (TypeError, ValueError, IndexError):
            continue
        length = max(0, end - start)
        covered += length
        if kind in _MAIN_ROADS:
            main += length
        elif kind in _ISOLATED:
            isolated += length
    if covered == 0:
        return 0.0, 0.0
    return main / covered, isolated / covered


_UNPAVED = {2, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18}   # ORS surface codes: unpaved, gravel, dirt, sand, grass...


def unpaved_share(surface: list) -> float:
    covered = unpaved = 0
    for item in surface or []:
        try:
            start, end, kind = int(item[0]), int(item[1]), int(item[2])
        except (TypeError, ValueError, IndexError):
            continue
        covered += max(0, end - start)
        if kind in _UNPAVED:
            unpaved += max(0, end - start)
    return unpaved / covered if covered else 0.0


def share_off_route(route_points: list, other_points: list) -> float:
    """Fraction of ``route_points`` that is more than 300 m away from the ``other_points`` road."""
    from geo import distance_to_polyline_m
    step = max(1, len(route_points) // 15)
    sample = route_points[::step]
    far = sum(1 for p in sample if (distance_to_polyline_m((p[0], p[1]), other_points) or 0) > 300)
    return far / len(sample) if sample else 0.0


def is_night(travel_datetime: str | None) -> bool:
    """Treat 8 pm - 5 am as night. Without a time, assume evening (the cautious choice)."""
    if not travel_datetime:
        return True
    try:
        hour = int(travel_datetime[11:13])
    except (ValueError, IndexError):
        return True
    return hour >= 20 or hour < 5


def risk_level(score: int) -> str:
    return "Low" if score >= 75 else "Moderate" if score >= 55 else "Elevated"


def build_route_response(
    options: list[dict], mode: str, mode_label: str, night: bool, contexts: list | None = None,
    dark_profiles: list | None = None, weather: list | None = None, depart_utc=None,
) -> list[dict]:
    """Turn raw candidates into comparable cards: fastest, safest, balanced and any alternatives.

    ``dark_profiles`` says, per route, which stretches fall after dark at the time you would be
    there; ``weather`` is the weather.assess() result per route. Both are optional.
    """
    scored = []
    from safety_data import build_segments, dark_share, facilities_for, lighting_coverage_pct
    from scoring import score_route

    for i, opt in enumerate(options):
        ctx = contexts[i] if contexts and i < len(contexts) else None
        profile = dark_profiles[i] if dark_profiles and i < len(dark_profiles) else None
        share = dark_share(profile) if profile else float(night)
        wx = weather[i] if weather and i < len(weather) else None
        main, isolated = way_shares(opt["waytypes"], len(opt["points"]))
        unpaved = unpaved_share(opt.get("surface"))
        result = score_route(main=main, isolated=isolated, unpaved=unpaved, ctx=ctx, dark=share, wx=wx, mode=mode)
        if wx and wx.get("available"):
            wx["summary"]["impactPoints"] = sum(f["points"] for f in result["factors"] if f["label"] in ("Weather", "Shelter from weather"))
        segments = build_segments(opt["points"], opt["waytypes"], ctx, share, dark_profile=profile, wx=wx, mode=mode)
        factors = result["factors"]
        score = result["score"]
        if len(segments) >= 2:
            # Blend in the stretch-by-stretch scores. Whole-route averages hide where the weak parts are,
            # and that is exactly where two routes between the same places differ.
            total_len = sum(sg["lengthKm"] for sg in segments) or 1.0
            seg_mean = sum(sg["score"] * sg["lengthKm"] for sg in segments) / total_len
            seg_view = 0.6 * seg_mean + 0.4 * min(sg["score"] for sg in segments)
            blended = int(round(max(20, min(97, 0.5 * score + 0.5 * seg_view))))
            if blended != score:
                factors = factors + [{
                    "label": "Stretch-by-stretch check", "points": blended - score,
                    "detail": f"The individual stretches average {round(seg_mean)} and the weakest scores "
                              f"{min(sg['score'] for sg in segments)}; half of the final score follows them.",
                    "dimensionScore": round(seg_view), "weightPct": 50}]
            score = blended
        scored.append({**opt, "unpaved": unpaved, "score": score, "factors": factors,
                       "dimensions": result["dimensions"], "ctx": ctx, "dark_share": share, "weather": wx,
                       "lighting": lighting_coverage_pct(ctx), "segments": segments,
                       "facilities": facilities_for(opt["points"], ctx),
                       "minutes": max(1, round(opt["duration_s"] / 60))})

    fastest = min(scored, key=lambda r: r["duration_s"])
    # Ranked by safety. Ties go to the quicker route.
    ranked = sorted(scored, key=lambda r: (-r["score"], r["duration_s"]))
    safest = ranked[0]
    same = safest is fastest
    rank_of = {id(r): n + 1 for n, r in enumerate(ranked)}

    def card(route: dict, kind: str, name: str, recommended: bool) -> dict:
        main, isolated = way_shares(route["waytypes"], len(route["points"]))
        ctx = route["ctx"]
        if ctx is not None and ctx.available:
            notes = ["Score uses road types, time of day, lighting and places from OpenStreetMap, and issue reports from users. "
                     "It is an estimate: it does not use crime statistics or CCTV data, and OpenStreetMap can be incomplete."]
        else:
            notes = ["Safety score is an estimate from road types and time of day. It does not use real lighting, crime or CCTV data."]
        if ctx is not None:
            notes.extend(ctx.notes)
        if MODE_NOTES.get(mode):
            notes.append(MODE_NOTES[mode])
        advantages = []
        if route is fastest:
            advantages.append("Shortest estimated travel time")
        if main >= 0.6:
            advantages.append(f"{round(main * 100)}% of the route is on main roads and streets")
        if isolated >= 0.15:
            notes.append(f"{round(isolated * 100)}% of the route is on paths or tracks, which may be quiet at night.")
        pos = sum(f["points"] for f in route["factors"] if f["points"] > 0)
        neg = sum(f["points"] for f in route["factors"] if f["points"] < 0)
        worst_seg = min(route["segments"], key=lambda sg: sg["score"]) if route["segments"] else None
        arrives = None
        if depart_utc is not None:
            local = depart_utc + timedelta(seconds=route["duration_s"], minutes=settings.local_utc_offset_minutes)
            arrives = local.strftime("%H:%M")
        wx = route["weather"]
        if wx and wx["available"] and wx["summary"]["impactPoints"] < 0:
            notes.append(f"Weather: {wx['summary']['label'].lower()} forecast, which lowers this score by "
                         f"{-wx['summary']['impactPoints']}"
                         + (" (more because there is little shelter along the way)." if any(
                             d["key"] == "shelter" and d["score"] < 50 for d in route["dimensions"]) else "."))
        elif wx and not wx["available"] and wx["note"]:
            notes.append(wx["note"])
        if route.get("variant"):
            advantages.append({"shortest": "Shortest distance option", "recommended": "ORS-recommended mix of speed and distance",
                               "no-highways": "Avoids highways", "no-tolls": "Avoids toll roads",
                               "via-left": "Takes a different corridor to the left of the direct line",
                               "via-right": "Takes a different corridor to the right of the direct line"}.get(route["variant"], "Different roads"))
        return {
            "id": f"route-{kind}-{mode}",
            "name": name,
            "type": kind,
            "mode": mode,
            "modeLabel": mode_label,
            "waypoints": simplify_polyline(route["points"]),
            "distanceKm": round(route["distance_m"] / 1000, 1),
            "durationMin": route["minutes"],
            "estimatedSafetyScore": route["score"],
            "isRecommended": recommended,
            "riskLevel": risk_level(route["score"]),
            "additionalMinutes": max(0, route["minutes"] - fastest["minutes"]),
            "scoreBasis": "map-data" if (route["ctx"] is not None and route["ctx"].available) else "heuristic",
            "safetyFactors": route["factors"],
            "dimensions": route["dimensions"],
            "weakestSide": min(route["dimensions"], key=lambda x: x["score"])["label"] if route["dimensions"] else None,
            "segments": route["segments"],
            "safetyFacilities": route["facilities"],
            "lightingCoveragePct": route["lighting"],
            "helpPointsNearby": route["ctx"].help_points if route["ctx"] is not None and route["ctx"].available else None,
            "advantages": advantages,
            "cautionNotes": notes,
            "darkSharePct": round(route["dark_share"] * 100),
            "weather": wx["summary"] if wx and wx["available"] else None,
            "mainRoadPct": round(main * 100),
            "isolatedPct": round(isolated * 100),
            "scorePointsGained": pos,
            "scorePointsLost": neg,
            "reportCount": route["ctx"].report_count if route["ctx"] is not None else 0,
            "worstSegment": {"name": worst_seg["name"], "score": worst_seg["score"]} if worst_seg else None,
            "arrivesAt": arrives,
            "safetyRank": rank_of[id(route)],
            "isFastest": route is fastest,
            "unpavedPct": round(route["unpaved"] * 100),
            "mappedPlaces": route["ctx"].mapped_places if route["ctx"] is not None and route["ctx"].available else None,
            "open24Count": route["ctx"].open24 if route["ctx"] is not None and route["ctx"].available else None,
            "differsFromFastestPct": 0 if route is fastest else round(share_off_route(route["points"], fastest["points"]) * 100),
        }

    # Cards are listed safest first. The fastest route is always shown so the time cost is clear.
    # "Balanced" is the best remaining option once a small penalty is taken off for every extra minute.
    rest = [r for r in ranked if r is not safest and r is not fastest]
    balanced = max(rest, key=lambda r: r["score"] - 0.5 * (r["minutes"] - fastest["minutes"])) if rest else None

    cards = [card(safest, "safest", "Safest Route" if same else "Safety Prioritized Route", True)]
    if not same:
        cards.append(card(fastest, "fastest", "Fastest Route", False))
    alt = 0
    for route in rest:
        if route is balanced:
            cards.append(card(route, "balanced", "Balanced Route", False))
        else:
            alt += 1
            cards.append(card(route, f"alt{alt}", f"Alternative Route {alt}", False))
    # Safest first, then everything else by safety score.
    cards.sort(key=lambda c: c["safetyRank"])
    return cards


_client: MapsClient | None = None


def get_client() -> MapsClient:
    global _client
    if _client is None:
        _client = MapsClient()
    return _client


def set_client(client: MapsClient | None) -> None:
    """Swap the client (used by tests)."""
    global _client
    _client = client


def maps_enabled() -> bool:
    return bool(settings.ors_api_key) or _client is not None