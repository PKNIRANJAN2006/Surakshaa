"""Safety score for a route (or one stretch of it).

The score is not a pile of +/- points added to a base number. Each side of safety is rated 0-100 on
its own (roads, lighting, weather, people and help nearby, shelter, surroundings, mobile signal,
community reports). The route score is their weighted average, pulled down towards the weakest
one: a long dark, unlit stretch is not rescued by a well-lit main road elsewhere.

Weights depend on the trip. After dark, lighting and mobile signal count for more. In rain, wind
or fog, weather counts, and shelter counts too, so rain with nowhere to step in lowers the score.

A side with no data (no map data, no forecast) is left out rather than guessed, and the weights of
the rest are rescaled. Every number here is an estimate from open map data, not crime statistics.
"""
from __future__ import annotations

NEUTRAL = 70.0          # a side scoring 70 neither helps nor hurts in the "points" shown to the user
WEAKEST_LINK = 0.3      # how far the score is pulled towards the weakest side
DAY_LIGHT_SCORE = 88.0


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def score_route(*, main: float, isolated: float, unpaved: float = 0.0, ctx=None, dark: float = 0.0,
                wx: dict | None = None, mode: str = "walking", length_km: float | None = None) -> dict:
    """Return {"score", "factors", "dimensions"}.

    ``main``/``isolated``/``unpaved`` are shares (0-1) of the route. ``dark`` is the share of the
    trip after dark. ``wx`` is weather.assess() output. ``ctx`` is a safety_data.RouteContext.
    """
    d = _clamp(float(dark), 0.0, 1.0)
    night = d >= 0.5
    have_map = ctx is not None and getattr(ctx, "available", False)
    km = length_km if length_km is not None else (ctx.length_km if have_map else 0.0)
    dims: list[dict] = []

    def add(key: str, label: str, score: float, weight: float, detail: str) -> None:
        if weight > 0:
            dims.append({"key": key, "label": label, "score": round(_clamp(score)), "weight": weight, "detail": detail})

    # 1. Roads
    roads = 40 + 55 * main - 60 * isolated - 50 * unpaved
    bits = [f"{round(main * 100)}% on main roads and streets"]
    if isolated >= 0.05:
        bits.append(f"{round(isolated * 100)}% on paths or tracks")
    if unpaved >= 0.05:
        bits.append(f"{round(unpaved * 100)}% unpaved")
    add("roads", "Road type", _clamp(roads, 10, 100), 0.24, ", ".join(bits) + ".")

    # 2. Lighting: daylight for the part of the trip before sunset, lamps and lit roads for the rest
    night_s = 50.0
    light_note = "No lighting data is mapped here, so night lighting is treated as uncertain."
    if have_map:
        share, density = ctx.lit_share, ctx.lamps_per_km
        if share is not None:
            night_s = 12 + 80 * share + (6 if (density or 0) >= 15 else 3 if (density or 0) >= 6 else 0)
            light_note = f"{round(share * 100)}% of mapped road sections are tagged as lit."
        elif density is not None and ctx.lamps >= 3:
            night_s = 40 + min(45, density * 3)
            light_note = f"About {density:.0f} mapped street lamps per km."
    light = (1 - d) * DAY_LIGHT_SCORE + d * night_s
    if d < 0.05:
        detail = "Daylight for the whole trip."
    elif d > 0.95:
        detail = "The sun is down for the whole trip. " + light_note
    else:
        detail = f"{round(d * 100)}% of the trip is after dark, at the time you would be there. " + light_note
    add("lighting", "Daylight and lighting", light, 0.10 + 0.14 * d, detail)

    # 3. Weather
    severity = 0.0
    if wx and wx.get("available"):
        severity = float(wx.get("severity", 0.0))
        reasons = wx.get("reasons") or []
        add("weather", "Weather", 100 - float(wx.get("penalty", 0.0)), 0.12,
            "; ".join(reasons) if reasons else "No rain, fog or strong wind forecast.")

    if have_map and km >= 0.2:
        # 4. People and help nearby
        act = ctx.activity_per_km or 0.0
        people = 25 + min(40, act * 12) + min(22, 11 * ctx.help_points) + min(12, 6 * ctx.open24) \
            + min(6, 3 * ctx.cameras) + (5 if ctx.stations else 0)
        quiet = night and act < 0.3 and ctx.mapped_places >= 10 and km >= 1
        if quiet:
            people -= 12
        parts = [f"{act:.1f} shops, food places, stations or stops per km"]
        if ctx.help_points:
            parts.append(f"{ctx.help_points} police, hospital or pharmacy within 150 m")
        if ctx.open24:
            parts.append(f"{ctx.open24} tagged open 24/7")
        if ctx.cameras:
            parts.append(f"{ctx.cameras} camera(s) mapped")
        if quiet:
            parts.append("very quiet for a dark trip")
        add("people", "People and help nearby", _clamp(people, 10, 100), 0.18, ", ".join(parts) + ".")

        # 5. Shelter: matters when the weather is bad
        if severity >= 0.1:
            places = (ctx.bus_stops + ctx.stations + ctx.shops + ctx.eateries + ctx.fuel + ctx.open24
                      + ctx.help_points) / km
            add("shelter", "Shelter from weather", _clamp(20 + 12 * places, 15, 100), 0.18 * severity,
                f"About {places:.1f} places per km where you could step in out of the weather. "
                "Bad weather with nowhere to shelter lowers the score.")

        # 6. Surroundings
        s_score, s_bits = 70.0, []
        land = ctx.active_land + ctx.quiet_land
        if land >= 3:
            active = ctx.active_land / land
            s_score += (active - 0.5) * (30 + 20 * d)
            s_bits.append(f"{round(active * 100)}% of nearby land is homes, offices or shops")
        if ctx.nightlife:
            s_score -= (4 + 8 * d) * min(3, ctx.nightlife) / 3 * 2
            s_bits.append(f"{ctx.nightlife} bar or alcohol outlet(s)")
        if ctx.derelict:
            s_score -= min(35, 15 * ctx.derelict)
            s_bits.append(f"{ctx.derelict} abandoned or construction site(s)")
        add("surroundings", "Surroundings", _clamp(s_score, 10, 100), 0.08,
            (", ".join(s_bits) + ".") if s_bits else "Nothing notable mapped beside the road.")

        # 7. Mobile signal (estimate)
        density = ctx.mapped_places / km
        quiet_share = ctx.quiet_land / land if land else 0.0
        signal = _clamp(25 + 5 * min(density, 14) - 35 * isolated - 20 * quiet_share, 10, 95)
        add("signal", "Mobile signal (estimate)", signal, 0.06 + 0.06 * d,
            "Estimated from how built-up the area is, not from a coverage map. "
            + ("Likely patchy: few buildings or services mapped here." if signal < 50 else
               "Built-up areas usually have better coverage." if signal >= 70 else "Coverage may vary."))

    total_w = sum(x["weight"] for x in dims)
    for x in dims:
        x["weight"] = x["weight"] / total_w
    mean = sum(x["weight"] * x["score"] for x in dims)
    weakest = min(dims, key=lambda x: x["score"])
    raw = (1 - WEAKEST_LINK) * mean + WEAKEST_LINK * weakest["score"]
    # Recent reports from other travellers (broken lights, harassment) scale the score down directly,
    # so they cannot be hidden by a good average. Each report counts, up to a quarter of the score.
    reports = ctx.report_count if have_map else 0
    cut = min(0.25, 0.07 * reports)
    score = int(round(_clamp(raw * (1 - cut), 20, 97)))

    factors = []
    for x in dims:
        pts = round((1 - WEAKEST_LINK) * x["weight"] * (x["score"] - NEUTRAL))
        factors.append({"label": x["label"], "points": pts, "detail": x["detail"],
                        "dimensionScore": x["score"], "weightPct": round(x["weight"] * 100)})
    wl = round(WEAKEST_LINK * (weakest["score"] - NEUTRAL))
    if wl:
        factors.append({"label": f"Weakest link: {weakest['label']}", "points": wl,
                        "detail": "The score is pulled towards the weakest side, so one bad stretch is not hidden by good ones.",
                        "dimensionScore": weakest["score"], "weightPct": round(WEAKEST_LINK * 100)})
    report_dim = []
    if reports:
        report_dim = [{"key": "reports", "label": "Community reports", "score": max(10, 60 - 15 * reports), "weightPct": 0,
                       "detail": f"{reports} recent report(s) of poor lighting, harassment or similar near the route "
                                 f"lower the score by {round(cut * 100)}%."}]
        factors.append({"label": "Community reports", "points": -round(raw * cut), "detail": report_dim[0]["detail"],
                        "dimensionScore": report_dim[0]["score"], "weightPct": 0})
    return {
        "score": score,
        "factors": factors,
        "dimensions": [{"key": x["key"], "label": x["label"], "score": x["score"], "weightPct": round(x["weight"] * 100),
                        "detail": x["detail"]} for x in dims] + report_dim,
        "weakest": weakest["label"],
    }