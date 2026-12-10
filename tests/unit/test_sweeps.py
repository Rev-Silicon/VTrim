"""Sweep inputs (--set / --sweep) and the E01 / E03 run targets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from vtrim.cli import main
from vtrim.core.results import Fidelity, RunStatus
from vtrim.execution.artifacts import read_manifest
from vtrim.experiments import e01, e03, e07
from vtrim.experiments.registry import EXPERIMENTS
from vtrim.experiments.sweep import SweepError, grid, parse_axes, resolve_inputs

SW = {"a": "1", "b": "C/m^2"}


def _runs(out: Path) -> list[tuple[Any, dict[str, Any]]]:
    res = []
    for mp in sorted(out.glob("*/manifest.json")):
        cfg = json.loads((mp.parent / "config.json").read_text(encoding="utf-8"))
        res.append((read_manifest(mp), cfg["experiment_config"]))
    return res


def test_parse_set_and_sweep() -> None:
    axes = parse_axes(["a=0.5"], ["b=0.1:0.3:3"], SW, "EX")
    assert axes["a"] == [0.5] and axes["b"] == pytest.approx([0.1, 0.2, 0.3])
    assert len(grid(axes)) == 3 and grid({}) == [{}]


@pytest.mark.parametrize(
    ("sets", "sweeps"),
    [
        (["zzz=1"], []),
        ([], ["zzz=0:1:2"]),
        (["a=nan"], []),
        (["a=x"], []),
        (["a"], []),
        (["a=1"], ["a=0:1:2"]),
        ([], ["a=0:1"]),
        ([], ["a=0:1:0"]),
        ([], ["a=1:1:3"]),
        ([], ["a=0:1:abc"]),
        ([], ["a=0:1:1000"]),
    ],
)
def test_bad_inputs_raise(sets: list[str], sweeps: list[str]) -> None:
    with pytest.raises(SweepError):
        parse_axes(sets, sweeps, SW, "EX")


def test_resolve_inputs_rejects_unknown_nonfinite_and_negative() -> None:
    d = {"a": 1.0}
    assert resolve_inputs({"a": 2}, d) == {"a": 2.0}
    for bad in ({"q": 1}, {"a": float("inf")}, {"a": True}, {"a": -1.0}):
        with pytest.raises(ValueError):
            resolve_inputs(bad, d)
    with pytest.raises(ValueError):
        resolve_inputs({"a": 0}, d, positive=("a",))


def test_registry_declares_units() -> None:
    assert EXPERIMENTS["E07"].sweepable == e07.SWEEPABLE
    assert EXPERIMENTS["E07"].sweepable["p_max_C_per_m2"] == "C/m^2"
    assert set(EXPERIMENTS["E06"].sweepable) == set()


def test_unknown_key_is_usage_error_and_runs_nothing(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert (
        main(
            [
                "--results-dir",
                str(out),
                "run",
                "E07",
                "--purpose",
                "development",
                "--profile",
                "test",
                "--set",
                "bogus=1",
            ]
        )
        == 2
    )
    assert (
        main(
            [
                "--results-dir",
                str(out),
                "run",
                "E06",
                "--purpose",
                "development",
                "--profile",
                "test",
                "--set",
                "tol_frac=1",
            ]
        )
        == 2
    )
    assert not out.exists() or not list(out.glob("*/manifest.json"))


def test_e07_set_is_recorded_and_changes_the_run(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main(
        [
            "--results-dir",
            str(out),
            "run",
            "E07",
            "--purpose",
            "development",
            "--profile",
            "test",
            "--set",
            "tol_frac=0.08",
        ]
    ) in (0, 1)
    ((m, cfg),) = _runs(out)
    assert cfg["overrides"] == {"tol_frac": {"value": 0.08, "unit": "1"}}
    assert "sweep" not in cfg
    assert m.experiment_id == "E07" and m.is_fixture
    job = next((out).glob("*/outputs/*")).parent.parent  # run dir exists with job outputs
    assert job.is_dir()


def test_e07_sweep_makes_one_run_per_point(tmp_path: Path) -> None:
    out = tmp_path / "out"
    main(
        [
            "--results-dir",
            str(out),
            "run",
            "E07",
            "--purpose",
            "development",
            "--profile",
            "test",
            "--sweep",
            "sigma_mm_frac=0.1:0.5:3",
        ]
    )
    runs = _runs(out)
    assert len(runs) == 3
    vals = sorted(cfg["overrides"]["sigma_mm_frac"]["value"] for _, cfg in runs)
    assert vals == pytest.approx([0.1, 0.3, 0.5])
    assert {cfg["sweep"]["n_points"] for _, cfg in runs} == {3}
    assert sorted(cfg["sweep"]["point_index"] for _, cfg in runs) == [0, 1, 2]
    assert len({m.run_id for m, _ in runs}) == 3


def test_e07_invalid_value_fails_the_job_not_silently(tmp_path: Path) -> None:
    out = tmp_path / "out"
    rc = main(
        [
            "--results-dir",
            str(out),
            "run",
            "E07",
            "--purpose",
            "development",
            "--profile",
            "test",
            "--set",
            "tol_frac=0",
        ]
    )
    ((m, _),) = _runs(out)
    assert rc == 1 and m.status is RunStatus.FAILED
    assert m.metrics["agg.abs_final_offset_V.mean"] is None  # null, never zero


def test_e07_default_run_has_no_overrides(tmp_path: Path) -> None:
    out = tmp_path / "out"
    main(["--results-dir", str(out), "run", "E07", "--purpose", "development", "--profile", "test"])
    ((_, cfg),) = _runs(out)
    assert "overrides" not in cfg


def test_e01_run_reports_capacitance_mesh_study(tmp_path: Path) -> None:
    out = tmp_path / "out"
    rc = main(
        ["--results-dir", str(out), "run", "E01", "--purpose", "development", "--profile", "test"]
    )
    ((m, _),) = _runs(out)
    assert rc == 0 and m.status is RunStatus.PASSED
    assert m.model_fidelity is Fidelity.F1_ELECTROSTATIC and m.is_fixture
    met = m.metrics
    assert met["capacitance_converged"] == 1.0
    gci = met["gci_fine_gate_capacitance"]
    assert gci is not None and gci <= e01.GCI_LIMIT
    assert met["gate_capacitance_F_per_m"] is not None and met["gate_capacitance_F_per_m"] > 0
    assert met["charge_balance_relative_max"] is not None
    assert met["charge_balance_relative_max"] < 1e-9
    assert any(out.glob("*/outputs/*field_fine.csv"))


def test_e01_eps_sweep_changes_capacitance(tmp_path: Path) -> None:
    out = tmp_path / "out"
    main(
        [
            "--results-dir",
            str(out),
            "run",
            "E01",
            "--purpose",
            "development",
            "--profile",
            "test",
            "--sweep",
            "eps_r_hfo2=15:25:2",
        ]
    )
    runs = _runs(out)
    caps = {
        cfg["overrides"]["eps_r_hfo2"]["value"]: m.metrics["gate_capacitance_F_per_m"]
        for m, cfg in runs
    }
    assert len(caps) == 2 and caps[15.0] != caps[25.0]
    assert caps[15.0] is not None and caps[25.0] is not None and caps[15.0] < caps[25.0]


def test_e03_run_reports_k_with_gci_gate(tmp_path: Path) -> None:
    out = tmp_path / "out"
    rc = main(
        ["--results-dir", str(out), "run", "E03", "--purpose", "development", "--profile", "test"]
    )
    ((m, _),) = _runs(out)
    assert rc == 0 and m.status is RunStatus.PASSED
    assert m.model_fidelity is Fidelity.F1_ELECTROSTATIC and m.is_fixture
    assert any("unvalidated_mapping" in w for w in m.warnings)
    met = m.metrics
    assert met["converged"] == 1.0
    assert met["gci_fine_max"] is not None and met["gci_fine_max"] <= met["gci_limit"]
    k = [v for key, v in met.items() if key.startswith("K_psi_V_m2_per_C.")]
    assert len(k) == 4 and all(v is not None for v in k)
    assert any(key.startswith("K_Vth_V_m2_per_C.") for key in met)


def test_e03_nonconverged_gives_null_k_and_failed_job() -> None:
    out = e03.run({}, 0)
    assert out.failed_cases == ()
    # a gate limit nothing can meet: K must be null with a failure, never zero
    import vtrim.experiments.e03 as mod

    original = mod.GCI_LIMIT
    mod.GCI_LIMIT = 1e-12
    try:
        bad = mod.run({}, 0)
    finally:
        mod.GCI_LIMIT = original
    assert bad.failed_cases and bad.metrics["converged"] == 0.0
    assert all(v is None for k, v in bad.metrics.items() if k.startswith(("K_", "alpha_g")))
    assert not any(k.startswith("K_Vth") for k in bad.metrics)
    assert bad.data["levels_diagnostic"][0]["validated"] is False


def test_targets_reject_unknown_inputs() -> None:
    for target in (e01.run, e03.run):
        with pytest.raises(ValueError):
            target({"nope": 1.0}, 0)


def test_physical_range_checks() -> None:
    d = dict(e07.DEFAULTS)
    for bad in ({"sigma_mm_frac": 0.0}, {"tol_frac": 1.5}, {"tol_frac": 0.0}):
        with pytest.raises(ValueError):
            resolve_inputs(
                bad, d, positive=("sigma_mm_frac", "tol_frac"), bounds={"tol_frac": (0, 1)}
            )
    assert resolve_inputs({"noise_frac": 0}, d)["noise_frac"] == 0.0  # noiseless limit
    with pytest.raises(ValueError):
        e01.run({"eps_r_hzo": 0.5}, 0)
    with pytest.raises(ValueError):
        e03.run({"eps_r_si": 0.5}, 0)


def test_e01_gate_failure_nulls_capacitance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(e01, "GCI_LIMIT", 1e-12)
    out = e01.run({}, 0)
    assert out.failed_cases and out.metrics["gate_capacitance_F_per_m"] is None
    assert out.metrics["gate_capacitance_F_per_m.n16"] is not None  # diagnostic kept
    assert out.data["capacitance_matrix"]["status"] == "unavailable"
    assert "ungated" in out.data["labels"]["e_max"]


def test_e01_manifest_records_parameter_sources(tmp_path: Path) -> None:
    main(
        [
            "--results-dir",
            str(tmp_path / "o"),
            "run",
            "E01",
            "--purpose",
            "development",
            "--profile",
            "test",
        ]
    )
    ((m, _),) = _runs(tmp_path / "o")
    assert "hzo.relative_permittivity" in m.parameter_sources
