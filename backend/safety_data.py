"""Safety signals gathered from live map data and from this app's own user reports.

Sources
-------
* OpenStreetMap (through the Overpass API): street lamps, whether roads are tagged as lit,
  police/hospital/pharmacy, shops, bars and alcohol outlets, abandoned or construction land.
* Reports that users of this app filed (broken streetlight, unsafe sidewalk, ...).
* The sun's position, to know whether it is actually dark at that place and time.

This is NOT crime data. There is no open, reliable crime feed for most places, and
OpenStreetMap is incomplete in some areas. Every result says how much data was found, and
missing data never lowers the score on its own.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import httpx

from common import db, utcnow
from config import settings
from geo import distance_to_polyline_m, simplify_polyline

log = logging.getLogger("suraksha.safety")

MAX_QUERY_POINTS = 40
MAX_BBOX_DEGREES = 0.35          # ~39 km: longer trips are skipped, not guessed
REPORT_LOOKBACK_DAYS = 60
REPORT_RADIUS_M = 100
REPORT_WEIGHT = {"Broken Streetlight": 3, "Low Evening Footfall": 3, "Blocked / Unsafe Sidewalk": 2, "Closed Transit Access": 1}
_LIT_YES = {"yes", "24/7", "automatic", "sunset-sunrise", "interval"}


# ---------------------------------------------------------------------------
# Is it dark?  (solar elevation, simplified NOAA formulas)
# ---------------------------------------------------------------------------
def solar_elevation_deg(when_utc: datetime, lat: float, lon: float) -> float:
    day = when_utc.timetuple().tm_yday
    hours = when_utc.hour + when_utc.minute / 60 + when_utc.second / 3600
    g = 2 * math.pi / 365 * (day - 1 + (hours - 12) / 24)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                       - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    solar_minutes = hours * 60 + eqtime + 4 * lon
    hour_angle = math.radians(solar_minutes / 4 - 180)
    rlat = math.radians(lat)
    cos_zenith = math.sin(rlat) * math.sin(decl) + math.cos(rlat) * math.cos(decl) * math.cos(hour_angle)
    return 90 - math.degrees(math.acos(max(-1.0, min(1.0, cos_zenith))))


def parse_local_time(travel_datetime: str | None) -> datetime:
    """The client sends local time without a zone (e.g. 2026-12-13T21:30). Return UTC."""
    if travel_datetime:
        try:
            naive = datetime.fromisoformat(travel_datetime[:19])
            if naive.tzinfo is None:
                return (naive - timedelta(minutes=settings.local_utc_offset_minutes)).replace(tzinfo=timezone.utc)
            return naive.astimezone(timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def is_dark(travel_datetime: str | None, lat: float, lon: float) -> bool:
    """Dark = the sun is more than 3 degrees below the horizon (late dusk, before dawn)."""
    return solar_elevation_deg(parse_local_time(travel_datetime), lat, lon) < -3


# ---------------------------------------------------------------------------
# Data gathered for one route
# ---------------------------------------------------------------------------
@dataclass
class RouteContext:
    available: bool = False                 # map data was fetched
    length_km: float = 0.0
    lamps: int = 0
    lit_ways: int = 0
    unlit_ways: int = 0
    help_points: int = 0                    # police, hospital, clinic, pharmacy
    police: int = 0
    shops: int = 0
    nightlife: int = 0                      # bars, pubs, nightclubs, alcohol shops
    derelict: int = 0                       # abandoned, construction, brownfield land
    bus_stops: int = 0
    reports: list[tuple[str, int]] = field(default_factory=list)  # (category, count)
    notes: list[str] = field(default_factory=list)
    # Kept so the route can be cut into segments and facilities shown on the map.
    elements: list[dict] = field(default_factory=list)        # raw OSM elements with a position
    report_points: list[tuple[str, float, float]] = field(default_factory=list)

    @property
    def lit_share(self) -> float | None:
        tagged = self.lit_ways + self.unlit_ways
        return self.lit_ways / tagged if tagged >= 3 else None

    @property
    def lamps_per_km(self) -> float | None:
        return self.lamps / self.length_km if self.length_km > 0.2 else None

    @property
    def has_lighting_data(self) -> bool:
        return self.lit_share is not None or self.lamps >= 3


def _route_length_km(points: list[list[float]]) -> float:
    from geo import haversine_m
    return sum(haversine_m(tuple(a), tuple(b)) for a, b in zip(points, points[1:])) / 1000


def build_query(points: list[list[float]]) -> str:
    line = ",".join(f"{p[0]:.5f},{p[1]:.5f}" for p in points)
    return (
        "[out:json][timeout:20];("
        f'node(around:40,{line})["highway"="street_lamp"];'
        f'way(around:25,{line})["highway"]["lit"];'
        f'nwr(around:150,{line})["amenity"~"^(police|hospital|clinic|pharmacy)$"];'
        f'nwr(around:100,{line})["shop"~"^(convenience|supermarket|mall)$"];'
        f'nwr(around:100,{line})["amenity"~"^(bar|pub|nightclub)$"];'
        f'nwr(around:100,{line})["shop"="alcohol"];'
        f'nwr(around:60,{line})["abandoned"];'
        f'nwr(around:50,{line})["highway"="construction"];'
        f'nwr(around:60,{line})["landuse"~"^(construction|brownfield)$"];'
        f'node(around:60,{line})["highway"="bus_stop"];'
        ");out tags center;"
    )


def element_position(el: dict) -> tuple[float, float] | None:
    if "lat" in el and "lon" in el:
        return float(el["lat"]), float(el["lon"])
    center = el.get("center")
    if center and "lat" in center and "lon" in center:
        return float(center["lat"]), float(center["lon"])
    return None


def _classify(elements: list[dict], ctx: RouteContext) -> None:
    seen: set[tuple] = set()
    for el in elements:
        key = (el.get("type"), el.get("id"))
        if key in seen:
            continue
        seen.add(key)
        tags = el.get("tags") or {}
        if tags.get("highway") == "street_lamp":
            ctx.lamps += 1
        elif el.get("type") == "way" and "lit" in tags and "highway" in tags:
            if tags["lit"] in _LIT_YES:
                ctx.lit_ways += 1
            elif tags["lit"] == "no":
                ctx.unlit_ways += 1
        amenity, shop = tags.get("amenity"), tags.get("shop")
        if amenity == "police":
            ctx.police += 1
            ctx.help_points += 1
        elif amenity in ("hospital", "clinic", "pharmacy"):
            ctx.help_points += 1
        if shop in ("convenience", "supermarket", "mall"):
            ctx.shops += 1
        if amenity in ("bar", "pub", "nightclub") or shop == "alcohol":
            ctx.nightlife += 1
        if "abandoned" in tags or tags.get("highway") == "construction" or tags.get("landuse") in ("construction", "brownfield"):
            ctx.derelict += 1
        if tags.get("highway") == "bus_stop":
            ctx.bus_stops += 1


def _community_reports(points: list[list[float]]) -> list[tuple[str, float, float]]:
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    pad = 0.002
    since = (utcnow() - timedelta(days=REPORT_LOOKBACK_DAYS)).isoformat()
    with db() as conn:
        rows = conn.execute(
            "SELECT category, latitude, longitude FROM journey_reports "
            "WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? AND created_at >= ?",
            (min(lats) - pad, max(lats) + pad, min(lons) - pad, max(lons) + pad, since),
        ).fetchall()
    found = []
    for r in rows:
        if r["latitude"] is None:
            continue
        if distance_to_polyline_m((r["latitude"], r["longitude"]), points) <= REPORT_RADIUS_M:
            found.append((r["category"], r["latitude"], r["longitude"]))
    return found


def _count_reports(found: list[tuple[str, float, float]]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for cat, _, _ in found:
        counts[cat] = counts.get(cat, 0) + 1
    return list(counts.items())


class SafetyDataClient:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(transport=transport, timeout=httpx.Timeout(22.0, connect=5.0),
                                    headers={"User-Agent": "SurakshaRoute/1.0 (route safety estimate)"})
        self._cache: dict[tuple, tuple[float, RouteContext]] = {}

    def route_context(self, points: list[list[float]]) -> RouteContext:
        ctx = RouteContext()
        line = simplify_polyline(points, tolerance_m=25, max_points=MAX_QUERY_POINTS)
        ctx.length_km = _route_length_km(points)
        try:
            ctx.report_points = _community_reports(points)
            ctx.reports = _count_reports(ctx.report_points)
        except Exception:  # reports are a bonus, never a reason to fail
            log.exception("community report lookup failed")

        lats = [p[0] for p in line]
        lons = [p[1] for p in line]
        if max(lats) - min(lats) > MAX_BBOX_DEGREES or max(lons) - min(lons) > MAX_BBOX_DEGREES:
            ctx.notes.append("This trip is too long for a detailed map-data check.")
            return ctx

        key = tuple((round(p[0], 4), round(p[1], 4)) for p in line)
        import time
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < 6 * 3600:
            cached = hit[1]
            cached.report_points = ctx.report_points  # reports change faster than map data
            cached.reports = ctx.reports
            return cached

        try:
            response = self._client.post(settings.overpass_url, data={"data": build_query(line)})
            if response.status_code != 200:
                raise httpx.HTTPError(f"HTTP {response.status_code}")
            elements = response.json().get("elements", [])
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Overpass lookup failed: %s", type(exc).__name__)
            ctx.notes.append("Live map data could not be loaded, so this score uses road types and time only.")
            return ctx

        ctx.available = True
        _classify(elements, ctx)
        ctx.elements = [e for e in elements if element_position(e)][:3000]
        if len(self._cache) > 200:
            self._cache.clear()
        self._cache[key] = (time.monotonic(), ctx)
        return ctx


# ---------------------------------------------------------------------------
# Scoring: every point added or removed is listed so the user can see why
# ---------------------------------------------------------------------------
def score_factors(ctx: RouteContext | None, dark: bool) -> list[dict]:
    """Return [{label, points, detail}] adjustments on top of the road-type score."""
    factors: list[dict] = []
    if dark:
        factors.append({"label": "After dark", "points": -8, "detail": "The sun is down at this time and place."})
    if ctx is None:
        return factors

    if ctx.available:
        share, density = ctx.lit_share, ctx.lamps_per_km
        if share is not None:
            pts = round((share - 0.5) * (24 if dark else 6))
            factors.append({"label": "Street lighting", "points": pts,
                            "detail": f"{round(share * 100)}% of mapped road sections are tagged as lit."})
        if density is not None and (dark or density < 3):
            pts = 5 if density >= 15 else 2 if density >= 6 else (-4 if dark and ctx.has_lighting_data else 0)
            if pts:
                factors.append({"label": "Street lamps", "points": pts, "detail": f"About {density:.0f} mapped lamps per km."})
        if not ctx.has_lighting_data:
            factors.append({"label": "Lighting unknown", "points": 0,
                            "detail": "No lighting data is mapped here. That is not the same as unlit."})
        if ctx.help_points:
            factors.append({"label": "Help nearby", "points": min(6, 3 + ctx.police * 2),
                            "detail": f"{ctx.help_points} police station, hospital or pharmacy within 150 m of the route."})
        if ctx.shops and dark:
            factors.append({"label": "Shops on the way", "points": 2, "detail": "Shops may still be open. Not checked."})
        if ctx.nightlife:
            factors.append({"label": "Bars or alcohol outlets", "points": -(4 if dark else 1),
                            "detail": f"{ctx.nightlife} within 100 m. Can mean more late-night crowding."})
        if ctx.derelict:
            factors.append({"label": "Abandoned or construction land", "points": -min(8, 4 * ctx.derelict),
                            "detail": f"{ctx.derelict} such place(s) next to the route."})

    if ctx.reports:
        total = sum(REPORT_WEIGHT.get(cat, 2) * n for cat, n in ctx.reports)
        n_reports = sum(n for _, n in ctx.reports)
        factors.append({"label": "Reports from users", "points": -min(12, total),
                        "detail": f"{n_reports} issue report(s) near this route in the last {REPORT_LOOKBACK_DAYS} days."})
    return factors


def lighting_coverage_pct(ctx: RouteContext | None) -> int | None:
    if ctx and ctx.available and ctx.lit_share is not None:
        return round(ctx.lit_share * 100)
    return None


_client: SafetyDataClient | None = None


def get_client() -> SafetyDataClient:
    global _client
    if _client is None:
        _client = SafetyDataClient()
    return _client


def set_client(client: SafetyDataClient | None) -> None:
    global _client
    _client = client


# ---------------------------------------------------------------------------
# Facilities to draw on the map
# ---------------------------------------------------------------------------
FACILITY_LIMIT = 40


def facilities_for(points: list[list[float]], ctx: RouteContext | None) -> list[dict]:
    """Police stations, hospitals, pharmacies, bus stops and shops next to the route."""
    if ctx is None or not ctx.available:
        return []
    kinds = {
        "police": ("police", "Police station"),
        "hospital": ("hospital", "Hospital"),
        "clinic": ("hospital", "Clinic"),
        "pharmacy": ("kiosk", "Pharmacy"),
    }
    out = []
    for el in ctx.elements:
        tags = el.get("tags") or {}
        pos = element_position(el)
        if pos is None:
            continue
        kind = None
        if tags.get("amenity") in kinds:
            kind = kinds[tags["amenity"]]
        elif tags.get("highway") == "bus_stop":
            kind = ("transit", "Bus stop")
        elif tags.get("shop") in ("convenience", "supermarket", "mall"):
            kind = ("kiosk", "Shop")
        if kind is None:
            continue
        away = distance_to_polyline_m(pos, points)
        out.append({
            "id": f"{el.get('type', 'n')}-{el.get('id')}",
            "type": kind[0],
            "typeLabel": kind[1],
            "name": str(tags.get("name") or kind[1])[:80],
            "hours": str(tags.get("opening_hours") or "Hours not mapped")[:80],
            "distanceText": f"About {round(away / 10) * 10} m from the route",
            "coords": [pos[0], pos[1]],
            "_away": away,
            "_prio": 0 if kind[0] in ("police", "hospital") else 1,
        })
    # Keep the important ones first, then the closest.
    out.sort(key=lambda f: (f["_prio"], f["_away"]))
    out = out[:FACILITY_LIMIT]
    for f in out:
        f.pop("_away"), f.pop("_prio")
    return out


# ---------------------------------------------------------------------------
# Segment-by-segment detail
# ---------------------------------------------------------------------------
def _cumulative_m(points: list[list[float]]) -> list[float]:
    from geo import haversine_m
    cum = [0.0]
    for a, b in zip(points, points[1:]):
        cum.append(cum[-1] + haversine_m(tuple(a), tuple(b)))
    return cum


def _lighting_label(ctx: RouteContext) -> str:
    share, density = ctx.lit_share, ctx.lamps_per_km
    if share is not None:
        return "Well lit" if share >= 0.7 else "Partly lit" if share >= 0.35 else "Poorly lit"
    if density is not None and ctx.lamps >= 3:
        return "Well lit" if density >= 10 else "Some lamps"
    return "Unknown"


def build_segments(points: list[list[float]], waytypes: list, ctx: RouteContext | None,
                   dark: bool, max_segments: int = 8) -> list[dict]:
    """Cut the route into pieces and score each one with the same rules as the whole route."""
    import maps

    if len(points) < 2:
        return []
    cum = _cumulative_m(points)
    total_m = cum[-1]
    if total_m < 50:
        return []
    count = max(1, min(max_segments, int(total_m // 400) or 1))
    bounds = [0]
    for k in range(1, count):
        target = total_m * k / count
        idx = next((i for i, c in enumerate(cum) if c >= target), len(points) - 1)
        if idx > bounds[-1]:
            bounds.append(idx)
    if bounds[-1] != len(points) - 1:
        bounds.append(len(points) - 1)

    spans = []
    for t in waytypes:
        try:
            spans.append((int(t[0]), int(t[1]), int(t[2])))
        except (TypeError, ValueError, IndexError):
            continue

    seg_slices = [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]
    seg_points = [points[a:b + 1] for a, b in seg_slices]

    # Give every mapped element / report to the nearest segment (within 200 m).
    assigned: list[list[dict]] = [[] for _ in seg_slices]
    reports_by: list[list[tuple[str, float, float]]] = [[] for _ in seg_slices]
    if ctx is not None and ctx.available:
        for el in ctx.elements:
            pos = element_position(el)
            best = min(range(len(seg_points)), key=lambda i: distance_to_polyline_m(pos, seg_points[i]))
            if distance_to_polyline_m(pos, seg_points[best]) <= 200:
                assigned[best].append(el)
    if ctx is not None:
        for rep in ctx.report_points:
            best = min(range(len(seg_points)), key=lambda i: distance_to_polyline_m((rep[1], rep[2]), seg_points[i]))
            reports_by[best].append(rep)

    segments = []
    for i, ((a, b), pts) in enumerate(zip(seg_slices, seg_points)):
        length_m = cum[b] - cum[a]
        main = isolated = covered = 0
        for s0, s1, kind in spans:
            overlap = max(0, min(b, s1) - max(a, s0))
            covered += overlap
            if overlap and kind in maps._MAIN_ROADS:
                main += overlap
            elif overlap and kind in maps._ISOLATED:
                isolated += overlap
        main_share = main / covered if covered else 0.0
        isolated_share = isolated / covered if covered else 0.0
        base = 62 + 25 * main_share - 22 * isolated_share

        seg_ctx = None
        if ctx is not None:
            seg_ctx = RouteContext(available=ctx.available, length_km=length_m / 1000)
            _classify(assigned[i], seg_ctx)
            seg_ctx.reports = _count_reports(reports_by[i])
        factors = score_factors(seg_ctx, dark)
        score = int(max(25, min(95, round(base + sum(f["points"] for f in factors)))))
        worst = [f for f in factors if f["points"] < 0 and f["label"] != "After dark"]
        worst.sort(key=lambda f: f["points"])
        notes = [f["label"] + ": " + f["detail"] for f in worst[:2]]
        if isolated_share >= 0.4:
            notes.append("Mostly paths or tracks, which can be quiet.")
        segments.append({
            "name": f"{cum[a] / 1000:.1f} to {cum[b] / 1000:.1f} km",
            "lengthKm": round(length_m / 1000, 2),
            "score": score,
            "risk": maps.risk_level(score),
            "lighting": _lighting_label(seg_ctx) if seg_ctx is not None else "Unknown",
            "notes": notes,
            "path": simplify_polyline(pts, tolerance_m=10, max_points=120),
        })
    return segments
