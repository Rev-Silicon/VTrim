from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import pytest

from vtrim.circuit.netlist import CLOCK_EDGE_FRAC
from vtrim.circuit.ngspice import NgspiceRun, SimulatorRuntime
from vtrim.circuit.strongarm import OffsetResult
from vtrim.cli import main
from vtrim.core.interfaces import SimStatus
from vtrim.core.results import Fidelity, RunManifest, RunStatus
from vtrim.execution.artifacts import read_manifest, sha256_file
from vtrim.experiments import e06
from vtrim.experiments.registry import EXPERIMENTS

FAKE_RT = SimulatorRuntime(Path("fake-ngspice"), 5.0)


def _run(tmp_path: Path) -> tuple[int, RunManifest, Path]:
    rc = main(["--results-dir", str(tmp_path / "out"), "run", "E06"])
    (path,) = (tmp_path / "out").glob("*/manifest.json")
    return rc, read_manifest(path), path.parent


def test_e06_is_registered() -> None:
    assert EXPERIMENTS["E06"].target == "vtrim.experiments.e06:run"


def test_runtime_none_is_unavailable_exit_3(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: SimulatorRuntime(None, 5.0))
    rc, m, root = _run(tmp_path)
    assert rc == 3 and m.status is RunStatus.UNAVAILABLE and m.metrics == {}
    assert (root / "outputs" / "E06-s000000.error.json").is_file()


def test_target_error_is_failed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: FAKE_RT)

    def boom(*a: Any, **k: Any) -> NgspiceRun:
        raise RuntimeError("simulator exploded")

    monkeypatch.setattr(e06, "run_deck", boom)
    rc, m, _ = _run(tmp_path)
    assert rc == 1 and m.status is RunStatus.FAILED
    assert any("simulator exploded" in w for w in m.warnings)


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
    assert m.metrics["offset_V.sym"] is None and m.metrics["reference_split_V"] is None
    assert any("failed cases" in w and "sym: no_bracket" in w for w in m.warnings)
    assert m.is_fixture and m.model_fidelity is Fidelity.F0_SURROGATE
    assert not (root / "outputs" / "E06-s000000_reference_waveforms.csv").exists()


@pytest.mark.needs_ngspice
def test_real_e06_run_directory(tmp_path: Path) -> None:
    rc, m, root = _run(tmp_path)
    assert rc == 0 and m.status is RunStatus.PASSED
    assert m.model_fidelity is Fidelity.F0_SURROGATE and m.is_fixture
    assert any("A-059" in w and "H-08" in w for w in m.warnings)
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
