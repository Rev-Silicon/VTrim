"""Doctor functional probes with fake subprocess results (no devsim, gmsh or ngspice needed)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from vtrim.circuit.ngspice import NgspiceRun, SimulatorRuntime
from vtrim.cli import main
from vtrim.core.interfaces import SimStatus
from vtrim.execution import probes
from vtrim.execution.probes import ProbeResult, probe_devsim, probe_gmsh, probe_ngspice


def _PRESENT(_name: str) -> object:  # noqa: N802
    return object()


def _ABSENT(_name: str) -> None:  # noqa: N802
    return None


def _fake(stdout: str = "", stderr: str = "", rc: int = 0) -> Any:
    def run(*_a: Any, **_k: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess([], rc, stdout, stderr)

    return run


def _marked(**data: Any) -> str:
    return "noise from solver\n" + probes._MARK + json.dumps(data) + "\n"


def test_not_installed_is_unavailable_and_never_spawns() -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("must not run")

    r = probe_devsim(runner=boom, find_spec=_ABSENT)
    assert (r.status, r.detail) == ("unavailable", "not installed")
    assert probe_gmsh(runner=boom, find_spec=_ABSENT).status == "unavailable"


def test_devsim_ok_reports_error_against_analytic() -> None:
    out = _marked(version="2.12.0", c_sim=3.4515e-13, c_analytic=3.4515e-13)
    r = probe_devsim(runner=_fake(out), find_spec=_PRESENT)
    assert r.status == "ok" and "2.12.0" in r.detail and "analytic" in r.detail


def test_devsim_wrong_answer_is_broken() -> None:
    out = _marked(version="2.12.0", c_sim=1.0e-13, c_analytic=3.4515e-13)
    assert probe_devsim(runner=_fake(out), find_spec=_PRESENT).status == "broken"


def test_devsim_import_runtime_error_is_broken_with_reason() -> None:
    err = "Traceback...\nRuntimeError: cannot load BLAS/LAPACK\n"
    r = probe_devsim(runner=_fake("", err, rc=1), find_spec=_PRESENT)
    assert r.status == "broken" and "RuntimeError: cannot load BLAS/LAPACK" in r.detail


def test_timeout_and_oserror_are_broken() -> None:
    def slow(*_a: Any, **_k: Any) -> Any:
        raise subprocess.TimeoutExpired("x", 1)

    def nope(*_a: Any, **_k: Any) -> Any:
        raise OSError("denied")

    assert "timed out" in probe_gmsh(runner=slow, find_spec=_PRESENT).detail
    assert "denied" in probe_gmsh(runner=nope, find_spec=_PRESENT).detail


def test_missing_marker_and_bad_json_are_broken() -> None:
    assert probe_gmsh(runner=_fake("hello"), find_spec=_PRESENT).status == "broken"
    bad = probes._MARK + "{not json\n"
    assert probe_gmsh(runner=_fake(bad), find_spec=_PRESENT).status == "broken"


def test_gmsh_ok_and_degenerate_mesh() -> None:
    ok = probe_gmsh(runner=_fake(_marked(version="4.15.2", nodes=9)), find_spec=_PRESENT)
    assert ok.status == "ok" and "9 nodes" in ok.detail
    empty = probe_gmsh(runner=_fake(_marked(version="4.15.2", nodes=0)), find_spec=_PRESENT)
    assert empty.status == "broken"


def _deck_runner(status: SimStatus, stdout: str = "", v: float | None = 1.0, **logs: str) -> Any:
    def run(_deck: str, _d: Path, _rt: SimulatorRuntime) -> NgspiceRun:
        vec = {"v(1)": np.array([v])} if v is not None else {}
        return NgspiceRun(status, vec, "v(1)", {"stdout": stdout, **logs})

    return run


def test_ngspice_not_configured_is_unavailable() -> None:
    assert probe_ngspice(None).status == "unavailable"


def test_ngspice_with_osdi() -> None:
    stdout = 'Error opening osdi lib "/x.osdi": No such file or directory!\n'
    r = probe_ngspice(Path("ng"), deck_runner=_deck_runner(SimStatus.OK, stdout))
    assert r.status == "ok" and "pre_osdi command present" in r.detail


def test_ngspice_without_osdi() -> None:
    stdout = "pre_osdi: no such command available in ngspice\n"
    r = probe_ngspice(Path("ng"), deck_runner=_deck_runner(SimStatus.OK, stdout))
    assert r.status == "ok" and "OSDI NOT available" in r.detail


def test_ngspice_failures() -> None:
    failed = _deck_runner(SimStatus.FAILED, error="rawfile not written")
    assert probe_ngspice(Path("ng"), deck_runner=failed).status == "broken"
    gone = _deck_runner(SimStatus.UNAVAILABLE, error="no such file")
    assert probe_ngspice(Path("ng"), deck_runner=gone).status == "unavailable"
    wrong = _deck_runner(SimStatus.OK, v=0.5)
    assert probe_ngspice(Path("ng"), deck_runner=wrong).status == "broken"


def test_doctor_functional_flag_prints_probes_and_exit_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    results = [
        ProbeResult("devsim", "unavailable", "not installed"),
        ProbeResult("gmsh", "ok", "gmsh 4.15.2, 2D mesh with 9 nodes"),
        ProbeResult("ngspice", "unavailable", "not configured"),
    ]
    monkeypatch.setattr("vtrim.cli.run_probes", lambda _ng: results)
    assert main(["doctor"]) == 0
    assert "functional" not in capsys.readouterr().out
    assert main(["doctor", "--functional"]) == 0
    out = capsys.readouterr().out
    assert "[unavailable] devsim functional: not installed" in out
    assert "[ok] gmsh functional" in out
    results[0] = ProbeResult("devsim", "broken", "RuntimeError: no BLAS")
    assert main(["doctor", "--functional"]) == 1
    assert "[broken] devsim functional: RuntimeError: no BLAS" in capsys.readouterr().out
