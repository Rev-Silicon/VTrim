"""BSIM-CMG via OpenVAF/OSDI plumbing check. F0 only; skipped without the .osdi."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "tcad" / "compact" / "run_plumbing_check.py"
_DEFAULT = ROOT / "tcad" / "compact" / "build" / "bsimcmg.osdi"
OSDI = Path(os.environ.get("VTRIM_BSIMCMG_OSDI", _DEFAULT))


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
    assert proc.returncode == 0
    for run in res["runs"]:
        assert run["status"] == "passed" and not run["has_nan"]
        if run["tag"].startswith("n"):
            assert run["id_sign_at_vg_end"] == 1 and run["vth_gmmax_V"] > 0
        else:
            assert run["id_sign_at_vg_end"] == -1 and run["vth_gmmax_V"] < 0
