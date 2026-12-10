"""E09 reliability scenarios: explicit inputs, pairing with E08, quasi-static disturb, accounting.

Tolerances fixed before the runs: counts and pairing are exact; the drift shift is exact because
the scenario read noise stream is keyed by (seed, 6) and independent of the scenario inputs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from vtrim.cli import main
from vtrim.core.results import Fidelity
from vtrim.execution.artifacts import read_manifest
from vtrim.execution.seeds import sample_seed
from vtrim.experiments import e07, e08, e09
from vtrim.experiments.registry import EXPERIMENTS
from vtrim.reliability import retention, scenarios

RET = {"retention_loss_frac": 0.3, "elapsed_time_s": 1e5}


def _rec(i: int, inputs: dict[str, float], seed: int = 42) -> dict[str, Any]:
    out = e09.run(dict(inputs), sample_seed(seed, i))
    return {"metrics": out.metrics, "failed": out.failed_cases, **out.data["sample"]}


# ---- V-E02-11: retention without explicit time and parameters raises
def test_retention_requires_explicit_time_and_loss() -> None:
    s = np.ones(10, dtype=np.int8)
    rng = np.random.default_rng(0)
    with pytest.raises(TypeError):
        retention.apply_retention_loss(s, rng=rng)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        retention.apply_retention_loss(s, loss_fraction=0.1, rng=rng)  # type: ignore[call-arg]
    for t, f in ((0.0, 0.1), (float("nan"), 0.1), (1.0, -0.1), (1.0, 1.1), (1.0, float("nan"))):
        with pytest.raises(ValueError):
            retention.apply_retention_loss(s, elapsed_time_s=t, loss_fraction=f, rng=rng)


def test_retention_loses_requested_fraction_and_ignores_time() -> None:
    s = np.where(np.arange(400) % 4 == 0, -1, 1).astype(np.int8)  # P = 0.5
    a = retention.apply_retention_loss(
        s, elapsed_time_s=10.0, loss_fraction=0.4, rng=np.random.default_rng(1)
    )
    b = retention.apply_retention_loss(
        s, elapsed_time_s=1e9, loss_fraction=0.4, rng=np.random.default_rng(1)
    )
    assert a.p_before == 0.5 and abs(a.p_after - 0.3) <= 2 / 400
    assert np.array_equal(a.s, b.s)  # elapsed time is a label, not mapped to loss
    z = retention.apply_retention_loss(
        s, elapsed_time_s=1.0, loss_fraction=0.0, rng=np.random.default_rng(1)
    )
    assert np.array_equal(z.s, s) and z.flips == 0
    full = retention.apply_retention_loss(
        s, elapsed_time_s=1.0, loss_fraction=1.0, rng=np.random.default_rng(1)
    )
    assert abs(full.p_after) <= 2 / 400


def test_scenario_input_validation() -> None:
    for bad in (
        {},  # no scenario at all, no defaults
        {"elapsed_time_s": 1.0},  # retention needs both
        {"retention_loss_frac": 0.1},
        {"retention_loss_frac": 1.5, "elapsed_time_s": 1.0},
        {"retention_loss_frac": 0.1, "elapsed_time_s": 0.0},
        {"nope": 1.0},
        {"drift_frac": float("nan")},
    ):
        with pytest.raises(ValueError):
            e09.resolve_scenario(bad)
    assert e09.resolve_scenario({"imprint_shift_V": -0.2}) == {"imprint_shift_V": -0.2}


# ---- V-E09-3: pairing with E08
def test_pre_state_is_e08_v1_state() -> None:
    for i in range(4):
        seed = sample_seed(42, i)
        rec = _rec(i, RET)
        o8 = e08.run({}, seed)
        assert rec["metrics"]["pre_offset_V"] == o8.metrics["V1.post_offset_V"]
        assert rec["metrics"]["pre_converged"] == o8.metrics["V1.converged"]
        assert rec["draw_sha256"] == o8.data["sample"]["draw_sha256"]


# ---- scenario physics
def _relays() -> tuple[Any, Any, Any]:
    u = e07.V_LO + (e07.V_HI - e07.V_LO) * (np.arange(100) + 0.5) / 100
    return np.ones(100, dtype=np.int8), u, -u


def test_read_disturb_quasi_static_threshold() -> None:
    s, up, down = _relays()
    s1, n1 = scenarios.apply_read_disturb(s, up, down, read_bias_V=0.5)
    assert n1 == 0 and np.array_equal(s1, s)  # below every threshold: no disturb
    s2, n2 = scenarios.apply_read_disturb(s, up, down, read_bias_V=-2.0)
    assert 0 < n2 < 100  # flips exactly the relays with down >= -2, i.e. u <= 2
    assert n2 == int(np.count_nonzero(down >= -2.0))
    s3, n3 = scenarios.apply_read_disturb(s2, up, down, read_bias_V=-2.0)
    assert n3 == 0 and np.array_equal(s3, s2)  # repeated reads are idempotent
    with pytest.raises(ValueError):
        scenarios.apply_read_disturb(s, up, down, read_bias_V=float("inf"))


def test_imprint_shifts_thresholds_and_relaxes_at_zero_bias() -> None:
    s, up, down = _relays()
    s1, up1, down1, n1 = scenarios.apply_imprint(s, up, down, shift_V=0.5)
    assert n1 == 0 and np.allclose(up1, up + 0.5)  # |shift| < V_LO: nothing crosses zero
    s2, _, _, n2 = scenarios.apply_imprint(s, up, down, shift_V=1.5)
    assert n2 == int(np.count_nonzero(up <= 1.5)) and (s2[up <= 1.5] == -1).all()
    with pytest.raises(ValueError):
        scenarios.apply_imprint(s, up, down, shift_V=float("nan"))


def test_drift_shifts_scenario_read_exactly() -> None:
    a = _rec(2, {**RET, "retention_loss_frac": 0.0})
    b = _rec(2, {**RET, "retention_loss_frac": 0.0, "drift_frac": 0.5})
    shift = b["metrics"]["scn_offset_V"] - a["metrics"]["scn_offset_V"]
    assert shift == pytest.approx(0.5 * a["trim_range_V"], rel=1e-9)
    assert a["metrics"]["scn_offset_V"] != a["metrics"]["pre_offset_V"]  # independent read noise


def test_unapplied_scenarios_are_none_not_zero() -> None:
    r = _rec(0, {"drift_frac": 0.1})
    assert r["metrics"]["retention_flips"] is None and r["metrics"]["disturb_flips"] is None
    assert r["scenario_status"]["retention"] == "not_applied"
    assert r["read_disturb_time_dependent"]["status"] == "unavailable"


# ---- V-E09-2: direction sanity (aggregate, fixed seeds)
def test_more_retention_loss_does_not_reduce_median_offset() -> None:
    med = []
    for f in (0.0, 0.3, 0.6):
        offs = [abs(_rec(i, {**RET, "retention_loss_frac": f})["metrics"]["scn_offset_V"])
                for i in range(12)]  # fmt: skip
        med.append(float(np.median(offs)))
    assert med[0] <= med[1] <= med[2]


# ---- aggregate and accounting
def _samples(n: int = 10, **inputs: float) -> list[dict[str, Any] | None]:
    inp = inputs or RET
    rows: list[dict[str, Any] | None] = []
    for i in range(n):
        r = _rec(i, inp)
        rows.append({"metrics": r["metrics"], **{k: v for k, v in r.items() if k != "metrics"}})
    return rows


def test_aggregate_counts_and_failures_stay_in_denominators() -> None:
    rows = _samples(10, retention_loss_frac=0.6, elapsed_time_s=1e5)
    rows.append(None)  # crashed job
    out = e09.aggregate(rows)
    assert out["n_samples"] == 11 and out["n_crashed"] == 1
    assert out["measured.pre.n_valid"] == 10 and out["measured.pre.n_invalid"] == 1
    assert (
        out["measured.pre.frac_within_tol"] == out["measured.pre.n_within_tol"] / 11
    )  # crash in denominator
    assert out["read_disturb_time_dependent.offset_p95_V"] is None
    assert (
        out["measured.pre_abs_V.p95_unconditional"] is None
    )  # +inf imputed beyond the 95th percentile
    assert out["measured.retrim_recovery.fraction"] is not None
    assert out["measured.retrim_recovery.n_recovered"] <= out["measured.n_degraded_by_scenario"]
    assert out["pre.n_converged"] + out["pre.n_stop.verify_failed"] <= 10


def test_aggregate_all_crashed_is_none() -> None:
    out = e09.aggregate([None, None])
    assert (
        out["measured.pre_abs_V.median_conditional"] is None
        and out["measured.retrim_recovery.fraction"] is None
    )
    assert (
        out["measured.pre.frac_within_tol"] == 0.0 and out["measured.n_degraded_by_scenario"] == 0.0
    )


def test_run_without_scenario_raises() -> None:
    with pytest.raises(ValueError):
        e09.run({}, 1)


# ---- registry, CLI, sweep
def test_registry_labels() -> None:
    e = EXPERIMENTS["E09"]
    assert e.target == "vtrim.experiments.e09:run" and e.is_fixture
    assert e.model_fidelity is Fidelity.F0_SURROGATE and e.sweepable == e09.SWEEPABLE
    assert e.aggregate == "vtrim.experiments.e09:aggregate"


def test_cli_run_and_three_point_sweep(tmp_path: Path) -> None:
    d = tmp_path / "r"
    main(["--results-dir", str(d), "run", "E09", "--purpose", "development", "--profile", "test",
          "--samples", "3",
          "--set", "elapsed_time_s=1e5", "--sweep", "retention_loss_frac=0:0.6:3"])  # fmt: skip
    mans = [read_manifest(p) for p in sorted(d.glob("*/manifest.json"))]
    assert len(mans) == 3 and all(m.is_fixture for m in mans)
    assert all(m.metrics["agg.n_samples"] == 3.0 for m in mans)


# ---- sign coverage
def test_retention_with_negative_polarization_decays_toward_zero() -> None:
    s = np.where(np.arange(400) % 4 == 0, 1, -1).astype(np.int8)  # P = -0.5
    r = retention.apply_retention_loss(
        s, elapsed_time_s=1.0, loss_fraction=0.4, rng=np.random.default_rng(3)
    )
    assert r.p_before == -0.5 and abs(r.p_after - (-0.3)) <= 2 / 400
    assert abs(r.p_after) < abs(r.p_before) and r.p_after < 0  # |P| falls, sign kept
    assert (r.s[s == 1] == 1).all()  # only relays aligned with sign(P) (-1) flipped


def test_negative_imprint_favours_plus_state() -> None:
    s = -np.ones(100, dtype=np.int8)
    u = e07.V_LO + (e07.V_HI - e07.V_LO) * (np.arange(100) + 0.5) / 100
    s2, up2, _, n = scenarios.apply_imprint(s, u, -u, shift_V=-1.5)
    assert n == int(np.count_nonzero(u <= 1.5)) and (s2[u <= 1.5] == 1).all()
    assert np.allclose(up2, u - 1.5)


# ---- noise-free (oracle-only) view and the zero-loss no-op
def test_zero_loss_is_noop_on_true_state_and_noise_only_on_measured() -> None:
    zero = {"retention_loss_frac": 0.0, "elapsed_time_s": 1e5}
    rows = []
    for i in range(12):
        r = _rec(i, zero)
        m = r["metrics"]
        assert m["scn_true_offset_V"] == m["pre_true_offset_V"]  # unchanged state, exactly
        sigma = e07.NOISE_FRAC * r["trim_range_V"]
        assert abs(m["scn_offset_V"] - m["scn_true_offset_V"]) < 6 * sigma  # only read noise
        assert abs(m["pre_offset_V"] - m["pre_true_offset_V"]) < 6 * sigma
        rows.append({"metrics": m, **{k: v for k, v in r.items() if k != "metrics"}})
    out = e09.aggregate(rows)
    assert (
        out["true.n_degraded_by_scenario"] == 0.0 and out["true.retrim_recovery.fraction"] is None
    )
    assert out["true.scn.n_within_tol"] == out["true.pre.n_within_tol"]


def test_true_offset_non_decreasing_in_loss_when_sign_aligned() -> None:
    # Per sample, on the noise-free column. Sign-aligned = the pre residual and the loss-induced
    # shift have the same sign; otherwise a loss can legitimately cancel a residual (not tested).
    losses = (0.0, 0.2, 0.4, 0.6, 0.8)
    n_aligned = 0
    for i in range(16):
        tr = [_rec(i, {"retention_loss_frac": f, "elapsed_time_s": 1e5})["metrics"] for f in losses]
        pre, end = tr[0]["pre_true_offset_V"], tr[-1]["scn_true_offset_V"]
        if pre * (end - pre) < 0:
            continue
        n_aligned += 1
        mags = [abs(x["scn_true_offset_V"]) for x in tr]
        assert all(a <= b + 1e-15 for a, b in zip(mags, mags[1:], strict=False))
    assert n_aligned >= 4
