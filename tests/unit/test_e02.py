"""E02 run target: FE loops, property checks and per-kinetics-set switching (V-E02-1 to 8).

F0 fixture on assumed HZO values. Tolerances fixed before the runs: exact for state equality,
1e-12 relative for congruency, a few loop-grid steps for the coercive points.
"""

from __future__ import annotations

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
    "minor_amplitude_V": 1.2,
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
    info = out.data["check_info"]
    assert info["history_dependent"]["nontrivial"] is True
    assert info["wiping_out"]["nontrivial"] is True
    assert info["congruency"]["nontrivial"] is True
    assert info["zero_field_invariance"]["state_partial"] is True
    assert info["nls_zero_field_invariance"]["state_partial"] is True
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
    assert m["minor.closure_residual_P_C_per_m2"] == 0.0  # wiping-out closes the minor loop


def test_unsaturated_loop_reports_no_saturation_instead_of_a_default() -> None:
    out = _run(loop_amplitude_V=0.3, minor_amplitude_V=0.2)  # nothing switches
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
