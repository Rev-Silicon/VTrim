"""Pulse-train helpers for E02 loops and state traces (FERROELECTRIC.md §6, §13.1).

The caller supplies both the ``Pulse`` (what the controller applied) and the matching
``LocalField`` (what electrostatics says the HZO sees). These helpers never derive one
from the other.
"""

from __future__ import annotations

from collections.abc import Sequence

from vtrim.core.interfaces import FerroelectricBackend, LocalField, PolarizationState, Pulse


def pulse_train(
    electrode_id: str, voltages_V: Sequence[float], widths_s: Sequence[float]
) -> list[Pulse]:
    """Build pulses from equal-length signed voltage and width sequences."""
    if len(voltages_V) != len(widths_s):
        raise ValueError("voltages_V and widths_s must have equal length")
    return [
        Pulse(electrode_id, float(v), float(w)) for v, w in zip(voltages_V, widths_s, strict=True)
    ]


def apply_sequence(
    backend: FerroelectricBackend,
    state: PolarizationState,
    pulses: Sequence[Pulse],
    fields_V_per_m: Sequence[float],
    temperature_K: float,
) -> list[PolarizationState]:
    """Apply pulses in order; returns the state after each pulse (same length as ``pulses``)."""
    if len(pulses) != len(fields_V_per_m):
        raise ValueError("pulses and fields_V_per_m must have equal length")
    trace: list[PolarizationState] = []
    for pulse, e in zip(pulses, fields_V_per_m, strict=True):
        result = backend.program(
            state, pulse, LocalField(pulse.electrode_id, float(e)), temperature_K
        )
        if result.state is None:  # a non-OK status ends the sequence; never continue silently
            raise RuntimeError(f"programming step failed with status {result.status}")
        state = result.state
        trace.append(state)
    return trace
