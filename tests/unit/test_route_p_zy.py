"""Route P (HZO film in the z-y DEVSIM MOSFET): pure logic tests and small DEVSIM checks.

All parameters are fixtures. Criteria are frozen in tcad/devsim/route_p_config.json (committed
before the first run). Pure tests run everywhere; DEVSIM tests are `needs_devsim`; the study
group test is also `slow`.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType

import pytest

DEV = Path(__file__).resolve().parents[2] / "tcad" / "devsim"


@pytest.fixture(scope="module")
def rp() -> ModuleType:
    spec = importlib.util.spec_from_file_location("route_p_zy_t", DEV / "route_p_zy.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_config_is_frozen_fixture_with_acceptance() -> None:
    cfg = json.loads((DEV / "route_p_config.json").read_text())
    assert cfg["is_fixture"] is True and cfg["classification"] == "assumed"
    assert {f"A{i}" for i in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14)} <= {
        k.split("_")[0] for k in cfg["acceptance"]
    }
    assert cfg["tolerances"]["map_abs_V"] > 0


def test_gci_monotone_and_non_monotone(rp: ModuleType) -> None:
    # exact second-order sequence f = f0 + c h^2 with r = 1.5
    f0, c, r = -0.1, 0.004, 1.5
    f = [f0 + c * h**2 for h in (r, 1.0, 1 / r)]
    g = rp.gci(f[0], f[1], f[2], r, 1.25, (1.0, 2.0))
    assert g["status"] == "ok" and g["p"] == pytest.approx(2.0)
    assert g["gci_V"] == pytest.approx(1.25 * abs(f[1] - f[2]) / (r**2 - 1))
    nm = rp.gci(0.0, 1.0, 0.5, r, 1.25, (1.0, 2.0))
    assert nm["status"] == "non_monotone" and nm["p"] == 1.0


def test_map_is_null_unless_alpha_ok(rp: ModuleType) -> None:
    assert rp.map_dvth(10.0, 1.0, 1.0, "ALPHA_UNRESOLVED") is None
    assert rp.map_dvth(None, 1.0, 1.0, "OK") is None
    v = rp.map_dvth(10.0, 0.5, 1.0, "OK")
    assert v == pytest.approx(-10.0 * 1e-2 / 0.5)  # positive dP lowers Vth, sign_applied = +1


def test_window_grids_mirror_for_p(rp: ModuleType) -> None:
    cfg = rp.load_rp_config()
    c, g = rp.grid_stage2(cfg, 1, 0.3295)
    cp, gp = rp.grid_stage2(cfg, -1, -0.3295)
    assert cp == pytest.approx(-c) and len(g) == 27
    assert [-v for v in g] == pytest.approx(gp)
    assert math.isclose(g[13], c)


def test_tol_ok_null_inputs(rp: ModuleType) -> None:
    assert rp.tol_ok(None, 1.0, 1e-3, 0.05) is None
    assert rp.tol_ok(1e-3, 0.0, 1e-3, 0.05) is True
    assert rp.tol_ok(2e-3, 0.0, 1e-3, 0.05) is False


@pytest.mark.needs_devsim
def test_no_film_builder_reproduces_mosfet_zy(rp: ModuleType) -> None:
    zc, rc = rp.zy.load_config(), rp.load_rp_config()
    p = rp.make_params(zc, rc, 1, 1.5e-9)
    # devsim.solve solves every live device, so build and close one at a time
    ids = []
    for make in (lambda: rp.RoutePDevice(p, films=()), lambda: rp.zy.MosfetZY(p)):
        d = make()
        try:
            assert d.goto(0.5, 0.0) and d.goto(0.5, 0.05)
            ids.append(d.point()["id_A_per_m"])
        finally:
            d.close()
    assert ids[0] == pytest.approx(ids[1], rel=1e-6)


@pytest.mark.needs_devsim
def test_positive_dP_raises_n_current_and_zero_term_identity(rp: ModuleType) -> None:
    zc, rc = rp.zy.load_config(), rp.load_rp_config()
    p = rp.make_params(zc, rc, 1)
    ids = {}
    for key, dp, term in (("on0", 0.0, True), ("off0", 0.0, False), ("pos", 1e-2, True)):
        d = rp.RoutePDevice(p, dP_C_m2=dp, pol_term=term)
        try:
            assert d.goto(0.3, 0.0) and d.goto(0.3, 0.05)
            ids[key] = d.point()["id_A_per_m"]
        finally:
            d.close()
    assert ids["on0"] == ids["off0"]
    assert ids["pos"] > 2.0 * ids["on0"]  # film-to-channel P puts + charge near the n channel


def test_frozen_config_hash_matches_preregistration(rp: ModuleType) -> None:
    # sha256 recorded in the PRE-REGISTRATION commit 452ccd2; any edit to the config changes it
    h = rp.ext.config_hash(rp.load_rp_config())
    assert h == "e53df9e99620b625c36df165d838be374ef311693348af3d2f58d6f2f7eec00a"
