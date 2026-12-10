from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest
from tests.unit._manifest_kw import NEW

from vtrim.circuit.netlist import CLOCK_EDGE_FRAC
from vtrim.circuit.ngspice import NgspiceRun, SimulatorRuntime
from vtrim.circuit.strongarm import OffsetResult
from vtrim.cli import main
from vtrim.core.interfaces import SimStatus
from vtrim.core.results import Fidelity, RunManifest, RunStatus
from vtrim.execution.artifacts import read_manifest, sha256_file
from vtrim.execution.executor import TargetOutput
from vtrim.execution.rundir import RunDirectory
from vtrim.experiments import e06
from vtrim.experiments.registry import EXPERIMENTS

FAKE_RT = SimulatorRuntime(Path("fake-ngspice"), 5.0)


def _run(tmp_path: Path) -> tuple[int, RunManifest, Path]:
    rc = main(
        [
            "--results-dir",
            str(tmp_path / "out"),
            "run",
            "E06",
            "--purpose",
            "development",
            "--profile",
            "test",
        ]
    )
    (path,) = (tmp_path / "out").glob("*/manifest.json")
    return rc, read_manifest(path), path.parent


def _labeled(m: RunManifest) -> None:
    assert m.model_fidelity is Fidelity.F0_SURROGATE and m.is_fixture
    assert any("A-059" in w and "H-08" in w for w in m.warnings)


def _ok_output(**kw: Any) -> TargetOutput:
    return TargetOutput({"offset_V.sym": 1e-4}, {"w.csv": "a,b\n1,2\n"}, (), {"x": 1} | kw)


def test_e06_is_registered() -> None:
    assert EXPERIMENTS["E06"].target == "vtrim.experiments.e06:run"


def test_runtime_none_is_unavailable_exit_3(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: SimulatorRuntime(None, 5.0))
    rc, m, root = _run(tmp_path)
    assert rc == 3 and m.status is RunStatus.UNAVAILABLE and m.metrics == {}
    _labeled(m)
    assert (root / "outputs" / "E06-s000000.error.json").is_file()


def test_target_error_is_failed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: FAKE_RT)

    def boom(*a: Any, **k: Any) -> NgspiceRun:
        raise RuntimeError("simulator exploded")

    monkeypatch.setattr(e06, "run_deck", boom)
    rc, m, _ = _run(tmp_path)
    assert rc == 1 and m.status is RunStatus.FAILED
    assert any("simulator exploded" in w for w in m.warnings)
    _labeled(m)


def test_non_ok_cases_give_none_metrics_and_failed_job(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: FAKE_RT)
    monkeypatch.setattr(e06, "run_deck", lambda *a, **k: NgspiceRun(SimStatus.TIMEOUT))
    monkeypatch.setattr(
        e06,
        "measure_offset",
        lambda *a, **k: OffsetResult(None, None, SimStatus.NO_BRACKET, 2),
    )
    rc, m, root = _run(tmp_path)
    assert rc == 1 and m.status is RunStatus.FAILED
    assert (
        m.metrics["offset_V.sym"] is None and m.metrics["reference_split_V_at_dvin_p10mV"] is None
    )
    assert any("failed cases" in w and "sym: no_bracket" in w for w in m.warnings)
    _labeled(m)
    err = json.loads((root / "outputs" / "E06-s000000.error.json").read_text(encoding="utf-8"))
    assert err["status"] == "failed" and err["partial"]["metrics"]["offset_V.sym"] is None
    assert not (root / "outputs" / "E06-s000000.json").exists()
    events = (root / "events.jsonl").read_text(encoding="utf-8")
    assert '"job_finished"' in events and '"status": "failed"' in events
    assert not (root / "outputs" / "E06-s000000_reference_waveforms.csv").exists()


def test_crash_manifest_keeps_labels(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: FAKE_RT)
    monkeypatch.setattr("vtrim.cli.sample_seed", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    assert (
        main(
            [
                "--results-dir",
                str(tmp_path / "out"),
                "run",
                "E06",
                "--purpose",
                "development",
                "--profile",
                "test",
            ]
        )
        == 1
    )
    (p,) = (tmp_path / "out").glob("*/manifest.json")
    m = read_manifest(p)
    assert m.status is RunStatus.FAILED
    _labeled(m)


def test_fake_all_ok_target_passes_without_ngspice(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: FAKE_RT)
    monkeypatch.setattr(e06, "run", lambda i, s, runtime=None: _ok_output())
    rc, m, root = _run(tmp_path)
    assert rc == 0 and m.status is RunStatus.PASSED and m.metrics == {"offset_V.sym": 1e-4}
    _labeled(m)
    assert (root / "outputs" / "E06-s000000_w.csv").read_text(encoding="utf-8") == "a,b\n1,2\n"
    assert "outputs/E06-s000000_w.csv" in m.artifacts


def test_two_samples_one_with_failed_cases_is_partial(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: FAKE_RT)
    calls: list[int] = []

    def fake(i: dict[str, Any], s: int, runtime: Any = None) -> TargetOutput:
        calls.append(s)
        if len(calls) == 2:
            return TargetOutput({"offset_V.sym": None}, {}, ("sym: no_bracket",), {})
        return _ok_output()

    monkeypatch.setattr(e06, "run", fake)
    rc = main(
        [
            "--results-dir",
            str(tmp_path / "out"),
            "run",
            "E06",
            "--purpose",
            "development",
            "--profile",
            "test",
            "--samples",
            "2",
        ]
    )
    (path,) = (tmp_path / "out").glob("*/manifest.json")
    m = read_manifest(path)
    assert rc == 1 and m.status is RunStatus.PARTIAL and m.sample_count_completed == 1
    assert m.metrics["E06-s000000.offset_V.sym"] == 1e-4
    assert m.metrics["E06-s000001.offset_V.sym"] is None
    _labeled(m)


@pytest.mark.parametrize(
    "kw",
    [
        {"metrics": {"a": float("nan")}},
        {"metrics": {"a": float("inf")}},
        {"metrics": {"a": "1"}},
        {"metrics": {"a": True}},
        {"text_artifacts": {"../x": "t"}},
        {"text_artifacts": {"a/b": "t"}},
        {"text_artifacts": {"a\\b": "t"}},
        {"text_artifacts": {"/abs": "t"}},
        {"text_artifacts": {"C:x": "t"}},
        {"text_artifacts": {"": "t"}},
        {"text_artifacts": {"a": b"t"}},
        {"failed_cases": ["list"]},
        {"data": {"x": float("nan")}},
    ],
)
def test_target_output_rejects_bad_values(kw: dict[str, Any]) -> None:
    base: dict[str, Any] = {"metrics": {}, "text_artifacts": {}, "failed_cases": (), "data": {}}
    with pytest.raises((TypeError, ValueError)):
        TargetOutput(**(base | kw))


def test_write_text_output_rejects_traversal_and_absolute(tmp_path: Path) -> None:
    m = RunManifest(**NEW, experiment_id="E06", run_id="r1", created_utc="2026-01-01T00:00:00Z")
    run = RunDirectory.create(tmp_path, m)
    for bad in ("../x", "a/b", "a\\b", "/abs", "C:x", "..", ""):
        with pytest.raises(ValueError):
            run.write_text_output(bad, "t")
    assert run.write_text_output("ok.csv", "t").is_file()


@pytest.mark.needs_ngspice
def test_real_e06_run_directory(tmp_path: Path) -> None:
    rc, m, root = _run(tmp_path)
    assert rc == 0 and m.status is RunStatus.PASSED
    _labeled(m)
    for rel, digest in m.artifacts.items():
        assert sha256_file(root / rel) == digest, rel
    wf = "outputs/E06-s000000_reference_waveforms.csv"
    assert wf in m.artifacts and "outputs/E06-s000000_reference_deck.cir" in m.artifacts
    for k, v in sorted(m.metrics.items()):
        print(f"E06_METRIC {k}={v}")
    for name, _ in e06.CASES:
        assert m.metrics[f"offset_V.{name}"] is not None
        assert m.metrics[f"uncertainty_V.{name}"] is not None
    with (root / wf).open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == [
        "time_s",
        "clk_V",
        "inp_V",
        "inn_V",
        "outp_V",
        "outn_V",
        "n1_V",
        "n2_V",
    ]
    t_sample = (e06.REFERENCE_CYCLES - 3 * CLOCK_EDGE_FRAC) * e06.CLOCK_PERIOD_S
    last = [r for r in rows if float(r["time_s"]) <= t_sample][-1]  # before clk falls
    hi, lo = sorted((float(last["outp_V"]), float(last["outn_V"])), reverse=True)
    print(f"E06_WAVE sample-time outp={last['outp_V']} outn={last['outn_V']} rows={len(rows)}")
    assert hi >= 0.9 * e06.VDD_V and lo <= 0.1 * e06.VDD_V  # resolved rail-to-rail
