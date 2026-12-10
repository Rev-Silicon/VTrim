"""E08 paired Monte Carlo: pairing, failure accounting, executor equivalence, refusal, labels.

Tolerances fixed before the runs (scenario units, R = trim range of the E07 plant):
  * pairing: every variant's first read of the shared draw is within 6 read-noise sigma
    (0.005 R) of the hidden mismatch; draws do not depend on the number of samples;
  * serial and process executors give bit-identical per-sample and aggregate metrics;
  * counts are exact; failures stay in every denominator.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from vtrim.analysis import statistics as st
from vtrim.cli import main
from vtrim.core.results import Fidelity, RunStatus
from vtrim.execution.artifacts import read_manifest
from vtrim.execution.seeds import sample_seed
from vtrim.experiments import e07, e08
from vtrim.experiments.registry import EXPERIMENTS


def _record(i: int, seed: int = 42) -> dict[str, Any]:
    out = e08.run({}, sample_seed(seed, i))
    return {"metrics": out.metrics, **out.data["sample"]}


def test_same_draw_for_every_variant() -> None:
    rec = _record(3)
    m = rec["latent_mismatch_V_post_hoc_oracle_only"]
    sigma = e07.NOISE_FRAC * rec["trim_range_V"]
    for v in e08.VARIANTS:
        assert abs(rec["metrics"][f"{v}.pre_offset_V"] - m) < 6 * sigma, v
    # noise is keyed by (sample, variant): B0 and B1 share the mismatch but not the read noise
    assert rec["metrics"]["B0.pre_offset_V"] != rec["metrics"]["B1.pre_offset_V"]


def test_draws_independent_of_sample_count_and_order() -> None:
    a = [_record(i) for i in range(4)]
    b = _record(3)
    assert a[3]["draw_sha256"] == b["draw_sha256"] and a[3]["metrics"] == b["metrics"]
    assert len({r["draw_sha256"] for r in a}) == 4  # distinct samples, distinct draws


def test_calibrated_variants_keep_controller_blind(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []
    real = e07.calibrate

    def spy(plant: Any, controller: Any, budget: Any, tol: float) -> Any:
        seen.append(controller)
        return real(plant, controller, budget, tol)

    monkeypatch.setattr(e07, "calibrate", spy)
    _record(0)
    assert len(seen) == len(e08.CALIBRATED)  # one calibration per calibrated variant


def test_failure_accounting_in_aggregate() -> None:
    def rec(post: float | None, stop: str = "success") -> dict[str, Any]:
        conv = 1.0 if stop == "success" and post is not None else 0.0
        met: dict[str, float | None] = {}
        for v in e08.VARIANTS:
            met |= {f"{v}.pre_offset_V": 0.02, f"{v}.post_offset_V": post, f"{v}.converged": conv}
            met |= {f"{v}.pulses": 3.0, f"{v}.exposure_s": 3e-7}
        var = {v: {"status": "ok", "stop_reason": stop} for v in e08.VARIANTS}
        return {"metrics": met, "stop_reason": "ok", "variants": var, "tolerance_V": 4e-3}

    samples: list[dict[str, Any] | None] = [rec(0.001), rec(0.002), rec(0.1, "pulse_limit")]
    samples += [rec(None, "sim_failure"), None, {"metrics": {}, "stop_reason": "refused"}]
    out = e08.aggregate(samples)
    assert out["n_samples"] == 6 and out["n_crashed"] == 1 and out["n_refused"] == 1
    for v in e08.VARIANTS:
        assert out[f"{v}.n_valid"] + out[f"{v}.n_invalid"] == 6  # Σ counts = n_requested
        assert out[f"{v}.n_invalid"] == 3 and out[f"{v}.n_success"] == 2
        assert out[f"{v}.success_rate"] == pytest.approx(2 / 6)
        assert out[f"{v}.post_abs_V.p95_unconditional"] is None  # >= 5% invalid: undefined
        assert out[f"{v}.post_abs_V.p95_conditional"] is not None
    assert out["diff.V1_vs_B0.n_pairs"] == 3 and out["diff.V1_vs_B0.n_pairs_lost"] == 3
    assert out["diff.V1_vs_B0.p95_abs_diff_unconditional_V"] is None
    assert out["V1.n_stop.pulse_limit"] == 1 and out["V1.n_stop.sim_failure"] == 1
    assert not any(isinstance(x, float) and np.isnan(x) for x in out.values())


def test_all_invalid_gives_none_not_zero() -> None:
    out = e08.aggregate([None, None])
    assert out["V1.post_abs_V.mean_conditional"] is None and out["V1.n_valid"] == 0
    assert out["V1.success_rate"] == 0.0 and out["diff.V1_vs_B0.p95_abs_diff_V.est"] is None


def test_statistics_helpers() -> None:
    lo, hi = st.wilson_interval(9, 10) or (0.0, 0.0)
    assert 0.55 < lo < 0.60 and 0.97 < hi < 0.99
    assert st.abs_quantile_unconditional([1.0, 2.0, 3.0, 4.0, 5.0], 0.5) == 3.0
    assert st.abs_quantile_unconditional([1.0, 2.0, None], 0.5) == 2.0
    assert st.abs_quantile_unconditional([1.0, None, None], 0.5) is None
    rng = np.random.default_rng(0)
    base = rng.normal(0, 1, 60)
    ci = st.paired_bootstrap(
        base + 0.5 + rng.normal(0, 0.3, 60), base, lambda a, b: float(np.mean(a - b))
    )
    assert ci.low is not None and ci.high is not None and ci.low < 0.5 < ci.high
    assert st.paired_bootstrap([1.0], [1.0], lambda a, b: 0.0).estimate is None


def _manifest(tmp: Path, name: str, samples: int, *flags: str) -> tuple[int, Any, Path]:
    d = tmp / name
    rc = main(
        [
            "--results-dir",
            str(d),
            *flags,
            "run",
            "E08",
            "--purpose",
            "development",
            "--profile",
            "test",
            "--samples",
            str(samples),
        ]
    )
    (path,) = d.glob("*/manifest.json")
    return rc, read_manifest(path), path.parent


def test_serial_and_process_identical(tmp_path: Path) -> None:
    _, ms, _ = _manifest(tmp_path, "s", 4, "--executor", "serial")
    _, mp, _ = _manifest(tmp_path, "p", 4, "--executor", "process", "--max-workers", "2")
    assert ms.metrics == mp.metrics and ms.metrics["agg.n_samples"] == 4.0
    assert ms.status == mp.status and ms.sample_count_completed == mp.sample_count_completed


def test_registry_and_manifest_labels(tmp_path: Path) -> None:
    e = EXPERIMENTS["E08"]
    assert e.target == "vtrim.experiments.e08:run" and e.is_fixture
    assert e.aggregate == "vtrim.experiments.e08:aggregate"
    assert e.model_fidelity is Fidelity.F0_SURROGATE
    _, m, root = _manifest(tmp_path, "m", 3)
    assert m.is_fixture and m.model_fidelity is Fidelity.F0_SURROGATE
    assert any("unvalidated_mapping" in w for w in m.warnings)
    assert any("A_VT" in w for w in m.warnings)
    blob = "".join(p.read_text(encoding="utf-8") for p in (root / "outputs").glob("E08-s*.json"))
    assert "unvalidated_mapping" in blob and "f0_linear_surrogate" in blob


def test_refuses_when_downstream_use_not_allowed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    real = e07.build_mapping()
    denied = replace(real, mapping=replace(real.mapping, downstream_use_allowed=False))
    monkeypatch.setattr(e07, "build_mapping", lambda: denied)
    rc, m, root = _manifest(tmp_path, "r", 2)
    assert rc == 1 and m.status is RunStatus.FAILED and m.sample_count_completed == 0
    assert any("downstream_use_not_allowed" in w for w in m.warnings)
    assert m.metrics["E08-s000000.V1.post_offset_V"] is None  # null, never zero
    assert m.metrics["agg.n_refused"] == 2.0 and m.metrics["agg.V1.n_invalid"] == 2.0
    out = (root / "outputs" / "E08-s000000.error.json").read_text(encoding="utf-8")
    assert "unvalidated_mapping" in out and '"downstream_use_allowed": false' in out
