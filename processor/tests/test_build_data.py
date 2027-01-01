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

    def test_three_temperature_potential_categories(self):
        self.assertEqual(build_data.temperature_class(-79.9)["code"], "inactive")
        self.assertEqual(build_data.temperature_class(-80.0)["code"], "increasing")
        self.assertEqual(build_data.temperature_class(-82.9)["code"], "increasing")
        self.assertEqual(build_data.temperature_class(-83.0)["code"], "active")
        self.assertEqual(build_data.temperature_class(-90.0)["code"], "active")

    def test_missing_temperature_is_unknown(self):
        self.assertEqual(build_data.temperature_class(None)["code"], "unknown")


if __name__ == "__main__":
    unittest.main()
