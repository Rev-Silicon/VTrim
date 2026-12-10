"""Environment block, manifest round trip and doctor checks (ADR 0004 sections 5 and 7)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from _manifest_kw import NEW
from pydantic import ValidationError

from vtrim.cli import main
from vtrim.core.interfaces import CONTRACT_VERSION
from vtrim.core.results import ConfigSetting, RunManifest
from vtrim.execution import environment as envmod
from vtrim.execution.artifacts import read_manifest, write_manifest
from vtrim.execution.config import resolve_config
from vtrim.execution.environment import capture_environment, parse_ngspice_version
from vtrim.execution.loading import validate

TS = "2000-01-01T00:00:00+00:00"

EXPECTED_KEYS = {
    "os", "machine", "cpu_model", "cpu_isa_flags", "python", "python_implementation", "numpy",
    "scipy", "pydantic", "vtrim", "contract_version", "uv_lock_sha256", "blas_lapack",
    "openblas_num_threads", "omp_num_threads", "openblas_coretype", "numpy_simd", "ngspice",
    "machine_label",
}  # fmt: skip


def test_environment_keys_and_values() -> None:
    env = capture_environment(
        None,
        "bench",
        env={"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "2", "OPENBLAS_CORETYPE": "Haswell"},
    )
    d = env.model_dump()
    assert set(d) == EXPECTED_KEYS
    assert d["contract_version"] == CONTRACT_VERSION
    assert d["ngspice"] is None and d["machine_label"] == "bench"
    assert (d["openblas_num_threads"], d["omp_num_threads"], d["openblas_coretype"]) == (
        "1", "2", "Haswell",
    )  # fmt: skip
    assert len(d["python"].split(".")) == 3  # full version
    assert d["uv_lock_sha256"] is None or len(d["uv_lock_sha256"]) == 64


def test_no_hostname_in_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    import platform

    monkeypatch.setattr(platform, "node", lambda: "SECRET-HOST")
    assert "SECRET-HOST" not in capture_environment().model_dump_json()


def test_uv_lock_hash_is_line_ending_invariant(tmp_path: Path) -> None:
    (tmp_path / "uv.lock").write_bytes(b"a\r\nb\r\n")
    h1 = envmod.uv_lock_sha256(tmp_path)
    (tmp_path / "uv.lock").write_bytes(b"a\nb\n")
    assert h1 == envmod.uv_lock_sha256(tmp_path) and h1 is not None
    assert envmod.uv_lock_sha256(tmp_path / "nowhere") is None


def test_parse_ngspice_version() -> None:
    assert parse_ngspice_version("** ngspice-45.2 : Circuit level simulation program") == "45.2"
    assert parse_ngspice_version("ngspice-44 : x") == "44"
    assert parse_ngspice_version("garbage") is None


def test_ngspice_version_uses_given_path(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def fake_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "** ngspice-45.2 : Circuit\n", "")

    monkeypatch.setattr(envmod.subprocess, "run", fake_run)
    assert envmod.ngspice_version("/opt/ng/ngspice") == "45.2"
    assert seen[0][0] == "/opt/ng/ngspice"
    assert envmod.ngspice_version(None) is None

    def boom(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        raise OSError("nope")

    monkeypatch.setattr(envmod.subprocess, "run", boom)
    assert envmod.ngspice_version("/x") is None


def test_manifest_round_trip_with_environment(tmp_path: Path) -> None:
    cfg = resolve_config({}, {}, home=tmp_path)
    m = RunManifest(
        **NEW,
        created_utc=TS,
        experiment_id="E01",
        run_id="E01-x",
        metrics={"k": float("inf")},
        environment=capture_environment(None, "lab"),
        config=cfg.as_settings(),
    )
    assert m.schema_version == "0.3.0"
    dumped = m.model_dump_json()
    assert RunManifest.model_validate_json(dumped) == m
    validate(json.loads(dumped), "run_manifest")
    path = write_manifest(tmp_path / "run", m)
    text = path.read_text(encoding="utf-8")

    def _no_constants(token: str) -> object:
        raise AssertionError(token)

    raw = json.loads(text, parse_constant=_no_constants)
    assert raw["environment"]["machine_label"] == "lab" and raw["metrics"]["k"] == "Infinity"
    assert raw["config"]["executor"] == {"value": "serial", "source": "default"}
    validate(raw, "run_manifest")
    assert read_manifest(path) == m


def test_manifest_without_environment_still_valid() -> None:
    m = RunManifest(**NEW, created_utc=TS, experiment_id="E01", run_id="E01-x")
    raw = json.loads(m.model_dump_json())
    assert raw["environment"] is None and raw["config"] is None
    validate(raw, "run_manifest")


def test_manifest_rejects_unknown_environment_and_config_fields() -> None:
    env = capture_environment().model_dump()
    with pytest.raises(ValidationError):
        RunManifest(
            **NEW,
            created_utc=TS,
            experiment_id="E",
            run_id="r",
            environment={**env, "hostname": "h"},
        )  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        ConfigSetting(value="x", source="somewhere")  # type: ignore[arg-type]
    bad = json.loads(
        RunManifest(**NEW, created_utc=TS, experiment_id="E", run_id="r").model_dump_json()
    )
    bad["environment"] = {**env, "hostname": "h"}
    with pytest.raises(Exception, match="hostname"):
        validate(bad, "run_manifest")


# --------------------------------------------------------------------------- doctor
def _fake_env_factory(version: str | None):  # type: ignore[no-untyped-def]
    def fake(ngspice_path: object = None, machine_label: object = None):  # type: ignore[no-untyped-def]
        return capture_environment(None, None).model_copy(update={"ngspice": version})

    return fake


def test_doctor_prints_environment_and_config(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--max-workers", "3", "doctor"]) == 0
    out = capsys.readouterr().out
    assert "environment:" in out and "contract_version:" in out
    assert "max_workers: 3 [cli]" in out and "executor: serial [default]" in out
    assert "[ok] python >= 3.12" in out and "[ok] schemas/" in out and "[ok] netlists/" in out


def test_doctor_bad_config_fails(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--max-workers", "0", "doctor"]) == 1
    assert "[FAIL] config" in capsys.readouterr().out


def test_doctor_failed_checks_give_nonzero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("vtrim.cli.python_ok", lambda: False)
    assert main(["doctor"]) == 1
    assert "[FAIL] python" in capsys.readouterr().out
    monkeypatch.undo()
    monkeypatch.setattr("vtrim.cli.REPO_ROOT", Path("Z:/definitely/not/here"))
    assert main(["doctor"]) == 1
    assert "[MISSING] schemas/" in capsys.readouterr().out


def test_doctor_missing_module_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real = __import__("importlib.util", fromlist=["find_spec"]).find_spec
    monkeypatch.setattr(
        "vtrim.cli.importlib.util.find_spec", lambda n: None if n == "scipy" else real(n)
    )
    assert main(["doctor"]) == 1
    assert "[MISSING] scipy" in capsys.readouterr().out


def test_doctor_ngspice_version_mismatch_is_a_warning(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("vtrim.execution.config.shutil.which", lambda _: "/usr/bin/ngspice")
    monkeypatch.setattr("vtrim.cli._reference_ngspice", lambda *a, **k: "45.2")
    monkeypatch.setattr("vtrim.cli.capture_environment", _fake_env_factory("44.1"))
    assert main(["doctor", "--require-ngspice"]) == 0  # warning, never a failure
    out = capsys.readouterr().out
    assert "[WARNING] ngspice 44.1 differs from the reference 45.2" in out
    monkeypatch.setattr("vtrim.cli.capture_environment", _fake_env_factory("45.2"))
    assert main(["doctor"]) == 0
    assert "matches reference 45.2" in capsys.readouterr().out


def test_reference_ngspice_read_from_snapshot_manifest() -> None:
    from vtrim.cli import _reference_ngspice

    assert _reference_ngspice() == "45.2"
    assert _reference_ngspice(Path("nonexistent.json")) is None


def test_run_records_git_dirty_and_no_unused_setting_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run records git_dirty and no unused-setting warnings.

    The run itself only proves the "unavailable" outcome (exit 3): an empty-file ngspice cannot run,
    so the experiment reports unavailable. Nothing here is specific to E04.
    """
    monkeypatch.setattr("vtrim.cli._git_dirty", lambda: True)
    exe = tmp_path / "ngspice"
    exe.write_text("", encoding="utf-8")
    monkeypatch.setattr("vtrim.cli.capture_environment", _fake_env_factory(None))
    rc = main(
        ["--results-dir", str(tmp_path / "out"), "--ngspice", str(exe),
         "--ngspice-timeout-s", "5", "run", "E04", "--purpose", "development", "--profile", "test"]
    )  # fmt: skip
    assert rc == 3
    (path,) = (tmp_path / "out").glob("*/manifest.json")
    m = read_manifest(path)
    assert m.git_dirty is True and m.schema_version == "0.3.0"
    assert not any("not yet used" in w for w in m.warnings)
    validate(json.loads(path.read_text(encoding="utf-8")), "run_manifest")
    assert (
        main(
            [
                "--results-dir",
                str(tmp_path / "out2"),
                "--ngspice",
                str(exe),
                "run",
                "E04",
                "--purpose",
                "development",
                "--profile",
                "test",
            ]
        )
        == 3
    )
    (p2,) = (tmp_path / "out2").glob("*/manifest.json")
    assert not any("not yet used" in w for w in read_manifest(p2).warnings)


def test_doctor_unknown_reference_gives_no_warning(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    from vtrim.cli import _reference_ngspice

    f = tmp_path / "m.json"
    f.write_text('{"environment": {"ngspice": "unknown"}}', encoding="utf-8")
    assert _reference_ngspice(f) is None
    f.write_text('{"environment": {"ngspice": null}}', encoding="utf-8")
    assert _reference_ngspice(f) is None


def test_schema_rejects_unknown_config_key() -> None:
    m = json.loads(
        RunManifest(**NEW, created_utc=TS, experiment_id="E", run_id="r").model_dump_json()
    )
    m["config"] = {"hostname": {"value": "h", "source": "cli"}}
    with pytest.raises(Exception, match="hostname"):
        validate(m, "run_manifest")
