"""CC/CV charge profiles and charge-time/energy helpers.

A lithium-ion cell is normally charged in two phases:

* **CC** (constant current): the full charge current is applied until the
  terminal voltage reaches the CV limit (typically 4.2 V);
* **CV** (constant voltage): the terminal voltage is held at the limit while the
  current tapers off exponentially; charging stops when the current falls below
  a small cut-off (often ``C/20``).

Sign convention: this module works with a *positive* charge-current magnitude.
Internally the current is negated to match the discharge-positive convention of
:mod:`battery_lab.model`.

Only the Python standard library (``math`` and ``dataclasses``) is used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .cell import CELL_18650, Cell

__all__ = [
    "ChargeResult",
    "cc_cv",
    "charge_time_cc",
    "time_to_soc",
    "charge_time_to_soc",
    "energy_delivered",
]


@dataclass
class ChargeResult:
    """A sampled CC/CV charge trajectory.

    ``current`` is stored as a positive magnitude (current into the cell).
    ``phase`` labels each sample ``"CC"`` or ``"CV"``.
    """

    time: list
    current: list
    soc: list
    voltage: list
    ocv: list
    phase: list
    dt: float
    cc_time: float
    cv_time: float
    energy_wh: float

    @property
    def total_time(self):
        """Return the total charge time in seconds."""
        return self.time[-1] if self.time else 0.0

    @property
    def final_soc(self):
        """Return the state of charge at the end of charging."""
        return self.soc[-1] if self.soc else 0.0


def _trapezoid(products, dt):
    if len(products) < 2:
        return 0.0
    total = 0.0
    for i in range(1, len(products)):
        total += 0.5 * (products[i] + products[i - 1]) * dt
    return total


def cc_cv(
    cell,
    current,
    dt=1.0,
    v_cv=None,
    soc0=0.0,
    i_cutoff=None,
    order=1,
    temp_c=None,
    max_time=1.0e9,
):
    """Simulate a CC/CV charge of ``cell`` at a positive ``current``.

    ``v_cv`` defaults to ``cell.max_voltage`` and ``i_cutoff`` to ``C/20``.
    ``order`` selects the 1-RC or 2-RC model.  Returns a :class:`ChargeResult`.
    """
    if dt <= 0.0:
        raise ValueError("dt must be > 0")
    if current <= 0.0:
        raise ValueError("charge current must be > 0")
    if order not in (1, 2):
        raise ValueError("order must be 1 or 2, got %r" % order)
    if v_cv is None:
        v_cv = cell.max_voltage
    if i_cutoff is None:
        i_cutoff = 0.05 * cell.capacity_ah

    r0, r1, r2 = cell.resistances(temp_c)
    use_r2 = order >= 2
    a1 = math.exp(-dt / cell.tau1) if cell.tau1 > 0.0 else 0.0
    a2 = math.exp(-dt / cell.tau2) if cell.tau2 > 0.0 else 0.0

    soc = float(soc0)
    v1 = 0.0
    v2 = 0.0
    phase = "CC"
    cc_end = None

    result = ChargeResult([], [], [], [], [], [], dt, 0.0, 0.0, 0.0)

    t = 0.0
    while t <= max_time:
        if phase == "CC":
            i_signed = -current
        else:
            i_signed = (
                cell.ocv(soc) - v1 - (v2 if use_r2 else 0.0) - v_cv
            ) / r0

        ocv_value = cell.ocv(soc)
        voltage = ocv_value - i_signed * r0 - v1 - (v2 if use_r2 else 0.0)
        i_magnitude = -i_signed

        result.time.append(t)
        result.current.append(i_magnitude)
        result.soc.append(soc)
        result.voltage.append(voltage)
        result.ocv.append(ocv_value)
        result.phase.append(phase)

        if phase == "CC" and voltage >= v_cv:
            cc_end = t
            phase = "CV"
        elif phase == "CV" and i_magnitude <= i_cutoff:
            break

        v1 = a1 * v1 + i_signed * r1 * (1.0 - a1)
        if use_r2:
            v2 = a2 * v2 + i_signed * r2 * (1.0 - a2)
        soc = soc - i_signed * dt / (3600.0 * cell.capacity_ah)
        t += dt

    total = result.time[-1] if result.time else 0.0
    result.cc_time = total if cc_end is None else cc_end
    result.cv_time = total - result.cc_time
    result.energy_wh = _trapezoid(
        [result.voltage[i] * result.current[i] for i in range(len(result.time))],
        dt,
    ) / 3600.0
    return result


def charge_time_cc(delta_soc, capacity_ah, current):
    """Return the CC charge time in seconds for a change of ``delta_soc``.

    ``t = delta_soc * capacity_ah * 3600 / current`` -- pure coulomb counting.
    """
    if current <= 0.0:
        raise ValueError("current must be > 0")
    if capacity_ah <= 0.0:
        raise ValueError("capacity_ah must be > 0")
    return delta_soc * capacity_ah * 3600.0 / current


def time_to_soc(times, socs, target):
    """Return the first time the SOC series reaches ``target`` (interpolated).

    Returns the last time if ``target`` is never reached, or ``None`` for an
    empty input.
    """
    if not times:
        return None
    if socs[0] >= target:
        return times[0]
    for i in range(1, len(socs)):
        if socs[i] >= target:
            span = socs[i] - socs[i - 1]
            if span == 0.0:
                return times[i]
            f = (target - socs[i - 1]) / span
            return times[i - 1] + f * (times[i] - times[i - 1])
    return times[-1]


def charge_time_to_soc(cell, current, target_soc, dt=1.0, soc0=0.0, **kwargs):
    """Return the CC/CV charge time in seconds to reach ``target_soc``."""
    result = cc_cv(cell, current, dt=dt, soc0=soc0, **kwargs)
    return time_to_soc(result.time, result.soc, target_soc)


def energy_delivered(result):
    """Return the energy delivered to the cell by a :class:`ChargeResult`."""
    return result.energy_wh
