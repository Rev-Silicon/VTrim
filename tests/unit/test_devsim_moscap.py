"""DEVSIM 1D MOS capacitor versus analytic Boltzmann MOS theory (F0 numerics check).

All parameters are assumed synthetic fixtures (`MosParams`); nothing here is device evidence.
Tolerances below were fixed BEFORE the first full run and are not modified after results:
  PS      band bending vs analytic Vg -> ps inversion          2 mV, every sweep point
  Q       gate charge vs -Qs(ps_analytic)                      2 % of |Q| + floor 1e-4*Cox*1V
  C       low-frequency C vs Cox-Cs series, analytic ps        2 %, every point
  VFB     DEVSIM zero-gate-charge voltage vs phi_m-phi_i+psi_b 2 mV
  VTH     DEVSIM Vg at ps = 2 phi_F vs exact analytic          2 mV
  CMIN    sweep minimum of C vs exact analytic LF minimum      2 %; trend: >= 0.98 * Cmin_depl
  MIRROR  n-substrate vs sign-flipped p-substrate              1 mV (voltages), 1 % (charge, C)
  MESH    mesh_scale 0.5 vs 1.0: ps 1 mV, Q 1 %, Vth 1 mV
  BODY    body contact psi equals its imposed psi_bulk        0.1 mV
Skipped when devsim is not importable (VTRIM_REQUIRE_TCAD=1 fails instead).
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

TOL_PS_V, TOL_Q_REL, TOL_C_REL = 2e-3, 0.02, 0.02
TOL_VFB_V, TOL_VTH_V, TOL_CMIN_REL = 2e-3, 2e-3, 0.02
TOL_MIRROR_V, TOL_MIRROR_REL = 1e-3, 0.01
TOL_MESH_PS_V, TOL_MESH_Q_REL, TOL_MESH_VTH_V = 1e-3, 0.01, 1e-3
TOL_BODY_CONTACT_V = 1e-4
Q_FLOOR_REL_COX = 1e-4  # absolute charge floor = this * Cox * 1 V

DEV = Path(__file__).resolve().parents[2] / "tcad" / "devsim"
VGS_P = [round(-1.5 + 0.1 * k, 10) for k in range(36)]  # -1.5 ... 2.0 V
VGS_N = [-v for v in VGS_P]


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"{name}_t", DEV / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def mos() -> ModuleType:
    return _load("moscap_1d")


@pytest.fixture(scope="module")
def p_params(mos: ModuleType) -> object:
    return mos.MosParams()


@pytest.fixture(scope="module")
def n_params(mos: ModuleType) -> object:
    return mos.MosParams(net_doping_m3=+5.0e22, phi_m_V=4.62)  # mirror of the p fixture


@pytest.fixture(scope="module")
def p_study(mos: ModuleType, p_params: object) -> dict:
    return mos.study(p_params, VGS_P)


@pytest.fixture(scope="module")
def n_study(mos: ModuleType, n_params: object) -> dict:
    return mos.study(n_params, VGS_N)


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_surface_potential_and_charge(p_study: dict, p_params: object) -> None:
    floor = Q_FLOOR_REL_COX * p_params.cox
    for r in p_study["table"]:
        assert abs(r["ps_V"] - r["ps_analytic_V"]) < TOL_PS_V
        assert abs(r["q_gate_C_m2"] - r["q_gate_analytic_C_m2"]) < (
            TOL_Q_REL * abs(r["q_gate_analytic_C_m2"]) + floor
        )
        assert abs(r["psi_body_contact_minus_bulk_V"]) < TOL_BODY_CONTACT_V


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_flatband_and_threshold_signs(p_study: dict) -> None:
    assert abs(p_study["vfb_devsim_V"] - p_study["vfb_analytic_V"]) < TOL_VFB_V
    assert abs(p_study["vth_devsim_V"] - p_study["vth_analytic_exact_V"]) < TOL_VTH_V
    assert p_study["vth_devsim_V"] > 0  # n-channel (p substrate): positive threshold


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_low_frequency_cv(p_study: dict) -> None:
    for r in p_study["table"]:
        assert abs(r["c_F_m2"] - r["c_analytic_F_m2"]) < TOL_C_REL * r["c_analytic_F_m2"]
        assert r["c_F_m2"] < p_study["cox_F_m2"] * (1 + TOL_C_REL)  # never above Cox
    cmin, cmin_a = p_study["c_min_devsim_F_m2"], p_study["c_min_analytic_lf_F_m2"]
    assert abs(cmin - cmin_a) < TOL_CMIN_REL * cmin_a
    assert cmin >= 0.98 * p_study["c_min_depletion_hf_F_m2"]  # LF minimum is above the HF Cmin


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_n_substrate_matches_analytic_and_mirrors(p_study: dict, n_study: dict) -> None:
    assert n_study["vth_devsim_V"] < 0 < p_study["vth_devsim_V"]  # signed: Vth_p < 0
    assert abs(n_study["vth_devsim_V"] + p_study["vth_devsim_V"]) < TOL_MIRROR_V
    assert abs(n_study["vfb_devsim_V"] + p_study["vfb_devsim_V"]) < TOL_MIRROR_V
    assert abs(n_study["vth_devsim_V"] - n_study["vth_analytic_exact_V"]) < TOL_VTH_V
    for rp, rn in zip(p_study["table"], reversed(n_study["table"]), strict=True):
        assert rp["vg_V"] == pytest.approx(-rn["vg_V"])
        assert abs(rp["ps_V"] + rn["ps_V"]) < TOL_MIRROR_V
        floor = Q_FLOOR_REL_COX * p_study["cox_F_m2"]
        assert (
            abs(rp["q_gate_C_m2"] + rn["q_gate_C_m2"])
            < TOL_MIRROR_REL * abs(rp["q_gate_C_m2"]) + floor
        )
        assert abs(rp["c_F_m2"] - rn["c_F_m2"]) < TOL_MIRROR_REL * rp["c_F_m2"]


@pytest.mark.slow
@pytest.mark.needs_devsim
@pytest.mark.physics
def test_mesh_refinement_stability(mos: ModuleType, p_params: object, p_study: dict) -> None:
    vgs = [-1.0, 0.0, 0.5, 1.0, 2.0]
    fine = mos.study(p_params, vgs, mesh_scale=0.5)
    assert fine["n_nodes"] > 1.5 * p_study["n_nodes"]
    base = {r["vg_V"]: r for r in p_study["table"]}
    floor = Q_FLOOR_REL_COX * p_study["cox_F_m2"]
    for r in fine["table"]:
        b = base[r["vg_V"]]
        assert abs(r["ps_V"] - b["ps_V"]) < TOL_MESH_PS_V
        assert (
            abs(r["q_gate_C_m2"] - b["q_gate_C_m2"])
            < TOL_MESH_Q_REL * abs(b["q_gate_C_m2"]) + floor
        )
    assert abs(fine["vth_devsim_V"] - p_study["vth_devsim_V"]) < TOL_MESH_VTH_V


@pytest.mark.needs_devsim
def test_repeated_moscap_studies_release_devices_and_meshes(
    mos: ModuleType, p_params: object
) -> None:
    import devsim as d

    devices, meshes = d.get_device_list(), d.get_mesh_list()
    for _ in range(2):
        mos.study(p_params, [-1.0, 0.0, 1.0])
        assert d.get_device_list() == devices
        assert d.get_mesh_list() == meshes


@pytest.mark.needs_devsim
@pytest.mark.parametrize("command", ["finalize_mesh", "solve"])
def test_moscap_releases_resources_on_failure(
    mos: ModuleType, p_params: object, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    import devsim as d

    devices, meshes = d.get_device_list(), d.get_mesh_list()

    def fail(**_: object) -> None:
        raise RuntimeError(command)

    monkeypatch.setattr(d, command, fail)
    with pytest.raises(RuntimeError, match=command):
        mos.study(p_params, [-1.0, 0.0, 1.0])
    assert d.get_device_list() == devices
    assert d.get_mesh_list() == meshes
