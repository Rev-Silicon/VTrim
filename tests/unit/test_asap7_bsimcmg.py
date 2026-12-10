"""ASAP7 v107 cards on BSIM-CMG 111.0.0 OSDI (Q-CIR-03). F1 predictive-PDK card only.

Synthetic-text tests always run. The real test skips cleanly unless ngspice, the compiled
bsimcmg.osdi and the fetched ASAP7 cards (tcad/compact/fetch_asap7_cards.sh) are present.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import tempfile
from pathlib import Path
from types import ModuleType

import pytest

from vtrim.circuit.ngspice import SimulatorRuntime

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "tcad" / "compact" / "run_asap7_check.py"
OSDI = Path(
    os.environ.get("VTRIM_BSIMCMG_OSDI", ROOT / "tcad" / "compact" / "build" / "bsimcmg.osdi")
)
CARDS = Path(os.environ.get("VTRIM_ASAP7_CARDS", ROOT / "tcad" / "compact" / "build" / "asap7"))
TT = CARDS / "7nm_TT_160803.pm"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("run_asap7_check", RUNNER)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rac = _load()

SYNTH = """* synthetic stand-in, not an ASAP7 card
.model nmos_x nmos level = 72
+version = 107  bulkmod = 1
.model PMOS_y pmos level=72
+l = 2.1e-008
"""


def test_transform_changes_only_model_headers() -> None:
    out, names = rac.to_osdi_card(SYNTH)
    assert names == ["nmos_x", "pmos_y"]
    assert ".model nmos_x bsimcmg_va type=1" in out
    assert ".model PMOS_y bsimcmg_va type=-1" in out
    body_in = [ln for ln in SYNTH.splitlines() if ln.startswith("+")]
    assert [ln for ln in out.splitlines() if ln.startswith("+")] == body_in


def test_whole_file_differs_only_in_model_headers() -> None:
    out, _ = rac.to_osdi_card(SYNTH)
    a, b = SYNTH.splitlines(), out.splitlines()
    assert len(a) == len(b)
    for x, y in zip(a, b, strict=True):
        if x != y:
            assert x.lower().startswith(".model") and y.startswith(".model")
            assert x.split()[1] == y.split()[1]


def test_transform_rejects_unexpected_card() -> None:
    with pytest.raises(ValueError):
        rac.to_osdi_card(".model m nmos level = 54\n")


def test_unrecognized_parameter_parsing() -> None:
    log = "x\nunrecognized parameter (version) - ignored\nunrecognized parameter (NSEG) - ignored\n"
    assert rac.unrecognized_params(log) == ["nseg", "version"]


def test_vth_constant_current_interpolation() -> None:
    import numpy as np

    vg = np.linspace(0.0, 0.7, 71)
    idr = 1e-12 * 10 ** (vg / 0.06)  # 60 mV/decade
    assert rac.vth_const_current(vg, idr, 1e-9) == pytest.approx(0.18, abs=2e-3)
    assert rac.vth_const_current(vg, idr, 1.0) is None  # never reached -> None, not a number


def test_missing_cards_report_failed_not_crash(tmp_path: Path) -> None:
    res = rac.run_all(SimulatorRuntime(None, 1.0), tmp_path / "x.osdi", tmp_path, tmp_path)
    assert all(v["status"] == "failed" for v in res["load"].values())
    assert "devices" not in res


@pytest.mark.needs_ngspice
def test_real_cards_load_and_inverter_is_monotone() -> None:
    exe = shutil.which("ngspice")
    if exe is None or not OSDI.is_file() or not TT.is_file():
        pytest.skip("needs ngspice, bsimcmg.osdi and fetched ASAP7 cards")
    runtime = SimulatorRuntime(Path(exe), 180.0)
    text, models = rac.to_osdi_card(TT.read_text(encoding="utf-8"))
    assert len(models) == 8
    with tempfile.TemporaryDirectory(prefix="asap7_test_") as tmp:
        base = Path(tmp)
        loads = rac.load_check(runtime, OSDI, text, models, base)
        for name, rec in loads.items():
            assert rec["status"] == "passed" and rec["finite"], (name, rec)
            # The documented 107 -> 111 caveat: exactly these four parameters are ignored.
            assert rec["unrecognized"] == ["capmod", "coremod", "nseg", "version"], name
        inv = rac.inverter_dc(runtime, OSDI, text, base, "rvt", 2)
    assert inv["status"] == "passed", inv
    assert inv["monotone_nonincreasing"]
    assert inv["vout_at_vin_0_V"] > 0.99 * rac.VDD
    assert inv["vout_at_vin_vdd_V"] < 0.01 * rac.VDD
