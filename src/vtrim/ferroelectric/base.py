"""NLS kinetics and the pulse-width-indexed coercive field (FERROELECTRIC.md §5.1, §5.3).

Fidelity: F0 surrogate on its own; F1 only when ``LocalField`` comes from the validated
electrostatics solver. All quantities are SI (V/m, s, K).

Field law (§5.1, temperature form adopted in VTrim):
    tau(E, T) = tau_inf * exp[(T_ref / T) * (E_a / |E|)**m]
Deterministic median criterion (§5.3): a region driven by a constant field |E| for a single
rectangular pulse of width t_p flips when its normalized age t_p / tau reaches the median
(ln 2)**(1/n). Inverting gives the threshold field

    E_th(t_p, T) = E_a / {(T / T_ref) * ln[t_p / (tau_inf * (ln 2)**(1/n))]}**(1/m),

valid for t_p > tau_inf * (ln 2)**(1/n). Shorter pulses switch nothing at any field.
No value here is a material default: every kinetic parameter is an explicit input.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class NLSKinetics:
    """NLS parameters, SI. Resolve values via ``Parameter.si()``; never use literals."""

    tau_inf_s: float
    Ea_V_per_m: float
    m: float  # field exponent ("alpha" in Alessandri 2018)
    n: float  # stretch exponent ("beta" there)
    T_ref_K: float

    def __post_init__(self) -> None:
        for name in ("tau_inf_s", "Ea_V_per_m", "m", "n", "T_ref_K"):
            value = getattr(self, name)
            if not (math.isfinite(value) and value > 0.0):
                raise ValueError(f"NLSKinetics.{name} must be finite and > 0, got {value!r}")

    @property
    def median_age(self) -> float:
        """Normalized age at which a region has switched with probability 1/2."""
        return float(math.log(2.0) ** (1.0 / self.n))

    @property
    def min_switching_width_s(self) -> float:
        """Pulses no longer than this flip no region at any finite field (§5.3)."""
        return self.tau_inf_s * self.median_age


def switching_time_s(kinetics: NLSKinetics, E_V_per_m: float, temperature_K: float) -> float:
    """tau(E, T); returns ``inf`` for E = 0 (no field, no switching)."""
    _check_temperature(temperature_K)
    if E_V_per_m == 0.0:
        return math.inf
    exponent = (kinetics.T_ref_K / temperature_K) * (kinetics.Ea_V_per_m / abs(E_V_per_m)) ** (
        kinetics.m
    )
    return kinetics.tau_inf_s * math.exp(exponent) if exponent < 700.0 else math.inf


def median_switching_field(kinetics: NLSKinetics, width_s: float, temperature_K: float) -> float:
    """E_th(t_p, T) of §5.3 in V/m; ``inf`` when the pulse is too short to switch."""
    _check_temperature(temperature_K)
    if not (math.isfinite(width_s) and width_s > 0.0):
        raise ValueError(f"pulse width must be finite and > 0, got {width_s!r}")
    log_ratio = math.log(width_s / kinetics.min_switching_width_s)
    if log_ratio <= 0.0:
        return math.inf
    scaled = (temperature_K / kinetics.T_ref_K) * log_ratio
    return kinetics.Ea_V_per_m / float(scaled ** (1.0 / kinetics.m))


def _check_temperature(temperature_K: float) -> None:
    if not (math.isfinite(temperature_K) and temperature_K > 0.0):
        raise ValueError(f"temperature_K must be finite and > 0, got {temperature_K!r}")
