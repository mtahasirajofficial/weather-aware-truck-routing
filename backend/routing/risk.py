"""Weather risk classification and route ranking.

Pure functions with no I/O, so the core business rules are easy to test.
"""
from dataclasses import dataclass, field
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


# Lower bound (inclusive) of each level above LOW, from the assessment table.
# Rain and snow "No Travel" are strictly greater than the top bound, so a
# value exactly on 1.00 in/hr rain is Severe, and anything above is No Travel.
WIND_MPH = [(55, Risk.NO_TRAVEL), (45, Risk.SEVERE), (35, Risk.HIGH), (25, Risk.MODERATE)]
RAIN_IN_HR = [(0.50, Risk.SEVERE), (0.25, Risk.HIGH), (0.10, Risk.MODERATE)]
RAIN_NO_TRAVEL = 1.00
SNOW_IN_HR = [(2.0, Risk.SEVERE), (1.0, Risk.HIGH), (0.5, Risk.MODERATE)]
SNOW_NO_TRAVEL = 3.0


def _by_threshold(value: float, table) -> Risk:
    for bound, level in table:
        if value >= bound:
            return level
    return Risk.LOW


def classify_wind(wind_mph: float, load_lb: float) -> Risk:
    level = _by_threshold(wind_mph, WIND_MPH)
    # Load rules: heavy trucks are more exposed to crosswinds.
    if 45 <= wind_mph < 55 and load_lb > 30_000:
        level = Risk.NO_TRAVEL
    elif 35 <= wind_mph < 45 and load_lb > 40_000:
        level = max(level, Risk.SEVERE)
    return level


def classify_rain(rain_in_hr: float) -> Risk:
    if rain_in_hr > RAIN_NO_TRAVEL:
        return Risk.NO_TRAVEL
    return _by_threshold(rain_in_hr, RAIN_IN_HR)


def classify_snow(snow_in_hr: float) -> Risk:
    if snow_in_hr > SNOW_NO_TRAVEL:
        return Risk.NO_TRAVEL
    return _by_threshold(snow_in_hr, SNOW_IN_HR)


@dataclass
class Assessment:
    level: Risk
    reasons: list = field(default_factory=list)


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Assessment:
    """Overall checkpoint risk = the worst of wind, rain and snow."""
    parts = {
        "wind": classify_wind(wind_mph or 0.0, load_lb),
        "rain": classify_rain(rain_in_hr or 0.0),
        "snow": classify_snow(snow_in_hr or 0.0),
    }
    level = max(parts.values())
    reasons = [name for name, lvl in parts.items() if lvl == level and lvl > Risk.LOW]
    return Assessment(level=level, reasons=reasons)


@dataclass
class RouteScore:
    miles_by_level: dict
    avg_risk: float
    duration_s: float

    def sort_key(self):
        """Ranking from the brief: fewest Severe miles, fewest High miles,
        lowest average risk, shortest time. No Travel miles are worse than
        Severe, so they are compared first."""
        m = self.miles_by_level
        return (
            round(m.get(Risk.NO_TRAVEL, 0.0), 1),
            round(m.get(Risk.SEVERE, 0.0), 1),
            round(m.get(Risk.HIGH, 0.0), 1),
            round(self.avg_risk, 2),
            self.duration_s,
        )


def score_route(segment_miles: list, segment_levels: list, duration_s: float) -> RouteScore:
    """Score a route from per-segment distances and risk levels.

    Average risk is distance-weighted, so a long risky stretch counts more
    than a short one.
    """
    miles_by_level = {lvl: 0.0 for lvl in Risk}
    total = 0.0
    weighted = 0.0
    for miles, lvl in zip(segment_miles, segment_levels):
        miles_by_level[Risk(lvl)] += miles
        total += miles
        weighted += miles * int(lvl)
    avg = weighted / total if total else 0.0
    return RouteScore(miles_by_level=miles_by_level, avg_risk=avg, duration_s=duration_s)


def explain_choice(best: RouteScore, others: list) -> str:
    """One sentence saying which rule decided the recommendation."""
    if not others:
        return "Only route available."
    names = ["No Travel miles", "Severe miles", "High miles", "average risk", "travel time"]
    best_key = best.sort_key()
    runner = min(others, key=lambda s: s.sort_key()).sort_key()
    for i, name in enumerate(names):
        if best_key[i] != runner[i]:
            return f"Chosen for the lowest {name}."
    return "Tied with another route on every rule; chosen as the fastest listed."
