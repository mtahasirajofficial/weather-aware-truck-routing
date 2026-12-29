"""Clients for the third-party APIs: geocoding, routing and weather.

- Geocoding: Nominatim (OpenStreetMap), no key needed.
- Routing: OpenRouteService truck profile (driving-hgv) when ORS_API_KEY is
  set, otherwise the public OSRM server. Both return GeoJSON-like lines.
- Weather: Open-Meteo hourly forecast, no key, many locations per request.
"""
import logging
import math
import re
import time
from datetime import datetime, timedelta, timezone

import requests
from django.conf import settings

from . import geo

log = logging.getLogger(__name__)
TIMEOUT = 20
_session = requests.Session()
_session.headers["User-Agent"] = settings.HTTP_USER_AGENT


class ServiceError(Exception):
    """A third-party call failed in a way the user should hear about."""


# ---------------------------------------------------------------- geocoding
_LATLON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")
_geo_cache: dict = {}


def geocode(query: str):
    """Return {'name', 'lat', 'lon'} for a place name or a "lat,lon" string."""
    m = _LATLON.match(query)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        return {"name": query.strip(), "lat": lat, "lon": lon}
    key = query.strip().lower()
    if key in _geo_cache:
        return _geo_cache[key]
    try:
        r = _session.get(
            f"{settings.NOMINATIM_URL}/search",
            params={"q": query, "format": "json", "limit": 1, "countrycodes": "us,ca"},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        hits = r.json()
    except requests.RequestException as exc:
        raise ServiceError(f"Geocoding failed: {exc}") from exc
    if not hits:
        raise ServiceError(f'Could not find "{query}". Try a city and state, e.g. "Dallas, TX".')
    hit = hits[0]
    result = {"name": hit.get("display_name", query), "lat": float(hit["lat"]), "lon": float(hit["lon"])}
    _geo_cache[key] = result
    return result


# ----------------------------------------------------------------- routing
def _osrm(coords):
    """coords: [(lat, lon), ...]. Returns list of {'points', 'distance_m', 'duration_s'}."""
    path = ";".join(f"{lon},{lat}" for lat, lon in coords)
    params = {"overview": "full", "geometries": "geojson"}
    if len(coords) == 2:
        params["alternatives"] = "3"
    try:
        r = _session.get(f"{settings.OSRM_URL}/route/v1/driving/{path}", params=params, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as exc:
        raise ServiceError(f"Routing failed: {exc}") from exc
    if data.get("code") != "Ok":
        raise ServiceError(f"Routing failed: {data.get('message', data.get('code'))}")
    return [
        {
            "points": [(lat, lon) for lon, lat in rt["geometry"]["coordinates"]],
            "distance_m": rt["distance"],
            "duration_s": rt["duration"],
        }
        for rt in data["routes"]
    ]


def _ors(coords):
    """OpenRouteService heavy-goods-vehicle profile. Alternatives only work for
    two-point requests, which is how we call it."""
    body = {"coordinates": [[lon, lat] for lat, lon in coords]}
    if len(coords) == 2:
        body["alternative_routes"] = {"target_count": 3, "weight_factor": 1.6, "share_factor": 0.6}
    try:
        r = _session.post(
            "https://api.openrouteservice.org/v2/directions/driving-hgv/geojson",
            json=body,
            headers={"Authorization": settings.ORS_API_KEY},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as exc:
        raise ServiceError(f"Routing failed: {exc}") from exc
    out = []
    for feat in data.get("features", []):
        s = feat["properties"]["summary"]
        out.append(
            {
                "points": [(lat, lon) for lon, lat in feat["geometry"]["coordinates"]],
                "distance_m": s["distance"],
                "duration_s": s["duration"],
            }
        )
    return out


def _route(coords):
    if settings.ORS_API_KEY:
        try:
            routes = _ors(coords)
            if routes:
                return routes
        except ServiceError as exc:  # fall back rather than fail the whole request
            log.warning("ORS failed, falling back to OSRM: %s", exc)
    return _osrm(coords)


def get_routes(origin, destination, wanted: int = 3):
    """Return up to `wanted` distinct routes. If the router returns fewer
    alternatives (common on long trips), build more by forcing the route
    through a point pushed sideways from the midpoint of the direct line."""
    a = (origin["lat"], origin["lon"])
    b = (destination["lat"], destination["lon"])
    routes = _route([a, b])
    if not routes:
        raise ServiceError("No route found between those places.")

    straight = geo.haversine_mi(a, b)
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    head = geo.bearing(a, b)
    # Detours at increasing distance on both sides of the direct line.
    for frac in (0.15, 0.25, 0.35):
        for side in (90, -90):
            if len(routes) >= wanted:
                break
            via = geo.offset_point(mid, head + side, max(straight * frac, 5))
            try:
                cand = _route([a, via, b])[0]
            except (ServiceError, IndexError):
                continue
            # Skip silly detours and near-duplicates of what we already have.
            if cand["distance_m"] > routes[0]["distance_m"] * 1.6:
                continue
            if any(geo.overlap_ratio(cand["points"], r["points"]) > 0.85 for r in routes):
                continue
            routes.append(cand)
    return routes[:wanted]


# ----------------------------------------------------------------- weather
_wx_cache: dict = {}
_WX_TTL = 30 * 60  # forecasts change slowly; cache 30 min per grid cell
_BATCH = 50  # locations per Open-Meteo request


def _cell(lat, lon):
    # ~0.1 degree cells (~7 mi): neighbouring checkpoints share one forecast.
    return (round(lat, 1), round(lon, 1))


def _fetch_batch(cells, days):
    lats = ",".join(str(c[0]) for c in cells)
    lons = ",".join(str(c[1]) for c in cells)
    params = {
        "latitude": lats,
        "longitude": lons,
        "hourly": "wind_speed_10m,rain,showers,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
        "timeformat": "unixtime",
        "forecast_days": days,
    }
    data = None
    for attempt in range(3):  # back off briefly on rate limiting
        try:
            r = _session.get(settings.OPEN_METEO_URL, params=params, timeout=TIMEOUT)
            if r.status_code == 429 and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            r.raise_for_status()
            data = r.json()
            break
        except requests.RequestException as exc:
            raise ServiceError(f"Weather lookup failed: {exc}") from exc
    if isinstance(data, dict):  # single location comes back as an object
        data = [data]
    for cell, loc in zip(cells, data):
        h = loc["hourly"]
        series = {}
        for i, ts in enumerate(h["time"]):
            rain = (h["rain"][i] or 0.0) + (h["showers"][i] or 0.0)
            series[int(ts)] = (h["wind_speed_10m"][i] or 0.0, rain, h["snowfall"][i] or 0.0)
        _wx_cache[cell] = (time.time(), max(series) if series else 0, series)


def _ensure(cells, until_ts):
    """Make sure every cell has a fresh forecast covering up to until_ts.
    Only as many forecast days as the trip needs are requested, which keeps
    Open-Meteo usage (and rate limiting) low."""
    now = time.time()
    days = min(max(math.ceil((until_ts - now) / 86400) + 1, 1), 16)
    missing = [
        c for c in dict.fromkeys(cells)
        if c not in _wx_cache or now - _wx_cache[c][0] > _WX_TTL or _wx_cache[c][1] < min(until_ts, now + 15 * 86400)
    ]
    for i in range(0, len(missing), _BATCH):
        _fetch_batch(missing[i : i + _BATCH], days)


def _hour_key(when: datetime) -> int:
    """Round to the nearest hour, as a UTC unix timestamp."""
    when = when.astimezone(timezone.utc)
    rounded = (when + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
    return int(rounded.timestamp())


def weather_at(points_times):
    """points_times: [((lat, lon), datetime), ...].
    Returns [(wind_mph, rain_in_hr, snow_in_hr) or None, ...]; None means the
    time is outside the available forecast."""
    cells = [_cell(*p) for p, _ in points_times]
    if not cells:
        return []
    _ensure(cells, max(_hour_key(t) for _, t in points_times))
    out = []
    for cell, (_, when) in zip(cells, points_times):
        series = _wx_cache[cell][2]
        out.append(series.get(_hour_key(when)))
    return out


def weather_series(points, start: datetime, hours: int):
    """Hourly weather for each point from `start` for `hours` hours.
    Returns (hour_timestamps, [[(wind, rain, snow) or None per point] per hour])."""
    cells = [_cell(*p) for p in points]
    first = _hour_key(start)
    stamps = [first + 3600 * h for h in range(hours + 1)]
    _ensure(cells, stamps[-1])
    grid = [[_wx_cache[c][2].get(ts) for c in cells] for ts in stamps]
    return stamps, grid
