"""Small geometry helpers (no external services)."""
from __future__ import annotations

import math

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d_lat, d_lon = lat2 - lat1, lon2 - lon1
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def _to_xy(point: tuple[float, float], ref_lat: float) -> tuple[float, float]:
    """Flat local projection in metres. Accurate enough over a city-sized route."""
    x = math.radians(point[1]) * EARTH_RADIUS_M * math.cos(math.radians(ref_lat))
    y = math.radians(point[0]) * EARTH_RADIUS_M
    return x, y


def _point_segment_distance(p, a, b) -> float:
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def distance_to_polyline_m(point: tuple[float, float], polyline: list[list[float]]) -> float | None:
    """Shortest distance in metres from ``point`` to the line through ``polyline``."""
    if not polyline:
        return None
    ref_lat = point[0]
    p = _to_xy(point, ref_lat)
    xy = [_to_xy((q[0], q[1]), ref_lat) for q in polyline]
    if len(xy) == 1:
        return math.hypot(p[0] - xy[0][0], p[1] - xy[0][1])
    return min(_point_segment_distance(p, xy[i], xy[i + 1]) for i in range(len(xy) - 1))


def simplify_polyline(points: list[list[float]], tolerance_m: float = 5.0, max_points: int = 800) -> list[list[float]]:
    """Ramer-Douglas-Peucker, then even sampling if it is still too long."""
    if len(points) <= 2:
        return [list(p) for p in points]
    ref_lat = points[0][0]
    xy = [_to_xy((p[0], p[1]), ref_lat) for p in points]
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        worst, index = 0.0, -1
        for i in range(start + 1, end):
            d = _point_segment_distance(xy[i], xy[start], xy[end])
            if d > worst:
                worst, index = d, i
        if index != -1 and worst > tolerance_m:
            keep[index] = True
            stack.extend([(start, index), (index, end)])
    result = [list(p) for p, k in zip(points, keep) if k]
    if len(result) > max_points:
        step = (len(result) - 1) / (max_points - 1)
        result = [result[round(i * step)] for i in range(max_points)]
    return result
