"""G3 single-film mapping: pure logic tests and one small DEVSIM check.

All parameters are fixtures. Criteria are frozen in tcad/devsim/g3_single_film_config.json
(committed before the first run). DEVSIM tests are `needs_devsim`.
"""

# ruff: noqa: E501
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
def g3m() -> ModuleType:
    spec = importlib.util.spec_from_file_location("g3_single_film_t", DEV / "g3_single_film.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_config_frozen_and_reuses_route_p_tolerance() -> None:
    g3 = json.loads((DEV / "g3_single_film_config.json").read_text())
    rp = json.loads((DEV / "route_p_config.json").read_text())
    assert g3["is_fixture"] is True and g3["classification"] == "assumed"
    assert g3["tolerances"]["map_abs_V"] == rp["tolerances"]["map_abs_V"]
    assert g3["tolerances"]["map_rel"] == rp["tolerances"]["map_rel"]
    lv = set(g3["dP_grid_uC_cm2"]["core_gated"]) | set(
        g3["dP_grid_uC_cm2"]["extended_gated_not_required_for_G3"]
    )
    assert {-2.0, -1.0, -0.5, 0.5, 1.0, 2.0} <= lv
    assert g3["mapping"]["primary"]["id"].startswith("M1")


def test_secant_finds_nonlinear_root(g3m: ModuleType) -> None:
    r = g3m.secant_root(lambda x: math.sinh(3 * x) - 0.4, 0.0, 0.05, 1e-9, 15)
    assert r["status"] == "OK" and abs(math.sinh(3 * r["x"]) - 0.4) < 1e-9


def test_secant_failures_are_statuses_not_numbers(g3m: ModuleType) -> None:
    assert g3m.secant_root(lambda x: None, 0.0, 0.1, 1e-9, 5)["status"] == "EVAL_FAILED"
    r = g3m.secant_root(lambda x: 1.0, 0.0, 0.1, 1e-9, 5)
    assert r["status"] == "ROOT_NOT_CONVERGED" and r["x"] is None
    assert g3m.secant_root(lambda x: x * x + 1.0, 0.0, 0.1, 1e-9, 5)["x"] is None


def test_secant_identity_at_start(g3m: ModuleType) -> None:
    r = g3m.secant_root(lambda x: 0.0, 0.3, 0.25, 1e-6, 15)
    assert r["status"] == "OK" and r["x"] == 0.3 and r["iterations"] == 0


def test_m2_recovers_quadratic_exactly(g3m: ModuleType) -> None:
    k1, k2, alpha, uc = 11.0, 40.0, 0.99, 1.0e-2
    psi = lambda x: 0.3 + k1 * x * uc + k2 * (x * uc) ** 2  # noqa: E731
    got = g3m.m2_quadratic(k1, psi(0.5), psi(-0.5), 0.3, 0.5, alpha, 1.0)
    assert got == pytest.approx(-(k1 * uc + k2 * uc**2) / alpha, rel=1e-9)
    assert g3m.m2_quadratic(None, 0.0, 0.0, 0.0, 0.5, 1.0, 1.0) is None
    assert g3m.m3_dpsi(0.31, 0.30, 1.0) == pytest.approx(-0.01)
    assert g3m.m3_dpsi(None, 0.30, 1.0) is None


def _group(pol: int, shifts: dict[float, float], noise: float = 0.0) -> dict:
    lv = {str(x): x for x in shifts}
    return {
        "group": "g", "polarity": pol, "vg_read_V": 0.3, "psi_target_V": 0.1,
        "k_alpha": {"status": "NA"},
        "transport": {k: {"status": "OK", "Vth_V": 0.3 + shifts[v] + (noise if v else 0.0)} for k, v in lv.items()},
        "m1": {k: {"status": "OK", "dVth_map_V": shifts[v], "psi_eff_at_read_V": 0.1} for k, v in lv.items()},
    }  # fmt: skip


def _full(noise: float = 0.0) -> dict:
    lv = [-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0]
    n = {x: -0.06 * x for x in lv}
    p = {x: -n[-x] for x in lv}
    res = {
        "n_top": _group(1, n, noise), "n_bottom": _group(1, n, noise),
        "p_top": _group(-1, p, noise), "p_bottom": _group(-1, p, noise),
        "n_both": _group(1, {-1.0: 0.11, 0.0: 0.0, 1.0: -0.11}, noise),
        "mesh_coarse": _group(1, {0.0: 0.0, 1.0: -0.06}, noise),
        "mesh_fine": _group(1, {0.0: 0.0, 1.0: -0.06}, noise),
    }  # fmt: skip
    return res


def test_evaluate_all_pass_on_consistent_synthetic(g3m: ModuleType) -> None:
    g3 = g3m.load_g3_config()
    checks = g3m.evaluate(_full(), g3)
    assert {c["id"]: c["status"] for c in checks if c["id"] in g3m.REQUIRED} == dict.fromkeys(
        g3m.REQUIRED, "PASS"
    )
    assert g3m.g3_verdict(checks) == "MET"


def test_evaluate_fails_when_transport_disagrees_beyond_rule(g3m: ModuleType) -> None:
    g3 = g3m.load_g3_config()
    checks = g3m.evaluate(_full(noise=0.01), g3)  # 10 mV off, above max(1 mV, 5 %)
    st = {c["id"]: c["status"] for c in checks}
    assert st["G3A2_single_film_agreement_n"] == "FAIL"
    assert g3m.g3_verdict(checks) == "NOT_MET"


def test_missing_data_is_not_evaluated_not_pass(g3m: ModuleType) -> None:
    g3 = g3m.load_g3_config()
    res = _full()
    res["n_top"]["m1"]["1.0"] = {
        "status": "ROOT_NOT_CONVERGED",
        "dVth_map_V": None,
        "psi_eff_at_read_V": None,
    }
    st = {c["id"]: c["status"] for c in g3m.evaluate(res, g3)}
    assert st["G3A2_single_film_agreement_n"] == "NOT_EVALUATED"
    assert st["G3A10_status"] == "NOT_EVALUATED"


@pytest.mark.needs_devsim
def test_m1_identity_and_sign_on_coarse_mesh(g3m: ModuleType) -> None:
    zcfg, rcfg, g3 = g3m.zy.load_config(), g3m.rp.load_rp_config(), g3m.load_g3_config()
    case = g3m.rp.Case(zcfg, rcfg, ("top",), 1, mesh_scale=1.5)
    vg = 0.33
    d0 = case.device(0.0)
    try:
        target = case._psi_at(d0, vg)["psi_eff_V"]
    finally:
        d0.close()
    r0 = g3m.solve_m1(case, 0.0, vg, target, g3)
    assert r0["status"] == "OK" and abs(r0["dVth_map_V"]) < 1e-6
    r1 = g3m.solve_m1(case, 1.0, vg, target, g3)
    assert r1["status"] == "OK" and r1["dVth_map_V"] < 0.0
