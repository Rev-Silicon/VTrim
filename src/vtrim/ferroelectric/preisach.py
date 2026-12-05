"""Multi-domain relay (Preisach-type) backend (FERROELECTRIC.md §4-6, §13.2).

Each domain i is a relay on its effective field (§4.3, bias assumed local, not scaled by eta)
    E_eff,i = eta_i * E_loc + E_b,i
It flips up (s_i: -1 -> +1) when E_eff,i >= +h_i and down when E_eff,i <= -h_i. Modes:

* ``static_relay`` (§5.4): h_i = E_c,i, the sampled intrinsic coercive field. Quasi-static;
  pulse width and temperature do not enter.
* ``nls_deterministic`` (§5.3): h = E_th(t_p, T) from NLS kinetics, the field at which a single
  pulse of width t_p ages a region to its median switching age. Longer pulses switch at lower
  amplitude; pulses no longer than tau_inf (ln 2)^(1/n) switch nothing.

Both are deterministic after population sampling. Each pulse is evaluated from age zero
(non-accumulating), because the v0.1 ``PolarizationState`` has no slot for per-domain ages
(§13.2). The FE package never converts ``pulse.voltage_V`` to a field: switching is driven by
``LocalField.E_V_per_m`` only, with no depolarization feedback (``field_feedback = "none"``,
§7.2). Imprint E_b > 0 favours s = +1 and shifts the loop along E_loc by -E_b / eta.
Fidelity: F0 surrogate; F1 only when the local field comes from the validated solver.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

import numpy as np

from vtrim.core.interfaces import (
    FerroelectricResult,
    FloatArray,
    LocalField,
    ModelLevel,
    PolarizationState,
    Pulse,
    SimStatus,
)
from vtrim.ferroelectric.base import median_switching_field
from vtrim.ferroelectric.state import (
    SCHEMA,
    SCHEMA_VERSION,
    DomainPopulation,
    initial_state,
    make_state,
    polarization,
    population_from_dict,
    population_to_dict,
    state_from_dict,
    state_to_dict,
)

MODEL_NAME = "preisach_relay"
MODEL_VERSION = "0.1.0"


class RelayMode(StrEnum):
    STATIC_RELAY = "static_relay"
    NLS_DETERMINISTIC = "nls_deterministic"


class PreisachRelayBackend:
    """Satisfies ``FerroelectricBackend``. Holds only immutable configuration."""

    def __init__(self, population: DomainPopulation, mode: RelayMode) -> None:
        self.population = population
        self.mode = RelayMode(mode)
        if self.mode is RelayMode.STATIC_RELAY and population.Ec_V_per_m is None:
            raise ValueError("static_relay needs a population sampled with Ec_V_per_m")
        if self.mode is RelayMode.NLS_DETERMINISTIC and population.spec.kinetics is None:
            raise ValueError("nls_deterministic needs a population sampled with kinetics")
        # model_id names the model and mode only; the population identity is
        # PolarizationState.population_sha256 (ADR 0003 item 3, A15).
        self.model_id = f"{MODEL_NAME}/{self.mode}"

    def initial_state(self, s0: int) -> PolarizationState:
        return initial_state(self.population, self.model_id, s0)

    def thresholds_V_per_m(self, width_s: float, temperature_K: float) -> FloatArray:
        """Relay half-width h_i on E_eff,i for a pulse of this width and temperature."""
        if self.mode is RelayMode.STATIC_RELAY:
            assert self.population.Ec_V_per_m is not None
            return self.population.Ec_V_per_m
        kinetics = self.population.spec.kinetics
        assert kinetics is not None
        h = median_switching_field(kinetics, width_s, temperature_K)
        return np.full(self.population.n_domains, h)

    def program(
        self,
        state: PolarizationState,
        pulse: Pulse,
        field: LocalField,
        temperature_K: float,
    ) -> FerroelectricResult:
        """Apply one pulse. Invalid inputs raise ``ValueError``; they are never statuses."""
        self._check(state, pulse, field, temperature_K)
        pop = self.population
        e_eff = pop.eta * field.E_V_per_m + pop.E_bias_V_per_m
        h = self.thresholds_V_per_m(pulse.duration_s, temperature_K)
        if self.mode is RelayMode.NLS_DETERMINISTIC and np.any(np.abs(pop.E_bias_V_per_m) >= h):
            # At this pulse width some domain's imprint alone reaches its switching field, so
            # any applied field (even ~0) would switch it. That is an implicit retention/imprint
            # effect, which must be an explicit E09 scenario, never a side effect of programming.
            raise ValueError(
                "imprint |E_b| reaches the NLS switching field at this pulse width; "
                "imprint-driven switching must be modelled as an explicit scenario"
            )
        s = state.domain_state.copy()
        up, down = (e_eff >= h), (e_eff <= -h)
        s[(s < 0) & up] = 1
        s[(s > 0) & down] = -1
        new_state = make_state(
            pop,
            self.model_id,
            s,
            last_update_s=state.last_update_s + pulse.duration_s,
            pulse_count=state.pulse_count + 1,
        )
        return FerroelectricResult(
            state=new_state,
            status=SimStatus.OK,
            model_level=ModelLevel.F0,
            diagnostics={"mode": str(self.mode)},
        )

    def _check(
        self, state: PolarizationState, pulse: Pulse, field: LocalField, temperature_K: float
    ) -> None:
        pop = self.population
        ids = {state.electrode_id, pulse.electrode_id, field.electrode_id, pop.electrode_id}
        if len(ids) != 1:
            raise ValueError(f"electrode_id mismatch among state/pulse/field/population: {ids}")
        if state.model_id != self.model_id:
            raise ValueError("state was produced by a different model or mode")
        if state.population_sha256 != pop.sha256:
            raise ValueError("state was produced from a different population")
        s = state.domain_state
        if s.shape != (pop.n_domains,) or not np.all(np.abs(s) == 1):
            raise ValueError("domain_state must match the population size and lie in {-1, +1}")
        if not np.array_equal(state.domain_weight, pop.weight):
            raise ValueError("state weights differ from the population weights")
        if polarization(pop, state.domain_state) != state.P_C_per_m2:
            raise ValueError("stored P disagrees with the state law (corrupted state)")
        if not (np.isfinite(pulse.duration_s) and pulse.duration_s > 0.0):
            raise ValueError("pulse.duration_s must be finite and > 0")
        if not np.isfinite(field.E_V_per_m):
            raise ValueError("LocalField.E_V_per_m must be finite")
        if not (np.isfinite(temperature_K) and temperature_K > 0.0):
            raise ValueError("temperature_K must be finite and > 0")


def fe_state_to_doc(backend: PreisachRelayBackend, state: PolarizationState) -> dict[str, Any]:
    """Pure conversion to one ``vtrim.fe_state`` layout-v1 document (§9). No file I/O (ADR 0004).

    Floats round-trip exactly (Python ``repr``). The caller writes the document as strict JSON.
    """
    if state.model_id != backend.model_id or state.population_sha256 != backend.population.sha256:
        raise ValueError("state does not belong to this backend's model and population")
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "model_id": backend.model_id,
        "model_version": MODEL_VERSION,
        "mode": str(backend.mode),
        "population_sha256": backend.population.sha256,
        "population": population_to_dict(backend.population),
        "state": state_to_dict(state),
        "model_state": {k: np.asarray(v).tolist() for k, v in state.model_state.items()},
        "units": "SI",
    }


def fe_state_from_doc(doc: dict[str, Any]) -> tuple[PreisachRelayBackend, PolarizationState]:
    """Rebuild backend and state from a layout-v1 document.

    Unknown keys, units, versions, a ``model_id`` that disagrees with the mode, or a
    ``population_sha256`` that does not match the population are errors.
    """
    expected = {"schema", "schema_version", "model_id", "model_version", "mode"}
    expected |= {"population_sha256", "population", "state", "model_state", "units"}
    if set(doc) != expected:
        raise ValueError(f"fe_state keys {sorted(doc)} != {sorted(expected)}")
    if (doc["schema"], doc["schema_version"], doc["units"]) != (SCHEMA, SCHEMA_VERSION, "SI"):
        raise ValueError("unsupported fe_state schema, version or units")
    if doc["model_version"] != MODEL_VERSION:
        raise ValueError(f"fe_state model_version {doc['model_version']} != {MODEL_VERSION}")
    if doc["model_state"] != {}:
        raise ValueError("preisach_relay carries no model_state; the file has some")
    population = population_from_dict(doc["population"])  # verifies the population sha256
    if doc["population_sha256"] != population.sha256:
        raise ValueError("fe_state population_sha256 does not match its population")
    backend = PreisachRelayBackend(population, RelayMode(doc["mode"]))
    if doc["model_id"] != backend.model_id:
        raise ValueError("fe_state model_id does not match its mode")
    state = state_from_dict(doc["state"], backend.population)
    if state.model_id != backend.model_id:
        raise ValueError("stored state belongs to a different model")
    return backend, state


__all__ = [
    "MODEL_NAME",
    "MODEL_VERSION",
    "PreisachRelayBackend",
    "RelayMode",
    "fe_state_from_doc",
    "fe_state_to_doc",
]
