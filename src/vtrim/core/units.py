"""SI unit handling.

All internal quantities are SI (m, V, C/m^2, F, s, K). Convert nm, mV and
uC/cm^2 only at user-facing boundaries (config loading, plotting, reports).
Unknown units are errors, never silently passed through.
"""

from __future__ import annotations

# factor such that value_SI = value * factor
_TO_SI: dict[str, tuple[str, float]] = {
    # length
    "m": ("m", 1.0),
    "um": ("m", 1e-6),
    "nm": ("m", 1e-9),
    "pm": ("m", 1e-12),
    # potential
    "V": ("V", 1.0),
    "mV": ("V", 1e-3),
    # polarization / surface charge
    "C/m^2": ("C/m^2", 1.0),
    "uC/cm^2": ("C/m^2", 1e-2),
    # electric field
    "V/m": ("V/m", 1.0),
    "MV/cm": ("V/m", 1e8),
    # time
    "s": ("s", 1.0),
    "ms": ("s", 1e-3),
    "us": ("s", 1e-6),
    "ns": ("s", 1e-9),
    "ps": ("s", 1e-12),
    # capacitance
    "F": ("F", 1.0),
    "fF": ("F", 1e-15),
    "F/m^2": ("F/m^2", 1.0),
    # temperature
    "K": ("K", 1.0),
    # coupling matrix K
    "V*m^2/C": ("V*m^2/C", 1.0),
    # dimensionless
    "1": ("1", 1.0),
}


class UnitError(ValueError):
    """Raised for unknown or incompatible units."""


def si_unit(unit: str) -> str:
    """Return the SI base unit for ``unit``."""
    try:
        return _TO_SI[unit][0]
    except KeyError as exc:
        raise UnitError(f"unknown unit: {unit!r}") from exc


def to_si(value: float, unit: str) -> float:
    """Convert ``value`` expressed in ``unit`` to SI."""
    try:
        return value * _TO_SI[unit][1]
    except KeyError as exc:
        raise UnitError(f"unknown unit: {unit!r}") from exc


def from_si(value_si: float, unit: str) -> float:
    """Convert an SI ``value_si`` to ``unit`` (for display only)."""
    try:
        return value_si / _TO_SI[unit][1]
    except KeyError as exc:
        raise UnitError(f"unknown unit: {unit!r}") from exc


def known_units() -> list[str]:
    return sorted(_TO_SI)
