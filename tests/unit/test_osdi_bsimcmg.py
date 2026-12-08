"""BSIM-CMG via OpenVAF/OSDI plumbing check. F0 only.

Mock regression tests always run; the real-OSDI test needs a built bsimcmg.osdi.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from vtrim.circuit import ngspice
from vtrim.circuit.ngspice import SimulatorRuntime

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "tcad" / "compact" / "run_plumbing_check.py"
_DEFAULT = ROOT / "tcad" / "compact" / "build" / "bsimcmg.osdi"
OSDI = Path(os.environ.get("VTRIM_BSIMCMG_OSDI", _DEFAULT))


def _load_runner() -> ModuleType:
    spec = importlib.util.spec_from_file_location("run_plumbing_check", RUNNER)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rpc = _load_runner()
RUNTIME = SimulatorRuntime(Path("ngspice"), 5.0)


def _raw(vg: np.ndarray, cur: np.ndarray) -> str:
    rows = "".join(
        f"{i}\t{float(v)!r}\n\t{float(c)!r}\n" for i, (v, c) in enumerate(zip(vg, cur, strict=True))
    )
    return (
        f"No. Variables: 2\nNo. Points: {vg.size}\nVariables:\n"
        "\t0\tv(v-sweep)\tvoltage\n\t1\ti(vd)\tcurrent\nValues:\n" + rows
    )


def _curve(polarity: int) -> tuple[np.ndarray, np.ndarray]:
    vg = polarity * 0.01 * np.arange(81)
    idrain = 1e-6 * np.maximum(np.abs(vg) - 0.3, 0.0) * polarity  # signed drain current
    return vg, -idrain  # i(Vd) is minus the drain current


def _patch_run(
    monkeypatch: pytest.MonkeyPatch, raw: str | None = None, exc: BaseException | None = None
) -> None:
    def fake_run(cmd: list[str], cwd: Path, **_: Any) -> subprocess.CompletedProcess[bytes]:
        if exc is not None:
            raise exc
        if raw is not None:
            (Path(cwd) / "out.raw").write_text(raw)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(ngspice.subprocess, "run", fake_run)


def _osdi(tmp_path: Path) -> Path:
    p = tmp_path / "in put" / "x.osdi"  # space in path on purpose
    p.parent.mkdir()
    p.write_bytes(b"fake")
    return p


@pytest.mark.parametrize("pol", [1, -1])
def test_good_mock_data_passes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pol: int) -> None:
    _patch_run(monkeypatch, _raw(*_curve(pol)))
    res = rpc.run_one(RUNTIME, _osdi(tmp_path), tmp_path / "w orkdir", pol, 0.05)
    assert res["status"] == "passed", res["reason"]
    assert res["n_points"] == 81
    assert res["id_sign_at_vg_end"] == pol and res["vth_gmmax_V"] * pol > 0
    staged = list((tmp_path / "w orkdir").glob("*/bsimcmg.osdi"))
    assert len(staged) == 1 and staged[0].read_bytes() == b"fake"


def test_stale_output_is_not_accepted(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    work = tmp_path / "work"
    stale = work / "n_0.05"
    stale.mkdir(parents=True)
    raw = _raw(*_curve(1))
    (stale / "out.raw").write_text(raw)
    (stale / "keep.txt").write_text("existing user data")
    _patch_run(monkeypatch, raw=None)  # exit 0, writes nothing
    osdi = _osdi(tmp_path)
    for _ in range(2):
        res = rpc.run_one(RUNTIME, osdi, work, 1, 0.05)
        assert res["status"] == "failed" and res["n_points"] is None
    assert (stale / "out.raw").read_text() == raw
    assert (stale / "keep.txt").read_text() == "existing user data"
    assert len(list(work.glob("bsimcmg_n_0.05_*/deck.cir"))) == 2


def test_truncated_output_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vg, cur = _curve(1)
    _patch_run(monkeypatch, _raw(vg[:3], cur[:3]))
    assert rpc.run_one(RUNTIME, _osdi(tmp_path), tmp_path / "w", 1, 0.05)["status"] == "failed"


def test_nonfinite_fails_and_json_is_strict(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    vg, cur = _curve(1)
    cur[10] = float("nan")
    _patch_run(monkeypatch, _raw(vg, cur))
    res = rpc.run_one(RUNTIME, _osdi(tmp_path), tmp_path / "w", 1, 0.05)
    assert res["status"] == "failed" and res["vth_gmmax_V"] is None
    json.dumps(res, allow_nan=False)


def test_wrong_gate_vector_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vg, cur = _curve(-1)  # PMOS sweep where NMOS was expected
    _patch_run(monkeypatch, _raw(vg, cur))
    assert rpc.run_one(RUNTIME, _osdi(tmp_path), tmp_path / "w", 1, 0.05)["status"] == "failed"


@pytest.mark.parametrize(
    ("original", "replacement", "reason"),
    [
        ("v(v-sweep)", "v(other)", "expected rawfile axis"),
        ("i(vd)", "v(channel)", "expected rawfile axis"),
        ("\t1\ti(vd)\tcurrent", "1", "malformed rawfile variable declaration"),
    ],
)
def test_bad_rawfile_variables_fail(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    original: str,
    replacement: str,
    reason: str,
) -> None:
    _patch_run(monkeypatch, _raw(*_curve(1)).replace(original, replacement))
    res = rpc.run_one(RUNTIME, _osdi(tmp_path), tmp_path / "w", 1, 0.05)
    assert res["status"] == "failed" and res["n_points"] is None
    assert reason in str(res["reason"])
    json.dumps(res, allow_nan=False)


def test_duplicate_rawfile_variable_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vg, cur = _curve(1)
    rows = "".join(
        f"{i}\t{float(v)!r}\n\t{float(c)!r}\n\t{float(c)!r}\n"
        for i, (v, c) in enumerate(zip(vg, cur, strict=True))
    )
    raw = (
        f"No. Variables: 3\nNo. Points: {vg.size}\nVariables:\n"
        "\t0\tv(v-sweep)\tvoltage\n\t1\ti(vd)\tcurrent\n\t2\ti(VD)\tcurrent\nValues:\n" + rows
    )
    _patch_run(monkeypatch, raw)
    res = rpc.run_one(RUNTIME, _osdi(tmp_path), tmp_path / "w", 1, 0.05)
    assert res["status"] == "failed" and res["n_points"] is None
    assert "duplicate variable names" in str(res["reason"])


@pytest.mark.parametrize("pol", [1, -1])
@pytest.mark.parametrize("zero_endpoint", [True, False])
def test_invalid_endpoint_current_fails(pol: int, zero_endpoint: bool) -> None:
    vg, cur = _curve(pol)
    if zero_endpoint:
        cur[-1] = 0.0
    else:
        cur = -cur
    res = rpc.analyze("fixture", pol, vg, cur)
    assert res["status"] == "failed" and res["id_sign_at_vg_end"] is None
    assert "drain endpoint current" in str(res["reason"])


@pytest.mark.parametrize("pol", [1, -1])
def test_threshold_with_wrong_polarity_fails(pol: int) -> None:
    vg, _ = _curve(pol)
    # The endpoint current has the expected sign but the linear intercept does not.
    cur = -(vg + 0.1 * pol) * 1e-6
    res = rpc.analyze("fixture", pol, vg, cur)
    assert res["status"] == "failed" and res["vth_gmmax_V"] is None
    assert "Vth must be finite, nonzero and match" in str(res["reason"])


def test_zero_threshold_fails() -> None:
    vg, _ = _curve(1)
    cur = -np.ones_like(vg)
    cur[0] = 0.0
    res = rpc.analyze("fixture", 1, vg, cur)
    assert res["status"] == "failed" and res["vth_gmmax_V"] is None
    assert "Vth must be finite, nonzero and match" in str(res["reason"])


def test_missing_model_fails(tmp_path: Path) -> None:
    res = rpc.run_one(RUNTIME, tmp_path / "missing.osdi", tmp_path / "w", 1, 0.05)
    assert res["status"] == "failed" and res["n_points"] is None
    assert "cannot stage osdi" in str(res["reason"])


def test_file_as_work_directory_fails(tmp_path: Path) -> None:
    work = tmp_path / "w"
    work.write_text("existing user data")
    res = rpc.run_one(RUNTIME, _osdi(tmp_path), work, 1, 0.05)
    assert res["status"] == "failed" and res["n_points"] is None
    assert "cannot create run directory" in str(res["reason"])
    assert work.read_text() == "existing user data"


def test_zero_gm_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vg, _ = _curve(1)
    _patch_run(monkeypatch, _raw(vg, np.zeros(81)))
    assert rpc.run_one(RUNTIME, _osdi(tmp_path), tmp_path / "w", 1, 0.05)["status"] == "failed"


def test_launch_error_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_run(monkeypatch, exc=FileNotFoundError("no ngspice"))
    res = rpc.run_one(RUNTIME, _osdi(tmp_path), tmp_path / "w", 1, 0.05)
    assert res["status"] == "failed" and "unavailable" in str(res["reason"])


def test_timeout_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_run(monkeypatch, exc=subprocess.TimeoutExpired("ngspice", 1.0))
    res = rpc.run_one(RUNTIME, _osdi(tmp_path), tmp_path / "w", 1, 0.05)
    assert res["status"] == "failed" and "timeout" in str(res["reason"])


@pytest.mark.needs_osdi_bsimcmg
@pytest.mark.skipif(not OSDI.is_file(), reason="bsimcmg.osdi not built")
@pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice not on PATH")
def test_bsimcmg_default_params_signs(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-I", str(RUNNER), "--osdi", str(OSDI), "--workdir", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    res = json.loads(proc.stdout)
    assert res["is_fixture"] is True and res["fidelity"] == "F0"
    assert proc.returncode == 0 and len(res["runs"]) == 4
    rawfiles = sorted(tmp_path.glob("*/out.raw"))
    assert len(rawfiles) == 4
    for rawfile in rawfiles:
        variables = rawfile.read_text(encoding="utf-8").split("Variables:\n", 1)[1]
        rows = variables.split("Values:", 1)[0].splitlines()
        assert [row.split() for row in rows] == [
            ["0", "v(v-sweep)", "voltage"],
            ["1", "i(vd)", "current"],
        ]
    for run in res["runs"]:
        assert run["status"] == "passed" and run["n_points"] == 81
        if run["tag"].startswith("n"):
            assert run["id_sign_at_vg_end"] == 1 and run["vth_gmmax_V"] > 0
        else:
            assert run["id_sign_at_vg_end"] == -1 and run["vth_gmmax_V"] < 0
