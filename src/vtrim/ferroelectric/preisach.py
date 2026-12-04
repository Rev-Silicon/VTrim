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

import json
from enum import StrEnum
from pathlib import Path

import numpy as np

from vtrim.core.interfaces import FloatArray, LocalField, PolarizationState, Pulse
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
        # v0.1 PolarizationState carries no population hash, so model_id carries it (§13.3 #1).
        self.model_id = f"{MODEL_NAME}/{self.mode}/{population.sha256}"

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
    ) -> PolarizationState:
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
        return make_state(
            pop,
            self.model_id,
            s,
            last_update_s=state.last_update_s + pulse.duration_s,
            pulse_count=state.pulse_count + 1,
        )

    def _check(
        self, state: PolarizationState, pulse: Pulse, field: LocalField, temperature_K: float
    ) -> None:
        pop = self.population
        ids = {state.electrode_id, pulse.electrode_id, field.electrode_id, pop.electrode_id}
        if len(ids) != 1:
            raise ValueError(f"electrode_id mismatch among state/pulse/field/population: {ids}")
        if state.model_id != self.model_id:
            raise ValueError("state was produced by a different model, mode or population")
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


def save_fe_state(path: Path, backend: PreisachRelayBackend, state: PolarizationState) -> None:
    """Write one ``vtrim.fe_state`` JSON document (§9). Floats round-trip exactly via repr."""
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "model_id": backend.model_id,
        "model_version": MODEL_VERSION,
        "mode": str(backend.mode),
        "population": population_to_dict(backend.population),
        "state": state_to_dict(state),
        "units": "SI",
    }
    path.write_text(json.dumps(doc, indent=1, allow_nan=False), encoding="utf-8")


def load_fe_state(path: Path) -> tuple[PreisachRelayBackend, PolarizationState]:
    """Read a ``vtrim.fe_state`` document; unknown keys, units or a bad hash are errors."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    expected = {"schema", "schema_version", "model_id", "model_version", "mode"}
    expected |= {"population", "state", "units"}
    if set(doc) != expected:
        raise ValueError(f"fe_state keys {sorted(doc)} != {sorted(expected)}")
    if (doc["schema"], doc["schema_version"], doc["units"]) != (SCHEMA, SCHEMA_VERSION, "SI"):
        raise ValueError("unsupported fe_state schema, version or units")
    if doc["model_version"] != MODEL_VERSION:
        raise ValueError(f"fe_state model_version {doc['model_version']} != {MODEL_VERSION}")
    backend = PreisachRelayBackend(population_from_dict(doc["population"]), RelayMode(doc["mode"]))
    if doc["model_id"] != backend.model_id:
        raise ValueError("fe_state model_id does not match its population and mode")
    state = state_from_dict(doc["state"], backend.population)
    if state.model_id != backend.model_id:
        raise ValueError("stored state belongs to a different model")
    return backend, state
