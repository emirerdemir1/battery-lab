"""Tests for :mod:`battery_lab.model`."""

from __future__ import annotations

import math
import unittest
from dataclasses import replace

from battery_lab.cell import CELL_18650
from battery_lab.model import (
    Simulation,
    constant_current,
    discharge,
    energy_wh,
    rc_step,
    simulate,
    trapezoid,
)


class TestProfiles(unittest.TestCase):
    def test_constant_current_length(self):
        self.assertEqual(len(constant_current(2.0, 10.0, 1.0)), 10)

    def test_constant_current_values(self):
        self.assertEqual(constant_current(2.0, 3.0, 1.0), [2.0, 2.0, 2.0])

    def test_constant_current_rounds_up_to_one(self):
        self.assertEqual(constant_current(1.0, 0.2, 1.0), [1.0])

    def test_constant_current_bad_dt(self):
        with self.assertRaises(ValueError):
            constant_current(1.0, 10.0, 0.0)


class TestRcStep(unittest.TestCase):
    def test_first_sample_is_zero(self):
        self.assertEqual(rc_step(1.0, 0.02, 30.0, 1.0, 5)[0], 0.0)

    def test_matches_analytic_step(self):
        current, r1, tau1, dt, n = 1.0, 0.02, 30.0, 1.0, 60
        samples = rc_step(current, r1, tau1, dt, n)
        for k in range(n):
            expected = current * r1 * (1.0 - math.exp(-k * dt / tau1))
            self.assertAlmostEqual(samples[k], expected, places=12)

    def test_steady_state_is_ir(self):
        samples = rc_step(2.0, 0.05, 30.0, 1.0, 400)
        self.assertAlmostEqual(samples[-1], 2.0 * 0.05, places=6)

    def test_bad_tau(self):
        with self.assertRaises(ValueError):
            rc_step(1.0, 0.02, 0.0, 1.0, 5)


class TestSimulate(unittest.TestCase):
    def setUp(self):
        self.cell = CELL_18650

    def test_soc_step_is_coulomb(self):
        currents = [1.25] * 10
        sim = simulate(self.cell, currents, 1.0, soc0=1.0)
        for k in range(10):
            expected = 1.0 - k * 1.25 * 1.0 / (3600.0 * self.cell.capacity_ah)
            self.assertAlmostEqual(sim.soc[k], expected, places=12)

    def test_first_sample_voltage(self):
        sim = simulate(self.cell, [1.25], 1.0, soc0=1.0)
        expected = self.cell.ocv(1.0) - 1.25 * self.cell.r0
        self.assertAlmostEqual(sim.voltage[0], expected, places=12)

    def test_voltage_identity(self):
        sim = simulate(self.cell, [2.0] * 50, 1.0, soc0=1.0)
        for k in range(len(sim.time)):
            expected = (
                sim.ocv[k] - sim.current[k] * self.cell.r0 - sim.v1[k]
            )
            self.assertAlmostEqual(sim.voltage[k], expected, places=12)

    def test_flat_ocv_matches_rc_step(self):
        flat = replace(
            self.cell, ocv_table=((0.0, 3.7), (1.0, 3.7))
        )
        n = 60
        sim = simulate(flat, [1.0] * n, 1.0, soc0=0.5)
        expected = rc_step(1.0, self.cell.r1, self.cell.tau1, 1.0, n)
        for k in range(n):
            self.assertAlmostEqual(sim.v1[k], expected[k], places=12)

    def test_order_two_uses_v2(self):
        sim1 = simulate(self.cell, [1.0] * 200, 1.0, order=1)
        sim2 = simulate(self.cell, [1.0] * 200, 1.0, order=2)
        self.assertTrue(all(v == 0.0 for v in sim1.v2))
        self.assertGreater(sim2.v2[-1], 0.0)

    def test_charge_current_raises_soc(self):
        sim = simulate(self.cell, [-1.25] * 10, 1.0, soc0=0.5)
        self.assertGreater(sim.soc[-1], 0.5)

    def test_bad_order(self):
        with self.assertRaises(ValueError):
            simulate(self.cell, [1.0], 1.0, order=3)

    def test_bad_dt(self):
        with self.assertRaises(ValueError):
            simulate(self.cell, [1.0], 0.0)


class TestEnergy(unittest.TestCase):
    def test_trapezoid_constant(self):
        self.assertAlmostEqual(trapezoid([1.0, 1.0, 1.0], 1.0), 2.0, places=12)

    def test_trapezoid_ramp(self):
        self.assertAlmostEqual(trapezoid([0.0, 1.0, 2.0], 1.0), 2.0, places=12)

    def test_trapezoid_short(self):
        self.assertEqual(trapezoid([5.0], 1.0), 0.0)

    def test_energy_known_constant(self):
        # 1 V * 1 A for 1 hour = 1 Wh.
        sim = Simulation(
            time=[0.0, 3600.0],
            current=[1.0, 1.0],
            soc=[1.0, 0.9],
            ocv=[1.0, 1.0],
            voltage=[1.0, 1.0],
            v1=[0.0, 0.0],
            v2=[0.0, 0.0],
            dt=3600.0,
        )
        self.assertAlmostEqual(energy_wh(sim), 1.0, places=12)

    def test_energy_method_matches_function(self):
        sim = simulate(CELL_18650, [1.0] * 100, 1.0)
        self.assertAlmostEqual(sim.energy_wh(), energy_wh(sim), places=12)


class TestDischarge(unittest.TestCase):
    def test_full_discharge_reaches_zero(self):
        sim = discharge(CELL_18650, 1.25, dt=1.0)
        self.assertLess(abs(sim.soc[-1]), 1e-9)

    def test_full_discharge_energy(self):
        sim = discharge(CELL_18650, 1.25, dt=1.0)
        self.assertGreater(sim.energy_wh(), 8.0)
        self.assertLess(sim.energy_wh(), 10.0)

    def test_cutoff_stops_early(self):
        sim = discharge(CELL_18650, 2.5, dt=1.0, cutoff=3.5)
        self.assertLessEqual(sim.voltage[-1], 3.5 + 1e-9)

    def test_cutoff_fewer_points(self):
        full = discharge(CELL_18650, 2.5, dt=1.0, cutoff=2.5)
        cut = discharge(CELL_18650, 2.5, dt=1.0, cutoff=3.5)
        self.assertLess(len(cut.time), len(full.time))

    def test_requires_positive_current(self):
        with self.assertRaises(ValueError):
            discharge(CELL_18650, -1.0)


if __name__ == "__main__":
    unittest.main()
