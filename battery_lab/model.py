"""Equivalent-circuit battery model written from scratch.

Implements a 1-RC (and optional 2-RC) Thevenin equivalent circuit driven by a
discrete current profile.  The terminal voltage is::

    V = OCV(SOC) - I * R0 - v1 [- v2]

with a single polarisation branch ``R1 C1`` (time constant ``tau1 = R1 * C1``)
and an optional second branch ``R2 C2``.  Each RC branch uses its *exact*
zero-order-hold discretisation over one step ``dt``::

    v[k+1] = a * v[k] + I * R1 * (1 - a),     a = exp(-dt / tau1)

Coupling the branch to a constant current therefore reproduces the textbook RC
step response ``v(t) = I * R1 * (1 - exp(-t / tau1))`` exactly.

Sign convention: **current is positive when the cell is being discharged** (it
flows out of the cell and lowers the SOC).  Charging uses a negative current.
SOC is integrated with ``SOC -= I * dt / (3600 * capacity_ah)``.

Only the Python standard library (``math`` and ``dataclasses``) is used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .cell import CELL_18650, Cell

__all__ = [
    "Simulation",
    "simulate",
    "discharge",
    "rc_step",
    "constant_current",
    "trapezoid",
    "energy_wh",
]


@dataclass
class Simulation:
    """A sampled trajectory of a cell under a current profile.

    All lists have the same length; sample ``k`` is at time ``k * dt`` seconds.
    ``v1`` (and ``v2`` when used) are the polarisation voltages *before* the
    step, i.e. the state that produces the reported terminal ``voltage``.
    """

    time: list
    current: list
    soc: list
    ocv: list
    voltage: list
    v1: list
    v2: list
    dt: float

    def energy_wh(self):
        """Return the energy ``integral(V * I dt)`` in Wh."""
        return energy_wh(self)

    @property
    def duration(self):
        """Return the total simulated time in seconds."""
        return self.time[-1] if self.time else 0.0


def trapezoid(y, dt):
    """Return the trapezoidal integral of the samples ``y`` with spacing ``dt``."""
    if len(y) < 2:
        return 0.0
    total = 0.0
    for i in range(1, len(y)):
        total += 0.5 * (y[i] + y[i - 1]) * dt
    return total


def energy_wh(simulation):
    """Return the energy ``integral(V * I dt)`` of ``simulation`` in Wh."""
    products = [
        simulation.voltage[i] * simulation.current[i]
        for i in range(len(simulation.time))
    ]
    return trapezoid(products, simulation.dt) / 3600.0


def constant_current(current, duration, dt=1.0):
    """Return a constant current profile of ``duration`` seconds at step ``dt``."""
    if dt <= 0.0:
        raise ValueError("dt must be > 0")
    n = int(round(duration / dt))
    if n < 1:
        n = 1
    return [float(current)] * n


def rc_step(current, r1, tau1, dt, n):
    """Return the exact RC-step polarisation voltages for ``n`` samples.

    ``v[k] = I * R1 * (1 - exp(-k * dt / tau1))`` with ``v[0] = 0``.
    """
    if dt <= 0.0:
        raise ValueError("dt must be > 0")
    if tau1 <= 0.0:
        raise ValueError("tau1 must be > 0")
    a = math.exp(-dt / tau1)
    out = []
    v = 0.0
    for _ in range(n):
        out.append(v)
        v = a * v + current * r1 * (1.0 - a)
    return out


def simulate(cell, currents, dt, soc0=1.0, order=1, temp_c=None):
    """Simulate ``cell`` under the sequence of currents ``currents``.

    ``dt`` is the step in seconds; ``soc0`` the initial state of charge;
    ``order`` selects 1-RC (``1``) or 2-RC (``2``) and ``temp_c`` optionally
    temperature-scales the resistances.  Returns a :class:`Simulation`.
    """
    if dt <= 0.0:
        raise ValueError("dt must be > 0")
    currents = [float(i) for i in currents]
    if order not in (1, 2):
        raise ValueError("order must be 1 or 2, got %r" % order)

    r0, r1, r2 = cell.resistances(temp_c)
    use_r2 = order >= 2
    a1 = math.exp(-dt / cell.tau1) if cell.tau1 > 0.0 else 0.0
    a2 = math.exp(-dt / cell.tau2) if cell.tau2 > 0.0 else 0.0

    soc = float(soc0)
    v1 = 0.0
    v2 = 0.0

    sim = Simulation([], [], [], [], [], [], [], dt)
    for k, current in enumerate(currents):
        t = k * dt
        ocv_value = cell.ocv(soc)
        voltage = ocv_value - current * r0 - v1 - (v2 if use_r2 else 0.0)

        sim.time.append(t)
        sim.current.append(current)
        sim.soc.append(soc)
        sim.ocv.append(ocv_value)
        sim.voltage.append(voltage)
        sim.v1.append(v1)
        sim.v2.append(v2 if use_r2 else 0.0)

        v1 = a1 * v1 + current * r1 * (1.0 - a1)
        if use_r2:
            v2 = a2 * v2 + current * r2 * (1.0 - a2)
        soc = soc - current * dt / (3600.0 * cell.capacity_ah)
    return sim


def discharge(
    cell,
    current,
    dt=1.0,
    cutoff=None,
    soc0=1.0,
    order=1,
    temp_c=None,
    max_steps=5000000,
):
    """Simulate a constant-current discharge down to a voltage cut-off.

    Stops at the first sample whose terminal voltage is at or below ``cutoff``
    (default ``cell.min_voltage``) or whose SOC has reached zero.  The stopping
    sample is included in the result.
    """
    if dt <= 0.0:
        raise ValueError("dt must be > 0")
    if current <= 0.0:
        raise ValueError("discharge current must be > 0")
    if cutoff is None:
        cutoff = cell.min_voltage
    if order not in (1, 2):
        raise ValueError("order must be 1 or 2, got %r" % order)

    r0, r1, r2 = cell.resistances(temp_c)
    use_r2 = order >= 2
    a1 = math.exp(-dt / cell.tau1) if cell.tau1 > 0.0 else 0.0
    a2 = math.exp(-dt / cell.tau2) if cell.tau2 > 0.0 else 0.0

    soc = float(soc0)
    v1 = 0.0
    v2 = 0.0

    sim = Simulation([], [], [], [], [], [], [], dt)
    for k in range(max_steps):
        t = k * dt
        ocv_value = cell.ocv(soc)
        voltage = ocv_value - current * r0 - v1 - (v2 if use_r2 else 0.0)

        sim.time.append(t)
        sim.current.append(current)
        sim.soc.append(soc)
        sim.ocv.append(ocv_value)
        sim.voltage.append(voltage)
        sim.v1.append(v1)
        sim.v2.append(v2 if use_r2 else 0.0)

        if voltage <= cutoff or soc <= 0.0:
            break

        v1 = a1 * v1 + current * r1 * (1.0 - a1)
        if use_r2:
            v2 = a2 * v2 + current * r2 * (1.0 - a2)
        soc = soc - current * dt / (3600.0 * cell.capacity_ah)
    return sim
