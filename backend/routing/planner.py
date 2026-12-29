"""Builds a trip plan: routes -> checkpoints -> weather -> risk -> ranking,
plus a corridor heatmap for the 0-48 h forecast slider."""
from datetime import datetime, timedelta, timezone

from . import geo, services
from .risk import Risk, assess, explain_choice, score_route

HEATMAP_HOURS = 48
HEATMAP_SPACING_MI = 25  # along-route spacing of heatmap cells
HEATMAP_SIDE_MI = 20  # corridor half-width
HEATMAP_MAX_POINTS = 240


def _thin(points, max_points=1500):
    """Fewer vertices for the browser; the map does not need every node."""
    step = max(len(points) // max_points, 1)
    thin = points[::step]
    if thin[-1] != points[-1]:
        thin.append(points[-1])
    return [[round(lat, 5), round(lon, 5)] for lat, lon in thin]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def build_route(rt, departure: datetime, interval_mi: float, load_lb: float):
    samples, total_mi = geo.sample_every(rt["points"], interval_mi)
    duration = rt["duration_s"]
    # ETA at each checkpoint: share of the route's own drive time, by distance.
    etas = [departure + timedelta(seconds=duration * (mi / total_mi if total_mi else 0)) for mi, _ in samples]
    wx = services.weather_at([(p, t) for (_, p), t in zip(samples, etas)])

    checkpoints = []
    for (mile, (lat, lon)), eta, w in zip(samples, etas, wx):
        if w is None:
            level, reasons, wind, rain, snow = None, [], None, None, None
        else:
            wind, rain, snow = w
            a = assess(wind, rain, snow, load_lb)
            level, reasons = a.level, a.reasons
        checkpoints.append(
            {
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "mile": round(mile, 1),
                "eta": _iso(eta),
                "wind_mph": None if wind is None else round(wind, 1),
                "rain_in_hr": None if rain is None else round(rain, 3),
                "snow_in_hr": None if snow is None else round(snow, 3),
                "level": None if level is None else int(level),
                "label": "No forecast" if level is None else level.label,
                "reasons": reasons,
            }
        )

    # Each stretch between two checkpoints takes the worse of its two ends,
    # so a hazard is never averaged away. Missing forecasts count as Low.
    seg_miles, seg_levels = [], []
    for c1, c2 in zip(checkpoints, checkpoints[1:]):
        seg_miles.append(c2["mile"] - c1["mile"])
        seg_levels.append(max(c1["level"] or 0, c2["level"] or 0))
    score = score_route(seg_miles, seg_levels, duration)

    return {
        "geometry": _thin(rt["points"]),
        "distance_mi": round(total_mi, 1),
        "duration_s": round(duration),
        "departure": _iso(departure),
        "arrival": _iso(departure + timedelta(seconds=duration)),
        "checkpoints": checkpoints,
        "summary": {
            "miles_by_level": {Risk(k).label: round(v, 1) for k, v in score.miles_by_level.items()},
            "avg_risk": round(score.avg_risk, 2),
            "max_level": max(seg_levels) if seg_levels else 0,
            "missing_forecast": sum(1 for c in checkpoints if c["level"] is None),
        },
        "_score": score,
    }


def build_heatmap(routes, departure: datetime, load_lb: float):
    """Risk at points across a corridor around all routes for each hour
    0..48 after departure. The frontend swaps hours without new requests."""
    pts = []
    for rt in routes:
        cum = geo.cumulative(rt["points"])
        total = cum[-1]
        d = 0.0
        while d <= total:
            p = geo.point_at(rt["points"], cum, d)
            q = geo.point_at(rt["points"], cum, min(d + 1, total))
            head = geo.bearing(p, q) if p != q else 0
            pts.append(p)
            for side in (90, -90):
                pts.append(geo.offset_point(p, head + side, HEATMAP_SIDE_MI))
            d += HEATMAP_SPACING_MI
    # De-duplicate to forecast cells; overlapping routes share cells.
    cells = list(dict.fromkeys((round(lat, 1), round(lon, 1)) for lat, lon in pts))
    if len(cells) > HEATMAP_MAX_POINTS:
        step = len(cells) / HEATMAP_MAX_POINTS
        cells = [cells[int(i * step)] for i in range(HEATMAP_MAX_POINTS)]

    stamps, grid = services.weather_series(cells, departure, HEATMAP_HOURS)
    frames = []
    for row in grid:
        frame = []
        for w in row:
            if w is None:
                frame.append(None)
            else:
                frame.append(int(assess(w[0], w[1], w[2], load_lb).level))
        frames.append(frame)
    return {
        "points": [[lat, lon] for lat, lon in cells],
        "hours": [_iso(datetime.fromtimestamp(ts, tz=timezone.utc)) for ts in stamps],
        "levels": frames,
    }


def plan_trip(origin_q: str, dest_q: str, departure: datetime, load_lb: float, interval_mi: float):
    origin = services.geocode(origin_q)
    dest = services.geocode(dest_q)
    raw = services.get_routes(origin, dest, wanted=3)
    routes = [build_route(rt, departure, interval_mi, load_lb) for rt in raw]

    order = sorted(range(len(routes)), key=lambda i: routes[i]["_score"].sort_key())
    best = order[0]
    reason = explain_choice(routes[best]["_score"], [routes[i]["_score"] for i in order[1:]])
    for rank, i in enumerate(order, start=1):
        routes[i]["rank"] = rank
        routes[i]["recommended"] = i == best
    routes[best]["reason"] = reason
    for i, r in enumerate(routes):
        r["id"] = i
        r["name"] = f"Route {chr(65 + i)}"
        del r["_score"]

    return {
        "origin": origin,
        "destination": dest,
        "load_lb": load_lb,
        "interval_mi": interval_mi,
        "routes": routes,
        "heatmap": build_heatmap(raw, departure, load_lb),
    }
