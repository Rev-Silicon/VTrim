"""HZO switching-kinetics scenario laws for time-dependent read disturb (A-018, A-062).

Two SEPARATE scenario sets from ``configs/materials/hzo.yaml``; members are never mixed. SI only
(E in V/m, t in s). Both are assumed, literature-anchored inputs (not VTrim-device fits) and every
law reports ``extrapolated`` when its field or time lies outside the range the source fitted.

* Set A, ``alessandri2018_merz`` (Merz/KAI, W/HZO(8 nm)/W): tau(E) = tau_inf exp((Ea/E)^alpha),
  switched fraction F(t, E) = 1 - exp(-(t/tau)^beta), beta the stretch exponent.
  Fitted 0.8-2.0 V on 8 nm (1.0e8-2.5e8 V/m) and 200 ns-7.6 ms.
* Set B, ``kondratyuk2022_lorentzian_nls`` (W/HZO(10 nm)/TiN-Al): mean switching time
  t(E) = t_inf exp(alpha/E). This form is INFERRED (the paper prints Eq. 6 with the opposite
  exponent sign); the authors have not confirmed it. Fitted 0.9-3 V on 10 nm (0.9e8-3.0e8 V/m) and
  30 ns-0.3 ms. The Lorentzian distribution width is NOT wired (the Gamma = 0.8 of Sec. 3.1 belongs
  to the flat-distribution Eq. 2, not the Lorentzian, whose width is omega), so set B is applied as
  a deterministic mean time: result label ``no distribution width``.

Relay coupling (how the film-level law drives voltage-domain relays) is an UNSOURCED F0
assumption, see ``kinetic_disturb`` and A-062.

Fitted ranges below are copied from the ``applicability`` text of the config entries.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt

from vtrim.core.interfaces import FloatArray

SET_A = "alessandri2018_merz"
SET_B = "kondratyuk2022_lorentzian_nls"
SETS = (SET_A, SET_B)

# Fitted ranges (field V/m, time s), from the config applicability notes.
RANGE_A = {"E_V_per_m": (0.8 / 8e-9, 2.0 / 8e-9), "t_s": (200e-9, 7.6e-3)}
RANGE_B = {"E_V_per_m": (0.9 / 10e-9, 3.0 / 10e-9), "t_s": (30e-9, 0.3e-3)}


def _pos(name: str, v: float) -> float:
    if isinstance(v, bool) or not math.isfinite(v) or not v > 0.0:
        raise ValueError(f"{name} must be a finite number > 0, got {v!r}")
    return float(v)


@dataclass(frozen=True)
class RangeCheck:
    """Extrapolation report for one evaluation (all fields True means outside the fit)."""

    field: bool
    time: bool

    @property
    def extrapolated(self) -> bool:
        return self.field or self.time


def _check(rng: Mapping[str, tuple[float, float]], E: float, t: float) -> RangeCheck:
    (e_lo, e_hi), (t_lo, t_hi) = rng["E_V_per_m"], rng["t_s"]
    return RangeCheck(not e_lo <= E <= e_hi, not t_lo <= t <= t_hi)


@dataclass(frozen=True)
class MerzKAI:
    """Set A. tau = tau_inf exp((Ea/E)^alpha); F = 1 - exp(-(t/tau)^beta)."""

    tau_inf_s: float
    Ea_V_per_m: float
    alpha: float
    beta: float
    name: str = SET_A

    def __post_init__(self) -> None:
        for n in ("tau_inf_s", "Ea_V_per_m", "alpha", "beta"):
            _pos(n, getattr(self, n))

    def tau_s(self, E: FloatArray | float) -> FloatArray:
        """Characteristic time at field E (V/m); +inf where E <= 0 (no drive)."""
        e = np.asarray(E, dtype=float)
        out = np.full(e.shape, np.inf)
        pos = e > 0.0
        with np.errstate(over="ignore"):
            out[pos] = self.tau_inf_s * np.exp((self.Ea_V_per_m / e[pos]) ** self.alpha)
        return out

    def switched_fraction(self, E: FloatArray | float, t_s: float) -> FloatArray:
        """KAI switched fraction after cumulative time t_s at constant field E, in [0, 1]."""
        if not math.isfinite(t_s) or t_s < 0.0:
            raise ValueError("time must be finite and >= 0")
        with np.errstate(over="ignore", invalid="ignore"):
            x = np.where(t_s == 0.0, 0.0, (t_s / self.tau_s(E)) ** self.beta)
        return np.asarray(1.0 - np.exp(-x), dtype=float)

    def extrapolation(self, E: float, t_s: float) -> RangeCheck:
        return _check(RANGE_A, E, t_s)


@dataclass(frozen=True)
class NLSInferred:
    """Set B. t(E) = t_inf exp(alpha/E) (inferred form); deterministic, no distribution width."""

    t_inf_s: float
    alpha_V_per_m: float
    name: str = SET_B
    label: str = "no distribution width"

    def __post_init__(self) -> None:
        _pos("t_inf_s", self.t_inf_s)
        _pos("alpha_V_per_m", self.alpha_V_per_m)

    def t_switch_s(self, E: FloatArray | float) -> FloatArray:
        e = np.asarray(E, dtype=float)
        out = np.full(e.shape, np.inf)
        pos = e > 0.0
        with np.errstate(over="ignore"):
            out[pos] = self.t_inf_s * np.exp(self.alpha_V_per_m / e[pos])
        return out

    def has_switched(self, E: FloatArray | float, t_s: float) -> npt.NDArray[np.bool_]:
        """Deterministic: switched iff cumulative time t_s >= t(E) (and t_s > 0)."""
        if not math.isfinite(t_s) or t_s < 0.0:
            raise ValueError("time must be finite and >= 0")
        return np.asarray((t_s > 0.0) & (t_s >= self.t_switch_s(E)))

    def extrapolation(self, E: float, t_s: float) -> RangeCheck:
        return _check(RANGE_B, E, t_s)


Law = MerzKAI | NLSInferred


def law_from_params(set_name: str, p: Mapping[str, Any]) -> Law:
    """Build one set from its ``parameter_id -> value`` mapping; members of the other set are
    rejected, so the sets cannot be mixed."""
    pre = f"hzo.switching_kinetics.{set_name}."
    got = {k[len(pre) :]: v for k, v in p.items() if k.startswith(pre)}
    other = [k for k in p if k.startswith("hzo.switching_kinetics.") and not k.startswith(pre)]
    if other:
        raise ValueError(f"mixing kinetics sets is not allowed: {other}")
    if set_name == SET_A:
        need = ("tau_inf", "activation_field", "field_exponent", "stretch_exponent")
        _need(set_name, got, need)
        return MerzKAI(
            got["tau_inf"], got["activation_field"], got["field_exponent"], got["stretch_exponent"]
        )
    if set_name == SET_B:
        _need(set_name, got, ("t_inf", "field_scale"))
        return NLSInferred(got["t_inf"], got["field_scale"])
    raise ValueError(f"unknown kinetics set {set_name!r}; allowed {SETS}")


def _need(set_name: str, got: Mapping[str, Any], need: tuple[str, ...]) -> None:
    miss = [k for k in need if got.get(k) is None]
    if miss or set(got) - set(need):
        raise ValueError(f"set {set_name}: needs exactly members {need}; missing {miss}")


def kinetic_disturb(
    law: Law,
    s: npt.NDArray[np.int8],
    *,
    susceptible: FloatArray,
    read_bias_V: float,
    t_FE_m: float,
    cumulative_time_s: float,
    read_pulse_s: float,
    u: FloatArray,
) -> tuple[npt.NDArray[np.bool_], dict[str, Any]]:
    """Time-dependent read disturb on relays (A-062). Returns (flip mask, record).

    ``susceptible`` marks relays whose state opposes the read polarity and that the quasi-static
    read did not already flip. Film field E_read = |V_read| / t_FE (uniform; no depolarization or
    dielectric division). UNSOURCED F0 ASSUMPTION (A-062): every at-risk relay sees E_read; the
    relay-to-relay spread enters only through the shared uniform draws ``u`` (common across inputs
    and sets, so results are monotone in time and field).

    * Set A (Merz/KAI): relay i flips iff u_i < F(E_read, T), F = 1 - exp(-(T/tau)^beta); T is the
      cumulative dwell at constant field (the KAI form).
    * Set B (inferred NLS, no distribution width): all at-risk relays flip iff T >= t(E_read);
      T is the cumulative time compared against a SINGLE-PULSE mean switching time, which is an
      assumption. The per-pulse check is reported too (``single_pulse_*`` in the record).

    Zero cumulative time flips nothing. The record carries the extrapolation flags.
    """
    _pos("t_FE_m", t_FE_m)
    _pos("read_pulse_s", read_pulse_s)
    if not math.isfinite(read_bias_V):
        raise ValueError("read_bias_V must be finite")
    if not math.isfinite(cumulative_time_s) or cumulative_time_s < 0.0:
        raise ValueError("cumulative_time_s must be finite and >= 0")
    sus = np.asarray(susceptible, dtype=bool)
    e_read = abs(read_bias_V) / t_FE_m
    rec: dict[str, Any] = {"set": law.name, "E_read_V_per_m": e_read}
    if isinstance(law, MerzKAI):
        frac = float(law.switched_fraction(e_read, cumulative_time_s))
        flips = sus & (np.asarray(u) < frac)
        rec["switched_fraction_cumulative"] = frac
        rec["single_pulse_fraction"] = float(law.switched_fraction(e_read, read_pulse_s))
        rec["time_interpretation"] = "cumulative dwell at constant field (KAI)"
    else:
        flips = sus & bool(law.has_switched(e_read, cumulative_time_s))
        rec["t_switch_s"] = float(law.t_switch_s(e_read))
        rec["single_pulse_switches"] = bool(law.has_switched(e_read, read_pulse_s))
        rec["label"] = law.label
        rec["form"] = "t = t_inf exp(alpha/E), inferred, unconfirmed by the authors"
        rec["time_interpretation"] = (
            "cumulative time against a single-pulse mean switching time (assumption)"
        )
    rc = law.extrapolation(e_read, cumulative_time_s)
    rec.update(
        cumulative_time_s=cumulative_time_s,
        extrapolated_read_field=rc.field,
        extrapolated_time=rc.time,
        extrapolated=rc.extrapolated,
    )
    return flips, rec
