from datetime import datetime, timedelta, timezone
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.test import APIClient

from . import geo, planner
from .risk import Risk, assess, classify_rain, classify_snow, classify_wind, score_route


class WindRules(SimpleTestCase):
    def test_thresholds_light_load(self):
        cases = [(24.9, Risk.LOW), (25, Risk.MODERATE), (34.9, Risk.MODERATE), (35, Risk.HIGH),
                 (44.9, Risk.HIGH), (45, Risk.SEVERE), (54.9, Risk.SEVERE), (55, Risk.NO_TRAVEL)]
        for mph, level in cases:
            self.assertEqual(classify_wind(mph, 10_000), level, mph)

    def test_no_travel_any_load(self):
        self.assertEqual(classify_wind(55, 0), Risk.NO_TRAVEL)

    def test_heavy_load_in_45_to_54(self):
        self.assertEqual(classify_wind(50, 30_000), Risk.SEVERE)  # not above 30k
        self.assertEqual(classify_wind(50, 30_001), Risk.NO_TRAVEL)

    def test_heavy_load_in_35_to_44(self):
        self.assertEqual(classify_wind(40, 40_000), Risk.HIGH)
        self.assertEqual(classify_wind(40, 40_001), Risk.SEVERE)


class PrecipRules(SimpleTestCase):
    def test_rain(self):
        cases = [(0.09, Risk.LOW), (0.10, Risk.MODERATE), (0.25, Risk.HIGH), (0.50, Risk.SEVERE),
                 (1.00, Risk.SEVERE), (1.01, Risk.NO_TRAVEL)]
        for v, level in cases:
            self.assertEqual(classify_rain(v), level, v)

    def test_snow(self):
        cases = [(0.4, Risk.LOW), (0.5, Risk.MODERATE), (1.0, Risk.HIGH), (2.0, Risk.SEVERE),
                 (3.0, Risk.SEVERE), (3.1, Risk.NO_TRAVEL)]
        for v, level in cases:
            self.assertEqual(classify_snow(v), level, v)

    def test_overall_is_worst(self):
        a = assess(wind_mph=30, rain_in_hr=0.6, snow_in_hr=0, load_lb=0)
        self.assertEqual(a.level, Risk.SEVERE)
        self.assertEqual(a.reasons, ["rain"])


class Ranking(SimpleTestCase):
    def test_severe_miles_beat_time(self):
        slow_safe = score_route([100], [Risk.HIGH], duration_s=20_000)
        fast_risky = score_route([10, 90], [Risk.SEVERE, Risk.LOW], duration_s=10_000)
        self.assertLess(slow_safe.sort_key(), fast_risky.sort_key())

    def test_time_breaks_ties(self):
        a = score_route([100], [Risk.LOW], duration_s=9_000)
        b = score_route([100], [Risk.LOW], duration_s=8_000)
        self.assertLess(b.sort_key(), a.sort_key())

    def test_average_is_distance_weighted(self):
        s = score_route([90, 10], [Risk.LOW, Risk.HIGH], 0)
        self.assertAlmostEqual(s.avg_risk, 0.2)


class Geometry(SimpleTestCase):
    def test_sampling_includes_ends(self):
        line = [(30.0, -97.0), (31.0, -97.0)]  # ~69 miles north
        samples, total = geo.sample_every(line, 25)
        miles = [m for m, _ in samples]
        self.assertEqual(miles[:3], [0.0, 25.0, 50.0])
        self.assertAlmostEqual(miles[-1], total)
        self.assertAlmostEqual(total, 69.1, delta=0.5)


def _fake_routes(origin, dest, wanted=3):
    # Two straight-line "routes"; the second is shorter in time.
    a, b = (origin["lat"], origin["lon"]), (dest["lat"], dest["lon"])
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.6)
    return [
        {"points": [a, b], "distance_m": 110_000, "duration_s": 4000},
        {"points": [a, mid, b], "distance_m": 120_000, "duration_s": 3600},
    ]


class PlanEndpoint(SimpleTestCase):
    def setUp(self):
        self.dep = datetime.now(timezone.utc) + timedelta(hours=2)

    def _weather(self, points_times):
        # Storm only east of -96.8: hits the detour route, not the straight one.
        return [(50.0, 0, 0) if p[1] > -96.8 else (5.0, 0, 0) for p, _ in points_times]

    def _series(self, points, start, hours):
        return list(range(hours + 1)), [[(5.0, 0, 0) for _ in points] for _ in range(hours + 1)]

    @mock.patch("routing.services.geocode", side_effect=lambda q: {"name": q, "lat": float(q.split(",")[0]), "lon": float(q.split(",")[1])})
    def test_plan_prefers_safe_route(self, _geo):
        with mock.patch("routing.services.get_routes", side_effect=_fake_routes), \
             mock.patch("routing.services.weather_at", side_effect=self._weather), \
             mock.patch("routing.services.weather_series", side_effect=self._series):
            res = APIClient().post("/api/plan/", {
                "origin": "30.5,-97.0", "destination": "31.5,-97.0",
                "departure": self.dep.isoformat(), "load_lb": 35_000, "interval_mi": 10,
            }, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        routes = res.json()["routes"]
        best = next(r for r in routes if r["recommended"])
        # Straight route (A) is slower but avoids the 50 mph storm (No Travel at 35k lb).
        self.assertEqual(best["name"], "Route A")
        self.assertIn("No Travel", best["reason"])
        self.assertEqual(len(res.json()["heatmap"]["levels"]), planner.HEATMAP_HOURS + 1)

    def test_validation(self):
        res = APIClient().post("/api/plan/", {"origin": "", "destination": "x"}, format="json")
        self.assertEqual(res.status_code, 400)
