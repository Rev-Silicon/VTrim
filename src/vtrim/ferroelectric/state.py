"""Domain population, state law and JSON (de)serialization (FERROELECTRIC.md §4, §8, §9).

State law (§4.1), one electrode segment with N domains:
    P = sum_i w_i * P_s,i * s_i,   s_i in {-1, +1},   sum_i w_i = 1
P is the switchable (remanent) part only, in C/m^2, signed along the segment normal n_hat
(trim metal -> HZO -> channel). The linear background response belongs to eps_r in the
Poisson solve and is never added here (§2).

Population (§4.2-4.3): equal weights w_i = 1/N; per-domain local-field factor eta_i
(lognormal, unit mean), internal bias (imprint) E_b,i, amplitude P_s,i and, for the static
relay, an intrinsic coercive field E_c,i > 0. Every distribution parameter is an explicit
input: there are no default "HZO values". Sampling uses ``numpy.random.SeedSequence``
seeded by (seed, stable 32-bit key of electrode_id) and spawns one child stream per
quantity in the fixed order (eta, E_b, P_s, E_c), so a new option never perturbs the
existing draws.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from types import MappingProxyType
from typing import Any

import numpy as np
import numpy.typing as npt

from vtrim.core.interfaces import FloatArray, PolarizationState
from vtrim.core.provenance import Classification
from vtrim.ferroelectric.base import NLSKinetics

SCHEMA = "vtrim.fe_state"
SCHEMA_VERSION = "1.0.0"  # layout v1 (ADR 0003 A15); 0.1.0 had no population_sha256/model_state
_WEIGHT_SUM_TOL = 1e-12
_STATE_KEYS = {
    "electrode_id",
    "model_id",
    "domain_state",
    "P_C_per_m2",
    "last_update_s",
    "pulse_count",
}


@dataclass(frozen=True, kw_only=True)
class PopulationSpec:
    """Explicit distribution parameters (SI). No field has a default on purpose."""

    n_domains: int
    Ps_C_per_m2: float  # mean switchable polarization
    Ps_sigma_C_per_m2: float  # normal spread of P_s,i (0: none)
    eta_lognormal_sigma: float  # ln(eta) ~ N(-s^2/2, s^2) (0: eta == 1)
    E_bias_V_per_m: float  # mean internal bias (imprint offset); > 0 favours s = +1
    E_bias_sigma_V_per_m: float
    Ec_V_per_m: float | None  # static relay: mean intrinsic coercive field
    Ec_sigma_V_per_m: float | None
    kinetics: NLSKinetics | None  # nls_deterministic mode
    classification: Classification  # provenance of this parameter set
    is_fixture: bool

    def __post_init__(self) -> None:
        if self.n_domains < 1:
            raise ValueError("n_domains must be >= 1")
        if self.classification is Classification.UNRESOLVED:
            raise ValueError("an unresolved parameter set cannot be sampled")
        if not self.Ps_C_per_m2 > 0.0:
            raise ValueError("Ps_C_per_m2 must be > 0")
        for name in ("Ps_sigma_C_per_m2", "eta_lognormal_sigma", "E_bias_sigma_V_per_m"):
            if not getattr(self, name) >= 0.0:
                raise ValueError(f"{name} must be >= 0")
        if (self.Ec_V_per_m is None) != (self.Ec_sigma_V_per_m is None):
            raise ValueError("Ec_V_per_m and Ec_sigma_V_per_m are given together or not at all")
        if self.Ec_V_per_m is not None and not (
            self.Ec_V_per_m > 0.0 and (self.Ec_sigma_V_per_m or 0.0) >= 0.0
        ):
            raise ValueError("Ec_V_per_m must be > 0 and Ec_sigma_V_per_m >= 0")


@dataclass(frozen=True)
class DomainPopulation:
    """Immutable, sampled once per (electrode_id, seed, spec)."""

    electrode_id: str
    seed: int
    spec: PopulationSpec
    weight: FloatArray
    Ps_C_per_m2: FloatArray
    eta: FloatArray
    E_bias_V_per_m: FloatArray
    Ec_V_per_m: FloatArray | None
    sha256: str = field(default="")

    @property
    def n_domains(self) -> int:
        return int(self.weight.shape[0])

    @property
    def Ps_bar_C_per_m2(self) -> float:
        """Saturation polarization sum_i w_i P_s,i (the bound on |P|)."""
        return math.fsum((self.weight * self.Ps_C_per_m2).tolist())


def electrode_key(electrode_id: str) -> int:
    """Stable 32-bit key of an electrode id (not Python's salted ``hash``)."""
    return int.from_bytes(hashlib.sha256(electrode_id.encode()).digest()[:4], "little")


def sample_population(electrode_id: str, seed: int, spec: PopulationSpec) -> DomainPopulation:
    """Draw the domain population from ``SeedSequence([seed, electrode_key])``."""
    if seed < 0:
        raise ValueError("seed must be >= 0")
    n = spec.n_domains
    eta_ss, bias_ss, ps_ss, ec_ss = np.random.SeedSequence(
        [seed, electrode_key(electrode_id)]
    ).spawn(4)
    s_eta = spec.eta_lognormal_sigma
    eta = np.exp(s_eta * np.random.default_rng(eta_ss).standard_normal(n) - 0.5 * s_eta**2)
    bias = spec.E_bias_V_per_m + spec.E_bias_sigma_V_per_m * np.random.default_rng(
        bias_ss
    ).standard_normal(n)
    ps = spec.Ps_C_per_m2 + spec.Ps_sigma_C_per_m2 * np.random.default_rng(ps_ss).standard_normal(n)
    if np.any(ps <= 0.0):
        raise ValueError("sampled P_s,i <= 0; reduce Ps_sigma_C_per_m2 (no silent clipping)")
    ec: FloatArray | None = None
    if spec.Ec_V_per_m is not None:
        sigma = spec.Ec_sigma_V_per_m or 0.0
        ec = spec.Ec_V_per_m + sigma * np.random.default_rng(ec_ss).standard_normal(n)
        if np.any(ec <= np.abs(bias)):
            raise ValueError(
                "sampled E_c,i <= |E_b,i|: a domain would have no stable state at zero field"
            )
    return _finalize(electrode_id, seed, spec, np.full(n, 1.0 / n), ps, eta, bias, ec)


def polarization(population: DomainPopulation, s: npt.NDArray[np.int8]) -> float:
    """State law P = sum_i w_i P_s,i s_i (C/m^2), exactly rounded with ``math.fsum``."""
    return math.fsum((population.weight * population.Ps_C_per_m2 * s).tolist())


def initial_state(population: DomainPopulation, model_id: str, s0: int) -> PolarizationState:
    """Uniform state s_i = s0 (saturated) at t = 0 with no pulses applied."""
    if s0 not in (-1, 1):
        raise ValueError("s0 must be -1 or +1")
    s = np.full(population.n_domains, s0, dtype=np.int8)
    return make_state(population, model_id, s, last_update_s=0.0, pulse_count=0)


def make_state(
    population: DomainPopulation,
    model_id: str,
    s: npt.NDArray[np.int8],
    *,
    last_update_s: float,
    pulse_count: int,
) -> PolarizationState:
    s = np.array(s, dtype=np.int8)
    if s.shape != (population.n_domains,) or not np.all(np.abs(s) == 1):
        raise ValueError(f"domain_state must have shape ({population.n_domains},) in {{-1, +1}}")
    s.setflags(write=False)
    return PolarizationState(
        electrode_id=population.electrode_id,
        model_id=model_id,
        population_sha256=population.sha256,
        domain_state=s,
        domain_weight=population.weight,
        P_C_per_m2=polarization(population, s),
        last_update_s=last_update_s,
        pulse_count=pulse_count,
        model_state=MappingProxyType({}),
    )


# ---------------------------------------------------------------- serialization (§9)


def population_to_dict(population: DomainPopulation) -> dict[str, Any]:
    body = _population_body(population)
    body["sha256"] = population.sha256
    return body


def population_from_dict(data: dict[str, Any]) -> DomainPopulation:
    keys = {"electrode_id", "seed", "spec", "weight", "Ps_C_per_m2", "eta", "E_bias_V_per_m"}
    _exact_keys(data, keys | {"Ec_V_per_m", "sha256"}, "population")
    spec_data = dict(data["spec"])
    _exact_keys(spec_data, {f for f in PopulationSpec.__dataclass_fields__}, "population.spec")
    kin = spec_data["kinetics"]
    if kin is not None:
        _exact_keys(kin, set(NLSKinetics.__dataclass_fields__), "population.spec.kinetics")
        spec_data["kinetics"] = NLSKinetics(**kin)
    spec_data["classification"] = Classification(spec_data["classification"])
    spec = PopulationSpec(**spec_data)
    ec = data["Ec_V_per_m"]
    w, ps, eta, bias = (
        np.array(data[k], dtype=np.float64)
        for k in ("weight", "Ps_C_per_m2", "eta", "E_bias_V_per_m")
    )
    ec_arr = None if ec is None else np.array(ec, dtype=np.float64)
    pop = _finalize(str(data["electrode_id"]), int(data["seed"]), spec, w, ps, eta, bias, ec_arr)
    if pop.sha256 != data["sha256"]:
        raise ValueError("population sha256 mismatch: file is corrupted or was edited")
    return pop


def state_to_dict(state: PolarizationState) -> dict[str, Any]:
    return {
        "electrode_id": state.electrode_id,
        "model_id": state.model_id,
        "domain_state": [int(v) for v in state.domain_state],
        "P_C_per_m2": state.P_C_per_m2,
        "last_update_s": state.last_update_s,
        "pulse_count": state.pulse_count,
    }


def state_from_dict(data: dict[str, Any], population: DomainPopulation) -> PolarizationState:
    _exact_keys(data, _STATE_KEYS, "state")
    state = make_state(
        population,
        str(data["model_id"]),
        np.array(data["domain_state"], dtype=np.int8),
        last_update_s=float(data["last_update_s"]),
        pulse_count=int(data["pulse_count"]),
    )
    if state.electrode_id != data["electrode_id"] or state.P_C_per_m2 != data["P_C_per_m2"]:
        raise ValueError("stored state disagrees with the state law or the population")
    return state


def _population_body(population: DomainPopulation) -> dict[str, Any]:
    spec = asdict(population.spec)
    spec["classification"] = str(population.spec.classification)
    ec = population.Ec_V_per_m
    return {
        "electrode_id": population.electrode_id,
        "seed": population.seed,
        "spec": spec,
        "weight": population.weight.tolist(),
        "Ps_C_per_m2": population.Ps_C_per_m2.tolist(),
        "eta": population.eta.tolist(),
        "E_bias_V_per_m": population.E_bias_V_per_m.tolist(),
        "Ec_V_per_m": None if ec is None else ec.tolist(),
    }


def _finalize(
    electrode_id: str,
    seed: int,
    spec: PopulationSpec,
    weight: FloatArray,
    ps: FloatArray,
    eta: FloatArray,
    bias: FloatArray,
    ec: FloatArray | None,
) -> DomainPopulation:
    n = spec.n_domains
    arrays = [weight, ps, eta, bias] + ([] if ec is None else [ec])
    if any(a.shape != (n,) or not np.all(np.isfinite(a)) for a in arrays):
        raise ValueError(f"population arrays must be finite with shape ({n},)")
    if abs(math.fsum(weight.tolist()) - 1.0) > _WEIGHT_SUM_TOL or np.any(weight <= 0.0):
        raise ValueError("weights must be positive and sum to 1")
    if (ec is None) != (spec.Ec_V_per_m is None):
        raise ValueError("E_c,i array must be present exactly when the spec defines E_c")
    for a in arrays:
        a.setflags(write=False)
    pop = DomainPopulation(electrode_id, seed, spec, weight, ps, eta, bias, ec)
    canonical = json.dumps(_population_body(pop), sort_keys=True, allow_nan=False)
    return DomainPopulation(
        electrode_id,
        seed,
        spec,
        weight,
        ps,
        eta,
        bias,
        ec,
        hashlib.sha256(canonical.encode()).hexdigest(),
    )


def _exact_keys(data: dict[str, Any], expected: set[str], where: str) -> None:
    if set(data) != expected:
        raise ValueError(
            f"{where}: unexpected keys {sorted(set(data) - expected)}, "
            f"missing keys {sorted(expected - set(data))}"
        )
