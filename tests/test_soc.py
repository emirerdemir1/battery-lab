"""Tests for :mod:`battery_lab.soc`."""

from __future__ import annotations

import unittest

from battery_lab.cell import CELL_18650
from battery_lab.model import discharge
from battery_lab.soc import (
    compare,
    coulomb_count,
    coulomb_soc,
    ekf,
    ocv_lookup,
    ocv_soc,
)


class TestCoulomb(unittest.TestCase):
    def test_known_charge(self):
        # 0.5 Ah into a 2.5 Ah cell raises the SOC by 0.2.
        self.assertAlmostEqual(coulomb_soc(0.5, 2.5, 0.1), 0.3, places=12)

    def test_known_discharge(self):
        self.assertAlmostEqual(coulomb_soc(-0.5, 2.5, 0.5), 0.3, places=12)

    def test_invalid_capacity(self):
        with self.assertRaises(ValueError):
            coulomb_soc(0.5, 0.0)

    def test_count_length(self):
        self.assertEqual(len(coulomb_count([1.0] * 7, 1.0, 2.5)), 7)

    def test_count_hand_computed(self):
        # 2 A for 1 h = 2 Ah into a 2.0 Ah cell -> +1.0 per step.
        socs = coulomb_count([-2.0] * 5, 3600.0, 2.0, soc0=0.0)
        self.assertEqual([round(s, 9) for s in socs], [0.0, 1.0, 2.0, 3.0, 4.0])

    def test_count_matches_simulate(self):
        sim = discharge(CELL_18650, 1.25, dt=10.0)
        socs = coulomb_count(sim.current, 10.0, CELL_18650.capacity_ah, 1.0)
        for k in range(len(socs)):
            self.assertAlmostEqual(socs[k], sim.soc[k], places=9)


class TestOcvLookup(unittest.TestCase):
    def test_known_point(self):
        self.assertAlmostEqual(ocv_soc(3.74, CELL_18650), 0.5, places=9)

    def test_lookup_length(self):
        self.assertEqual(len(ocv_lookup([3.0, 3.74, 4.2], CELL_18650)), 3)

    def test_lookup_monotonic(self):
        estimates = ocv_lookup([3.0, 3.5, 3.74, 4.0, 4.2], CELL_18650)
        for i in range(1, len(estimates)):
            self.assertGreater(estimates[i], estimates[i - 1])


class TestEkf(unittest.TestCase):
    def setUp(self):
        self.sim = discharge(CELL_18650, 1.25, dt=1.0, temp_c=None)

    def test_length(self):
        est = ekf(
            self.sim.voltage, self.sim.current, 1.0,
            cell=CELL_18650, soc0=1.0,
        )
        self.assertEqual(len(est), len(self.sim.time))

    def test_clamped_to_range(self):
        est = ekf(
            self.sim.voltage, self.sim.current, 1.0,
            cell=CELL_18650, soc0=0.6,
        )
        for value in est:
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)

    def test_converges_from_wrong_initial(self):
        est = ekf(
            self.sim.voltage, self.sim.current, 1.0,
            cell=CELL_18650, soc0=0.6,
        )
        initial_error = abs(est[0] - self.sim.soc[0])
        final_error = abs(est[-1] - self.sim.soc[-1])
        self.assertLess(final_error, 0.02)
        self.assertLess(final_error, initial_error)

    def test_tracks_when_initialised_correctly(self):
        est = ekf(
            self.sim.voltage, self.sim.current, 1.0,
            cell=CELL_18650, soc0=1.0,
        )
        rms = (sum(
            (est[i] - self.sim.soc[i]) ** 2 for i in range(len(est))
        ) / len(est)) ** 0.5
        self.assertLess(rms, 0.02)

    def test_decreasing_over_discharge(self):
        est = ekf(
            self.sim.voltage, self.sim.current, 1.0,
            cell=CELL_18650, soc0=1.0,
        )
        self.assertLess(est[-1], est[0])

    def test_bad_dt(self):
        with self.assertRaises(ValueError):
            ekf([1.0], [1.0], 0.0)

    def test_bad_order(self):
        with self.assertRaises(ValueError):
            ekf([1.0], [1.0], 1.0, order=2)


class TestCompare(unittest.TestCase):
    def test_keys(self):
        sim = discharge(CELL_18650, 1.25, dt=10.0)
        result = compare(sim.voltage, sim.current, 10.0, soc0=1.0)
        self.assertEqual(set(result), {"coulomb", "ocv", "ekf"})

    def test_coulomb_exact_when_soc0_known(self):
        sim = discharge(CELL_18650, 1.25, dt=10.0)
        result = compare(sim.voltage, sim.current, 10.0, soc0=1.0)
        for k in range(len(sim.soc)):
            self.assertAlmostEqual(result["coulomb"][k], sim.soc[k], places=9)

    def test_ocv_biased_low_under_load(self):
        sim = discharge(CELL_18650, 2.5, dt=10.0)
        estimates = ocv_lookup(sim.voltage, CELL_18650)
        self.assertLess(estimates[0], sim.soc[0])


if __name__ == "__main__":
    unittest.main()
