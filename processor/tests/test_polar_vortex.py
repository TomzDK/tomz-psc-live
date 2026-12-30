import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import polar_vortex


class PolarVortexTests(unittest.TestCase):
    def test_choose_recent_gfs_cycle(self):
        now = datetime(2026, 12, 30, 15, 25, tzinfo=timezone.utc)
        cycle, fh = polar_vortex.choose_cycle(now)
        self.assertEqual(cycle, datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc))
        self.assertEqual(fh, 3)

    def test_choose_previous_day_cycle(self):
        now = datetime(2026, 12, 30, 2, 20, tzinfo=timezone.utc)
        cycle, fh = polar_vortex.choose_cycle(now)
        self.assertEqual(cycle, datetime(2026, 12, 29, 18, 0, tzinfo=timezone.utc))
        self.assertEqual(fh, 6)

    def test_interpolate_to_450k(self):
        theta = np.array([[[400.0]], [[500.0]]])
        field = np.array([[[10.0]], [[30.0]]])
        result = polar_vortex.interpolate_to_theta(field, theta, 450.0)
        self.assertAlmostEqual(float(result[0, 0]), 20.0)

    def test_no_theta_crossing_is_nan(self):
        theta = np.array([[[300.0]], [[400.0]]])
        field = np.array([[[1.0]], [[2.0]]])
        result = polar_vortex.interpolate_to_theta(field, theta, 450.0)
        self.assertTrue(np.isnan(result[0, 0]))

    def test_equivalent_latitude_poleward_rank(self):
        lat = np.arange(20.0, 90.0, 0.5)
        lon = np.arange(0.0, 360.0, 0.5)
        lat2d = np.broadcast_to(lat[:, None], (len(lat), len(lon)))
        pv = lat2d.copy()
        eq, valid, area = polar_vortex.equivalent_latitude_grid(pv, lat, lon)
        high_lat = np.broadcast_to((lat[:, None] >= 70.0), eq.shape) & valid
        low_lat = np.broadcast_to((lat[:, None] <= 40.0), eq.shape) & valid
        self.assertGreater(np.nanmean(eq[high_lat]), np.nanmean(eq[low_lat]))
        self.assertTrue(np.isfinite(area[valid]).all())


if __name__ == "__main__":
    unittest.main()
