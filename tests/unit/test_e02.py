"""E02 run target: FE loops, property checks and per-kinetics-set switching (V-E02-1 to 8).

F0 fixture on assumed HZO values. Tolerances fixed before the runs: exact for state equality,
1e-12 relative for congruency, a few loop-grid steps for the coercive points.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from vtrim.core.results import Fidelity
from vtrim.experiments import e02
from vtrim.experiments.registry import EXPERIMENTS
from vtrim.experiments.sweep import SweepError, parse_axes
from vtrim.reliability import kinetics as kin

A, B = kin.SET_A, kin.SET_B
BASE: dict[str, Any] = {
    "n_relays": 200,
    "ec_sigma_frac": 0.1,
    "loop_amplitude_V": 2.0,
    "minor_amplitude_V": 1.1,
    "minor_bottom_V": 0.9,
    "loop_points": 20,
    "switch_amplitude_V": 1.5,
    "pulse_width_min_s": 3e-8,
    "pulse_width_max_s": 1e-3,
    "n_widths": 9,
    "kinetics_set": "both",
}


def _run(**changes: Any) -> Any:
    return e02.run({**BASE, **changes}, seed=1)


def _frac(out: Any, name: str) -> list[float]:
    pre = f"kinetics.{name}.switched_fraction.w"
    return [v for k, v in sorted(out.metrics.items()) if k.startswith(pre)]


def test_registry_entry_is_f0_fixture_with_declared_inputs() -> None:
    spec = EXPERIMENTS["E02"]
    assert spec.target == "vtrim.experiments.e02:run"
    assert spec.is_fixture and spec.model_fidelity is Fidelity.F0_SURROGATE
    assert dict(spec.sweepable) == e02.SWEEPABLE
    assert all(p.startswith("hzo.") for p in spec.parameter_sources)
    assert parse_axes(["kinetics_set=" + A], ["n_relays=100:200:3"], spec.sweepable, "E02")
    with pytest.raises(SweepError):
        parse_axes(["unknown=1"], [], spec.sweepable, "E02")


def test_all_property_checks_pass_on_fixture_and_none_vacuous() -> None:
    out = _run()
    assert out.failed_cases == ()
    checks = {k: v for k, v in out.metrics.items() if k.startswith("check.")}
    assert checks and all(v == 1.0 for v in checks.values()), checks
    assert out.metrics["checks_unavailable"] == 0.0
    assert out.metrics["checks_vacuous"] == 0.0
    info = out.data["check_info"]
    for name in (
        "bounded",
        "history_dependent",
        "zero_field_invariance",
        "wiping_out",
        "congruency",
        "monotone_amplitude",
        "serialization_round_trip",
        "nls_zero_field_invariance",
    ):
        assert info[name]["nontrivial"] is True, name
    h = info["history_dependent"]
    assert h["P_low_a_C_per_m2"] != h["P_low_b_C_per_m2"]
    assert abs(h["P_low_a_C_per_m2"]) < 0.2 and abs(h["P_low_b_C_per_m2"]) < 0.2
    assert (
        info["wiping_out"]["all_reversals_partial"]
        and info["wiping_out"]["excursion_changes_state"]
    )
    assert info["congruency"]["max_fraction_of_relays_differing_at_d"] >= 0.05
    assert info["congruency"]["max_deviation_relative"] <= 1e-12
    assert out.data["labels"]["is_fixture"] is True and out.data["labels"]["fidelity"] == "F0"


def test_loop_metrics_follow_configured_coercive_fields() -> None:
    out = _run()
    m = out.metrics
    step = m["major.grid_step_V"]
    t = out.data["parameters_assumed"]["t_FE"]
    assert m["major.saturated"] == 1.0
    assert m["major.remanent_P_C_per_m2"] == out.data["parameters_assumed"]["Ps"]
    # median relay threshold sits at the configured branch within a few grid steps
    assert (
        abs(m["major.coercive_V_plus_V"] - out.data["parameters_assumed"]["Ec_pos"] * t) < 3 * step
    )
    assert (
        abs(m["major.coercive_V_minus_V"] - out.data["parameters_assumed"]["Ec_neg"] * t) < 3 * step
    )
    assert m["major.loop_area_J_per_m3"] > 0.0
    assert 0.0 < m["minor.loop_area_over_major"] < 1.0 and m["minor.nested"] == 1.0
    assert m["minor.top_saturated"] == 0.0 and m["minor.bottom_saturated"] == 0.0
    assert m["minor.closure_residual_P_C_per_m2"] == 0.0  # wiping-out closes the minor loop


def test_unsaturated_loop_reports_no_saturation_instead_of_a_default() -> None:
    out = _run(loop_amplitude_V=0.3, minor_amplitude_V=0.2, minor_bottom_V=0.2)  # nothing switches
    assert out.metrics["major.saturated"] == 0.0
    assert out.metrics["major.coercive_V_plus_V"] is None  # no zero crossing: None, not zero


@pytest.mark.parametrize("name", [A, B])
def test_switched_fraction_monotone_in_width(name: str) -> None:
    out = _run()
    f = _frac(out, name)
    assert len(f) == BASE["n_widths"]
    assert f == sorted(f) and f[0] < f[-1]
    assert out.metrics[f"check.{name}.switched_fraction_monotone_in_width"] == 1.0
    assert all(0.0 <= x <= 1.0 for x in f)


def test_set_a_is_graded_and_set_b_is_a_labelled_step() -> None:
    out = _run()
    fa, fb = _frac(out, A), _frac(out, B)
    assert any(0.0 < x < 1.0 for x in fa)
    assert set(fb) <= {0.0, 1.0}
    assert "no distribution width" in out.data["kinetics"][B]["meaning"]
    assert "inferred" in out.data["kinetics"][B]["meaning"]
    assert (
        out.metrics[f"kinetics.{A}.characteristic_time_s"]
        != out.metrics[f"kinetics.{B}.characteristic_time_s"]
    )
    # relay model (nls_deterministic) switches iff the KAI fraction reaches 1/2
    rel = [v for k, v in sorted(out.metrics.items()) if "relay_switched_fraction" in k]
    assert [r >= 0.5 for r in rel] == [x >= 0.5 for x in fa]


def test_extrapolation_flags_per_width_and_set() -> None:
    out = _run()
    for name in (A, B):
        flags = [
            v for k, v in out.metrics.items() if k.startswith(f"kinetics.{name}.extrapolated.")
        ]
        assert len(flags) == BASE["n_widths"] and set(flags) <= {0.0, 1.0}
    # 3e-8 s is below set A's fitted 200 ns minimum, so at least one flag is raised
    assert out.metrics[f"kinetics.{A}.extrapolated.w00"] == 1.0
    assert out.metrics[f"kinetics.{A}.any_extrapolated"] == 1.0
    # 1e-3 s exceeds set B's fitted 0.3 ms maximum
    assert out.metrics[f"kinetics.{B}.extrapolated.w08"] == 1.0
    assert (
        out.metrics[f"kinetics.{B}.field_extrapolated"] == 0.0
    )  # 1.5 V on 10 nm is inside 0.9-3 V


def test_sets_are_never_mixed() -> None:
    both, only_a, only_b = _run(), _run(kinetics_set=A), _run(kinetics_set=B)
    assert not [k for k in only_a.metrics if B in k]
    assert not [k for k in only_b.metrics if A in k]
    for k, v in only_a.metrics.items():
        if k.startswith(f"kinetics.{A}."):
            assert both.metrics[k] == v  # bitwise: set B does not influence set A
    for k, v in only_b.metrics.items():
        if k.startswith(f"kinetics.{B}."):
            assert both.metrics[k] == v
    # set A relay-model checks are unavailable (None), not zero, under set B alone
    assert only_b.metrics["check.nls_zero_field_invariance"] is None
    assert only_b.metrics["check.finite_switching_time_relay"] is None
    assert only_b.metrics["checks_unavailable"] == 2.0
    assert only_b.failed_cases == () and only_a.failed_cases == ()
    members = e02.load_parameters()["_members"]
    mixed = {k: v for k, v in members.items() if k.startswith("hzo.switching_kinetics.")}
    with pytest.raises(ValueError, match="mixing"):
        kin.law_from_params(A, mixed)


@pytest.mark.parametrize("key", sorted(BASE))
def test_every_input_is_required(key: str) -> None:
    bad = {k: v for k, v in BASE.items() if k != key}
    with pytest.raises(ValueError, match="required"):
        e02.run(bad, seed=1)


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"kinetics_set": "mixed"}, "kinetics_set"),
        ({"minor_amplitude_V": 3.0}, "minor_amplitude_V"),
        ({"minor_bottom_V": 3.0}, "minor_bottom_V"),
        ({"pulse_width_max_s": 1e-9}, "pulse_width_max_s"),
        ({"n_relays": 10.5}, "integer"),
        ({"loop_points": 2}, "loop_points"),
        ({"ec_sigma_frac": 0.9}, "ec_sigma_frac"),
        ({"switch_amplitude_V": 0.0}, "switch_amplitude_V"),
        ({"loop_amplitude_V": float("nan")}, "finite"),
    ],
)
def test_invalid_inputs_raise(changes: dict[str, Any], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        _run(**changes)


def test_run_is_deterministic_and_seed_changes_population() -> None:
    a, b = e02.run(BASE, seed=3), e02.run(BASE, seed=3)
    assert a.metrics == b.metrics and a.data["population_sha256"] == b.data["population_sha256"]
    c = e02.run(BASE, seed=4)
    assert c.data["population_sha256"] != a.data["population_sha256"]


def test_a_failed_property_check_fails_the_job_and_keeps_metrics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = e02._property_checks

    def broken(*args: Any, **kw: Any) -> Any:
        ck, info = real(*args, **kw)
        ck["wiping_out"] = False
        return ck, info

    monkeypatch.setattr(e02, "_property_checks", broken)
    out = _run()
    assert out.failed_cases == ("property check failed: wiping_out",)
    assert out.metrics["check.wiping_out"] == 0.0 and out.metrics["major.remanent_P_C_per_m2"]


NONTRIVIAL_DEPENDENT = (
    "bounded",
    "history_dependent",
    "zero_field_invariance",
    "wiping_out",
    "congruency",
    "monotone_amplitude",
    "serialization_round_trip",
)


@pytest.mark.parametrize("changes", [{"ec_sigma_frac": 0.0}, {"n_relays": 2}, {"n_relays": 19}])
def test_degenerate_populations_are_vacuous_not_pass(changes: dict[str, Any]) -> None:
    out = _run(**changes)
    for name in NONTRIVIAL_DEPENDENT:
        assert out.metrics[f"check.{name}"] is None, name
        assert out.data["check_status"][name] == "vacuous"
        assert out.data["check_info"][name]["nontrivial"] is False
    assert out.metrics["checks_vacuous"] >= len(NONTRIVIAL_DEPENDENT)
    assert out.failed_cases == ()  # vacuous is reported, not hidden as PASS or FAIL


def test_saturating_reversals_make_memory_checks_vacuous() -> None:
    out = _run(minor_amplitude_V=2.0, minor_bottom_V=2.0)  # both turning points saturate
    assert (
        out.metrics["minor.top_saturated"] == 1.0 and out.metrics["minor.bottom_saturated"] == 1.0
    )
    assert out.metrics["minor.nested"] == 0.0
    for name in ("wiping_out", "congruency"):
        assert out.metrics[f"check.{name}"] is None
        assert out.data["check_status"][name] == "vacuous"


def test_history_ignoring_model_fails_history_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """An anhysteretic model (each relay follows the instantaneous field) must FAIL, not pass."""
    import numpy as np

    from vtrim.core.interfaces import FerroelectricResult, ModelLevel, SimStatus
    from vtrim.ferroelectric.preisach import PreisachRelayBackend
    from vtrim.ferroelectric.state import make_state

    class Memoryless(PreisachRelayBackend):
        def program(self, state: Any, pulse: Any, field: Any, temperature_K: float) -> Any:
            pop = self.population
            assert pop.Ec_V_per_m is not None
            centre = 10.0 * (pop.Ec_V_per_m - float(pop.Ec_V_per_m.mean()))  # wide spread
            up = pop.eta * field.E_V_per_m + pop.E_bias_V_per_m >= centre
            s = np.where(up, 1, -1).astype(state.domain_state.dtype)
            new = make_state(
                pop,
                self.model_id,
                s,
                last_update_s=state.last_update_s + pulse.duration_s,
                pulse_count=state.pulse_count + 1,
            )
            return FerroelectricResult(
                state=new, status=SimStatus.OK, model_level=ModelLevel.F0, diagnostics={}
            )

    real = e02._static_backend
    monkeypatch.setattr(
        e02,
        "_static_backend",
        lambda par, p, seed: Memoryless(real(par, p, seed).population, e02.RelayMode.STATIC_RELAY),
    )
    out = _run()
    info = out.data["check_info"]["history_dependent"]
    assert info["nontrivial"] is True  # both end states are partial, so this is a real FAIL
    assert info["P_low_a_C_per_m2"] == info["P_low_b_C_per_m2"]
    assert out.metrics["check.history_dependent"] == 0.0
    assert "property check failed: history_dependent" in out.failed_cases


def test_relay_matches_law_uses_analytic_median_time() -> None:
    out = _run(kinetics_set=A)
    tau = out.metrics[f"kinetics.{A}.characteristic_time_s"]
    t_med = out.metrics[f"kinetics.{A}.median_switching_time_s"]
    law = e02._law(A, e02.load_parameters()["_members"])
    assert isinstance(law, kin.MerzKAI)
    assert t_med == pytest.approx(tau * math.log(2.0) ** (1.0 / law.beta), rel=1e-12)
    assert "E09 flips relay i iff u_i < F" in e02.LABELS["relay_matches_law"]
    assert "CHECK_ETA_SIGMA" in e02.LABELS["check_population"]


def test_narrow_threshold_distribution_is_vacuous_not_a_false_fail() -> None:
    """Regression: at ec_sigma_frac=0.01 the histories cannot be resolved; a correct hysteretic
    model must not FAIL history_dependent (it is vacuous)."""
    out = _run(ec_sigma_frac=0.01)
    info = out.data["check_info"]["history_dependent"]
    assert info["relays_differing_at_interior_extremum"] == 0 and info["nontrivial"] is False
    assert out.metrics["check.history_dependent"] is None
    assert out.failed_cases == ()
    assert "history_dependent" in out.data["checks_vacuous"]


def test_vacuous_checks_are_listed_and_labelled() -> None:
    clean = _run()
    assert clean.data["checks_vacuous"] == []
    out = _run(ec_sigma_frac=0.0)
    assert out.data["checks_vacuous"] == sorted(NONTRIVIAL_DEPENDENT)
    assert out.metrics["checks_vacuous"] == float(len(out.data["checks_vacuous"]))
    assert "no property verdict" in e02.LABELS["vacuous_checks"]
    assert "floor" in e02.LABELS["min_relays"]


def _cli_status(tmp_path: Any, **changes: Any) -> tuple[int, Any]:
    from vtrim.cli import main
    from vtrim.execution.artifacts import read_manifest

    inputs = {**BASE, **changes}
    argv = ["--results-dir", str(tmp_path), "run", "E02", "--purpose", "development"]
    argv += ["--profile", "test"]
    for k, v in inputs.items():
        argv += ["--set", f"{k}={v}"]
    rc = main(argv)
    (path,) = tmp_path.glob("*/manifest.json")
    return rc, read_manifest(path)


def test_run_with_vacuous_checks_is_partial_and_clean_run_passes(tmp_path: Any) -> None:
    from vtrim.core.results import RunStatus

    rc, m = _cli_status(tmp_path / "clean")
    assert m.status is RunStatus.PASSED and rc == 0
    assert not any("partial:" in w for w in m.warnings)
    rc, m = _cli_status(tmp_path / "vac", ec_sigma_frac=0.0)
    assert m.status is RunStatus.PARTIAL and rc == 1
    assert any("partial: 7 property checks vacuous" in w for w in m.warnings)
    assert m.metrics is not None and m.metrics["checks_vacuous"] == 7.0


def test_vacuous_run_output_carries_the_status_hint() -> None:
    out = _run(ec_sigma_frac=0.0)
    assert out.data["run_status_hint"] == "partial"
    assert "history_dependent" in out.data["partial_reason"]
    assert "run_status_hint" not in _run().data
