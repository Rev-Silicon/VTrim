"""E07 closed-loop trim calibration (F1-informed F0 fixture plant, unvalidated mapping).

Tolerances, fixed BEFORE the runs of these tests (scenario units; R = |K| * P_MAX is the trim
range of the synthetic plant, K = -0.7 V m^2/C there):
  * noise-free linear plant, target inside the trim range (|mismatch| <= 0.7 R): the controller
    must converge (stop SUCCESS and verify OK) with |final offset| <= 0.04 R (the stop tolerance;
    exact for a noise-free read) in <= 60 pulses, for every listed mismatch;
  * target outside the range (|mismatch| = 3 R): never converged, never SUCCESS, final offset
    reported and |final| > 0.04 R;
  * budget compliance, determinism, labels and status checks are exact.
"""

from __future__ import annotations

import inspect
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from vtrim.calibration.controller import CFISPPConfig, CFISPPController
from vtrim.cli import main
from vtrim.core.interfaces import (
    MeasurementHistory,
    Observation,
    ProgrammingAction,
    Pulse,
    PulseBudget,
    SimStatus,
    StopReason,
)
from vtrim.core.results import Fidelity, RunStatus
from vtrim.execution.artifacts import read_manifest
from vtrim.experiments import e07
from vtrim.experiments.registry import EXPERIMENTS

K = -0.7  # V m^2/C, synthetic plant gain
R = abs(K) * e07.P_MAX_C_PER_M2
TOL = e07.TOL_FRAC * R


def _cfg(**kw: Any) -> CFISPPConfig:
    base = dict(
        electrode_id="trim_n", tolerance_V=TOL, v_start_V=e07.V_START, dv_coarse_V=e07.DV_COARSE,
        shrink=e07.SHRINK, dv_min_V=e07.DV_MIN, v_max_V=e07.V_MAX, duration_s=e07.PULSE_S,
        meas_sigma_V=0.0,
    )  # fmt: skip
    return CFISPPConfig(**(base | kw))


def _calibrate(
    mismatch_frac: float, sigma_V: float = 0.0, seed: int = 0, budget: PulseBudget = e07.BUDGET
) -> e07.CalibrationRun:
    plant = e07.TrimPlant(K, mismatch_frac * R, sigma_V, seed)
    return e07.calibrate(plant, CFISPPController(_cfg(meas_sigma_V=sigma_V)), budget, TOL)


def test_controller_signature_takes_observations_only() -> None:
    sig = inspect.signature(CFISPPController.choose)
    assert list(sig.parameters) == ["self", "history", "budget"]
    assert sig.parameters["history"].annotation in (MeasurementHistory, "MeasurementHistory")


def test_controller_never_receives_hidden_mismatch() -> None:
    seen: list[tuple[object, object]] = []
    inner = CFISPPController(_cfg())

    class Spy:
        def choose(self, history: MeasurementHistory, budget: PulseBudget) -> ProgrammingAction:
            seen.append((history, budget))
            return inner.choose(history, budget)

    plant = e07.TrimPlant(K, 0.3 * R, 0.0, 1)
    e07.calibrate(plant, Spy(), e07.BUDGET, TOL)
    assert seen
    for h, b in seen:
        assert type(h) is MeasurementHistory and type(b) is PulseBudget
        assert all(type(o) is Observation for o in h.observations)  # type: ignore[attr-defined]


def test_information_flow_canary_same_history_same_action() -> None:
    """V-E07-2: two plants with different latent mismatch, one shared history -> same action."""
    hist = MeasurementHistory((Observation(None, 0.0, 0.03, 1e-4, SimStatus.OK),), ())
    ctl = CFISPPController(_cfg())
    a1 = ctl.choose(hist, e07.BUDGET)
    _ = e07.TrimPlant(K, 0.9 * R, 0.0, 0)  # latent values are irrelevant to choose()
    _ = e07.TrimPlant(K, -0.9 * R, 0.0, 0)
    assert ctl.choose(hist, e07.BUDGET) == a1


@pytest.mark.parametrize("frac", [-0.7, -0.3, 0.2, 0.6, 0.7])
def test_converges_on_noise_free_linear_plant(frac: float) -> None:
    run = _calibrate(frac)
    assert run.converged and run.stop_reason == StopReason.SUCCESS.value
    assert run.final_offset_V is not None and abs(run.final_offset_V) <= TOL
    assert run.pulses <= e07.BUDGET.max_pulses


def test_out_of_range_target_is_saturation_or_limit_never_success() -> None:
    for frac in (3.0, -3.0):
        run = _calibrate(frac)
        assert not run.converged
        assert run.stop_reason not in (StopReason.SUCCESS.value, StopReason.VERIFY_FAILED.value)
        assert run.final_offset_V is not None and abs(run.final_offset_V) > TOL


def test_pulse_limit_is_a_status() -> None:
    tight = replace(e07.BUDGET, max_pulses=2)
    run = _calibrate(0.6, budget=tight)
    assert not run.converged and run.stop_reason == StopReason.PULSE_LIMIT.value
    assert run.pulses <= 2


def test_budget_compliance_and_determinism() -> None:
    for seed in range(6):
        r1 = _calibrate(0.4, sigma_V=0.005 * R, seed=seed)
        r2 = _calibrate(0.4, sigma_V=0.005 * R, seed=seed)
        assert r1.history == r2.history and r1.stop_reason == r2.stop_reason
        b = e07.BUDGET
        ps = r1.history.pulses
        assert len(ps) <= b.max_pulses
        assert all(abs(p.voltage_V) <= b.max_abs_voltage_V for p in ps)
        assert all(p.duration_s <= b.max_duration_s for p in ps)
        assert sum(p.duration_s for p in ps) <= b.max_total_exposure_s + 1e-18


def test_non_ok_observation_stops_with_status() -> None:
    bad = MeasurementHistory((Observation(None, 0.0, None, None, SimStatus.NO_BRACKET),), ())
    act = CFISPPController(_cfg()).choose(bad, e07.BUDGET)
    assert act.pulse is None and act.stop_reason is StopReason.SIM_FAILURE


def test_config_guard_rejects_noise_chasing_tolerance() -> None:
    with pytest.raises(ValueError, match="measurement noise"):
        _cfg(meas_sigma_V=TOL)


def test_aggregate_keeps_failures_in_denominator() -> None:
    ok = {
        "metrics": {"converged": 1.0, "final_offset_V": 1e-3, "pulses": 4.0},
        "stop_reason": "success",
    }
    bad = {
        "metrics": {"converged": 0.0, "final_offset_V": 2e-2, "pulses": 60.0},
        "stop_reason": "pulse_limit",
    }
    refused = {
        "metrics": {"converged": None, "final_offset_V": None, "pulses": None},
        "stop_reason": "refused",
    }
    out = e07.aggregate([ok, bad, refused, None])
    assert out["n_samples"] == 4 and out["n_converged"] == 1
    assert out["convergence_rate"] == 0.25 and out["n_crashed"] == 1
    assert out["n_no_residual"] == 2  # refused and crashed: no residual, not zero
    assert out["abs_final_offset_V.max"] == 2e-2 and out["n_stop.refused"] == 1


def test_registry_labels() -> None:
    e = EXPERIMENTS["E07"]
    assert e.target == "vtrim.experiments.e07:run" and e.is_fixture
    assert e.model_fidelity is Fidelity.F0_SURROGATE
    assert any("unvalidated_mapping" in n for n in e.notes)


def _manifest(tmp_path: Path, samples: int) -> tuple[int, Any, Path]:
    rc = main(
        [
            "--results-dir",
            str(tmp_path / "out"),
            "run",
            "E07",
            "--purpose",
            "development",
            "--profile",
            "test",
            "--samples",
            str(samples),
        ]
    )
    (path,) = (tmp_path / "out").glob("*/manifest.json")
    return rc, read_manifest(path), path.parent


def test_run_writes_labelled_manifest(tmp_path: Path) -> None:
    rc, m, root = _manifest(tmp_path, 3)
    assert rc in (0, 1) and m.experiment_id == "E07"
    assert m.model_fidelity is Fidelity.F0_SURROGATE and m.is_fixture
    assert any("unvalidated_mapping" in w for w in m.warnings)
    assert any("Dec 27" in w for w in m.warnings)
    assert m.sample_count_requested == 3
    assert m.metrics["agg.n_samples"] == 3.0
    assert "agg.convergence_rate" in m.metrics and "agg.n_converged" in m.metrics
    blob = "".join(p.read_text(encoding="utf-8") for p in (root / "outputs").glob("E07-s*.json"))
    assert blob.count("unvalidated_mapping") >= 1 and "downstream_use_allowed" in blob


def test_run_refuses_when_downstream_use_not_allowed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    real = e07.build_mapping()
    denied = replace(real, mapping=replace(real.mapping, downstream_use_allowed=False))
    monkeypatch.setattr(e07, "build_mapping", lambda: denied)
    rc, m, root = _manifest(tmp_path, 2)
    assert rc == 1 and m.status is RunStatus.FAILED
    assert m.sample_count_completed == 0
    assert any("downstream_use_not_allowed" in w for w in m.warnings)
    assert m.metrics["agg.n_converged"] == 0.0 and m.metrics["agg.n_no_residual"] == 2.0
    assert m.metrics["E07-s000000.final_offset_V"] is None  # null, never zero
    assert any("unvalidated_mapping" in w for w in m.warnings)
    out = (root / "outputs" / "E07-s000000.error.json").read_text(encoding="utf-8")
    assert "unvalidated_mapping" in out and '"downstream_use_allowed": false' in out


# ---- bidirectional probe when the sign is unknown (rail-saturated plants) ----


def _railed_run(
    rail: int, mismatch_frac: float, prior: int | None, sigma_V: float = 0.0, seed: int = 0
) -> e07.CalibrationRun:
    plant = e07.TrimPlant(K, mismatch_frac * R, sigma_V, seed)
    plant._s[:] = rail  # test fixture: every relay already at the rail (state set, not observed)
    ctl = CFISPPController(_cfg(sens_sign_prior=prior, meas_sigma_V=sigma_V))
    return e07.calibrate(plant, ctl, e07.BUDGET, TOL)


@pytest.mark.parametrize("rail", [1, -1])
def test_noisy_rail_saturated_plant_converges_in_most_seeds(rail: int) -> None:
    """Read sigma 0.005 R with uncertainty_V supplied. Rate over a fixed seed set, not per seed:
    a few quiet pulses can still pass the 3 sigma guard by chance and learn a false sign
    (documented residual, V-E07-11)."""
    ok = sum(_railed_run(rail, 0.5 * rail, None, 0.005 * R, seed).converged for seed in range(50))
    assert ok >= 45, f"{ok}/50 converged"


@pytest.mark.parametrize("rail", [1, -1])
def test_rail_saturated_plant_converges_with_unknown_sign(rail: int) -> None:
    # rail +1: positive pulses change nothing, so the controller must probe negative (the old
    # positive-only probe stopped with SATURATION here). rail -1: the positive probe works at once.
    run = _railed_run(rail, 0.5 * rail, None)
    if rail == 1:
        assert any(p.voltage_V < 0 for p in run.history.pulses)
    assert run.converged and run.stop_reason == StopReason.SUCCESS.value
    assert run.final_offset_V is not None and abs(run.final_offset_V) <= TOL
    assert run.pulses <= e07.BUDGET.max_pulses


def test_rail_saturated_unreachable_in_both_directions_is_saturation() -> None:
    # target far outside the range on a railed plant: both polarities stall or only one moves
    for rail in (1, -1):
        run = _railed_run(rail, 3.0, None)
        assert not run.converged
        assert run.stop_reason in (StopReason.SATURATION.value, StopReason.NO_IMPROVEMENT.value)
        assert run.final_offset_V is not None and abs(run.final_offset_V) > TOL


def test_probe_goes_negative_after_positive_stall_and_never_exceeds_cap() -> None:
    plant = e07.TrimPlant(K, 0.0, 0.0, 0)
    plant._s[:] = 1
    run = e07.calibrate(plant, CFISPPController(_cfg()), e07.BUDGET, TOL)
    volts = [p.voltage_V for p in run.history.pulses]
    first_neg = next(i for i, v in enumerate(volts) if v < 0)
    assert all(v > 0 for v in volts[:first_neg])
    assert volts[first_neg - 1] == pytest.approx(e07.V_MAX)  # positive probe reached the cap
    assert abs(volts[first_neg]) == pytest.approx(e07.V_START)
    assert all(abs(v) <= e07.V_MAX + 1e-12 for v in volts)


def test_both_polarities_stalled_reports_saturation_from_history() -> None:
    cfg = _cfg()
    cap = min(cfg.v_max_V, e07.BUDGET.max_abs_voltage_V)
    obs = [Observation(None, 0.0, 0.5 * R, None, SimStatus.OK) for _ in range(7)]
    pulses = tuple(Pulse("trim_n", s * cap, cfg.duration_s) for s in (1, 1, 1, -1, -1, -1))
    act = CFISPPController(cfg).choose(MeasurementHistory(tuple(obs), pulses), e07.BUDGET)
    assert act.pulse is None and act.stop_reason is StopReason.SATURATION
    only_pos = MeasurementHistory(tuple(obs[:4]), pulses[:3])
    act = CFISPPController(cfg).choose(only_pos, e07.BUDGET)
    assert act.pulse is not None and act.pulse.voltage_V < 0
