"""vtrim.experiments.baselines - shared helpers for the E10 baseline comparison (F0 fixture).

Pure functions with no simulator dependency:

* :func:`iso_offset_area_factor`: the area factor ``A / A0`` a B0 device would need so that its
  p95 |offset| equals a target p95 |offset|, under an ASSUMED Pelgrom model form
  sigma(A) = sigma(A0) * sqrt(A0 / A) (A-036, A-061). Not a measured scaling.
* :func:`programming_time_s`: pulse count times an explicit pulse-width input (no default).
* :data:`UNAVAILABLE_OVERHEADS`: overhead metrics that cannot be computed at F0, each with the
  reason. They are reported as ``None`` with this status and are never estimated by hand.
"""

from __future__ import annotations

import math

import numpy as np

PELGROM_FORM = "sigma(A) = sigma(A0) * sqrt(A0 / A); p95|offset| scales as A^-1/2 (assumed, A-061)"

UNAVAILABLE_OVERHEADS: dict[str, str] = {
    "delay_s": "unavailable: no per-variant ngspice offset/delay path at F0; E08's offset readout "
    "is the f0_linear_surrogate and E05 (inverter delay) is not built as an experiment; B1's "
    "gate-control loss is not modelled (no evidence)",
    "energy_J": "unavailable: no per-variant switching-energy path at F0 (same reason as delay_s)",
    "leakage_A": "unavailable: no per-variant leakage path at F0 (same reason as delay_s)",
    "programming_energy_J": "unavailable: A-021 capacitive estimate needs the trim-terminal "
    "capacitance and pulse voltage history, which the E07/E08 trim plant does not export",
    "area_proxy_m2": "unavailable: variant footprint/routing overhead is not modelled (A-029); "
    "only the B0 upsizing needed to match each variant's p95 is reported",
}


def iso_offset_area_factor(target_p95_abs: float, b0_p95_abs: float) -> float | None:
    """A/A0 for B0 to reach ``target_p95_abs`` (Pelgrom form). None if undefined (target <= 0)."""
    if not (math.isfinite(target_p95_abs) and math.isfinite(b0_p95_abs)):
        return None
    if target_p95_abs <= 0.0 or b0_p95_abs < 0.0:
        return None
    return (b0_p95_abs / target_p95_abs) ** 2


def iso_area_statistic(variant: np.ndarray, b0: np.ndarray) -> float:
    """Paired-bootstrap statistic: iso-offset area factor of B0 vs a variant's post offsets.

    Returns NaN where undefined (e.g. the variant p95 is 0) so the bootstrap reports "undefined".
    """
    f = iso_offset_area_factor(
        float(np.quantile(np.abs(variant), 0.95)), float(np.quantile(np.abs(b0), 0.95))
    )
    return float("nan") if f is None else f


def p95_ratio(variant: np.ndarray, b0: np.ndarray) -> float:
    """Un-squared p95 |offset| ratio B0 / variant (NaN where undefined)."""
    q = float(np.quantile(np.abs(variant), 0.95))
    return float(np.quantile(np.abs(b0), 0.95)) / q if q > 0.0 else float("nan")


def programming_time_s(pulses: float | None, pulse_width_s: float | None) -> float | None:
    """Pulse count x pulse width; None if either is missing (never zero by default)."""
    if pulses is None or pulse_width_s is None:
        return None
    return float(pulses) * float(pulse_width_s)
