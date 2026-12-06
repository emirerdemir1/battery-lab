"""Series/parallel pack construction, usable energy and health estimates.

A pack is built from identical cells: series connections add voltage, parallel
connections add capacity and current.  For ``N_s`` cells in series and ``N_p``
strings in parallel::

    V_pack    = N_s * V_cell
    Q_pack    = N_p          * Q_cell
    E_pack    = N_s * N_p    * E_cell
    R_pack    = (N_s / N_p)  * R_cell

The module also estimates *usable* energy down to a voltage cut-off, models
passive (resistor-bleed) cell balancing, and computes a simple state of health.

Only the Python standard library (``math`` and ``dataclasses``) is used.
"""

from __future__ import annotations

from dataclasses import dataclass

from .cell import CELL_18650, Cell
from .model import discharge, energy_wh

__all__ = [
    "Pack",
    "StateOfHealth",
    "build_pack",
    "pack_voltage",
    "pack_capacity_ah",
    "pack_energy_wh",
    "pack_resistance",
    "usable_energy_wh",
    "balance_time",
    "passive_balance",
    "state_of_health",
]


@dataclass(frozen=True)
class Pack:
    """A series/parallel arrangement of identical cells."""

    n_series: int
    n_parallel: int
    cell: Cell = CELL_18650

    def __post_init__(self):
        if self.n_series < 1:
            raise ValueError("n_series must be >= 1")
        if self.n_parallel < 1:
            raise ValueError("n_parallel must be >= 1")

    def voltage(self, cell_voltage):
        """Return the pack voltage for a given per-cell ``cell_voltage``."""
        return self.n_series * cell_voltage

    def capacity_ah(self):
        """Return the pack capacity in Ah."""
        return self.n_parallel * self.cell.capacity_ah

    def energy_wh(self):
        """Return the pack nominal energy in Wh."""
        return self.n_series * self.n_parallel * self.cell.energy_wh()

    def resistance(self, temp_c=None):
        """Return the pack DC resistance in ohms."""
        return (self.n_series / self.n_parallel) * self.cell.resistance(temp_c)

    def cell_current(self, pack_current):
        """Return the per-string current for a given pack current."""
        return pack_current / self.n_parallel

    def pack_current(self, cell_current):
        """Return the pack current for a given per-string current."""
        return cell_current * self.n_parallel

    def cell_count(self):
        """Return the total number of cells ``N_s * N_p``."""
        return self.n_series * self.n_parallel


@dataclass(frozen=True)
class StateOfHealth:
    """A simple state-of-health breakdown for a cell or pack."""

    soh: float
    capacity_health: float
    resistance_health: float


def build_pack(n_series, n_parallel, cell=CELL_18650):
    """Return a :class:`Pack` with the given series/parallel counts."""
    return Pack(int(n_series), int(n_parallel), cell)


def pack_voltage(pack, cell_voltage):
    """Return ``n_series * cell_voltage``."""
    return pack.n_series * cell_voltage


def pack_capacity_ah(pack):
    """Return ``n_parallel * cell.capacity_ah``."""
    return pack.n_parallel * pack.cell.capacity_ah


def pack_energy_wh(pack, cell_voltage=None):
    """Return the pack energy in Wh.

    With ``cell_voltage`` given, computes ``N_s * N_p * Q_cell * V_cell``;
    otherwise uses the cell's nominal energy.
    """
    if cell_voltage is None:
        return pack.n_series * pack.n_parallel * pack.cell.energy_wh()
    return pack.n_series * pack.n_parallel * pack.cell.capacity_ah * cell_voltage


def pack_resistance(pack, temp_c=None):
    """Return ``(n_series / n_parallel) * R_cell`` in ohms."""
    return (pack.n_series / pack.n_parallel) * pack.cell.resistance(temp_c)


def usable_energy_wh(pack, current, dt=1.0, cutoff_voltage=None, temp_c=None):
    """Return the energy in Wh delivered down to the voltage cut-off.

    ``current`` is the pack-level discharge current; each parallel string
    carries ``current / n_parallel``.  ``cutoff_voltage`` is interpreted at the
    pack terminals and converted to a per-cell cut-off; it defaults to
    ``n_series * cell.min_voltage``.
    """
    cell_current = pack.cell_current(current)
    if cutoff_voltage is None:
        cell_cutoff = pack.cell.min_voltage
    else:
        cell_cutoff = cutoff_voltage / pack.n_series
    sim = discharge(
        pack.cell,
        cell_current,
        dt=dt,
        cutoff=cell_cutoff,
        temp_c=temp_c,
    )
    return pack.n_series * pack.n_parallel * energy_wh(sim)


def balance_time(soc_high, soc_low, capacity_ah, bleed_current):
    """Return the seconds to bleed ``soc_high`` down to ``soc_low``.

    ``t = (soc_high - soc_low) * capacity_ah * 3600 / bleed_current``.
    """
    if bleed_current <= 0.0:
        raise ValueError("bleed_current must be > 0")
    if capacity_ah <= 0.0:
        raise ValueError("capacity_ah must be > 0")
    return (soc_high - soc_low) * capacity_ah * 3600.0 / bleed_current


def passive_balance(socs, bleed_resistance, cell=CELL_18650):
    """Model passive balancing of a set of cell SOCs.

    Every cell above the lowest SOC is bled through ``bleed_resistance`` at
    roughly ``OCV / R_bleed``; the process ends when all cells reach the lowest
    SOC.  Returns a dict with the balancing time, the bleed current, the wasted
    charge/energy and the final (equalised) SOCs.
    """
    if not socs:
        raise ValueError("socs must not be empty")
    if bleed_resistance <= 0.0:
        raise ValueError("bleed_resistance must be > 0")

    soc_min = min(socs)
    soc_max = max(socs)
    bleed_current = cell.ocv(soc_max) / bleed_resistance
    times = [
        balance_time(s, soc_min, cell.capacity_ah, bleed_current) for s in socs
    ]
    wasted_ah = sum((s - soc_min) * cell.capacity_ah for s in socs)
    avg_voltage = 0.5 * (cell.ocv(soc_max) + cell.ocv(soc_min))
    return {
        "time_s": max(times),
        "bleed_current_a": bleed_current,
        "wasted_ah": wasted_ah,
        "wasted_energy_wh": wasted_ah * avg_voltage,
        "initial_spread": soc_max - soc_min,
        "final_socs": [soc_min] * len(socs),
    }


def state_of_health(
    capacity_now_ah,
    capacity_rated_ah,
    resistance_now=None,
    resistance_rated=None,
    weight=0.5,
):
    """Return a :class:`StateOfHealth`.

    ``capacity_health = Q_now / Q_rated`` and ``resistance_health = R_rated /
    R_now`` (both one when new).  The combined ``soh`` is the ``weight``-blend
    of the two; when the resistance is unknown, capacity alone is used.
    """
    if capacity_rated_ah <= 0.0:
        raise ValueError("capacity_rated_ah must be > 0")
    capacity_health = capacity_now_ah / capacity_rated_ah
    if resistance_now is not None and resistance_rated is not None:
        resistance_health = resistance_rated / resistance_now
        soh = weight * capacity_health + (1.0 - weight) * resistance_health
    else:
        resistance_health = 1.0
        soh = capacity_health
    return StateOfHealth(soh, capacity_health, resistance_health)
