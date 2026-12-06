# battery-lab

[![tests](https://github.com/emirerdemir1/battery-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/emirerdemir1/battery-lab/actions/workflows/tests.yml)

**Dependency-free lithium-ion battery modelling and pack analysis, written from scratch.**

`battery-lab` is a small, pure-Python toolkit for modelling an 18650 Li-ion
cell: its open-circuit-voltage curve, an equivalent-circuit discharge/charge
model, state-of-charge estimation, series/parallel pack analysis, and thermal
checks. Everything is implemented by hand using only the Python standard
library — no NumPy, no SciPy, no pandas, no Matplotlib. It is useful as a
reference implementation, a teaching aid, and a lightweight command-line tool
for quick battery studies.

- Pure standard library: `math`, `csv`, `json`, `argparse`, `pathlib`.
- Python 3.9+ compatible.
- An OCV–SOC model for an 18650 cell with a temperature-dependent resistance.
- A 1-RC (and optional 2-RC) equivalent-circuit model with an exact RC-step
  integrator for constant-current discharge and charge.
- CC/CV charging profiles, charge time to a target SOC, and delivered energy.
- SOC estimation by coulomb counting, OCV look-up, and an extended Kalman
  filter, compared on one profile.
- Series/parallel packs, usable energy with a voltage cut-off, passive cell
  balancing, and a state-of-health estimate.
- Heat generation, steady-state temperature, and a cooling check.
- A CLI (`discharge`, `charge`, `soc`, `pack`) that writes CSV, JSON and SVG.

## Modules

| Module | Contents |
| --- | --- |
| `battery_lab/cell.py` | `Cell`, `CELL_18650`, `CELLS`, `ocv`, `soc_from_ocv`, `resistance`, `resistance_factor`, `get_cell`, `interp` |
| `battery_lab/model.py` | `simulate`, `discharge`, `rc_step`, `constant_current`, `trapezoid`, `energy_wh`, `Simulation` |
| `battery_lab/charge.py` | `cc_cv`, `charge_time_cc`, `time_to_soc`, `charge_time_to_soc`, `energy_delivered`, `ChargeResult` |
| `battery_lab/soc.py` | `coulomb_soc`, `coulomb_count`, `ocv_soc`, `ocv_lookup`, `ekf`, `compare` |
| `battery_lab/pack.py` | `Pack`, `build_pack`, `pack_voltage`, `pack_capacity_ah`, `pack_energy_wh`, `pack_resistance`, `usable_energy_wh`, `passive_balance`, `state_of_health` |
| `battery_lab/thermal.py` | `heat_generation`, `steady_state_temperature`, `cell_temperature`, `equilibrium_temperature`, `cooling_check`, `temperature_after` |
| `battery_lab/plot.py` | `line_chart`, `discharge_svg`, `cccv_svg`, `soc_svg` |
| `battery_lab/cli.py` | `build_parser`, `main` — the `discharge`, `charge`, `soc` and `pack` subcommands |
| `battery_lab/__main__.py` | Enables `python -m battery_lab` |

## The cell model

The open-circuit voltage is a monotonic table of `(SOC, volts)` pairs,
interpolated linearly and defended by `Cell.is_monotonic()`:

| SOC | 0.00 | 0.05 | 0.10 | 0.20 | 0.30 | 0.40 | 0.50 | 0.60 | 0.70 | 0.80 | 0.90 | 1.00 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OCV (V) | 3.00 | 3.30 | 3.45 | 3.55 | 3.62 | 3.68 | 3.74 | 3.82 | 3.90 | 4.00 | 4.11 | 4.20 |

The internal resistance follows an Arrhenius temperature law with
temperatures in kelvin:

```
R(T) = R0 * exp(beta * (1/T - 1/T_ref))          beta = activation_temp
```

The terminal voltage of the 1-RC Thevenin circuit is

```
V = OCV(SOC) - I * R0 - v1                       and v2 for the 2-RC model
```

with the polarisation branch advanced by its exact zero-order-hold update per
step `dt`:

```
v1[k+1] = a * v1[k] + I * R1 * (1 - a),          a = exp(-dt / tau1)
```

so a constant current reproduces the textbook RC step
`v(t) = I * R1 * (1 - exp(-t / tau1))` at the sample times.

Sign convention: current is positive during discharge; charging uses a
negative current and raises the SOC.

## Installation

```bash
pip install .
```

or, for development, simply run from the repository root without installing:

```bash
python -m battery_lab --help
```

## Command line usage

### `discharge` — constant-current discharge curve

Discharges the cell at 0.5C and writes `discharge.csv`
(`time_s,soc,voltage_v,current_a,ocv_v`), `summary.json` and `discharge.svg`.

```bash
python -m battery_lab discharge --current 1.25 --dt 1 --out out/discharge
```

Real output:

```text
battery-lab discharge
  cell              : 18650
  current           : 1.25 A
  soc0              : 1
  dt                : 1 s
  points            : 7201
  duration          : 7200.0 s
  energy            : 9.2209 Wh
  final soc         : 0.0000
  final voltage     : 2.9375 V
  wrote             : out\discharge\discharge.csv
  wrote             : out\discharge\summary.json
  wrote             : out\discharge\discharge.svg
```

The generated `summary.json`:

```json
{
  "cell": "18650",
  "capacity_ah": 2.5,
  "current_a": 1.25,
  "soc0": 1.0,
  "dt_s": 1.0,
  "temp_c": null,
  "cutoff_v": 2.5,
  "order": 1,
  "points": 7201,
  "duration_s": 7200.0,
  "energy_wh": 9.220885440778622,
  "final_soc": -1.0931441299030786e-13,
  "final_voltage_v": 2.9375
}
```

The first few lines of `discharge.csv`:

```text
time_s,soc,voltage_v,current_a,ocv_v
0.0,1.0,4.1625000000000005,1.25,4.2
1.0,0.9998611111111111,4.161555402512051,1.25,4.1998750000000005
2.0,0.9997222222222222,4.16063767462579,1.25,4.19975
```

### `charge` — CC/CV charge profile

Charges at 0.5C: constant current until 4.2 V, then constant voltage until the
current tapers below C/20. Writes `charge.csv`
(`time_s,soc,voltage_v,current_a,phase`), `summary.json` and `charge.svg`.

```bash
python -m battery_lab charge --current 1.25 --dt 1 --out out/charge
```

Real output:

```text
battery-lab charge
  cell              : 18650
  current           : 1.25 A
  soc0              : 0
  v_cv              : 4.2 V
  points            : 7868
  cc time           : 6700.0 s
  cv time           : 1167.0 s
  total time        : 7867.0 s
  energy            : 9.4522 Wh
  final soc         : 0.9929
  wrote             : out\charge\charge.csv
  wrote             : out\charge\summary.json
  wrote             : out\charge\charge.svg
```

The generated `summary.json`:

```json
{
  "cell": "18650",
  "capacity_ah": 2.5,
  "current_a": 1.25,
  "soc0": 0.0,
  "v_cv": 4.2,
  "dt_s": 1.0,
  "temp_c": null,
  "order": 1,
  "points": 7868,
  "cc_time_s": 6700.0,
  "cv_time_s": 1167.0,
  "total_time_s": 7867.0,
  "energy_wh": 9.452165586135449,
  "final_soc": 0.9928935966859008,
  "final_voltage_v": 4.2
}
```

### `soc` — compare SOC estimation methods

Runs a discharge and estimates the SOC three ways on the same data. The
estimators start from a deliberately wrong initial guess of 0.6 (the true value
is 1.0) to show how each behaves. Writes `soc.csv`
(`time_s,true_soc,coulomb,ocv,ekf`), `summary.json` and `soc.svg`.

```bash
python -m battery_lab soc --current 1.25 --dt 1 --out out/soc
```

Real output:

```text
battery-lab soc
  cell              : 18650
  current           : 1.25 A
  true soc0         : 1
  estimate soc0     : 0.6
  points            : 7201
  true final        : 0.0000
  coulomb final     : -0.4000 (rms 0.4000)
  ocv final         : 0.0000 (rms 0.0743)
  ekf final         : 0.0000 (rms 0.0079)
  wrote             : out\soc\soc.csv
  wrote             : out\soc\summary.json
  wrote             : out\soc\soc.svg
```

Coulomb counting keeps the 0.4 offset from its wrong start, OCV look-up is
pulled low by the IR drop at the start of the discharge, and the EKF converges
to the true SOC — its RMS error is an order of magnitude smaller than the OCV
look-up's.

The generated `summary.json`:

```json
{
  "cell": "18650",
  "current_a": 1.25,
  "soc0": 1.0,
  "soc0_est": 0.6,
  "dt_s": 1.0,
  "points": 7201,
  "true_final_soc": -1.0931441299030786e-13,
  "errors": {
    "coulomb": {
      "final": -0.39999999999995306,
      "rms": 0.3999999999999686,
      "max_abs": 0.4
    },
    "ocv": {
      "final": 1.0931441299030786e-13,
      "rms": 0.07425492279397078,
      "max_abs": 0.10416666666666696
    },
    "ekf": {
      "final": 1.0931441299030786e-13,
      "rms": 0.007864207861121977,
      "max_abs": 0.23118535390148032
    }
  }
}
```

### `pack` — series/parallel pack analysis

Builds a 3S2P pack, computes the usable energy down to a 9.0 V pack cut-off,
and balances a set of cell SOCs through a 10 ohm bleed resistor. Writes
`pack.csv` (`metric,value`), `pack.json` and `pack.svg`.

```bash
python -m battery_lab pack --series 3 --parallel 2 --cutoff 9.0 --current 5 --out out/pack
```

Real output:

```text
battery-lab pack
  cell              : 18650
  series            : 3
  parallel          : 2
  pack voltage      : 10.800 V
  capacity          : 5.0000 Ah
  energy            : 54.0000 Wh
  resistance        : 0.04500 ohm
  usable energy     : 53.4745 Wh
  soh               : 1.0000
  balance time      : 3249.1 s
  wrote             : out\pack\pack.csv
  wrote             : out\pack\pack.json
  wrote             : out\pack\pack.svg
```

The generated `pack.json`:

```json
{
  "cell": "18650",
  "n_series": 3,
  "n_parallel": 2,
  "cells": 6,
  "pack_voltage_v": 10.8,
  "capacity_ah": 5.0,
  "energy_wh": 54.0,
  "resistance_ohm": 0.045,
  "usable_energy_wh": 53.47453182869214,
  "soh": 1.0,
  "balance": {
    "time_s": 3249.0974729241852,
    "bleed_current_a": 0.41550000000000004,
    "wasted_ah": 0.7499999999999996,
    "wasted_energy_wh": 3.0581249999999986,
    "initial_spread": 0.1499999999999999,
    "final_socs": [
      0.8,
      0.8,
      0.8,
      0.8
    ]
  }
}
```

## A worked example

Take the 2.5 Ah, 3.6 V nominal 18650 cell (`CELL_18650`). Charging from empty
to 50% SOC at 1.25 A is pure coulomb counting:

```
t = delta_soc * Q / I = 0.5 * 2.5 Ah / 1.25 A = 1.0 h = 3600 s
```

Building a 3S2P pack scales the cell linearly — 3 cells in series triple the
voltage, 2 strings in parallel double the capacity:

```
V_pack = 3 * 3.6 V    = 10.8 V
Q_pack = 2 * 2.5 Ah   = 5.0 Ah
E_pack = 3 * 2 * 9.0  = 54.0 Wh
R_pack = (3 / 2) * 0.03 = 0.045 ohm
```

## Library usage

```python
from battery_lab.cell import CELL_18650
from battery_lab.model import discharge
from battery_lab.charge import charge_time_cc
from battery_lab.soc import coulomb_soc, ekf
from battery_lab.pack import build_pack, pack_voltage, pack_capacity_ah

# Charge time by coulomb counting.
print(charge_time_cc(0.5, CELL_18650.capacity_ah, 1.25))   # -> 3600.0

# SOC after a known charge: 0.25 + 0.5 Ah / 2.0 Ah = 0.5.
print(coulomb_soc(0.5, 2.0, 0.25))                         # -> 0.5

# Discharge curve and an EKF estimate from its terminal voltage.
sim = discharge(CELL_18650, 1.25, dt=1.0)
estimate = ekf(sim.voltage, sim.current, 1.0, cell=CELL_18650, soc0=0.6)
print(estimate[-1], sim.soc[-1])                           # -> ~0.0 ~0.0

# Pack scaling.
pack = build_pack(3, 2)
print(pack_voltage(pack, 3.6), pack_capacity_ah(pack))     # -> 10.8 5.0
```

## Tests

The test suite covers the OCV interpolation and monotonicity, the RC-step and
1-RC/2-RC discharge models, the CC/CV profile and charge time, the three SOC
estimators, pack scaling and balancing, the thermal model, the SVG plotting,
and the CLI. It includes hand-computed known values (coulomb counting after a
known charge, CC charge time for a stated current, pack voltage and capacity,
the RC step, and `energy = integral(V * I)`). Run it with:

```bash
python -m unittest discover -s tests -t .
```

Expected result:

```text
Ran 164 tests in ...s

OK
```

On Windows PowerShell, `unittest` writes its progress to stderr, so the shell
may report a non-zero exit code even when the run ends with `OK`; trust the
`OK` line.

## License

MIT License. See [LICENSE](LICENSE).

Copyright (c) 2026 Emir Erdemir.
