"""Open-circuit-voltage and resistance model for a lithium-ion cell.

This module describes a single 18650 Li-ion cell through:

* a monotonic *open-circuit-voltage* (OCV) table expressed as a function of the
  state of charge (SOC), interpolated linearly and defended by
  :meth:`Cell.is_monotonic`;
* an internal DC resistance ``R0`` and optional polarisation resistances, plus
  an Arrhenius temperature dependence of every resistance.

Only the Python standard library (``math`` and ``dataclasses``) is used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

__all__ = [
    "Cell",
    "CELL_18650",
    "CELLS",
    "interp",
    "ocv",
    "soc_from_ocv",
    "resistance",
    "resistance_factor",
    "get_cell",
]


def interp(x, xs, ys):
    """Linearly interpolate the points ``(xs, ys)`` at ``x``.

    ``xs`` must be sorted in increasing order.  Values of ``x`` outside the
    table are clamped to the first or last entry.  This keeps the OCV model
    defined on the whole real line instead of raising near the ends.
    """
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] <= x:
            lo = mid
        else:
            hi = mid
    span = xs[hi] - xs[lo]
    if span == 0.0:
        return ys[lo]
    t = (x - xs[lo]) / span
    return ys[lo] + t * (ys[hi] - ys[lo])


@dataclass(frozen=True)
class Cell:
    """A lithium-ion cell described by an OCV table and a resistance model.

    ``ocv_table`` is a tuple of ``(soc, ocv)`` pairs with SOC in ``0..1`` and
    OCV in volts.  ``r0`` is the DC resistance at ``temp_ref_c`` in ohms and is
    the reference for the temperature scaling ``R(T) = R0 * exp(beta * (1/T -
    1/T_ref))`` with temperatures in kelvin.
    """

    name: str
    capacity_ah: float
    nominal_voltage: float
    r0: float
    ocv_table: tuple
    r1: float = 0.0
    tau1: float = 30.0
    r2: float = 0.0
    tau2: float = 500.0
    temp_ref_c: float = 25.0
    activation_temp: float = 3000.0
    max_voltage: float = 4.2
    min_voltage: float = 2.5

    def __post_init__(self):
        if self.capacity_ah <= 0.0:
            raise ValueError("capacity_ah must be > 0")
        if self.r0 <= 0.0:
            raise ValueError("r0 must be > 0")
        if len(self.ocv_table) < 2:
            raise ValueError("ocv_table needs at least two points")
        socs = [pair[0] for pair in self.ocv_table]
        for i in range(1, len(socs)):
            if socs[i] <= socs[i - 1]:
                raise ValueError("ocv_table SOC values must be increasing")

    def _socs(self):
        return [pair[0] for pair in self.ocv_table]

    def _volts(self):
        return [pair[1] for pair in self.ocv_table]

    def ocv(self, soc):
        """Return the open-circuit voltage in volts at ``soc``."""
        return interp(soc, self._socs(), self._volts())

    def soc_from_ocv(self, voltage):
        """Return the SOC whose OCV equals ``voltage`` (inverse of :meth:`ocv`)."""
        return interp(voltage, self._volts(), self._socs())

    def docv_dsoc(self, soc, h=1e-4):
        """Return ``dOCV/dSOC`` in volts per unit SOC by central difference."""
        lo = soc if soc < h else soc - h
        hi = soc if soc > 1.0 - h else soc + h
        if hi == lo:
            return 0.0
        return (self.ocv(hi) - self.ocv(lo)) / (hi - lo)

    def resistance_factor(self, temp_c):
        """Return the Arrhenius multiplier of the resistances at ``temp_c``.

        ``exp(beta * (1/T - 1/T_ref))`` with ``T`` and ``T_ref`` in kelvin.
        """
        t = temp_c + 273.15
        t_ref = self.temp_ref_c + 273.15
        if t <= 0.0:
            raise ValueError("temperature must be above absolute zero")
        return math.exp(self.activation_temp * (1.0 / t - 1.0 / t_ref))

    def resistance(self, temp_c=None):
        """Return the DC resistance ``R0`` in ohms, optionally at ``temp_c``."""
        if temp_c is None:
            return self.r0
        return self.r0 * self.resistance_factor(temp_c)

    def resistances(self, temp_c=None):
        """Return ``(r0, r1, r2)`` in ohms, temperature-scaled if given."""
        factor = 1.0 if temp_c is None else self.resistance_factor(temp_c)
        return (self.r0 * factor, self.r1 * factor, self.r2 * factor)

    def energy_wh(self):
        """Return the nominal energy ``capacity_ah * nominal_voltage`` in Wh."""
        return self.capacity_ah * self.nominal_voltage

    def is_monotonic(self):
        """Return ``True`` if the OCV table is strictly increasing in volts."""
        volts = self._volts()
        return all(volts[i] > volts[i - 1] for i in range(1, len(volts)))


#: OCV table (SOC, volts) for a typical 18650 NMC/LCO cell, at rest, 25 C.
OCV_TABLE_18650 = (
    (0.00, 3.00),
    (0.05, 3.30),
    (0.10, 3.45),
    (0.20, 3.55),
    (0.30, 3.62),
    (0.40, 3.68),
    (0.50, 3.74),
    (0.60, 3.82),
    (0.70, 3.90),
    (0.80, 4.00),
    (0.90, 4.11),
    (1.00, 4.20),
)

#: A classic 2.5 Ah / 3.6 V nominal 18650 cell.
CELL_18650 = Cell(
    name="18650",
    capacity_ah=2.5,
    nominal_voltage=3.6,
    r0=0.030,
    r1=0.020,
    tau1=30.0,
    r2=0.010,
    tau2=500.0,
    ocv_table=OCV_TABLE_18650,
)

#: A higher-capacity 18650 variant for comparison.
CELL_18650_HC = Cell(
    name="18650-hc",
    capacity_ah=3.5,
    nominal_voltage=3.6,
    r0=0.025,
    r1=0.018,
    tau1=35.0,
    r2=0.009,
    tau2=500.0,
    ocv_table=OCV_TABLE_18650,
)

#: Registry of named cells.
CELLS = {
    "18650": CELL_18650,
    "18650-hc": CELL_18650_HC,
}


def ocv(soc, cell=CELL_18650):
    """Return the OCV of ``cell`` at ``soc`` (convenience wrapper)."""
    return cell.ocv(soc)


def soc_from_ocv(voltage, cell=CELL_18650):
    """Return the SOC of ``cell`` at ``voltage`` (convenience wrapper)."""
    return cell.soc_from_ocv(voltage)


def resistance(temp_c, cell=CELL_18650):
    """Return the DC resistance of ``cell`` at ``temp_c`` in ohms."""
    return cell.resistance(temp_c)


def resistance_factor(temp_c, cell=CELL_18650):
    """Return the resistance multiplier of ``cell`` at ``temp_c``."""
    return cell.resistance_factor(temp_c)


def get_cell(name):
    """Return the registered cell called ``name``.

    Raises :class:`ValueError` for an unknown name.
    """
    key = str(name).lower()
    try:
        return CELLS[key]
    except KeyError:
        available = ", ".join(sorted(CELLS))
        raise ValueError(
            "unknown cell %r (choose from: %s)" % (name, available)
        )
