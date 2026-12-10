"""RunManifest 0.3.0: run_purpose and profile (required for new runs, legacy 0.2.0 readable)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from _manifest_kw import NEW
from pydantic import ValidationError

from vtrim.cli import main
from vtrim.core.config import ConfigError
from vtrim.core.interfaces import RunPurpose
from vtrim.core.results import RunManifest, RunProfile, RunStatus, migrate_manifest
from vtrim.execution.artifacts import read_manifest, write_manifest
from vtrim.execution.executor import TargetOutput
from vtrim.execution.loading import validate
from vtrim.experiments.registry import EXPERIMENTS, ExperimentSpec

TS = "2000-01-01T00:00:00+00:00"
M = __name__  # target defined below: importable under pytest and python -m pytest


def typed(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    return TargetOutput({"v": float(seed)}, {}, (), {})


PROFILE = RunProfile(name="p1", sha256="a" * 64)


def _legacy() -> dict[str, Any]:
    doc = json.loads(
        RunManifest(**NEW, created_utc=TS, experiment_id="E1", run_id="r").model_dump_json()
    )
    for k in ("run_purpose", "profile", "production_approval"):
        del doc[k]
    return {**doc, "schema_version": "0.2.0"}


def _run(tmp_path: Path, *argv: str) -> int:
    return main(["--results-dir", str(tmp_path / "out"), "run", "E99", *argv])


@pytest.fixture(autouse=True)
def _e99(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(EXPERIMENTS, "E99", ExperimentSpec("E99", "t", "e", "X", f"{M}:typed"))


def test_new_manifest_requires_purpose_and_profile() -> None:
    with pytest.raises(ValidationError, match="required"):
        RunManifest(created_utc=TS, experiment_id="E1", run_id="r")
    with pytest.raises(ValidationError, match="required"):
        RunManifest(created_utc=TS, experiment_id="E1", run_id="r", run_purpose=RunPurpose.DEMO)
    with pytest.raises(ValidationError):
        RunManifest(
            **{**NEW, "run_purpose": "nonsense"}, created_utc=TS, experiment_id="E", run_id="r"
        )
    with pytest.raises(ValidationError):
        RunProfile(name="has space", sha256="a" * 64)
    with pytest.raises(ValidationError):
        RunProfile(name="ok", sha256="xyz")


def test_production_manifest_needs_approval_and_others_forbid_it() -> None:
    base: dict[str, Any] = {
        "created_utc": TS,
        "experiment_id": "E1",
        "run_id": "r",
        "profile": PROFILE,
    }
    with pytest.raises(ValidationError, match="production_approval"):
        RunManifest(**base, run_purpose=RunPurpose.PRODUCTION)
    with pytest.raises(ValidationError, match="production_approval"):
        RunManifest(**base, run_purpose=RunPurpose.PRODUCTION, production_approval="  ")
    with pytest.raises(ValidationError, match="only valid"):
        RunManifest(**base, run_purpose=RunPurpose.DEMO, production_approval="x")
    ok = RunManifest(
        **base, run_purpose=RunPurpose.PRODUCTION, production_approval="lead 2026-12-20"
    )
    validate(json.loads(ok.model_dump_json()), "run_manifest")


def test_legacy_manifest_still_reads_and_validates(tmp_path: Path) -> None:
    doc = _legacy()
    validate(doc, "run_manifest")
    m = RunManifest.model_validate(doc)
    assert m.schema_version == "0.2.0" and m.run_purpose is None and m.profile is None
    d = tmp_path / "old"
    d.mkdir()
    (d / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
    assert read_manifest(d / "manifest.json").run_purpose is None  # unknown, never guessed
    with pytest.raises(ValidationError):  # a legacy version cannot carry the new fields
        RunManifest.model_validate({**doc, "run_purpose": "demo"})
    with pytest.raises(ValidationError, match="unsupported"):
        RunManifest.model_validate({**doc, "schema_version": "0.9.9"})


def test_migrate_is_explicit_and_refuses_production() -> None:
    doc = _legacy()
    new = migrate_manifest(doc, run_purpose=RunPurpose.PRELIMINARY, profile=PROFILE)
    validate(new, "run_manifest")
    m = RunManifest.model_validate(new)
    assert m.schema_version == "0.3.0" and m.run_purpose is RunPurpose.PRELIMINARY
    assert doc["schema_version"] == "0.2.0"  # input untouched
    with pytest.raises(ValueError, match="production"):
        migrate_manifest(doc, run_purpose=RunPurpose.PRODUCTION, profile=PROFILE)
    with pytest.raises(ValueError, match="not a legacy"):
        migrate_manifest(new, run_purpose=RunPurpose.DEMO, profile=PROFILE)


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d.pop("run_purpose"),
        lambda d: d.pop("profile"),
        lambda d: d.update(run_purpose="nonsense"),
        lambda d: d.update(profile={"name": "x"}),
        lambda d: d.update(run_purpose="production"),  # no approval
        lambda d: d.update(production_approval="ref"),  # approval without production
    ],
)
def test_schema_rejects_bad_new_manifests(edit: Any) -> None:
    doc = json.loads(
        RunManifest(**NEW, created_utc=TS, experiment_id="E1", run_id="r").model_dump_json()
    )
    validate(doc, "run_manifest")
    edit(doc)
    with pytest.raises(ConfigError):
        validate(doc, "run_manifest")


def test_schema_rejects_legacy_with_new_fields() -> None:
    with pytest.raises(ConfigError):
        validate({**_legacy(), "run_purpose": "demo"}, "run_manifest")


def test_cli_requires_purpose_and_profile(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as e1:
        _run(tmp_path, "--profile", "p")
    with pytest.raises(SystemExit) as e2:
        _run(tmp_path, "--purpose", "demo")
    assert e1.value.code == 2 and e2.value.code == 2
    assert not (tmp_path / "out").exists()


def test_cli_records_purpose_and_profile(tmp_path: Path) -> None:
    assert _run(tmp_path, "--purpose", "preliminary", "--profile", "smoke-1") == 0
    (path,) = (tmp_path / "out").glob("*/manifest.json")
    m = read_manifest(path)
    assert m.run_purpose is RunPurpose.PRELIMINARY and m.schema_version == "0.3.0"
    assert m.profile is not None and m.profile.name == "smoke-1" and len(m.profile.sha256) == 64
    assert m.production_approval is None
    validate(json.loads(path.read_text(encoding="utf-8")), "run_manifest")


def test_profile_hash_tracks_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = ExperimentSpec("E99", "t", "e", "X", f"{M}:typed", sweepable={"a": "1"})
    monkeypatch.setitem(EXPERIMENTS, "E99", spec)
    for tag, extra in (("x", ["--set", "a=1"]), ("y", ["--set", "a=2"]), ("z", ["--set", "a=1"])):
        argv = ["--results-dir", str(tmp_path / tag), "run", "E99", "--purpose", "demo"]
        main([*argv, "--profile", "p", *extra])
    hashes = [read_manifest(next((tmp_path / t).glob("*/manifest.json"))).profile for t in "xyz"]
    assert all(h is not None for h in hashes)
    h = [h.sha256 for h in hashes if h is not None]
    assert h[0] == h[2] and h[0] != h[1]


def test_production_refused_without_approval(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(tmp_path, "--purpose", "production", "--profile", "p") == 2
    assert "--production-approval" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()  # nothing was run or written
    assert (
        _run(tmp_path, "--purpose", "production", "--profile", "p", "--production-approval", " ")
        == 2
    )
    assert not (tmp_path / "out").exists()


def test_production_with_approval_is_recorded(tmp_path: Path) -> None:
    ref = "lead go-ahead, PR comment 2026-12-20"
    assert (
        _run(tmp_path, "--purpose", "production", "--profile", "p", "--production-approval", ref)
        == 0
    )
    (path,) = (tmp_path / "out").glob("*/manifest.json")
    m = read_manifest(path)
    assert m.run_purpose is RunPurpose.PRODUCTION and m.production_approval == ref
    assert m.status is RunStatus.PASSED


def test_approval_flag_refused_for_other_purposes(tmp_path: Path) -> None:
    assert _run(tmp_path, "--purpose", "demo", "--profile", "p", "--production-approval", "x") == 2


def test_bad_profile_name_refused(tmp_path: Path) -> None:
    assert _run(tmp_path, "--purpose", "demo", "--profile", "bad name") == 2
    assert not (tmp_path / "out").exists()


def test_write_then_read_round_trip(tmp_path: Path) -> None:
    m = RunManifest(**NEW, created_utc=TS, experiment_id="E1", run_id="r")
    assert read_manifest(write_manifest(tmp_path, m)) == m


def test_legacy_manifest_round_trips_through_write(tmp_path: Path) -> None:
    doc = _legacy()
    src = tmp_path / "old"
    src.mkdir()
    (src / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
    m = read_manifest(src / "manifest.json")
    dst = tmp_path / "copy"
    out = write_manifest(dst, m)
    back = json.loads(out.read_text(encoding="utf-8"))
    assert not {"run_purpose", "profile", "production_approval"} & set(back)
    validate(back, "run_manifest")
    assert back == json.loads(json.dumps(doc))  # same fields as the input
    assert json.loads(m.model_dump_json()) == back
