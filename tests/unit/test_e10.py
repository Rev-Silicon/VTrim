"""E10 baseline comparison: pairing with E08, iso-area model, overhead statuses, no verdict.

Tolerances fixed before the runs: pairing is exact (hash and metric equality with E08);
iso-area factor is exact for the stated Pelgrom form; counts are exact.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from vtrim.execution.seeds import sample_seed
from vtrim.experiments import baselines, e07, e08, e10
from vtrim.experiments.registry import EXPERIMENTS


def _rec(i: int, inputs: dict[str, Any] | None = None) -> dict[str, Any]:
    out = e10.run(inputs or {}, sample_seed(42, i))
    return {"metrics": out.metrics, **out.data["sample"], "labels": out.data["labels"]}


def test_paired_with_e08_same_seed() -> None:
    a = e08.run({}, sample_seed(42, 2))
    b = e10.run({}, sample_seed(42, 2))
    assert a.data["sample"]["draw_sha256"] == b.data["sample"]["draw_sha256"]
    for k, v in a.metrics.items():
        assert b.metrics[k] == v, k


def test_iso_area_pelgrom_form() -> None:
    assert baselines.iso_offset_area_factor(1.0, 2.0) == pytest.approx(4.0)  # half the p95 = 4x
    assert baselines.iso_offset_area_factor(2.0, 2.0) == pytest.approx(1.0)
    assert baselines.iso_offset_area_factor(0.0, 2.0) is None  # UB-like: undefined, not inf
    rng = np.random.default_rng(0)
    b0 = rng.normal(size=4000)
    # A variant that is exactly B0 scaled by 1/2 needs 4x area
    assert baselines.iso_area_statistic(b0 / 2.0, b0) == pytest.approx(4.0)


def test_programming_time_requires_explicit_pulse_width() -> None:
    r = _rec(0)
    assert r["metrics"]["V1.programming_time_s"] is None  # no default pulse width
    assert r["labels"]["programming_time_status"].startswith("unavailable")
    pw = e07.PULSE_S
    r2 = _rec(0, {"pulse_width_s": pw, "devices_per_die": 10})
    assert r2["metrics"]["V1.programming_time_s"] == pytest.approx(r2["metrics"]["V1.pulses"] * pw)
    assert r2["metrics"]["V1.programming_time_per_die_s"] == pytest.approx(
        10 * r2["metrics"]["V1.programming_time_s"]
    )


def test_pulse_width_must_match_simulated_pulse() -> None:
    with pytest.raises(ValueError, match="PULSE_S"):
        e10.run({"pulse_width_s": 2 * e07.PULSE_S}, 1)


def test_not_applicable_without_programming_flow() -> None:
    r = _rec(0, {"pulse_width_s": e07.PULSE_S, "devices_per_die": 10})
    for v in ("B0", "B1", "UB"):
        assert r["metrics"][f"{v}.programming_time_s"] is None
        assert r["metrics"][f"{v}.programming_time_per_die_s"] is None
        assert r["labels"]["programming_time_status_by_variant"][v].startswith("not_applicable")
    assert r["metrics"]["B0.pulses"] == 0.0  # integer pulse count kept
    assert r["labels"]["input_classification"]["pulse_width_s"] == "assumed"


def test_mapping_classified_as_choice() -> None:
    r = _rec(0, {"mapping": "k_map"})
    assert r["labels"]["input_classification"]["mapping"] == "choice"


def test_iso_area_caveat_label_present() -> None:
    r = _rec(0)
    assert "do not quote" in r["labels"]["iso_area_caveat"]
    assert "not a physical area saving" in r["labels"]["iso_area_caveat"]


def test_unavailable_overheads_are_none_with_reason() -> None:
    r = _rec(1)
    for v in e10.VARIANTS:
        for f in baselines.UNAVAILABLE_OVERHEADS:
            assert r["metrics"][f"{v}.{f}"] is None
    for f in baselines.UNAVAILABLE_OVERHEADS:
        assert r["labels"]["overheads"][f].startswith("unavailable")
    assert r["labels"]["mapping_status"] == "unvalidated_mapping"


def test_bad_inputs_raise() -> None:
    with pytest.raises(ValueError):
        e10.run({"pulse_width_s": 0.0}, 1)
    with pytest.raises(ValueError):
        e10.run({"nope": 1.0}, 1)
    with pytest.raises(ValueError):
        e10.run({"devices_per_die": 2.5}, 1)


def test_aggregate_suppresses_factor_below_30_pairs() -> None:
    recs = [_rec(i) for i in range(8)]
    agg = e10.aggregate(recs)
    for v in ("B0", "B1", "B2", "V1", "V2", "UB"):
        k = f"{e10.ISO}.{v}"
        assert agg[f"{k}.suppressed_insufficient_n"] == 1.0
        assert agg[f"{k}.factor.est"] is None and agg[f"{k}.p95_ratio.est"] is None
    assert not any(k.startswith("iso_area.") for k in agg)  # old name gone
    for v in ("B1", "B2", "V1", "V2", "UB"):
        assert f"diff.{v}_vs_B0.p95_abs_diff_V.est" in agg
    for v in ("B0", "B1", "B2", "V1", "V2"):
        assert f"diff.{v}_vs_UB.p95_abs_diff_V.est" in agg
    assert agg["V1.delay_s"] is None and agg["V1.energy_J"] is None
    assert not any("pass" in k or "verdict" in k for k in agg)
    assert agg["n_samples"] == 8.0 and agg["V1.n_invalid"] + agg["V1.n_valid"] == 8.0
    agg2 = e10.aggregate([*recs[:3], None])  # a crashed job stays in the denominators
    assert agg2["n_crashed"] == 1.0 and agg2["V1.n_invalid"] >= 1.0


def test_aggregate_factor_with_expectation_at_30_pairs() -> None:
    recs = [_rec(i) for i in range(30)]
    agg = e10.aggregate(recs)
    k = f"{e10.ISO}.V1"
    assert agg[f"{k}.suppressed_insufficient_n"] == 0.0
    assert agg[f"{k}.factor.est"] is not None and agg[f"{k}.p95_ratio.est"] is not None
    exp = (1.96 * e07.SIGMA_MM_FRAC / e07.TOL_FRAC) ** 2
    assert agg[f"{k}.assumption_only_expectation"] == pytest.approx(exp)
    assert agg[f"{k}.observed_over_expectation"] == pytest.approx(agg[f"{k}.factor.est"] / exp)
    assert agg[f"{e10.ISO}.B0.factor.est"] == pytest.approx(1.0)
    assert agg[f"{e10.ISO}.UB.factor.est"] is None  # undefined, not infinite or zero


def test_registry_entry() -> None:
    spec = EXPERIMENTS["E10"]
    assert spec.target == "vtrim.experiments.e10:run" and spec.is_fixture
    assert set(spec.sweepable) == {
        "mapping",
        "pulse_width_s",
        "devices_per_die",
        "inv_load_F",
        "inv_vdd_V",
    }
