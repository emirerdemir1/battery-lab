"""Tests for :mod:`battery_lab.pack`."""

from __future__ import annotations

import unittest

from battery_lab.cell import CELL_18650
from battery_lab.pack import (
    balance_time,
    build_pack,
    pack_capacity_ah,
    pack_energy_wh,
    pack_resistance,
    pack_voltage,
    passive_balance,
    state_of_health,
    usable_energy_wh,
)


class TestConstruction(unittest.TestCase):
    def test_build_values(self):
        p = build_pack(3, 2)
        self.assertEqual(p.n_series, 3)
        self.assertEqual(p.n_parallel, 2)
        self.assertEqual(p.cell_count(), 6)

    def test_bad_series(self):
        with self.assertRaises(ValueError):
            build_pack(0, 1)

    def test_bad_parallel(self):
        with self.assertRaises(ValueError):
            build_pack(1, 0)


class TestScaling(unittest.TestCase):
    def setUp(self):
        self.p = build_pack(3, 2)

    def test_voltage(self):
        self.assertAlmostEqual(pack_voltage(self.p, 3.7), 3 * 3.7, places=12)

    def test_capacity(self):
        self.assertAlmostEqual(
            pack_capacity_ah(self.p), 2 * CELL_18650.capacity_ah, places=12
        )

    def test_energy(self):
        self.assertAlmostEqual(pack_energy_wh(self.p), 6 * 9.0, places=12)

    def test_energy_with_voltage(self):
        self.assertAlmostEqual(
            pack_energy_wh(self.p, 3.7), 6 * 2.5 * 3.7, places=12
        )

    def test_resistance(self):
        expected = 3.0 / 2.0 * CELL_18650.r0
        self.assertAlmostEqual(pack_resistance(self.p), expected, places=12)

    def test_cell_current(self):
        self.assertAlmostEqual(self.p.cell_current(5.0), 2.5, places=12)

    def test_current_roundtrip(self):
        self.assertAlmostEqual(self.p.pack_current(self.p.cell_current(5.0)), 5.0, places=12)

    def test_voltage_scales_with_series(self):
        p1 = build_pack(1, 1)
        p2 = build_pack(4, 1)
        self.assertAlmostEqual(pack_voltage(p2, 3.7), 4 * pack_voltage(p1, 3.7), places=12)


class TestUsableEnergy(unittest.TestCase):
    def test_positive_and_bounded(self):
        p = build_pack(3, 2)
        usable = usable_energy_wh(p, 5.0, dt=10.0, cutoff_voltage=9.0)
        self.assertGreater(usable, 0.0)
        self.assertLess(usable, pack_energy_wh(p) + 2.0)

    def test_scales_with_series(self):
        p1 = build_pack(1, 1)
        p2 = build_pack(2, 1)
        e1 = usable_energy_wh(p1, 2.5, dt=10.0)
        e2 = usable_energy_wh(p2, 2.5, dt=10.0)
        self.assertAlmostEqual(e2, 2.0 * e1, places=6)


class TestBalancing(unittest.TestCase):
    def test_balance_time_known(self):
        # (0.9 - 0.8) * 2.5 Ah at 1 A = 900 s.
        self.assertAlmostEqual(balance_time(0.9, 0.8, 2.5, 1.0), 900.0, places=9)

    def test_balance_time_invalid(self):
        with self.assertRaises(ValueError):
            balance_time(0.9, 0.8, 2.5, 0.0)

    def test_passive_balance_final_uniform(self):
        result = passive_balance([0.9, 0.85, 0.8, 0.95], 10.0, CELL_18650)
        for soc in result["final_socs"]:
            self.assertAlmostEqual(soc, 0.8, places=12)

    def test_passive_balance_time_positive(self):
        result = passive_balance([0.9, 0.85, 0.8, 0.95], 10.0, CELL_18650)
        self.assertGreater(result["time_s"], 0.0)

    def test_passive_balance_spread(self):
        result = passive_balance([0.9, 0.8], 10.0, CELL_18650)
        self.assertAlmostEqual(result["initial_spread"], 0.1, places=12)

    def test_passive_balance_empty(self):
        with self.assertRaises(ValueError):
            passive_balance([], 10.0)

    def test_passive_balance_bad_resistance(self):
        with self.assertRaises(ValueError):
            passive_balance([0.9, 0.8], 0.0)


class TestStateOfHealth(unittest.TestCase):
    def test_capacity_only(self):
        soh = state_of_health(2.0, 2.5)
        self.assertAlmostEqual(soh.soh, 0.8, places=12)
        self.assertAlmostEqual(soh.capacity_health, 0.8, places=12)

    def test_new_cell_is_one(self):
        soh = state_of_health(2.5, 2.5, 0.03, 0.03)
        self.assertAlmostEqual(soh.soh, 1.0, places=12)

    def test_resistance_health(self):
        soh = state_of_health(2.5, 2.5, 0.06, 0.03)
        self.assertAlmostEqual(soh.resistance_health, 0.5, places=12)

    def test_blended(self):
        soh = state_of_health(2.0, 2.5, 0.06, 0.03, weight=0.5)
        self.assertAlmostEqual(soh.soh, 0.5 * 0.8 + 0.5 * 0.5, places=12)

    def test_invalid_rated(self):
        with self.assertRaises(ValueError):
            state_of_health(2.0, 0.0)


if __name__ == "__main__":
    unittest.main()
