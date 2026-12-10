"""3D wall pilot runner (tcad/devsim/wall3d_pilot.py): frozen-config guard, rules, mechanics.

Nothing here asserts a pilot result (those are in the committed reports). Coarse-mesh
mechanical checks only; tests needing DEVSIM skip cleanly when it is absent.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

DEV = Path(__file__).resolve().parents[2] / "tcad" / "devsim"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("wall3d_pilot_t", DEV / "wall3d_pilot.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_frozen_config_hash_matches_the_preregistration() -> None:
    pilot = _load()
    cfg, sha = pilot.load_config()
    assert sha == pilot.FROZEN_SHA256
    assert cfg["pass_rule"]["tolerances_not_loosened"] is True
    assert cfg["variants"]["B2"]["dV_trim_levels_V"] == [-0.5, -0.25, 0.25, 0.5]


def test_g3_rule_is_max_of_1mv_and_5_percent() -> None:
    pilot = _load()
    assert pilot.g3_pass(-0.0069, -0.0074) is True  # inside the 1 mV floor
    assert pilot.g3_pass(-0.0090, -0.0074) is False
    assert pilot.g3_pass(-1.04, -1.0) is True  # inside 5 %
    assert pilot.g3_pass(-1.06, -1.0) is False
    assert pilot.g3_pass(None, -1.0) is None  # missing is neither pass nor zero


def test_gci_reports_nonconverged_for_nonmonotone_or_missing() -> None:
    pilot = _load()
    assert pilot._gci([1.0, None, 1.2], 1.5)["status"] == "nonconverged"
    assert pilot._gci([1.0, 1.2, 1.1], 1.5)["status"] == "nonconverged"
    ok = pilot._gci([1.0, 1.1, 1.13], 1.5)
    assert ok["status"] == "asymptotic" and ok["order"] > 0


def test_unavailable_backend_is_a_status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pilot = _load()
    monkeypatch.setattr(pilot._probe(), "backend_status", lambda: {"devsim": {"available": False}})
    assert pilot.run_variant("v1", tmp_path)["status"] == "unavailable"


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_baseline_identity_and_sign_on_a_coarse_mesh(tmp_path: Path) -> None:
    pilot = _load()
    cfg, _ = pilot.load_config()
    dev = pilot.PilotDevice(cfg, "V1", 3.0, tmp_path)
    try:
        dev.goto(0.0)
        target = dev.psi_eff()
        ident = dev.find_vg(target, 0.0, 0.0, 0.0)
        assert ident["status"] == "converged" and abs(ident["dvth_V"]) <= 1e-6
        pos = dev.find_vg(target, 0.0, 1.0, 0.0)
        dev.goto(0.0)
        neg = dev.find_vg(target, 0.0, -1.0, 0.0)
        assert pos["dvth_V"] < 0 < neg["dvth_V"]  # +P toward the channel lowers Vth
        assert dev.alpha_g(0.0, 0.01) > 0
    finally:
        dev.close()
