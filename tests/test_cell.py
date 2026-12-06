"""Tests for :mod:`battery_lab.cell`."""

from __future__ import annotations

import unittest

from battery_lab.cell import (
    CELL_18650,
    CELLS,
    Cell,
    get_cell,
    interp,
    ocv,
    resistance,
    resistance_factor,
    soc_from_ocv,
)


class TestOcv(unittest.TestCase):
    def test_ocv_at_table_points(self):
        self.assertAlmostEqual(CELL_18650.ocv(0.0), 3.00, places=12)
        self.assertAlmostEqual(CELL_18650.ocv(0.5), 3.74, places=12)
        self.assertAlmostEqual(CELL_18650.ocv(1.0), 4.20, places=12)

    def test_ocv_interpolation_midpoint(self):
        # Halfway between (0.2, 3.55) and (0.3, 3.62).
        self.assertAlmostEqual(CELL_18650.ocv(0.25), 3.585, places=12)

    def test_ocv_monotonic_increasing(self):
        previous = CELL_18650.ocv(0.0)
        soc = 0.01
        while soc <= 1.0 + 1e-9:
            current = CELL_18650.ocv(soc)
            self.assertGreater(current, previous)
            previous = current
            soc += 0.01

    def test_ocv_clamps_low(self):
        self.assertAlmostEqual(CELL_18650.ocv(-0.5), 3.00, places=12)

    def test_ocv_clamps_high(self):
        self.assertAlmostEqual(CELL_18650.ocv(1.5), 4.20, places=12)

    def test_ocv_wrapper(self):
        self.assertAlmostEqual(ocv(0.5), CELL_18650.ocv(0.5), places=12)

    def test_docv_dsoc_positive(self):
        self.assertGreater(CELL_18650.docv_dsoc(0.5), 0.0)
        self.assertGreater(CELL_18650.docv_dsoc(0.9), 0.0)

    def test_interp_helper(self):
        self.assertAlmostEqual(interp(0.5, [0.0, 1.0], [0.0, 10.0]), 5.0, places=12)
        self.assertAlmostEqual(interp(-1.0, [0.0, 1.0], [2.0, 4.0]), 2.0, places=12)


class TestSocFromOcv(unittest.TestCase):
    def test_roundtrip(self):
        for soc in (0.1, 0.3, 0.55, 0.8, 0.95):
            self.assertAlmostEqual(
                CELL_18650.soc_from_ocv(CELL_18650.ocv(soc)), soc, places=9
            )

    def test_known_point(self):
        self.assertAlmostEqual(CELL_18650.soc_from_ocv(3.74), 0.5, places=12)

    def test_clamps(self):
        self.assertAlmostEqual(CELL_18650.soc_from_ocv(2.0), 0.0, places=12)
        self.assertAlmostEqual(CELL_18650.soc_from_ocv(5.0), 1.0, places=12)

    def test_wrapper(self):
        self.assertAlmostEqual(soc_from_ocv(3.74), 0.5, places=12)


class TestResistance(unittest.TestCase):
    def test_factor_at_reference_is_one(self):
        self.assertAlmostEqual(CELL_18650.resistance_factor(25.0), 1.0, places=12)

    def test_factor_cold_is_larger(self):
        self.assertGreater(CELL_18650.resistance_factor(0.0), 1.0)

    def test_factor_cold_known(self):
        self.assertAlmostEqual(CELL_18650.resistance_factor(0.0), 2.512, places=3)

    def test_factor_hot_is_smaller(self):
        self.assertLess(CELL_18650.resistance_factor(45.0), 1.0)

    def test_resistance_scales_with_temperature(self):
        expected = CELL_18650.r0 * CELL_18650.resistance_factor(0.0)
        self.assertAlmostEqual(CELL_18650.resistance(0.0), expected, places=12)

    def test_resistance_defaults_to_reference(self):
        self.assertAlmostEqual(CELL_18650.resistance(), CELL_18650.r0, places=12)

    def test_resistances_length(self):
        self.assertEqual(len(CELL_18650.resistances(10.0)), 3)

    def test_wrappers(self):
        self.assertAlmostEqual(resistance(0.0), CELL_18650.resistance(0.0), places=12)
        self.assertAlmostEqual(
            resistance_factor(25.0), 1.0, places=12
        )


class TestCell(unittest.TestCase):
    def test_energy_wh(self):
        self.assertAlmostEqual(CELL_18650.energy_wh(), 2.5 * 3.6, places=12)

    def test_is_monotonic_true(self):
        self.assertTrue(CELL_18650.is_monotonic())

    def test_is_monotonic_false(self):
        bad = Cell(
            name="bad",
            capacity_ah=1.0,
            nominal_voltage=3.6,
            r0=0.03,
            ocv_table=((0.0, 3.0), (0.5, 3.9), (1.0, 3.8)),
        )
        self.assertFalse(bad.is_monotonic())

    def test_validation_bad_capacity(self):
        with self.assertRaises(ValueError):
            Cell("x", 0.0, 3.6, 0.03, ((0.0, 3.0), (1.0, 4.2)))

    def test_validation_short_table(self):
        with self.assertRaises(ValueError):
            Cell("x", 1.0, 3.6, 0.03, ((0.0, 3.0),))

    def test_validation_unsorted_soc(self):
        with self.assertRaises(ValueError):
            Cell("x", 1.0, 3.6, 0.03, ((0.5, 3.0), (0.2, 4.2)))


class TestRegistry(unittest.TestCase):
    def test_18650_registered(self):
        self.assertIn("18650", CELLS)

    def test_get_cell(self):
        self.assertEqual(get_cell("18650").name, CELL_18650.name)

    def test_get_cell_case_insensitive(self):
        self.assertEqual(get_cell("18650").name, "18650")

    def test_get_cell_unknown_raises(self):
        with self.assertRaises(ValueError):
            get_cell("aa")


if __name__ == "__main__":
    unittest.main()
