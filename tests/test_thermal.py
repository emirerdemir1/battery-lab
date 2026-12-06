"""Tests for :mod:`battery_lab.thermal`."""

from __future__ import annotations

import unittest

from battery_lab.cell import CELL_18650
from battery_lab.thermal import (
    cell_temperature,
    cooling_check,
    equilibrium_temperature,
    heat_generation,
    is_cooling_adequate,
    steady_state_temperature,
    temperature_after,
    temperature_margin,
    thermal_time_constant,
)


class TestHeatGeneration(unittest.TestCase):
    def test_known_value(self):
        # 2.5^2 * 0.03 = 0.1875 W.
        self.assertAlmostEqual(heat_generation(2.5, 0.03), 0.1875, places=12)

    def test_zero_current(self):
        self.assertEqual(heat_generation(0.0, 0.03), 0.0)

    def test_scales_with_square(self):
        self.assertAlmostEqual(
            heat_generation(4.0, 0.03), 4.0 * heat_generation(2.0, 0.03), places=12
        )


class TestTemperature(unittest.TestCase):
    def test_steady_state_known(self):
        self.assertAlmostEqual(
            steady_state_temperature(0.1875, 15.0, 25.0), 27.8125, places=12
        )

    def test_steady_state_ambient_at_zero_heat(self):
        self.assertAlmostEqual(
            steady_state_temperature(0.0, 15.0, 25.0), 25.0, places=12
        )

    def test_cell_temperature_known(self):
        temp = cell_temperature(2.5, CELL_18650, 15.0, 25.0)
        self.assertAlmostEqual(temp, 27.8125, places=9)

    def test_cooling_check_true(self):
        self.assertTrue(cooling_check(40.0, 60.0))

    def test_cooling_check_false(self):
        self.assertFalse(cooling_check(70.0, 60.0))

    def test_margin(self):
        self.assertAlmostEqual(temperature_margin(50.0, 60.0), 10.0, places=12)


class TestTransient(unittest.TestCase):
    def test_time_constant(self):
        self.assertAlmostEqual(thermal_time_constant(0.045, 1000.0, 15.0), 675.0, places=9)

    def test_temperature_after_initial(self):
        self.assertAlmostEqual(
            temperature_after(0.2, 15.0, 25.0, 600.0, 0.0), 25.0, places=12
        )

    def test_temperature_after_steady(self):
        value = temperature_after(0.2, 15.0, 25.0, 600.0, 60000.0)
        self.assertAlmostEqual(value, 25.0 + 0.2 * 15.0, places=6)

    def test_temperature_after_bad_constant(self):
        with self.assertRaises(ValueError):
            temperature_after(0.2, 15.0, 25.0, 0.0, 10.0)


class TestEquilibrium(unittest.TestCase):
    def test_zero_current_is_ambient(self):
        self.assertAlmostEqual(
            equilibrium_temperature(0.0, CELL_18650, 15.0, 25.0), 25.0, places=9
        )

    def test_self_consistent_below_room_resistance_estimate(self):
        # Warmer resistance is lower, so the fixed point is below the value
        # computed with the reference-temperature resistance.
        simple = cell_temperature(2.5, CELL_18650, 15.0, 25.0)
        equilibrium = equilibrium_temperature(2.5, CELL_18650, 15.0, 25.0)
        self.assertLess(equilibrium, simple)
        self.assertGreater(equilibrium, 25.0)

    def test_cooling_adequate(self):
        self.assertTrue(
            is_cooling_adequate(2.5, CELL_18650, 15.0, 25.0, 60.0)
        )

    def test_cooling_inadequate(self):
        self.assertFalse(
            is_cooling_adequate(40.0, CELL_18650, 15.0, 25.0, 60.0)
        )


if __name__ == "__main__":
    unittest.main()
