import sys
import unittest
from datetime import datetime, timedelta

from unittest.mock import Mock, patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_data


class PscMathTests(unittest.TestCase):
    def test_ice_saturation_pressure_below_water(self):
        t = 190.0
        self.assertGreater(build_data.saturation_vapour_pressure_water(t),
                           build_data.saturation_vapour_pressure_ice(t))

    def test_rh_over_ice_is_greater_than_rh_over_water_in_cold_air(self):
        rh_ice = build_data.ice_relative_humidity(-85.0, 50.0)
        self.assertGreater(rh_ice, 50.0)

    def test_temperature_indicator_bands(self):
        self.assertEqual(build_data.temperature_class(-78.0)["code"], "inactive")
        self.assertEqual(build_data.temperature_class(-82.0)["code"], "inactive")
        self.assertEqual(build_data.temperature_class(-77.0)["code"], "inactive")
        self.assertEqual(build_data.temperature_class(-60.0)["code"], "inactive")
        self.assertEqual(build_data.temperature_class(-82.6)["code"], "good_activity")
        self.assertEqual(build_data.temperature_class(-83.0)["code"], "good_activity")
        self.assertEqual(build_data.temperature_class(-86.0)["code"], "good_activity")
        self.assertEqual(build_data.temperature_class(-86.6)["code"], "extreme_activity")
        self.assertEqual(build_data.temperature_class(-87.0)["code"], "extreme_activity")
        self.assertEqual(build_data.temperature_class(-90.0)["code"], "extreme_activity")
        self.assertEqual(build_data.temperature_class(-91.0)["code"], "outside_range")

    def test_missing_temperature_is_unknown(self):
        self.assertEqual(build_data.temperature_class(None)["code"], "unknown")

    @patch.object(build_data.requests, "get")
    def test_fetch_location_builds_three_level_current_and_forecast(self, get):
        start = datetime.now(build_data.TZ).replace(minute=0, second=0, microsecond=0)
        times = [(start + timedelta(hours=i)).isoformat() for i in range(24)]
        hourly = {"time": times}
        for level in build_data.LEVELS:
            hourly[f"temperature_{level}hPa"] = [-84.0] * 24
            hourly[f"relative_humidity_{level}hPa"] = [50.0] * 24
        response = Mock()
        response.json.return_value = {"hourly": hourly}
        response.raise_for_status.return_value = None
        get.return_value = response

        result = build_data.fetch_location(
            "denmark", {"label": "Danmark", "latitude": 56.0, "longitude": 10.0}
        )

        self.assertEqual(len(result["forecast"]), 24)
        self.assertEqual(result["current"], result["forecast"][0])
        self.assertEqual(
            [p["pressure_hpa"] for p in result["current"]["profile"]],
            [70, 50, 30]
        )
        self.assertTrue(all(p["temperature_potential"]["code"] == "good_activity"
                            for p in result["current"]["profile"]))

    @patch.object(build_data.requests, "get")
    def test_temperature_is_retained_when_humidity_is_missing(self, get):
        start = datetime.now(build_data.TZ).replace(minute=0, second=0, microsecond=0)
        times = [(start + timedelta(hours=i)).isoformat() for i in range(24)]
        hourly = {"time": times}
        for level in build_data.LEVELS:
            hourly[f"temperature_{level}hPa"] = [-84.0] * 24
            hourly[f"relative_humidity_{level}hPa"] = [None] * 24
        response = Mock()
        response.json.return_value = {"hourly": hourly}
        response.raise_for_status.return_value = None
        get.return_value = response
        result = build_data.fetch_location(
            "denmark", {"label": "Danmark", "latitude": 56.0, "longitude": 10.0}
        )
        self.assertEqual(len(result["current"]["profile"]), 3)
        self.assertEqual(result["current"]["profile"][0]["temperature_c"], -84.0)
        self.assertIsNone(result["current"]["profile"][0]["relative_humidity_ice_pct"])


if __name__ == "__main__":
    unittest.main()
