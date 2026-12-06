"""State-of-charge estimation: coulomb counting, OCV look-up and an EKF.

Three estimators are provided so they can be compared on the same profile:

* :func:`coulomb_count` -- open-loop integration of the current (accurate only
  when the initial SOC and the capacity are known);
* :func:`ocv_lookup` -- inverts the OCV curve from the measured voltage (no
  drift, but biased whenever the cell is under load);
* :func:`ekf` -- a two-state extended Kalman filter over ``[SOC, v1]`` that
  fuses the current integration with the voltage measurement.

Sign convention: current is positive during discharge, as in
:mod:`battery_lab.model`.

Only the Python standard library (``math``) is used.
"""

from __future__ import annotations

import math

from .cell import CELL_18650, Cell

__all__ = [
    "coulomb_soc",
    "coulomb_count",
    "ocv_soc",
    "ocv_lookup",
    "ekf",
    "compare",
]


def coulomb_soc(charge_ah, capacity_ah, soc0=0.0):
    """Return the SOC after ``charge_ah`` ampere-hours enter the cell.

    ``SOC = soc0 + charge_ah / capacity_ah``.  A negative ``charge_ah`` (a
    discharge) lowers the SOC.
    """
    if capacity_ah <= 0.0:
        raise ValueError("capacity_ah must be > 0")
    return soc0 + charge_ah / capacity_ah


def coulomb_count(currents, dt, capacity_ah, soc0=1.0):
    """Return the SOC samples from open-loop integration of ``currents``.

    ``soc[k]`` is the SOC at sample ``k`` (the state before applying
    ``currents[k]``), matching :func:`battery_lab.model.simulate`.
    """
    if dt <= 0.0:
        raise ValueError("dt must be > 0")
    if capacity_ah <= 0.0:
        raise ValueError("capacity_ah must be > 0")
    out = []
    soc = float(soc0)
    for current in currents:
        out.append(soc)
        soc = soc - current * dt / (3600.0 * capacity_ah)
    return out


def ocv_soc(voltage, cell=CELL_18650):
    """Return the SOC implied by an open-circuit ``voltage`` for ``cell``."""
    return cell.soc_from_ocv(voltage)


def ocv_lookup(voltages, cell=CELL_18650):
    """Return a list of SOC estimates from OCV look-up on ``voltages``."""
    return [cell.soc_from_ocv(v) for v in voltages]


def ekf(
    voltages,
    currents,
    dt,
    cell=CELL_18650,
    soc0=1.0,
    order=1,
    temp_c=None,
    p_soc0=1.0e-2,
    p_v1_0=1.0e-2,
    q_soc=1.0e-9,
    q_v1=1.0e-7,
    r=1.0e-4,
):
    """Return SOC estimates from a two-state extended Kalman filter.

    The state is ``[SOC, v1]``.  The predict step integrates the current and
    relaxes the polarisation branch; the update step corrects both using the
    measured terminal voltage and the OCV slope ``dOCV/dSOC``.  Noise parameters
    are the initial covariances ``p_soc0``/``p_v1_0``, the process noises
    ``q_soc``/``q_v1`` and the measurement variance ``r`` (volts squared).
    """
    if dt <= 0.0:
        raise ValueError("dt must be > 0")
    if order != 1:
        raise ValueError("the EKF is implemented for the 1-RC model only")

    r0, r1, _ = cell.resistances(temp_c)
    a = math.exp(-dt / cell.tau1) if cell.tau1 > 0.0 else 0.0
    b = r1 * (1.0 - a)

    soc = float(soc0)
    v1 = 0.0
    p00 = float(p_soc0)
    p01 = 0.0
    p10 = 0.0
    p11 = float(p_v1_0)

    estimates = []
    for k in range(len(voltages)):
        current = currents[k]
        measurement = voltages[k]

        # --- predict -----------------------------------------------------
        soc_pred = soc - current * dt / (3600.0 * cell.capacity_ah)
        v1_pred = a * v1 + b * current
        p00_pred = p00 + q_soc
        p01_pred = a * p01
        p10_pred = a * p10
        p11_pred = a * a * p11 + q_v1
        soc, v1 = soc_pred, v1_pred
        p00, p01, p10, p11 = p00_pred, p01_pred, p10_pred, p11_pred

        # --- update ------------------------------------------------------
        slope = cell.docv_dsoc(soc)
        h0, h1 = slope, -1.0
        ph0 = p00 * h0 + p01 * h1
        ph1 = p10 * h0 + p11 * h1
        s = h0 * ph0 + h1 * ph1 + r
        k0 = ph0 / s
        k1 = ph1 / s

        predicted = cell.ocv(soc) - current * r0 - v1
        innovation = measurement - predicted

        soc = soc + k0 * innovation
        v1 = v1 + k1 * innovation
        if soc < 0.0:
            soc = 0.0
        elif soc > 1.0:
            soc = 1.0

        # P <- (I - K H) P, with H = [h0, h1] and K = [k0, k1].
        n00 = (1.0 - k0 * h0) * p00 - k0 * h1 * p10
        n01 = (1.0 - k0 * h0) * p01 - k0 * h1 * p11
        n10 = -k1 * h0 * p00 + (1.0 - k1 * h1) * p10
        n11 = -k1 * h0 * p01 + (1.0 - k1 * h1) * p11
        p00, p01, p10, p11 = n00, n01, n10, n11

        estimates.append(soc)
    return estimates


def compare(voltages, currents, dt, cell=CELL_18650, soc0=1.0, ekf_soc0=None, **kwargs):
    """Return a dict with the coulomb, OCV and EKF SOC estimates.

    ``ekf_soc0`` defaults to ``soc0``.  Extra keyword arguments are forwarded to
    :func:`ekf`.
    """
    if ekf_soc0 is None:
        ekf_soc0 = soc0
    return {
        "coulomb": coulomb_count(currents, dt, cell.capacity_ah, soc0),
        "ocv": ocv_lookup(voltages, cell),
        "ekf": ekf(
            voltages,
            currents,
            dt,
            cell=cell,
            soc0=ekf_soc0,
            **kwargs
        ),
    }
