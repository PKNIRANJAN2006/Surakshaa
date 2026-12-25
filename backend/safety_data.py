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
import threading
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


PROFILE_SAMPLES = 12


def darkness_profile(points: list[list[float]], travel_datetime: str | None, duration_s: float) -> list[bool]:
    """Is it dark at each stretch of the trip, at the time you would actually be there?

    The route is sampled evenly; the clock time at each sample is the departure time plus the
    share of the trip travelled so far. A trip that starts at dusk is partly lit and partly dark.
    """
    if not points:
        return []
    depart = parse_local_time(travel_datetime)
    n = min(PROFILE_SAMPLES, len(points))
    out = []
    for k in range(n):
        frac = (k + 0.5) / n
        p = points[min(len(points) - 1, int(frac * len(points)))]
        when = depart + timedelta(seconds=duration_s * frac)
        out.append(solar_elevation_deg(when, p[0], p[1]) < -3)
    return out


def dark_share(profile: list[bool]) -> float:
    return sum(profile) / len(profile) if profile else 0.0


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
    stations: int = 0                       # railway, metro and bus stations
    fuel: int = 0                           # petrol stations
    eateries: int = 0                       # restaurants, cafes, cinemas, markets
    cameras: int = 0                        # mapped CCTV / surveillance
    open24: int = 0                         # places whose opening_hours is tagged 24/7
    active_land: int = 0                    # residential, commercial, retail land use
    quiet_land: int = 0                     # farmland, forest, quarry, industrial, military
    reports: list[tuple[str, int]] = field(default_factory=list)  # (category, count)
    notes: list[str] = field(default_factory=list)
    # Kept so the route can be cut into segments and facilities shown on the map.
    elements: list[dict] = field(default_factory=list)        # raw OSM elements with a position
    report_points: list[tuple[str, float, float]] = field(default_factory=list)
    sampled_km: float | None = None         # long trips: how much of the route was actually checked
    total_km: float = 0.0

    @property
    def lit_share(self) -> float | None:
        tagged = self.lit_ways + self.unlit_ways
        return self.lit_ways / tagged if tagged >= 3 else None

    @property
    def lamps_per_km(self) -> float | None:
        return self.lamps / self.length_km if self.length_km > 0.2 else None

    @property
    def activity_per_km(self) -> float | None:
        """Places people go to (shops, food, stops, stations, petrol) per km of route."""
        if self.length_km <= 0.2:
            return None
        return (self.shops + self.eateries + self.bus_stops + self.stations + self.fuel) / self.length_km

    @property
    def mapped_places(self) -> int:
        return (self.lamps + self.lit_ways + self.unlit_ways + self.shops + self.eateries + self.bus_stops
                + self.stations + self.fuel + self.help_points + self.nightlife + self.cameras)

    @property
    def has_lighting_data(self) -> bool:
        return self.lit_share is not None or self.lamps >= 3


def _route_length_km(points: list[list[float]]) -> float:
    from geo import haversine_m
    return sum(haversine_m(tuple(a), tuple(b)) for a, b in zip(points, points[1:])) / 1000


def build_query(lines: list[list[list[float]]] | list[list[float]], timeout: int = 20) -> str:
    """One Overpass union around one polyline, or around several sample windows of a long route."""
    if lines and isinstance(lines[0][0], (int, float)):
        lines = [lines]  # a single polyline was given
    parts = []
    for pts in lines:
        line = ",".join(f"{p[0]:.5f},{p[1]:.5f}" for p in pts)
        parts.extend([
            f'node(around:40,{line})["highway"="street_lamp"];',
            f'way(around:25,{line})["highway"]["lit"];',
            f'nwr(around:150,{line})["amenity"~"^(police|hospital|clinic|pharmacy)$"];',
            f'nwr(around:100,{line})["shop"~"^(convenience|supermarket|mall)$"];',
            f'nwr(around:100,{line})["amenity"~"^(bar|pub|nightclub)$"];',
            f'nwr(around:100,{line})["shop"="alcohol"];',
            f'nwr(around:60,{line})["abandoned"];',
            f'nwr(around:50,{line})["highway"="construction"];',
            f'nwr(around:60,{line})["landuse"~"^(construction|brownfield)$"];',
            f'node(around:60,{line})["highway"="bus_stop"];',
            f'nwr(around:150,{line})["railway"~"^(station|halt)$"];',
            f'nwr(around:150,{line})["amenity"="bus_station"];',
            f'nwr(around:100,{line})["amenity"="fuel"];',
            f'nwr(around:100,{line})["amenity"~"^(restaurant|cafe|fast_food|cinema|marketplace)$"];',
            f'node(around:60,{line})["man_made"="surveillance"];',
            f'nwr(around:30,{line})["landuse"~"^(residential|commercial|retail|farmland|forest|quarry|industrial|military)$"];',
            f'nwr(around:30,{line})["natural"="wood"];',
        ])
    return f"[out:json][timeout:{timeout}];(" + "".join(parts) + ");out tags center;"


def _point_at(points: list[list[float]], cum: list[float], d: float) -> list[float]:
    """The position d metres along the route."""
    for i in range(1, len(points)):
        if cum[i] >= d:
            span = cum[i] - cum[i - 1]
            t = (d - cum[i - 1]) / span if span > 0 else 0.0
            a, b = points[i - 1], points[i]
            return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
    return list(points[-1])


SAMPLE_WINDOWS = 14
WINDOW_KM = 1.2


def sample_windows(points: list[list[float]], windows: int = SAMPLE_WINDOWS, window_km: float = WINDOW_KM
                   ) -> tuple[list[list[list[float]]], float]:
    """Evenly spaced short stretches of a long route. Returns (stretches, km covered)."""
    cum = _cumulative_m(points)
    total = cum[-1]
    half = window_km * 500
    out, covered = [], 0.0
    for k in range(windows):
        centre = total * (k + 0.5) / windows
        lo, hi = max(0.0, centre - half), min(total, centre + half)
        # Long straight stretches have few vertices, so interpolate the ends of the window.
        piece = [_point_at(points, cum, lo)]
        piece += [p for p, c in zip(points, cum) if lo < c < hi]
        piece.append(_point_at(points, cum, hi))
        piece = simplify_polyline(piece, tolerance_m=25, max_points=8)
        if len(piece) < 2:
            continue
        out.append(piece)
        covered += hi - lo
    return out, covered / 1000


def element_position(el: dict) -> tuple[float, float] | None:
    if "lat" in el and "lon" in el:
        return float(el["lat"]), float(el["lon"])
    center = el.get("center")
    if center and "lat" in center and "lon" in center:
        return float(center["lat"]), float(center["lon"])
    return None


def is_open_24_7(tags: dict) -> bool:
    return "24/7" in str(tags.get("opening_hours", "")).replace(" ", "")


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
        if tags.get("railway") in ("station", "halt") or amenity == "bus_station":
            ctx.stations += 1
        if amenity == "fuel":
            ctx.fuel += 1
        if amenity in ("restaurant", "cafe", "fast_food", "cinema", "marketplace"):
            ctx.eateries += 1
        if tags.get("man_made") == "surveillance":
            ctx.cameras += 1
        if is_open_24_7(tags):
            ctx.open24 += 1
        landuse = tags.get("landuse")
        if landuse in ("residential", "commercial", "retail"):
            ctx.active_land += 1
        elif landuse in ("farmland", "forest", "quarry", "industrial", "military") or tags.get("natural") == "wood":
            ctx.quiet_land += 1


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
        self._client = httpx.Client(transport=transport, timeout=httpx.Timeout(32.0, connect=5.0),
                                    headers={"User-Agent": "SurakshaRoute/1.0 (route safety estimate)"})
        self._cache: dict[tuple, tuple[float, RouteContext]] = {}
        self._slots = threading.Semaphore(2)

    def _overpass(self, query: str) -> list[dict]:
        """Try each configured Overpass server in turn; the public ones are often busy."""
        last: Exception = httpx.HTTPError("no Overpass server configured")
        for url in [u.strip() for u in settings.overpass_url.split(",") if u.strip()]:
            try:
                with self._slots:  # the public servers refuse more than a couple of parallel requests
                    response = self._client.post(url, data={"data": query})
                if response.status_code != 200:
                    raise httpx.HTTPError(f"HTTP {response.status_code}")
                return response.json().get("elements", [])
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("Overpass server %s failed: %s", url.split("/")[2] if "//" in url else url, type(exc).__name__)
                last = exc
        raise last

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
        ctx.total_km = ctx.length_km
        query_lines = None
        if max(lats) - min(lats) > MAX_BBOX_DEGREES or max(lons) - min(lons) > MAX_BBOX_DEGREES:
            # Too long for one map-data request: check evenly spaced stretches instead.
            query_lines, ctx.sampled_km = sample_windows(points)
            if not query_lines:
                ctx.notes.append("This trip is too long for a detailed map-data check.")
                return ctx
            line = [p for w in query_lines for p in w]

        key = tuple((round(p[0], 4), round(p[1], 4)) for p in line)
        import time
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < 6 * 3600:
            cached = hit[1]
            cached.report_points = ctx.report_points  # reports change faster than map data
            cached.reports = ctx.reports
            return cached

        try:
            query = build_query(query_lines, timeout=28) if query_lines else build_query(line)
            elements = self._overpass(query)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Overpass lookup failed: %s", type(exc).__name__)
            ctx.notes.append("Live map data could not be loaded, so this score uses road types and time only.")
            return ctx

        ctx.available = True
        if ctx.sampled_km:
            # Densities (lamps per km) must be measured over the part we actually looked at.
            ctx.length_km = ctx.sampled_km
            ctx.notes.append(
                f"Long trip: map data was checked for {ctx.sampled_km:.0f} km in {len(query_lines)} sample stretches "
                f"spread along the {ctx.total_km:.0f} km route, not the whole way.")
        _classify(elements, ctx)
        ctx.elements = [e for e in elements if element_position(e)][:3000]
        if len(self._cache) > 200:
            self._cache.clear()
        self._cache[key] = (time.monotonic(), ctx)
        return ctx


# ---------------------------------------------------------------------------
# Scoring: every point added or removed is listed so the user can see why
# ---------------------------------------------------------------------------
def score_factors(ctx: RouteContext | None, dark: bool | float) -> list[dict]:
    """Return [{label, points, detail}] adjustments on top of the road-type score.

    ``dark`` is the share (0 to 1) of the trip that happens after dark; True and False still work.
    Penalties for darkness grow with that share, so a trip that ends before sunset is not
    punished like one made fully at night.
    """
    d = max(0.0, min(1.0, float(dark)))
    night = d >= 0.5
    factors: list[dict] = []
    if d >= 0.05:
        detail = "The sun is down at this time and place." if d >= 0.95 else \
            f"About {round(d * 100)}% of this trip happens after dark, at the time you would be there."
        factors.append({"label": "After dark", "points": -round(8 * d), "detail": detail})
    if ctx is None:
        return factors

    if ctx.available:
        share, density = ctx.lit_share, ctx.lamps_per_km
        if share is not None:
            pts = round((share - 0.5) * (6 + 18 * d))
            factors.append({"label": "Street lighting", "points": pts,
                            "detail": f"{round(share * 100)}% of mapped road sections are tagged as lit."})
        if density is not None and (night or density < 3):
            pts = 5 if density >= 15 else 2 if density >= 6 else (-4 if night and ctx.has_lighting_data else 0)
            if pts:
                factors.append({"label": "Street lamps", "points": pts, "detail": f"About {density:.0f} mapped lamps per km."})
        if not ctx.has_lighting_data:
            factors.append({"label": "Lighting unknown", "points": 0,
                            "detail": "No lighting data is mapped here. That is not the same as unlit."})
        if ctx.help_points:
            factors.append({"label": "Help nearby", "points": min(6, 3 + ctx.police * 2),
                            "detail": f"{ctx.help_points} police station, hospital or pharmacy within 150 m of the route."})
        if ctx.shops and night:
            factors.append({"label": "Shops on the way", "points": 2, "detail": "Shops may still be open. Not checked."})
        if ctx.nightlife:
            factors.append({"label": "Bars or alcohol outlets", "points": -round(1 + 3 * d),
                            "detail": f"{ctx.nightlife} within 100 m. Can mean more late-night crowding."})
        act = ctx.activity_per_km
        if act is not None and act >= 0.5:
            pts = round(min(6, act * 1.5) * (0.6 + 0.4 * d))
            if pts:
                factors.append({"label": "People around", "points": pts,
                                "detail": f"About {act:.1f} shops, food places, stations or stops per km: more chance of people nearby."})
        elif act is not None and act < 0.3 and night and ctx.mapped_places >= 10 and ctx.length_km >= 1:
            factors.append({"label": "Very quiet stretch", "points": -3,
                            "detail": "Few places that draw people are mapped along this route, and it is dark."})
        if ctx.open24:
            factors.append({"label": "Open 24/7 places", "points": min(4, 2 * ctx.open24),
                            "detail": f"{ctx.open24} place(s) tagged as open 24 hours next to the route."})
        if ctx.cameras:
            factors.append({"label": "Cameras mapped", "points": min(3, ctx.cameras),
                            "detail": f"{ctx.cameras} surveillance camera(s) mapped near the route."})
        land = ctx.active_land + ctx.quiet_land
        if land >= 3:
            share_active = ctx.active_land / land
            factors.append({"label": "Surroundings", "points": round((share_active - 0.5) * (4 + 8 * d)),
                            "detail": f"{round(share_active * 100)}% of mapped land next to the route is homes, offices or shops "
                                      "(the rest is farmland, forest, industry or similar)."})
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
FACILITY_LIMIT = 60


def facilities_for(points: list[list[float]], ctx: RouteContext | None) -> list[dict]:
    """Police, hospitals, pharmacies, stations, petrol stations, bus stops and shops next to the route.

    ``open24`` is true only when OpenStreetMap tags the place as open 24/7. Missing hours are
    shown as "not mapped", never guessed.
    """
    if ctx is None or not ctx.available:
        return []
    kinds = {
        "police": ("police", "Police station"),
        "hospital": ("hospital", "Hospital"),
        "clinic": ("hospital", "Clinic"),
        "pharmacy": ("kiosk", "Pharmacy"),
        "fuel": ("kiosk", "Petrol station"),
        "bus_station": ("transit", "Bus station"),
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
        elif tags.get("railway") in ("station", "halt"):
            label = "Metro station" if tags.get("station") in ("subway", "light_rail") else "Railway station"
            kind = ("transit", label)
        elif tags.get("highway") == "bus_stop":
            kind = ("transit", "Bus stop")
        elif tags.get("shop") in ("convenience", "supermarket", "mall"):
            kind = ("kiosk", "Shop")
        if kind is None:
            continue
        away = distance_to_polyline_m(pos, points)
        open24 = is_open_24_7(tags)
        important = kind[0] in ("police", "hospital") or kind[1] in ("Railway station", "Metro station", "Bus station")
        out.append({
            "id": f"{el.get('type', 'n')}-{el.get('id')}",
            "type": kind[0],
            "typeLabel": kind[1],
            "name": str(tags.get("name") or kind[1])[:80],
            "hours": "Open 24/7 (from OpenStreetMap)" if open24 else str(tags.get("opening_hours") or "Hours not mapped")[:80],
            "open24": open24,
            "distanceText": f"About {round(away / 10) * 10} m from the route",
            "coords": [pos[0], pos[1]],
            "_away": away,
            "_prio": 0 if important else 1 if open24 else 2,
        })
    # Important places and 24/7 places first, then the closest.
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
                   dark: bool | float, max_segments: int = 8, dark_profile: list[bool] | None = None) -> list[dict]:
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
        seg_dark = dark
        if dark_profile:
            mid = (cum[a] + cum[b]) / 2 / total_m
            seg_dark = dark_profile[min(len(dark_profile) - 1, int(mid * len(dark_profile)))]
        factors = score_factors(seg_ctx, seg_dark)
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
            "dark": bool(seg_dark) if isinstance(seg_dark, bool) or dark_profile else None,
            "notes": notes,
            "path": simplify_polyline(pts, tolerance_m=10, max_points=120),
        })
    return segments