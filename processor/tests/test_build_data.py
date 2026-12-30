import sys
import unittest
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

    def test_temperature_thresholds(self):
        self.assertEqual(build_data.temperature_class(-85.0)["code"], "not_active")
        self.assertEqual(build_data.temperature_class(-85.5)["code"], "active_potential")
        self.assertEqual(build_data.temperature_class(-87.0)["code"], "strong_potential")
        self.assertEqual(build_data.temperature_class(-89.0)["code"], "extreme_potential")

    def test_missing_temperature_is_unknown(self):
        self.assertEqual(build_data.temperature_class(None)["code"], "unknown")


if __name__ == "__main__":
    unittest.main()
