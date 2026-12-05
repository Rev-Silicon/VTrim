"""E02 multi-domain relay benchmarks (FERROELECTRIC.md §15; VALIDATION.md V-E02-1..8, 10).

Every number here is a synthetic fixture (is_fixture: true, classification: assumed), chosen
as round values. None is an HZO material parameter or a VTrim result. Fidelity: F0.
"""

from __future__ import annotations

import dataclasses
import json
import math
from pathlib import Path

import numpy as np
import pytest

from vtrim.core.interfaces import (
    FerroelectricBackend,
    FerroelectricResult,
    FloatArray,
    LocalField,
    ModelLevel,
    PolarizationState,
    Pulse,
    SimStatus,
)
from vtrim.core.provenance import Classification
from vtrim.experiments.fe_state_io import load_fe_state, save_fe_state
from vtrim.ferroelectric.base import NLSKinetics, median_switching_field, switching_time_s
from vtrim.ferroelectric.preisach import (
    PreisachRelayBackend,
    RelayMode,
    fe_state_from_doc,
    fe_state_to_doc,
)
from vtrim.ferroelectric.pulses import apply_sequence
from vtrim.ferroelectric.state import PopulationSpec, sample_population

pytestmark = pytest.mark.physics

EL = "trim_n"
T_K = 300.0
T_FIX = 10e-9  # fixture thickness used only to label Pulse.voltage_V; the backend never reads it
KIN = NLSKinetics(tau_inf_s=1e-7, Ea_V_per_m=2e8, m=4.0, n=2.0, T_ref_K=300.0)
SPEC = PopulationSpec(
    n_domains=200,
    Ps_C_per_m2=0.2,
    Ps_sigma_C_per_m2=0.01,
    eta_lognormal_sigma=0.1,
    E_bias_V_per_m=0.0,
    E_bias_sigma_V_per_m=0.0,
    Ec_V_per_m=1e8,
    Ec_sigma_V_per_m=1.5e7,
    kinetics=KIN,
    classification=Classification.ASSUMED,
    is_fixture=True,
)
GRID = 3e8 * np.arange(-60, 61) / 60.0  # exactly odd-symmetric field grid, V/m


def backend(mode: RelayMode, seed: int = 1, **changes: object) -> PreisachRelayBackend:
    spec = dataclasses.replace(SPEC, **changes)  # type: ignore[arg-type]
    return PreisachRelayBackend(sample_population(EL, seed, spec), mode)


def pulse(E: float, width: float, volts: float | None = None) -> Pulse:
    return Pulse(EL, E * T_FIX if volts is None else volts, width)


def step(
    be: PreisachRelayBackend,
    state: PolarizationState,
    pulse: Pulse,
    field: LocalField,
    temperature_K: float,
) -> PolarizationState:
    """One programming step; asserts the F0/OK result and returns its state."""
    result = be.program(state, pulse, field, temperature_K)
    assert isinstance(result, FerroelectricResult)
    assert result.status is SimStatus.OK and result.model_level is ModelLevel.F0
    assert result.state is not None
    return result.state


def drive(
    be: PreisachRelayBackend, state: PolarizationState, fields: FloatArray, width: float = 1e-5
) -> list[PolarizationState]:
    return apply_sequence(be, state, [pulse(e, width) for e in fields], list(fields), T_K)


def p_of(trace: list[PolarizationState]) -> FloatArray:
    return np.array([s.P_C_per_m2 for s in trace])


def same(a: PolarizationState, b: PolarizationState) -> bool:
    return bool(
        np.array_equal(a.domain_state, b.domain_state)
        and a.P_C_per_m2 == b.P_C_per_m2
        and a.last_update_s == b.last_update_s
        and a.pulse_count == b.pulse_count
    )


@pytest.mark.parametrize("imprint", [0.0, 1e7])
@pytest.mark.parametrize("mode", list(RelayMode))
def test_fe_zero_and_read_field_leave_state_unchanged(mode: RelayMode, imprint: float) -> None:
    be = backend(mode, E_bias_V_per_m=imprint)
    assert isinstance(be, FerroelectricBackend)
    pop = be.population
    start = drive(be, be.initial_state(-1), np.array([1.2e8]))[-1]
    assert abs(start.P_C_per_m2) < pop.Ps_bar_C_per_m2  # a partial state, not a trivial one
    for width in (1e-9, 1e-6, 1.0, 1e6):
        margin = float(np.min((be.thresholds_V_per_m(width, T_K) - imprint) / pop.eta))
        assert margin > 0.0  # largest |E_read| that cannot reach any threshold
        e_read = 0.5 * margin if math.isfinite(margin) else 1e12
        for e in (0.0, e_read, -e_read):
            out = step(be, start, pulse(e, width), LocalField(EL, e), T_K)
            assert np.array_equal(out.domain_state, start.domain_state)
            assert out.P_C_per_m2 == start.P_C_per_m2


def test_fe_pulse_sweep_bounded_monotone_and_saturating() -> None:
    be = backend(RelayMode.NLS_DETERMINISTIC)
    ps_bar = be.population.Ps_bar_C_per_m2
    neg = be.initial_state(-1)
    amps = np.append(np.linspace(0.0, 4e8, 401), 1e9)
    widths = (1e-6, 1e-5, 1e-4, 1e-3)
    table = np.array(
        [
            [step(be, neg, pulse(a, w), LocalField(EL, a), T_K).P_C_per_m2 for a in amps]
            for w in widths
        ]
    )
    assert np.all(np.abs(table) <= ps_bar)
    assert np.all(np.diff(table, axis=1) >= 0.0)  # non-decreasing in amplitude
    assert np.all(np.diff(table, axis=0) >= 0.0)  # non-decreasing in width
    assert table[:, 0].tolist() == [-ps_bar] * len(widths)
    assert table[:, -1].tolist() == [ps_bar] * len(widths)  # exact saturation
    assert len(np.unique(table[1])) > 20  # genuine partial states between the extremes
    static = backend(RelayMode.STATIC_RELAY)
    up = step(static, static.initial_state(-1), pulse(1e9, 1e-6), LocalField(EL, 1e9), T_K)
    down = step(static, up, pulse(-1e9, 1e-6), LocalField(EL, -1e9), T_K)
    assert (up.P_C_per_m2, down.P_C_per_m2) == (ps_bar, -ps_bar)


def test_fe_history_dependence() -> None:
    be = backend(RelayMode.STATIC_RELAY)
    final = 0.9e8
    a = drive(be, be.initial_state(-1), np.array([final]))[-1]
    b = drive(be, be.initial_state(-1), np.array([1.1e8, final]))[-1]
    c = drive(be, be.initial_state(+1), np.array([-1.0e8, final]))[-1]
    assert len({a.P_C_per_m2, b.P_C_per_m2, c.P_C_per_m2}) == 3


def major_loop(be: PreisachRelayBackend, grid: FloatArray = GRID) -> tuple[FloatArray, FloatArray]:
    asc = drive(be, be.initial_state(-1), grid)
    desc = drive(be, asc[-1], grid[::-1])
    return p_of(asc), p_of(desc)[::-1]  # both indexed by grid position


def test_fe_major_loop_symmetric_without_imprint_and_shifted_with_imprint() -> None:
    plain = backend(RelayMode.STATIC_RELAY, eta_lognormal_sigma=0.0)
    asc, desc = major_loop(plain)
    assert np.array_equal(desc, -asc[::-1])  # odd symmetry P_desc(E) = -P_asc(-E)
    eb = 3e7
    imprinted = backend(RelayMode.STATIC_RELAY, eta_lognormal_sigma=0.0, E_bias_V_per_m=eb)
    assert np.array_equal(imprinted.population.Ec_V_per_m, plain.population.Ec_V_per_m)
    asc_i, desc_i = major_loop(imprinted, GRID - eb)
    assert np.array_equal(asc_i, asc) and np.array_equal(desc_i, desc)  # shifted by exactly -E_b
    asc_g, desc_g = major_loop(imprinted)
    assert not np.array_equal(desc_g, -asc_g[::-1])  # imprint breaks the symmetry on a fixed grid


def test_fe_minor_loops_nested_with_return_point_memory() -> None:
    be = backend(RelayMode.STATIC_RELAY, E_bias_V_per_m=5e6, E_bias_sigma_V_per_m=5e6)
    asc, desc = major_loop(be)
    i1, i2 = 80, 50  # turning points: E1 = +1e8 V/m, E2 = -5e7 V/m
    path = list(range(61, i1 + 1)) + list(range(i1 - 1, i2 - 1, -1)) + list(range(i2 + 1, i1 + 1))
    trace = drive(be, be.initial_state(-1), GRID[path])
    p = p_of(trace)
    assert np.all(asc[path] <= p) and np.all(p <= desc[path])
    assert p[path.index(i2)] > asc[i2]  # the minor loop is not just the major branch
    first_e1, last_e1 = trace[path.index(i1)], trace[-1]
    assert np.array_equal(first_e1.domain_state, last_e1.domain_state)  # return-point memory
    assert abs(first_e1.P_C_per_m2) < be.population.Ps_bar_C_per_m2  # partial at E1


def test_fe_longer_pulses_switch_at_lower_amplitude() -> None:
    be = backend(RelayMode.NLS_DETERMINISTIC)
    neg = be.initial_state(-1)
    amps = np.linspace(0.0, 4e8, 401)
    e_half = []  # smallest amplitude that switches at least half of P_s, per width
    for w in (1e-6, 1e-5, 1e-4, 1e-3):
        p = np.array([step(be, neg, pulse(a, w), LocalField(EL, a), T_K).P_C_per_m2 for a in amps])
        switched = p >= 0.0
        assert switched.any(), f"no amplitude switches at width {w}"
        e_half.append(amps[int(np.argmax(switched))])
    assert all(x > y for x, y in zip(e_half, e_half[1:], strict=False))
    for w in (1e-6, 1e-3):  # §5.3 inversion: tau(E_th) * median age == t_p
        e_th = median_switching_field(KIN, w, T_K)
        assert switching_time_s(KIN, e_th, T_K) * KIN.median_age == pytest.approx(w, rel=1e-9)
    short = 0.99 * KIN.min_switching_width_s  # finite switching time (V-E02-8)
    out = step(be, neg, pulse(1e12, short), LocalField(EL, 1e12), T_K)
    assert np.array_equal(out.domain_state, neg.domain_state)
    hot = step(be, neg, pulse(1.5e8, 1e-5), LocalField(EL, 1.5e8), 400.0)
    cold = step(be, neg, pulse(1.5e8, 1e-5), LocalField(EL, 1.5e8), 250.0)
    assert hot.P_C_per_m2 > cold.P_C_per_m2  # T/T_ref lowers E_th (assumed T law, §5.1)


@pytest.mark.parametrize("mode", list(RelayMode))
def test_fe_serialization_identical_next_pulse(mode: RelayMode, tmp_path: Path) -> None:
    be = backend(mode, E_bias_V_per_m=5e6, E_bias_sigma_V_per_m=5e6)
    state = drive(be, be.initial_state(-1), np.array([1.6e8, -1.2e8, 1.3e8]))[-1]
    path = tmp_path / "fe_state.json"
    save_fe_state(path, be, state)
    be2, state2 = load_fe_state(path)
    assert same(state, state2) and be2.model_id == be.model_id
    assert state2.population_sha256 == be.population.sha256
    nxt = pulse(-1.4e8, 3e-6)
    a = step(be, state, nxt, LocalField(EL, -1.4e8), T_K)
    b = step(be2, state2, nxt, LocalField(EL, -1.4e8), T_K)
    assert same(a, b)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["population"]["eta"][0] = math.nextafter(doc["population"]["eta"][0], 2.0)
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="sha256"):
        load_fe_state(path)
    save_fe_state(path, be, state)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["extra"] = 1
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="keys"):
        load_fe_state(path)
    save_fe_state(path, be, state)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["population_sha256"] = "0" * 64  # population itself is intact; the top-level hash lies
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="population_sha256"):
        load_fe_state(path)


@pytest.mark.parametrize("mode", list(RelayMode))
def test_fe_model_id_has_no_hash_and_doc_is_pure(mode: RelayMode) -> None:
    be = backend(mode)
    assert be.model_id == f"preisach_relay/{mode}"
    state = be.initial_state(-1)
    assert state.model_id == be.model_id and state.population_sha256 == be.population.sha256
    doc = fe_state_to_doc(be, state)
    assert doc["population_sha256"] == be.population.sha256 and doc["model_state"] == {}
    be2, state2 = fe_state_from_doc(json.loads(json.dumps(doc)))
    assert same(state, state2) and be2.population.sha256 == be.population.sha256
    other = backend(mode, seed=2)  # same model, different population: a state must not cross
    with pytest.raises(ValueError, match="population"):
        step(other, state, pulse(0.0, 1e-6), LocalField(EL, 0.0), T_K)


def test_fe_population_seeding_and_state_law() -> None:
    a, b = sample_population(EL, 7, SPEC), sample_population(EL, 7, SPEC)
    c, d = sample_population(EL, 8, SPEC), sample_population("trim_p", 7, SPEC)
    assert a.Ec_V_per_m is not None and b.Ec_V_per_m is not None
    assert a.sha256 == b.sha256 and np.array_equal(a.eta, b.eta)
    assert np.array_equal(a.Ec_V_per_m, b.Ec_V_per_m)
    for other in (c, d):
        assert other.sha256 != a.sha256 and not np.array_equal(other.eta, a.eta)
    assert math.fsum(a.weight.tolist()) == pytest.approx(1.0, abs=1e-12)
    be = PreisachRelayBackend(a, RelayMode.STATIC_RELAY)
    s = drive(be, be.initial_state(-1), np.array([1e8]))[-1]
    expected = float(np.sum(a.weight * a.Ps_C_per_m2 * s.domain_state))
    assert s.P_C_per_m2 == pytest.approx(expected, rel=1e-12)


def test_fe_local_field_drives_switching_not_voltage() -> None:
    be = backend(RelayMode.NLS_DETERMINISTIC)
    neg = be.initial_state(-1)
    one = step(be, neg, pulse(0.0, 1e-5, volts=2.0), LocalField(EL, 1.6e8), T_K)
    two = step(be, neg, pulse(0.0, 1e-5, volts=-2.0), LocalField(EL, 1.6e8), T_K)
    three = step(be, neg, pulse(0.0, 1e-5, volts=2.0), LocalField(EL, 1.2e8), T_K)
    assert same(one, two) and one.P_C_per_m2 != three.P_C_per_m2


def test_fe_rejects_mismatched_inputs() -> None:
    be = backend(RelayMode.STATIC_RELAY)
    other = backend(RelayMode.STATIC_RELAY, seed=2)
    s = be.initial_state(-1)
    with pytest.raises(ValueError, match="electrode_id"):
        step(be, s, pulse(0.0, 1e-6), LocalField("trim_p", 0.0), T_K)
    with pytest.raises(ValueError, match="different population"):
        step(other, s, pulse(0.0, 1e-6), LocalField(EL, 0.0), T_K)
    other_mode = PreisachRelayBackend(be.population, RelayMode.NLS_DETERMINISTIC)
    with pytest.raises(ValueError, match="different model or mode"):
        step(other_mode, s, pulse(0.0, 1e-6), LocalField(EL, 0.0), T_K)
    with pytest.raises(ValueError, match="duration"):
        step(be, s, pulse(0.0, 0.0), LocalField(EL, 0.0), T_K)
    with pytest.raises(ValueError, match="unresolved"):
        dataclasses.replace(SPEC, classification=Classification.UNRESOLVED)


@pytest.mark.parametrize("width", [1e-6, 1e-3, 1.0])
@pytest.mark.parametrize("e_loc", [0.0, 1e-9, -1e-9])
def test_fe_imprint_reaching_nls_threshold_is_refused(width: float, e_loc: float) -> None:
    """Imprint at or above the NLS switching field would switch domains under ~0 applied field.

    That is an implicit retention effect, so programming must refuse it rather than flip the film
    (review finding: +1e-9 V/m previously flipped every domain).
    """
    be = backend(
        RelayMode.NLS_DETERMINISTIC,
        E_bias_V_per_m=5e8,
        E_bias_sigma_V_per_m=5e7,
        Ec_V_per_m=None,
        Ec_sigma_V_per_m=None,
    )
    assert np.max(np.abs(be.population.E_bias_V_per_m)) >= np.min(be.thresholds_V_per_m(width, T_K))
    for start in (-1, 1):
        with pytest.raises(ValueError, match="imprint"):
            step(be, be.initial_state(start), pulse(0.0, width), LocalField(EL, e_loc), T_K)
