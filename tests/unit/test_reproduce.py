"""`vtrim reproduce`: identical, tampered (differs) and unreproducible runs."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from vtrim.circuit.ngspice import SimulatorRuntime
from vtrim.cli import main
from vtrim.execution.artifacts import read_manifest, write_manifest
from vtrim.execution.executor import TargetOutput
from vtrim.execution.reproduce import CannotReproduce, diff_values, load_original
from vtrim.experiments.registry import EXPERIMENTS, ExperimentSpec

M = __name__  # the target lives in this module, importable under pytest and python -m pytest


def typed(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    v = float(np.random.default_rng(seed).uniform())
    return TargetOutput({"v": v}, {"a.txt": "hi"}, (), {})


def _assert_real(run: Path, status: str = "passed") -> None:
    """A reproduction test is vacuous if the original did not actually produce results."""
    assert read_manifest(run / "manifest.json").status.value == status
    assert list((run / "outputs").glob("*.json"))


PF = ("--purpose", "development", "--profile", "test")


def _runs(out: Path) -> list[Path]:
    return sorted(p.parent for p in out.glob("*/manifest.json"))


def _make(tmp_path: Path, _mp: pytest.MonkeyPatch, exp: str, *extra: str) -> tuple[Path, Path]:
    out = tmp_path / "out"
    main(["--results-dir", str(out), "run", exp, *PF, *extra])
    (orig,) = _runs(out)
    return out, orig


def _reproduce(out: Path, orig: Path, *extra: str) -> tuple[int, Path | None]:
    before = set(_runs(out))
    rc = main(["--results-dir", str(out), "reproduce", str(orig), *extra])
    new = set(_runs(out)) - before
    return rc, (new.pop() if new else None)


def _patch_e99(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(EXPERIMENTS, "E99", ExperimentSpec("E99", "t", "e", "X", f"{M}:typed"))


def test_e99_multi_sample_is_identical(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99", "--samples", "3", "--seed", "11")
    _assert_real(orig)
    capsys.readouterr()
    rc, new = _reproduce(out, orig)
    assert rc == 0 and new is not None and new != orig
    _assert_real(new)
    text = capsys.readouterr().out
    assert "IDENTICAL" in text and "environment drift" in text
    assert read_manifest(new / "manifest.json").seed == 11


def test_e06_unavailable_run_is_identical(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: SimulatorRuntime(None, 5.0))
    out, orig = _make(tmp_path, monkeypatch, "E06")
    assert read_manifest(orig / "manifest.json").status.value == "unavailable"
    assert list((orig / "outputs").glob("*.error.json"))
    rc, _ = _reproduce(out, orig)
    assert rc == 0


def test_e07_small_run_with_override_is_identical(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    main(["--results-dir", str(out), "run", "E07", *PF, "--samples", "2", "--seed", "5"])
    (orig,) = _runs(out)
    assert list((orig / "outputs").glob("*.json"))
    assert read_manifest(orig / "manifest.json").status.value in ("passed", "partial")
    rc, new = _reproduce(out, orig)
    assert rc == 0 and new is not None
    cfg = json.loads((orig / "config.json").read_text(encoding="utf-8"))
    assert cfg["samples"] == 2


def test_overrides_are_replayed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    key, unit = next(iter(EXPERIMENTS["E01"].sweepable.items()))
    assert unit
    out = tmp_path / "out"
    main(["--results-dir", str(out), "run", "E01", *PF, "--set", f"{key}=3.9"])
    (orig,) = _runs(out)
    _assert_real(orig)
    rc, new = _reproduce(out, orig)
    assert rc == 0 and new is not None
    c1 = json.loads((new / "config.json").read_text(encoding="utf-8"))["experiment_config"]
    assert c1["overrides"][key]["value"] == 3.9


def test_tampered_output_differs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99", "--samples", "2")
    target = orig / "outputs" / "E99-s000001.json"
    doc: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    doc["metrics"]["v"] += 0.5
    target.write_text(json.dumps(doc), encoding="utf-8")
    capsys.readouterr()
    rc, _ = _reproduce(out, orig, "--max-diffs", "1")
    text = capsys.readouterr().out
    assert rc == 1 and "DIFFERS" in text and "outputs/E99-s000001.json" in text
    assert "integrity" in text  # the edit also breaks the recorded checksum


def test_tampered_metric_differs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99", "--samples", "2")
    m = read_manifest(orig / "manifest.json")
    metrics = {k: (v or 0) + 1.0 for k, v in m.metrics.items()}
    write_manifest(orig, m.model_copy(update={"metrics": metrics}))
    rc, _ = _reproduce(out, orig)
    assert rc == 1


def test_rtol_accepts_small_differences() -> None:
    assert diff_values({"a": [1.0]}, {"a": [1.0 + 1e-12]}, "x") != []
    assert diff_values({"a": [1.0]}, {"a": [1.0 + 1e-12]}, "x", rtol=1e-9) == []
    assert diff_values(True, 1, "x") != []  # bool is not a number here


def test_missing_artifact_cannot_reproduce(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99")
    (orig / "outputs" / "E99-s000000.json").unlink()
    capsys.readouterr()
    rc, new = _reproduce(out, orig)
    assert rc == 2 and new is None  # refused before any re-run
    assert "missing" in capsys.readouterr().err


@pytest.mark.parametrize("missing", ["manifest.json", "config.json"])
def test_missing_record_file_cannot_reproduce(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, missing: str
) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99")
    (orig / missing).unlink()
    rc, new = _reproduce(out, orig)
    assert rc == 2 and new is None


def test_not_a_run_dir_and_unknown_experiment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["reproduce", str(tmp_path / "nope")]) == 2
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99")
    monkeypatch.delitem(EXPERIMENTS, "E99")
    capsys.readouterr()
    assert main(["--results-dir", str(out), "reproduce", str(orig)]) == 2
    assert "unknown experiment" in capsys.readouterr().err


def test_config_hash_mismatch_cannot_reproduce(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("vtrim.cli.simulator_runtime", lambda rc: SimulatorRuntime(None, 5.0))
    out, orig = _make(tmp_path, monkeypatch, "E06")
    cfg_path = orig / "config.json"
    doc = json.loads(cfg_path.read_text(encoding="utf-8"))
    doc["experiment_config"]["sha256"] = "0" * 64
    cfg_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(CannotReproduce, match="hash differs"):
        load_original(orig)
    # restore config.json, then change the manifest hash only: the file on disk no longer matches
    m = read_manifest(orig / "manifest.json")
    doc["experiment_config"]["sha256"] = "0" * 64
    cfg_path.write_text(json.dumps(doc), encoding="utf-8")
    write_manifest(orig, m.model_copy(update={"config_sha256": "0" * 64}))
    capsys.readouterr()
    rc, new = _reproduce(out, orig)
    assert rc == 2 and new is None
    assert "hash mismatch" in capsys.readouterr().err


def test_seed_disagreement_cannot_reproduce(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99")
    doc = json.loads((orig / "config.json").read_text(encoding="utf-8"))
    doc["seed"] = 999
    (orig / "config.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(CannotReproduce, match="seed differs"):
        load_original(orig)


def test_drift_is_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99")
    _assert_real(orig)
    monkeypatch.setattr("vtrim.cli._git_commit", lambda: "f" * 40)
    capsys.readouterr()
    rc, _ = _reproduce(out, orig)
    assert rc == 0  # drift alone does not make results differ
    assert "git_commit:" in capsys.readouterr().out


@pytest.mark.parametrize(
    "bad", ["../escape.json", "/abs/path.json", "C:/x.json", "outputs/../../x"]
)
def test_artifact_paths_outside_run_dir_are_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, bad: str
) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99")
    m = read_manifest(orig / "manifest.json")
    write_manifest(orig, m.model_copy(update={"artifacts": {**m.artifacts, bad: "0" * 64}}))
    with pytest.raises(CannotReproduce, match="outside the run directory"):
        load_original(orig)
    rc, new = _reproduce(out, orig)
    assert rc == 2 and new is None


def test_extra_output_file_differs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99")
    (orig / "outputs" / "extra.json").write_text("{}", encoding="utf-8")
    rc, _ = _reproduce(out, orig)
    assert rc == 1


def test_sweep_point_is_replayed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = ExperimentSpec("E99", "t", "e", "X", f"{M}:typed", sweepable={"a": "1"})
    monkeypatch.setitem(EXPERIMENTS, "E99", spec)
    out = tmp_path / "out"
    main(["--results-dir", str(out), "run", "E99", *PF, "--sweep", "a=1:3:3"])
    runs = _runs(out)
    assert len(runs) == 3
    capsys.readouterr()
    for orig in runs:
        _assert_real(orig)
        rc, new = _reproduce(out, orig)
        assert rc == 0 and new is not None
        replayed = json.loads((new / "config.json").read_text(encoding="utf-8"))
        want = json.loads((orig / "config.json").read_text(encoding="utf-8"))
        assert replayed["experiment_config"]["overrides"] == want["experiment_config"]["overrides"]
    assert "sweep point" in capsys.readouterr().out


# ---- run_purpose / profile (RunManifest 0.3.0) --------------------------------------------
def _legacy_copy(orig: Path, dst: Path) -> Path:
    """A 0.2.0 version of a run: manifest without the new fields (files keep their hashes)."""
    shutil.copytree(orig, dst)
    doc = json.loads((orig / "manifest.json").read_text(encoding="utf-8"))
    for k in ("run_purpose", "profile", "production_approval"):
        del doc[k]
    doc["schema_version"] = "0.2.0"
    (dst / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
    return dst


def test_v3_replays_recorded_purpose_and_profile(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_e99(monkeypatch)
    out = tmp_path / "out"
    main(["--results-dir", str(out), "run", "E99", "--purpose", "validation", "--profile", "pf"])
    (orig,) = _runs(out)
    _assert_real(orig)
    rc, new = _reproduce(out, orig)
    assert rc == 0 and new is not None
    m = read_manifest(new / "manifest.json")
    assert m.run_purpose is not None and m.run_purpose.value == "validation"
    assert m.profile is not None and m.profile.name == "pf"
    assert m.profile == read_manifest(orig / "manifest.json").profile
    # recorded purpose cannot be overridden
    assert main(["--results-dir", str(out), "reproduce", str(orig), "--purpose", "demo"]) == 2


def test_legacy_without_flags_cannot_reproduce(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99")
    old = _legacy_copy(orig, tmp_path / "legacy" / orig.name)
    capsys.readouterr()
    before = set(_runs(out))
    rc = main(["--results-dir", str(out), "reproduce", str(old)])
    assert rc == 2 and set(_runs(out)) == before
    assert "purpose not recorded" in capsys.readouterr().err
    assert main(["--results-dir", str(out), "reproduce", str(old), "--purpose", "demo"]) == 2


def test_legacy_with_flags_reproduces(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99", "--samples", "2")
    old = _legacy_copy(orig, tmp_path / "legacy" / orig.name)
    rc, new = _reproduce(out, old, "--purpose", "preliminary", "--profile", "legacy-redo")
    assert rc == 0 and new is not None
    m = read_manifest(new / "manifest.json")
    assert m.schema_version == "0.3.0" and m.run_purpose is not None
    assert m.run_purpose.value == "preliminary"


def test_production_replay_needs_fresh_approval(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_e99(monkeypatch)
    out = tmp_path / "out"
    argv = ["--results-dir", str(out), "run", "E99", "--purpose", "production"]
    assert main([*argv, "--profile", "pf", "--production-approval", "lead-1"]) == 0
    (orig,) = _runs(out)
    rc, new = _reproduce(out, orig)
    assert rc == 2 and new is None  # nothing written
    rc, new = _reproduce(out, orig, "--production-approval", "lead-1")  # recorded one reused
    assert rc == 2 and new is None
    rc, new = _reproduce(out, orig, "--production-approval", "lead-2")
    assert rc == 0 and new is not None
    assert read_manifest(new / "manifest.json").production_approval == "lead-2"


def test_profile_drift_is_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_e99(monkeypatch)
    out, orig = _make(tmp_path, monkeypatch, "E99")
    m = read_manifest(orig / "manifest.json")
    assert m.profile is not None
    write_manifest(
        orig, m.model_copy(update={"profile": m.profile.model_copy(update={"sha256": "1" * 64})})
    )
    capsys.readouterr()
    rc, _ = _reproduce(out, orig)
    assert rc == 0  # drift is information
    assert "profile.sha256:" in capsys.readouterr().out
