"""Small geometry helpers for polylines given as [(lat, lon), ...]."""
import math

EARTH_RADIUS_MI = 3958.8


def haversine_mi(a, b) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(h))


def cumulative(points) -> list:
    """Cumulative distance in miles at each vertex."""
    out = [0.0]
    for p, q in zip(points, points[1:]):
        out.append(out[-1] + haversine_mi(p, q))
    return out


def point_at(points, cum, target_mi):
    """Interpolated point at a given distance along the polyline."""
    if target_mi <= 0:
        return points[0]
    if target_mi >= cum[-1]:
        return points[-1]
    lo, hi = 0, len(cum) - 1
    while hi - lo > 1:  # binary search for the containing segment
        mid = (lo + hi) // 2
        if cum[mid] <= target_mi:
            lo = mid
        else:
            hi = mid
    seg = cum[hi] - cum[lo]
    t = (target_mi - cum[lo]) / seg if seg else 0.0
    (a_lat, a_lon), (b_lat, b_lon) = points[lo], points[hi]
    return (a_lat + (b_lat - a_lat) * t, a_lon + (b_lon - a_lon) * t)


def sample_every(points, interval_mi: float):
    """Checkpoints every interval_mi along the route, always including the
    start and the destination. Returns [(mile, (lat, lon)), ...]."""
    cum = cumulative(points)
    total = cum[-1]
    miles = [0.0]
    m = interval_mi
    while m < total:
        miles.append(m)
        m += interval_mi
    if total - miles[-1] > 0.05:
        miles.append(total)
    return [(mi, point_at(points, cum, mi)) for mi in miles], total


def offset_point(p, bearing_deg: float, dist_mi: float):
    """Move a point dist_mi along a compass bearing (flat-earth, fine for <100 mi)."""
    lat, lon = p
    b = math.radians(bearing_deg)
    dlat = (dist_mi * math.cos(b)) / 69.0
    dlon = (dist_mi * math.sin(b)) / (69.0 * max(math.cos(math.radians(lat)), 0.01))
    return (lat + dlat, lon + dlon)


def bearing(a, b) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    y = math.sin(lon2 - lon1) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def overlap_ratio(a, b, tol_mi: float = 2.0, samples: int = 40) -> float:
    """Share of route a's sampled points that lie within tol_mi of route b.
    Used to drop near-duplicate alternatives."""
    ca = cumulative(a)
    if ca[-1] == 0:
        return 1.0
    step = max(len(b) // 400, 1)
    b_thin = b[::step]
    hits = 0
    for i in range(samples):
        p = point_at(a, ca, ca[-1] * i / (samples - 1))
        if any(haversine_mi(p, q) <= tol_mi for q in b_thin):
            hits += 1
    return hits / samples
