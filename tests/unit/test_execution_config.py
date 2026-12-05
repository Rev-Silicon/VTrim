"""ADR 0004 section 2: precedence CLI > env > machine TOML > default, with sources."""

from __future__ import annotations

from pathlib import Path

import pytest

from vtrim.execution.config import (
    ExecutionConfigError,
    default_config_path,
    redact_path,
    resolve_config,
)


@pytest.fixture(autouse=True)
def _no_ngspice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("vtrim.execution.config.shutil.which", lambda _: None)


def _toml(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "machine.toml"
    p.write_text(text, encoding="utf-8")
    return p


def test_defaults(tmp_path: Path) -> None:
    c = resolve_config({}, {}, repo_root=tmp_path / "repo", home=tmp_path / "home", windows=False)
    assert c.results_dir.value == tmp_path / "repo" / "results"
    assert c.ngspice.value is None
    assert (c.ngspice_timeout_s.value, c.executor.value, c.max_workers.value) == (60, "serial", 1)
    assert c.machine_label.value is None
    assert c.config_path.value == tmp_path / "home" / ".config" / "vtrim" / "machine.toml"
    assert {s.source for s in c.as_settings().values()} == {"default"}
    assert not c.config_file_found


def test_precedence_cli_env_file_default(tmp_path: Path) -> None:
    f = _toml(tmp_path, 'ngspice_timeout_s = 30\nmax_workers = 4\nmachine_label = "lab"\n')
    env = {"VTRIM_CONFIG": str(f), "VTRIM_MAX_WORKERS": "8", "VTRIM_NGSPICE_TIMEOUT_S": "20"}
    c = resolve_config({"ngspice_timeout_s": 10}, env, home=tmp_path)
    assert (c.ngspice_timeout_s.value, c.ngspice_timeout_s.source) == (10, "cli")
    assert (c.max_workers.value, c.max_workers.source) == (8, "env")
    assert (c.machine_label.value, c.machine_label.source) == ("lab", "file")
    assert (c.executor.value, c.executor.source) == ("serial", "default")
    assert c.config_path.source == "env" and c.config_file_found
    s = c.as_settings()
    assert s["max_workers"].source == "env" and s["max_workers"].value == 8


def test_config_path_from_cli_beats_env(tmp_path: Path) -> None:
    a = _toml(tmp_path, "max_workers = 2\n")
    b = tmp_path / "b.toml"
    b.write_text("max_workers = 3\n", encoding="utf-8")
    c = resolve_config({"config_path": str(b)}, {"VTRIM_CONFIG": str(a)}, home=tmp_path)
    assert c.max_workers.value == 3 and c.config_path.source == "cli"


def test_explicit_missing_machine_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ExecutionConfigError, match="does not exist"):
        resolve_config({}, {"VTRIM_CONFIG": str(tmp_path / "nope.toml")}, home=tmp_path)


def test_default_machine_file_locations(tmp_path: Path) -> None:
    assert default_config_path({}, tmp_path, windows=False) == (
        tmp_path / ".config" / "vtrim" / "machine.toml"
    )
    ap = tmp_path / "AppData" / "Roaming"
    assert default_config_path({"APPDATA": str(ap)}, tmp_path, windows=True) == (
        ap / "vtrim" / "machine.toml"
    )


def test_default_machine_file_is_read(tmp_path: Path) -> None:
    f = tmp_path / ".config" / "vtrim" / "machine.toml"
    f.parent.mkdir(parents=True)
    f.write_text("max_workers = 5\n", encoding="utf-8")
    c = resolve_config({}, {}, home=tmp_path, windows=False)
    assert (c.max_workers.value, c.max_workers.source) == (5, "file")
    assert c.config_path.source == "default" and c.config_file_found


@pytest.mark.parametrize(
    ("text", "match"),
    [
        ("bogus = 1\n", "unknown keys"),
        ("config_path = 'x'\n", "unknown keys"),
        ("ngspice_timeout_s = 0\n", "must be >= 1"),
        ("ngspice_timeout_s = -3\n", "must be >= 1"),
        ("max_workers = 0\n", "must be >= 1"),
        ("max_workers = true\n", "expected an integer"),
        ("max_workers = 1.5\n", "expected an integer"),
        ('executor = "process"\n', "not in"),
        ("executor = 3\n", "non-empty string"),
        ("max_workers = \n", "invalid TOML"),
    ],
)
def test_toml_errors(tmp_path: Path, text: str, match: str) -> None:
    f = _toml(tmp_path, text)
    with pytest.raises(ExecutionConfigError, match=match):
        resolve_config({}, {"VTRIM_CONFIG": str(f)}, home=tmp_path)


@pytest.mark.parametrize(
    ("env", "match"),
    [
        ({"VTRIM_NGSPICE_TIMEOUT_S": "abc"}, "expected an integer"),
        ({"VTRIM_NGSPICE_TIMEOUT_S": "0"}, "must be >= 1"),
        ({"VTRIM_MAX_WORKERS": "-2"}, "must be >= 1"),
        ({"VTRIM_EXECUTOR": "slurm"}, "not in"),
    ],
)
def test_env_and_cli_invalid_values(env: dict[str, str], match: str, tmp_path: Path) -> None:
    with pytest.raises(ExecutionConfigError, match=match):
        resolve_config({}, env, home=tmp_path)
    with pytest.raises(ExecutionConfigError, match="unknown CLI settings"):
        resolve_config({"hostname": "x"}, {}, home=tmp_path)


def test_ngspice_resolved_to_absolute_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    exe = tmp_path / "bin" / "ngspice"
    exe.parent.mkdir()
    exe.write_text("", encoding="utf-8")
    monkeypatch.setattr("vtrim.execution.config.shutil.which", lambda name: str(exe))
    c = resolve_config({}, {"VTRIM_NGSPICE": "ng"}, home=tmp_path)
    assert c.ngspice.value == exe.resolve() and c.ngspice.source == "env"
    d = resolve_config({}, {}, home=tmp_path)
    assert d.ngspice.value == exe.resolve() and d.ngspice.source == "default"
    c2 = resolve_config({"ngspice": str(exe)}, {}, home=tmp_path)
    assert c2.ngspice.source == "cli"
    for cli, env in (
        ({"ngspice": str(tmp_path / "gone")}, {}),
        ({}, {"VTRIM_NGSPICE": str(tmp_path / "gone")}),
    ):
        with pytest.raises(ExecutionConfigError, match="ngspice .* not found"):
            resolve_config(cli, env, home=tmp_path)
    f = _toml(tmp_path, 'ngspice = "' + (tmp_path / "gone").as_posix() + '"\n')
    with pytest.raises(ExecutionConfigError, match=r"ngspice \(file\)"):
        resolve_config({}, {"VTRIM_CONFIG": str(f)}, home=tmp_path)


def test_path_redaction(tmp_path: Path) -> None:
    repo, home = tmp_path / "repo", tmp_path / "alice"
    assert redact_path(repo / "results", repo, home) == "results"
    assert redact_path(home / "data" / "runs", repo, home) == "~/data/runs"
    assert redact_path(home, repo, home) == "~"
    other = tmp_path / "alice_elsewhere" / "alice" / "x"
    assert "alice" not in redact_path(other, repo, home).split("/")
    c = resolve_config(
        {"results_dir": str(home / "out")}, {}, repo_root=repo, home=home, windows=False
    )
    s = c.as_settings()
    assert s["results_dir"].value == "~/out"
    assert s["config_path"].value == "~/.config/vtrim/machine.toml"
    assert "alice" not in repr(s)


def test_no_hostname_setting() -> None:
    from vtrim.execution.config import ENV_VARS

    assert not any("HOST" in v for v in ENV_VARS.values())


def test_machine_file_unreadable_or_not_utf8(tmp_path: Path) -> None:
    f = tmp_path / "bad.toml"
    f.write_bytes(bytes([0xFF, 0xFE, 0x00]) + b"bad")
    with pytest.raises(ExecutionConfigError, match="bad.toml"):
        resolve_config({}, {"VTRIM_CONFIG": str(f)}, home=tmp_path)
    from vtrim.execution.config import load_machine_file

    with pytest.raises(ExecutionConfigError, match="unreadable"):
        load_machine_file(tmp_path)  # a directory: OSError


def test_redaction_case_insensitive_and_unc(tmp_path: Path) -> None:
    repo, home = Path("C:/Work/Repo"), Path("C:/Users/Alice")
    assert redact_path(Path("c:/work/repo/results"), repo, home, case_insensitive=True) == (
        "results"
    )
    assert redact_path(Path("c:/users/ALICE/x"), repo, home, case_insensitive=True) == "~/x"
    assert redact_path(Path("D:/data/alice/x"), repo, home, case_insensitive=True) == (
        "D:/data/<user>/x"
    )
    out = redact_path(Path("//labhost/share/alice/x"), repo, home, case_insensitive=True)
    assert out == "//<host>/share/alice/x" and "labhost" not in out
