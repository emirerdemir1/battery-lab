"""Tests for :mod:`battery_lab.plot`."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from battery_lab.cell import CELL_18650
from battery_lab.charge import cc_cv
from battery_lab.model import discharge
from battery_lab.plot import cccv_svg, discharge_svg, line_chart, soc_svg


class _TempDirMixin:
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.out = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


class TestLineChart(_TempDirMixin, unittest.TestCase):
    def _panels(self):
        return [
            {
                "ylabel": "volts",
                "series": [
                    {"label": "a", "x": [0, 1, 2], "y": [1.0, 2.0, 3.0]},
                ],
            }
        ]

    def test_returns_svg(self):
        svg = line_chart(self._panels())
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("</svg>", svg)

    def test_contains_polyline(self):
        svg = line_chart(self._panels())
        self.assertIn("<polyline", svg)

    def test_contains_label(self):
        svg = line_chart(self._panels(), title="my chart")
        self.assertIn("my chart", svg)
        self.assertIn("volts", svg)

    def test_writes_file(self):
        path = self.out / "chart.svg"
        line_chart(self._panels(), path=path)
        self.assertTrue(path.exists())
        self.assertIn("<svg", path.read_text(encoding="utf-8"))

    def test_two_series(self):
        panels = [
            {
                "ylabel": "y",
                "series": [
                    {"label": "a", "x": [0, 1], "y": [0.0, 1.0]},
                    {"label": "b", "x": [0, 1], "y": [1.0, 0.0]},
                ],
            }
        ]
        svg = line_chart(panels)
        self.assertEqual(svg.count("<polyline"), 2)

    def test_empty_series_is_safe(self):
        svg = line_chart([{"ylabel": "y", "series": []}])
        self.assertIn("<svg", svg)


class TestWrappers(_TempDirMixin, unittest.TestCase):
    def test_discharge_svg(self):
        sim = discharge(CELL_18650, 1.25, dt=10.0)
        svg = discharge_svg(sim, self.out / "d.svg")
        self.assertIn("<svg", svg)
        self.assertTrue((self.out / "d.svg").exists())

    def test_cccv_svg_has_two_panels(self):
        result = cc_cv(CELL_18650, 1.25, dt=10.0)
        svg = cccv_svg(result, self.out / "c.svg")
        self.assertIn("voltage (V)", svg)
        self.assertIn("current (A)", svg)

    def test_soc_svg(self):
        svg = soc_svg(
            [0, 10, 20],
            {"true": [1.0, 0.9, 0.8], "EKF": [0.8, 0.85, 0.82]},
            self.out / "s.svg",
        )
        self.assertIn("EKF", svg)
        self.assertTrue((self.out / "s.svg").exists())


if __name__ == "__main__":
    unittest.main()
