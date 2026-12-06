"""battery-lab: dependency-free lithium-ion battery modelling.

A small, standard-library-only toolkit for OCV/SOC modelling, equivalent-circuit
discharge and charge simulation, SOC estimation, pack analysis, and thermal
checks.

Author: Emir Erdemir
"""

from __future__ import annotations

from . import cell, charge, model, pack, plot, soc, thermal

__all__ = ["cell", "model", "charge", "soc", "pack", "thermal", "plot"]
__version__ = "0.1.0"
