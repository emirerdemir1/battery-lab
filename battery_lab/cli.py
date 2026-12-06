"""Command line interface for battery-lab.

Four subcommands are provided:

``discharge``
    Simulate a constant-current discharge and write ``discharge.csv``,
    ``summary.json`` and ``discharge.svg``.

``charge``
    Simulate a CC/CV charge and write ``charge.csv``, ``summary.json`` and
    ``charge.svg``.

``soc``
    Estimate the SOC by coulomb counting, OCV look-up and an EKF on the same
    discharge, writing ``soc.csv``, ``summary.json`` and ``soc.svg``.

``pack``
    Build a series/parallel pack, compute its usable energy and balance time,
    and write ``pack.csv``, ``pack.json`` and ``pack.svg``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from .cell import get_cell
from .charge import cc_cv
from .model import discharge
from .pack import (
    build_pack,
    pack_capacity_ah,
    pack_energy_wh,
    pack_resistance,
    pack_voltage,
    passive_balance,
    state_of_health,
    usable_energy_wh,
)
from .plot import cccv_svg, discharge_svg, soc_svg
from .soc import coulomb_count, ekf, ocv_lookup

__all__ = ["build_parser", "main"]


def _row(label, value):
    print("  %-18s: %s" % (label, value))


def _snap(value):
    """Return 0.0 for tiny values so displays do not show ``-0.0000``."""
    return 0.0 if abs(value) < 5e-5 else value


def _rms(error_list):
    if not error_list:
        return 0.0
    return math.sqrt(sum(e * e for e in error_list) / len(error_list))


def _write_csv(path, header, rows):
    with path.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)


def _write_json(path, payload):
    with path.open("w") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")


def _run_discharge(args):
    cell = get_cell(args.cell)
    sim = discharge(
        cell,
        args.current,
        dt=args.dt,
        cutoff=args.cutoff,
        soc0=args.soc0,
        order=args.order,
        temp_c=args.temp,
    )
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    _write_csv(
        out_dir / "discharge.csv",
        ["time_s", "soc", "voltage_v", "current_a", "ocv_v"],
        [
            [sim.time[i], sim.soc[i], sim.voltage[i], sim.current[i], sim.ocv[i]]
            for i in range(len(sim.time))
        ],
    )

    summary = {
        "cell": cell.name,
        "capacity_ah": cell.capacity_ah,
        "current_a": args.current,
        "soc0": args.soc0,
        "dt_s": args.dt,
        "temp_c": args.temp,
        "cutoff_v": args.cutoff if args.cutoff is not None else cell.min_voltage,
        "order": args.order,
        "points": len(sim.time),
        "duration_s": sim.duration,
        "energy_wh": sim.energy_wh(),
        "final_soc": sim.soc[-1],
        "final_voltage_v": sim.voltage[-1],
    }
    _write_json(out_dir / "summary.json", summary)
    discharge_svg(sim, out_dir / "discharge.svg")

    print("battery-lab discharge")
    _row("cell", cell.name)
    _row("current", "%g A" % args.current)
    _row("soc0", "%g" % args.soc0)
    _row("dt", "%g s" % args.dt)
    _row("points", len(sim.time))
    _row("duration", "%.1f s" % sim.duration)
    _row("energy", "%.4f Wh" % sim.energy_wh())
    _row("final soc", "%.4f" % _snap(sim.soc[-1]))
    _row("final voltage", "%.4f V" % sim.voltage[-1])
    _row("wrote", out_dir / "discharge.csv")
    _row("wrote", out_dir / "summary.json")
    _row("wrote", out_dir / "discharge.svg")
    return 0


def _run_charge(args):
    cell = get_cell(args.cell)
    result = cc_cv(
        cell,
        args.current,
        dt=args.dt,
        v_cv=args.v_cv,
        soc0=args.soc0,
        i_cutoff=args.i_cutoff,
        order=args.order,
        temp_c=args.temp,
    )
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    _write_csv(
        out_dir / "charge.csv",
        ["time_s", "soc", "voltage_v", "current_a", "phase"],
        [
            [
                result.time[i],
                result.soc[i],
                result.voltage[i],
                result.current[i],
                result.phase[i],
            ]
            for i in range(len(result.time))
        ],
    )

    summary = {
        "cell": cell.name,
        "capacity_ah": cell.capacity_ah,
        "current_a": args.current,
        "soc0": args.soc0,
        "v_cv": args.v_cv if args.v_cv is not None else cell.max_voltage,
        "dt_s": args.dt,
        "temp_c": args.temp,
        "order": args.order,
        "points": len(result.time),
        "cc_time_s": result.cc_time,
        "cv_time_s": result.cv_time,
        "total_time_s": result.total_time,
        "energy_wh": result.energy_wh,
        "final_soc": result.final_soc,
        "final_voltage_v": result.voltage[-1] if result.voltage else 0.0,
    }
    _write_json(out_dir / "summary.json", summary)
    cccv_svg(result, out_dir / "charge.svg")

    print("battery-lab charge")
    _row("cell", cell.name)
    _row("current", "%g A" % args.current)
    _row("soc0", "%g" % args.soc0)
    _row("v_cv", "%g V" % summary["v_cv"])
    _row("points", len(result.time))
    _row("cc time", "%.1f s" % result.cc_time)
    _row("cv time", "%.1f s" % result.cv_time)
    _row("total time", "%.1f s" % result.total_time)
    _row("energy", "%.4f Wh" % result.energy_wh)
    _row("final soc", "%.4f" % result.final_soc)
    _row("wrote", out_dir / "charge.csv")
    _row("wrote", out_dir / "summary.json")
    _row("wrote", out_dir / "charge.svg")
    return 0


def _run_soc(args):
    cell = get_cell(args.cell)
    sim = discharge(
        cell,
        args.current,
        dt=args.dt,
        cutoff=args.cutoff,
        soc0=args.soc0,
        temp_c=args.temp,
    )
    times = sim.time
    currents = sim.current
    voltages = sim.voltage
    true = sim.soc

    coulomb = coulomb_count(currents, args.dt, cell.capacity_ah, args.soc0_est)
    ocv = ocv_lookup(voltages, cell)
    kalman = ekf(
        voltages,
        currents,
        args.dt,
        cell=cell,
        soc0=args.soc0_est,
        temp_c=args.temp,
    )

    estimators = {"coulomb": coulomb, "ocv": ocv, "ekf": kalman}
    errors = {}
    for name, estimates in estimators.items():
        diffs = [estimates[i] - true[i] for i in range(len(true))]
        errors[name] = {
            "final": diffs[-1],
            "rms": _rms(diffs),
            "max_abs": max(abs(d) for d in diffs),
        }

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    _write_csv(
        out_dir / "soc.csv",
        ["time_s", "true_soc", "coulomb", "ocv", "ekf"],
        [
            [times[i], true[i], coulomb[i], ocv[i], kalman[i]]
            for i in range(len(times))
        ],
    )

    summary = {
        "cell": cell.name,
        "current_a": args.current,
        "soc0": args.soc0,
        "soc0_est": args.soc0_est,
        "dt_s": args.dt,
        "points": len(times),
        "true_final_soc": true[-1],
        "errors": errors,
    }
    _write_json(out_dir / "summary.json", summary)
    soc_svg(
        times,
        {"true": true, "coulomb": coulomb, "OCV": ocv, "EKF": kalman},
        out_dir / "soc.svg",
    )

    print("battery-lab soc")
    _row("cell", cell.name)
    _row("current", "%g A" % args.current)
    _row("true soc0", "%g" % args.soc0)
    _row("estimate soc0", "%g" % args.soc0_est)
    _row("points", len(times))
    _row("true final", "%.4f" % _snap(true[-1]))
    for name in ("coulomb", "ocv", "ekf"):
        _row(
            name + " final",
            "%.4f (rms %.4f)"
            % (_snap(errors[name]["final"]), errors[name]["rms"]),
        )
    _row("wrote", out_dir / "soc.csv")
    _row("wrote", out_dir / "summary.json")
    _row("wrote", out_dir / "soc.svg")
    return 0


def _run_pack(args):
    cell = get_cell(args.cell)
    p = build_pack(args.series, args.parallel, cell)
    socs = [float(x) for x in args.socs.split(",") if x.strip()]

    pack_voltage_v = pack_voltage(p, cell.nominal_voltage)
    capacity_ah = pack_capacity_ah(p)
    energy_wh = pack_energy_wh(p)
    resistance_ohm = pack_resistance(p, args.temp)

    current = args.current if args.current is not None else capacity_ah
    usable_wh = usable_energy_wh(
        p, current, dt=args.dt, cutoff_voltage=args.cutoff, temp_c=args.temp
    )

    balance = passive_balance(socs, args.bleed_resistance, cell)
    soh = state_of_health(capacity_ah, capacity_ah, resistance_ohm, resistance_ohm)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    metrics = [
        ["series", p.n_series],
        ["parallel", p.n_parallel],
        ["cells", p.cell_count()],
        ["pack_voltage_v", pack_voltage_v],
        ["capacity_ah", capacity_ah],
        ["energy_wh", energy_wh],
        ["resistance_ohm", resistance_ohm],
        ["usable_energy_wh", usable_wh],
        ["soh", soh.soh],
        ["balance_time_s", balance["time_s"]],
        ["wasted_energy_wh", balance["wasted_energy_wh"]],
    ]
    _write_csv(out_dir / "pack.csv", ["metric", "value"], metrics)

    payload = {
        "cell": cell.name,
        "n_series": p.n_series,
        "n_parallel": p.n_parallel,
        "cells": p.cell_count(),
        "pack_voltage_v": pack_voltage_v,
        "capacity_ah": capacity_ah,
        "energy_wh": energy_wh,
        "resistance_ohm": resistance_ohm,
        "usable_energy_wh": usable_wh,
        "soh": soh.soh,
        "balance": balance,
    }
    _write_json(out_dir / "pack.json", payload)

    indices = list(range(len(socs)))
    soc_svg(
        indices,
        {"before": socs, "after": balance["final_socs"]},
        out_dir / "pack.svg",
        title="Cell balancing",
    )

    print("battery-lab pack")
    _row("cell", cell.name)
    _row("series", p.n_series)
    _row("parallel", p.n_parallel)
    _row("pack voltage", "%.3f V" % pack_voltage_v)
    _row("capacity", "%.4f Ah" % capacity_ah)
    _row("energy", "%.4f Wh" % energy_wh)
    _row("resistance", "%.5f ohm" % resistance_ohm)
    _row("usable energy", "%.4f Wh" % usable_wh)
    _row("soh", "%.4f" % soh.soh)
    _row("balance time", "%.1f s" % balance["time_s"])
    _row("wrote", out_dir / "pack.csv")
    _row("wrote", out_dir / "pack.json")
    _row("wrote", out_dir / "pack.svg")
    return 0


def build_parser():
    """Build and return the argument parser for the ``battery-lab`` CLI."""
    parser = argparse.ArgumentParser(
        prog="battery-lab",
        description="Dependency-free lithium-ion battery modelling and pack analysis.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(sp):
        sp.add_argument("--cell", default="18650", help="registered cell name")
        sp.add_argument("--dt", type=float, default=1.0, help="time step in seconds")
        sp.add_argument(
            "--temp", type=float, default=None, help="cell temperature in Celsius"
        )
        sp.add_argument("--order", type=int, default=1, choices=[1, 2], help="RC order")
        sp.add_argument("--out", default="out", help="output directory")

    sp = sub.add_parser("discharge", help="constant-current discharge curve")
    sp.add_argument("--current", type=float, required=True, help="discharge current in A")
    sp.add_argument("--soc0", type=float, default=1.0, help="initial SOC")
    sp.add_argument("--cutoff", type=float, default=None, help="voltage cut-off in V")
    add_common(sp)
    sp.set_defaults(func=_run_discharge)

    cp = sub.add_parser("charge", help="CC/CV charge profile")
    cp.add_argument("--current", type=float, required=True, help="charge current in A")
    cp.add_argument("--soc0", type=float, default=0.0, help="initial SOC")
    cp.add_argument("--v-cv", dest="v_cv", type=float, default=None, help="CV limit in V")
    cp.add_argument(
        "--i-cutoff", dest="i_cutoff", type=float, default=None,
        help="CV termination current in A",
    )
    add_common(cp)
    cp.set_defaults(func=_run_charge)

    pp = sub.add_parser("soc", help="compare SOC estimation methods")
    pp.add_argument("--current", type=float, default=1.25, help="discharge current in A")
    pp.add_argument("--soc0", type=float, default=1.0, help="true initial SOC")
    pp.add_argument(
        "--soc0-est", dest="soc0_est", type=float, default=0.6,
        help="estimator initial SOC guess",
    )
    pp.add_argument("--cutoff", type=float, default=None, help="voltage cut-off in V")
    add_common(pp)
    pp.set_defaults(func=_run_soc)

    kp = sub.add_parser("pack", help="series/parallel pack analysis")
    kp.add_argument("--series", type=int, default=3, help="cells in series")
    kp.add_argument("--parallel", type=int, default=2, help="parallel strings")
    kp.add_argument(
        "--current", type=float, default=None, help="pack discharge current in A"
    )
    kp.add_argument("--cutoff", type=float, default=None, help="pack cut-off in V")
    kp.add_argument(
        "--bleed-resistance", dest="bleed_resistance", type=float, default=10.0,
        help="balancing bleed resistor in ohms",
    )
    kp.add_argument(
        "--socs", default="0.90,0.85,0.80,0.95", help="comma-separated cell SOCs"
    )
    add_common(kp)
    kp.set_defaults(func=_run_pack)

    return parser


def main(argv=None):
    """Entry point.  ``argv`` defaults to ``sys.argv[1:]`` when ``None``."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
