"""Tests for :mod:`battery_lab.charge`."""

from __future__ import annotations

import unittest

from battery_lab.cell import CELL_18650
from battery_lab.charge import (
    cc_cv,
    charge_time_cc,
    charge_time_to_soc,
    energy_delivered,
    time_to_soc,
)


class TestChargeTimeCc(unittest.TestCase):
    def test_known_half_charge(self):
        # 0.5 * 2.5 Ah at 1.25 A = 1 hour.
        self.assertAlmostEqual(
            charge_time_cc(0.5, 2.5, 1.25), 3600.0, places=9
        )

    def test_known_full_charge(self):
        self.assertAlmostEqual(
            charge_time_cc(1.0, 2.5, 2.5), 3600.0, places=9
        )

    def test_scales_with_current(self):
        self.assertAlmostEqual(
            charge_time_cc(1.0, 2.5, 1.25), 7200.0, places=9
        )

    def test_invalid_current(self):
        with self.assertRaises(ValueError):
            charge_time_cc(0.5, 2.5, 0.0)

    def test_invalid_capacity(self):
        with self.assertRaises(ValueError):
            charge_time_cc(0.5, 0.0, 1.0)


class TestTimeToSoc(unittest.TestCase):
    def test_interpolates(self):
        self.assertAlmostEqual(time_to_soc([0.0, 10.0], [0.0, 1.0], 0.5), 5.0)

    def test_below_first_returns_first(self):
        self.assertAlmostEqual(time_to_soc([0.0, 10.0], [0.5, 1.0], 0.2), 0.0)

    def test_never_reached_returns_last(self):
        self.assertAlmostEqual(time_to_soc([0.0, 10.0], [0.0, 0.5], 0.9), 10.0)

    def test_empty_returns_none(self):
        self.assertIsNone(time_to_soc([], [], 0.5))


class TestCcCv(unittest.TestCase):
    def setUp(self):
        self.result = cc_cv(CELL_18650, 1.25, dt=1.0)

    def test_phases_present(self):
        self.assertIn("CC", self.result.phase)
        self.assertIn("CV", self.result.phase)

    def test_starts_at_soc0(self):
        self.assertAlmostEqual(self.result.soc[0], 0.0, places=12)

    def test_reaches_high_soc(self):
        self.assertGreater(self.result.final_soc, 0.99)

    def test_first_current_is_command(self):
        self.assertAlmostEqual(self.result.current[0], 1.25, places=9)

    def test_cv_voltage_is_held(self):
        first_cv = self.result.phase.index("CV")
        for k in range(first_cv, len(self.result.voltage)):
            self.assertAlmostEqual(self.result.voltage[k], 4.2, places=9)

    def test_cc_voltage_rises(self):
        first_cv = self.result.phase.index("CV")
        self.assertLess(self.result.voltage[0], self.result.voltage[first_cv])

    def test_total_is_cc_plus_cv(self):
        self.assertAlmostEqual(
            self.result.total_time,
            self.result.cc_time + self.result.cv_time,
            places=9,
        )

    def test_final_current_below_cutoff(self):
        self.assertLessEqual(self.result.current[-1], 0.05 * CELL_18650.capacity_ah)

    def test_cv_current_tapers(self):
        first_cv = self.result.phase.index("CV")
        self.assertLess(self.result.current[first_cv], 1.25)
        self.assertLess(self.result.current[-1], self.result.current[first_cv])

    def test_energy_positive_and_plausible(self):
        self.assertGreater(self.result.energy_wh, 8.0)
        self.assertLess(self.result.energy_wh, 11.0)

    def test_energy_delivered_helper(self):
        self.assertAlmostEqual(
            energy_delivered(self.result), self.result.energy_wh, places=12
        )

    def test_invalid_current(self):
        with self.assertRaises(ValueError):
            cc_cv(CELL_18650, 0.0)

    def test_bad_order(self):
        with self.assertRaises(ValueError):
            cc_cv(CELL_18650, 1.0, order=3)

    def test_charge_time_to_soc_in_cc(self):
        t = charge_time_to_soc(CELL_18650, 1.25, 0.5, dt=1.0)
        self.assertAlmostEqual(t, 3600.0, delta=2.0)


if __name__ == "__main__":
    unittest.main()
