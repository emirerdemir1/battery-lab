"""Tests for the :mod:`battery_lab.cli` command line interface."""

from __future__ import annotations

import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from battery_lab.cli import main


class _TempOutMixin:
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.out = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def call(self, argv):
        """Run the CLI quietly and return its exit code."""
        with contextlib.redirect_stdout(io.StringIO()):
            return main(argv)


class TestDischargeCommand(_TempOutMixin, unittest.TestCase):
    def test_creates_files(self):
        rc = self.call(
            ["discharge", "--current", "1.25", "--dt", "10", "--out", str(self.out)]
        )
        self.assertEqual(rc, 0)
        self.assertTrue((self.out / "discharge.csv").exists())
        self.assertTrue((self.out / "summary.json").exists())
        self.assertTrue((self.out / "discharge.svg").exists())

    def test_csv_header(self):
        self.call(["discharge", "--current", "2.5", "--dt", "10", "--out", str(self.out)])
        with (self.out / "discharge.csv").open(newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(
            rows[0], ["time_s", "soc", "voltage_v", "current_a", "ocv_v"]
        )
        self.assertGreater(len(rows) - 1, 10)

    def test_summary_keys(self):
        self.call(["discharge", "--current", "1.25", "--dt", "10", "--out", str(self.out)])
        with (self.out / "summary.json").open() as fh:
            summary = json.load(fh)
        for key in ("cell", "current_a", "energy_wh", "final_soc", "points"):
            self.assertIn(key, summary)
        self.assertGreater(summary["energy_wh"], 0.0)

    def test_svg_has_content(self):
        self.call(["discharge", "--current", "1.25", "--dt", "10", "--out", str(self.out)])
        text = (self.out / "discharge.svg").read_text(encoding="utf-8")
        self.assertIn("<svg", text)


class TestChargeCommand(_TempOutMixin, unittest.TestCase):
    def test_creates_files(self):
        rc = self.call(
            ["charge", "--current", "1.25", "--dt", "10", "--out", str(self.out)]
        )
        self.assertEqual(rc, 0)
        self.assertTrue((self.out / "charge.csv").exists())
        self.assertTrue((self.out / "summary.json").exists())
        self.assertTrue((self.out / "charge.svg").exists())

    def test_csv_header(self):
        self.call(["charge", "--current", "1.25", "--dt", "10", "--out", str(self.out)])
        with (self.out / "charge.csv").open(newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(
            rows[0], ["time_s", "soc", "voltage_v", "current_a", "phase"]
        )

    def test_summary_has_cc_and_cv(self):
        self.call(["charge", "--current", "1.25", "--dt", "10", "--out", str(self.out)])
        with (self.out / "summary.json").open() as fh:
            summary = json.load(fh)
        self.assertGreater(summary["cc_time_s"], 0.0)
        self.assertGreater(summary["cv_time_s"], 0.0)
        self.assertAlmostEqual(
            summary["total_time_s"],
            summary["cc_time_s"] + summary["cv_time_s"],
            places=6,
        )
        self.assertGreater(summary["final_soc"], 0.99)


class TestSocCommand(_TempOutMixin, unittest.TestCase):
    def _run(self):
        return self.call(
            [
                "soc", "--current", "1.25", "--dt", "10",
                "--soc0", "1.0", "--soc0-est", "0.6", "--out", str(self.out),
            ]
        )

    def test_creates_files(self):
        rc = self._run()
        self.assertEqual(rc, 0)
        self.assertTrue((self.out / "soc.csv").exists())
        self.assertTrue((self.out / "summary.json").exists())
        self.assertTrue((self.out / "soc.svg").exists())

    def test_csv_header(self):
        self._run()
        with (self.out / "soc.csv").open(newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0], ["time_s", "true_soc", "coulomb", "ocv", "ekf"])

    def test_summary_keys(self):
        self._run()
        with (self.out / "summary.json").open() as fh:
            summary = json.load(fh)
        for key in ("errors", "true_final_soc", "soc0_est", "points"):
            self.assertIn(key, summary)
        for name in ("coulomb", "ocv", "ekf"):
            self.assertIn(name, summary["errors"])

    def test_ekf_converges(self):
        self._run()
        with (self.out / "summary.json").open() as fh:
            summary = json.load(fh)
        ekf_final = summary["errors"]["ekf"]["final"]
        self.assertLess(abs(ekf_final), 0.05)
        self.assertLess(
            summary["errors"]["ekf"]["rms"], summary["errors"]["coulomb"]["rms"]
        )


class TestPackCommand(_TempOutMixin, unittest.TestCase):
    def _run(self):
        return self.call(
            [
                "pack", "--series", "3", "--parallel", "2",
                "--cutoff", "9.0", "--current", "5", "--dt", "10",
                "--out", str(self.out),
            ]
        )

    def test_creates_files(self):
        rc = self._run()
        self.assertEqual(rc, 0)
        self.assertTrue((self.out / "pack.csv").exists())
        self.assertTrue((self.out / "pack.json").exists())
        self.assertTrue((self.out / "pack.svg").exists())

    def test_csv_rows(self):
        self._run()
        with (self.out / "pack.csv").open(newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0], ["metric", "value"])
        self.assertEqual(len(rows) - 1, 11)

    def test_json_values(self):
        self._run()
        with (self.out / "pack.json").open() as fh:
            payload = json.load(fh)
        self.assertEqual(payload["n_series"], 3)
        self.assertEqual(payload["n_parallel"], 2)
        self.assertAlmostEqual(payload["pack_voltage_v"], 3 * 3.6, places=9)
        self.assertAlmostEqual(payload["capacity_ah"], 2 * 2.5, places=9)
        self.assertAlmostEqual(payload["soh"], 1.0, places=9)

    def test_balance_present(self):
        self._run()
        with (self.out / "pack.json").open() as fh:
            payload = json.load(fh)
        self.assertIn("balance", payload)
        self.assertGreater(payload["balance"]["time_s"], 0.0)


if __name__ == "__main__":
    unittest.main()
