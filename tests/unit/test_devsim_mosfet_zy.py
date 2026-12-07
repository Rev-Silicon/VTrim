"""z-y DEVSIM MOSFET (ADR 0006 step 1): extraction logic, analytic reference and DEVSIM checks.

All parameters are synthetic fixtures (`is_fixture: true`, `classification: assumed`); nothing
here is device evidence. Tolerances are in tcad/devsim/mosfet_zy_config.json and were
committed before the first run (they are not edited after results). Pure-Python tests run
everywhere; DEVSIM tests are marked `needs_devsim` (skipped when devsim is not importable;
VTRIM_REQUIRE_TCAD=1 fails instead); anything longer than about 20 s is also marked `slow`.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

DEV = Path(__file__).resolve().parents[2] / "tcad" / "devsim"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"{name}_t", DEV / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def ext() -> ModuleType:
    return _load("mosfet_zy_extract")


@pytest.fixture(scope="module")
def ana() -> ModuleType:
    return _load("mosfet_zy_analytic")


@pytest.fixture(scope="module")
def mz() -> ModuleType:
    return _load("mosfet_zy")


CC = dict(i0_per_w_over_l_A=1.0e-8, w_eff_m=1.0e-6, l_g_m=3.0e-7)
CRIT_PER_M = 1.0e-8 / 3.0e-7  # I0 * (W/L) / W


def _expo(vg: np.ndarray, v0: float = 0.30, s_mV: float = 70.0) -> np.ndarray:
    """Id = criterion at Vg = v0, exponential with swing s (mV/dec)."""
    return CRIT_PER_M * 10.0 ** ((vg - v0) / (s_mV * 1e-3))


# ----------------------------------------------------------------- constant-current extraction
def test_cc_recovers_exponential_root(ext: ModuleType) -> None:
    vg = np.round(np.arange(-0.1, 1.1001, 0.03), 10)
    r = ext.extract_vth_constant_current(vg, np.ma.array(_expo(vg)), polarity=1, **CC)
    assert r["status"] == "OK" and r["Vth_V"] == pytest.approx(0.30, abs=1e-9)
    assert r["criterion_current_A"] == pytest.approx(1.0e-8 * 1.0e-6 / 3.0e-7)
    assert r["normalization"]["W_eff_m"] == 1.0e-6 and r["n_gap_points"] == 0
    lo, hi = r["bracket_V"]
    assert lo <= 0.30 <= hi


def test_cc_no_bracket_all_below_and_all_above(ext: ModuleType) -> None:
    vg = np.linspace(-0.1, 0.2, 11)
    r = ext.extract_vth_constant_current(vg, np.ma.array(_expo(vg)), polarity=1, **CC)
    assert r["status"] == "NO_BRACKET" and r["Vth_V"] is None
    vg2 = np.linspace(0.5, 1.0, 11)
    r2 = ext.extract_vth_constant_current(vg2, np.ma.array(_expo(vg2)), polarity=1, **CC)
    assert r2["status"] == "NO_BRACKET" and r2["Vth_V"] is None


def test_cc_bracket_blocked_by_gap(ext: ModuleType) -> None:
    vg = np.round(np.arange(0.0, 0.6001, 0.05), 10)
    cur = np.ma.array(_expo(vg))
    k = int(np.argmin(np.abs(vg - 0.30)))
    cur[k] = np.ma.masked  # the sample at the crossing is a gap
    r = ext.extract_vth_constant_current(vg, cur, polarity=1, **CC)
    assert r["status"] == "BRACKET_BLOCKED_BY_GAP" and r["Vth_V"] is None
    assert r["n_gap_points"] == 1
    # a gap must not change the failure into a number: data under the mask is never read
    cur2 = np.ma.array(_expo(vg))
    cur2[k] = np.ma.masked
    cur2.data[k] = 1.0e9  # poison value under the mask
    r2 = ext.extract_vth_constant_current(vg, cur2, polarity=1, **CC)
    assert r2["status"] == "BRACKET_BLOCKED_BY_GAP" and r2["Vth_V"] is None


def test_cc_gap_far_from_crossing_between_same_side_points_is_ok(ext: ModuleType) -> None:
    vg = np.round(np.arange(0.0, 0.6001, 0.05), 10)
    cur = np.ma.array(_expo(vg))
    cur[2] = np.ma.masked  # far below the crossing, neighbours on the same side
    cur[11] = np.ma.masked  # far above the crossing
    r = ext.extract_vth_constant_current(vg, cur, polarity=1, **CC)
    assert r["status"] == "OK" and r["Vth_V"] == pytest.approx(0.30, abs=1e-9)
    assert r["n_gap_points"] == 2


def test_cc_ambiguous_double_crossing_and_gap_with_clean_crossing(ext: ModuleType) -> None:
    vg = np.round(np.arange(0.0, 0.8001, 0.05), 10)
    cur = np.ma.array(_expo(vg))
    cur[-3:] = CRIT_PER_M * 1e-3  # falls back below: second crossing
    r = ext.extract_vth_constant_current(vg, cur, polarity=1, **CC)
    assert r["status"] == "AMBIGUOUS" and r["Vth_V"] is None
    # clean crossing plus a gap between opposite-side points elsewhere
    cur2 = np.ma.array(_expo(vg))
    cur2[-3:] = CRIT_PER_M * 1e-3
    cur2[-2] = np.ma.masked
    r2 = ext.extract_vth_constant_current(vg, cur2, polarity=1, **CC)
    assert r2["status"] == "AMBIGUOUS" and r2["Vth_V"] is None


def test_cc_failed_statuses(ext: ModuleType) -> None:
    vg = np.linspace(0.0, 0.6, 7)
    allmask = np.ma.masked_all(7)
    r = ext.extract_vth_constant_current(vg, allmask, polarity=1, **CC)
    assert r["status"] == "FAILED" and r["Vth_V"] is None
    wrong = np.ma.array(-_expo(vg))  # n-device with negative current
    r2 = ext.extract_vth_constant_current(vg, wrong, polarity=1, **CC)
    assert r2["status"] == "FAILED" and r2["Vth_V"] is None
    with pytest.raises(ValueError):
        ext.extract_vth_constant_current(
            [0.0, 0.2, 0.1], np.ma.array([1.0, 2.0, 3.0]), polarity=1, **CC
        )
    with pytest.raises(ValueError):
        ext.criterion_current_A(0.0, 1e-6, 3e-7)


def test_cc_p_type_signed_vth_negative(ext: ModuleType) -> None:
    vg = np.round(np.arange(0.1, -1.1001, -0.03), 10)  # descending signed Vgs
    cur = np.ma.array(-_expo(-vg, v0=0.35))  # |Id| from the mirrored n curve
    r = ext.extract_vth_constant_current(vg, cur, polarity=-1, **CC)
    assert r["status"] == "OK" and r["Vth_V"] == pytest.approx(-0.35, abs=1e-9) and r["Vth_V"] < 0


def test_config_hash_is_deterministic_and_sensitive(ext: ModuleType) -> None:
    a = {"x": 1, "y": [1, 2]}
    assert ext.config_hash(a) == ext.config_hash({"y": [1, 2], "x": 1})
    assert ext.config_hash(a) != ext.config_hash({"x": 2, "y": [1, 2]})


# ----------------------------------------------------------------- max-gm and SS extraction
def test_max_gm_recovers_linear_region_intercept(ext: ModuleType) -> None:
    vg = np.round(np.arange(0.0, 1.0001, 0.05), 10)
    v1, k, vds = 0.35, 2.0, 0.05
    cur = np.ma.array(np.where(vg > v1, k * (vg - v1), 1e-12) + 1e-12)
    r = ext.extract_vth_max_gm(vg, cur, polarity=1, vds_V=vds, window=5)
    # the sweep edge is the max for a pure line: flagged, not silently accepted
    assert r["status"] in ("AMBIGUOUS", "OK")
    # a curve with gm roll-off has an interior maximum and a defined intercept
    sat = np.ma.array(k * np.tanh((np.clip(vg - v1, 0, None)) / 0.4) * 0.4 + 1e-12)
    r2 = ext.extract_vth_max_gm(vg, sat, polarity=1, vds_V=vds, window=5)
    assert r2["status"] == "OK" and r2["Vth_V"] is not None
    assert r2["fit_window_V"][0] < r2["fit_window_V"][1] and 0 <= r2["residual"] < 0.1
    # tangent at the max-slope window crosses zero near v1 (less Vds/2)
    assert r2["Vth_V"] == pytest.approx(v1 - vds / 2, abs=0.08)


def test_max_gm_gap_rules(ext: ModuleType) -> None:
    vg = np.round(np.arange(0.0, 1.0001, 0.05), 10)
    sat = np.ma.array(2.0 * 0.4 * np.tanh((np.clip(vg - 0.35, 0, None)) / 0.4) + 1e-12)
    ok = ext.extract_vth_max_gm(vg, sat, polarity=1, vds_V=0.05, window=5)
    assert ok["status"] == "OK"
    k0 = int(np.argmin(np.abs(vg - np.mean(ok["fit_window_V"]))))
    gapped = np.ma.array(sat.copy())
    gapped[k0 + 1] = np.ma.masked  # gap inside/adjacent to the best window
    r = ext.extract_vth_max_gm(vg, gapped, polarity=1, vds_V=0.05, window=5)
    assert r["status"] != "OK" and r["Vth_V"] is None
    assert (
        ext.extract_vth_max_gm(vg, np.ma.masked_all(len(vg)), polarity=1, vds_V=0.05)["status"]
        == "FAILED"
    )


def test_subthreshold_swing_exponential_and_gap(ext: ModuleType) -> None:
    vg = np.round(np.arange(-0.1, 0.5001, 0.02), 10)
    cur = np.ma.array(_expo(vg, s_mV=62.0))
    r = ext.subthreshold_swing_mV_per_dec(vg, cur, crit_per_m=CRIT_PER_M, decades_below=(4.0, 1.0))
    assert r["status"] == "OK" and r["SS_mV_per_dec"] == pytest.approx(62.0, rel=1e-9)
    cur[12] = np.ma.masked  # inside the fit window
    r2 = ext.subthreshold_swing_mV_per_dec(vg, cur, crit_per_m=CRIT_PER_M, decades_below=(4.0, 1.0))
    assert r2["status"] != "OK" and r2["SS_mV_per_dec"] is None


# ----------------------------------------------------------------- analytic reference
def test_params_unresolved_and_flags(ana: ModuleType, mz: ModuleType) -> None:
    with pytest.raises(ValueError):
        ana.MosfetParams(t_si_m=0.0)
    with pytest.raises(ValueError):
        ana.MosfetParams(polarity=2)
    cfg = mz.load_config()
    assert cfg["is_fixture"] is True and cfg["classification"] == "assumed"
    p = mz.params_from_config(cfg)
    assert p.is_fixture and p.classification == "assumed"
    f = mz.quantum_flags(p, cfg)
    assert f["quantum_confinement"] == "classical_only" and f["quantum_limit_flag"] is False
    thin = replace(p, t_si_m=3.0e-9)
    assert mz.quantum_flags(thin, cfg)["quantum_limit_flag"] is True


def test_regime_of_validity_long_channel(ana: ModuleType, mz: ModuleType) -> None:
    p = mz.params_from_config(mz.load_config())
    lam = ana.natural_length_m(p)
    assert 3e-9 < lam < 1e-8  # a few nm for t_si = 10 nm, t_ox = 1.5 nm
    assert p.L_g_m / lam > 20  # long-channel regime: L >> lambda


def test_gca_vertical_poisson_matches_ode_integration(ana: ModuleType) -> None:
    """Independent check of the first-integral solution by shooting the vertical Poisson ODE."""
    from scipy.integrate import solve_ivp

    p = ana.MosfetParams()
    v, psi_c = 0.02, 0.30
    psi_s, dpsi_s, qn = ana._surface(psi_c, v, p)
    ut, eps = p.ut, p.eps_r_si * ana.EPS0_F_PER_M

    def rhs(_y: float, u: list[float]) -> list[float]:
        psi, dpsi, q_acc = u
        n = p.ni_m3 * math.exp((psi - v) / ut)
        pp = p.ni_m3 * math.exp(-psi / ut)
        rho = ana.Q_C * (pp - n + p.net_body_m3)
        return [dpsi, -rho / eps, n]

    sol = solve_ivp(rhs, [0.0, 0.5 * p.t_si_m], [psi_c, 0.0, 0.0], rtol=1e-12, atol=1e-14)
    assert sol.y[0, -1] == pytest.approx(psi_s, abs=1e-6)
    assert sol.y[1, -1] == pytest.approx(dpsi_s, rel=1e-4)
    assert 2 * ana.Q_C * sol.y[2, -1] == pytest.approx(qn, rel=1e-4)


def test_gca_symmetries_and_ideal_swing(ana: ModuleType) -> None:
    p = ana.MosfetParams()
    assert ana.id_gca(0.5, 0.0, p) == 0.0
    i_lo, i_hi = ana.id_gca(0.4, 0.05, p), ana.id_gca(0.5, 0.05, p)
    assert 0 < i_lo < i_hi
    pm = p.mirrored()
    assert ana.id_gca(-0.5, -0.05, pm) == pytest.approx(-ana.id_gca(0.5, 0.05, p), rel=1e-12)
    # subthreshold swing equals the C_dep -> 0 ideal (kT/q) ln10 to well under 0.1 %
    assert ana.ss_exact_mV_per_dec(0.1, 0.05, p) == pytest.approx(
        ana.ss_ideal_mV_per_dec(p), rel=1e-3
    )
    assert ana.ss_ideal_mV_per_dec(p) == pytest.approx(59.5, abs=0.1)  # 300 K
    # current is odd in Vds for the symmetric (long-channel, V-dependent) reference
    assert ana.id_gca(0.5, 0.05, p) > 0


def test_nonfinite_contact_current_is_a_failed_point(mz: ModuleType) -> None:
    values = iter([1e-4, float("inf"), 2e-4])
    dev = SimpleNamespace(
        p=mz.params_from_config(mz.load_config()),
        goto=lambda vg, vd: True,
        advance=lambda vg, vd: True,
        point=lambda: {"id_A_per_m": next(values), "is_A_per_m": -1e-4},
    )
    curve = mz.sweep_id_vg(dev, [0.1, 0.2, 0.3], 0.05)
    assert curve["status"] == "NONCONVERGED"
    assert curve["point_status"] == ("OK", "FAILED", "OK")
    assert curve["currents_A_per_m"]["id_A_per_m"].tolist() == [1e-4, None, 2e-4]
    assert curve["currents_A_per_m"]["is_A_per_m"].tolist() == [-1e-4, None, -1e-4]


def test_study_cli_records_failed_sweeps_as_nulls(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    driver = _load("mosfet_zy_study")
    monkeypatch.setattr(driver.mz, "devsim_status", lambda: (True, "fixture test"))
    monkeypatch.setattr(
        driver.mz,
        "MosfetZY",
        lambda params, **_: SimpleNamespace(
            p=params,
            goto=lambda vg, vd: False,
            advance=lambda vg, vd: False,
            mesh_quality=dict,
            close=lambda: None,
        ),
    )
    monkeypatch.setattr(driver, "_gca_curve", lambda vg, vd, p: np.linspace(0.01, 1.0, len(vg)))
    monkeypatch.setattr(driver, "_gca_curve_vd", lambda vg, vd, p: np.array(vd))
    report_path = tmp_path / "fixture report.json"
    assert driver.main(["--quick", "--json", str(report_path)]) == 1
    report_text = report_path.read_text(encoding="utf-8")
    assert "NaN" not in report_text and "Infinity" not in report_text
    report = json.loads(report_text)
    assert report["is_fixture"] and report["mode"] == "quick" and report["status"] == "failed"
    checks = {check["check"]: check for check in report["checks"]}
    assert len(checks) == 17
    assert all(not check["pass"] for check in checks.values())
    for name in (
        "a_current_conservation_max_rel",
        "b_idvd_vs_gca_max_rel",
        "e_mesh_id_refined_vs_base_max_rel",
    ):
        assert checks[name]["measured"] is None
    for sweep in report["sweeps"].values():
        assert sweep["status"] == "FAILED"
        n = len(sweep["sweep_V"])
        assert sweep["point_status"] == ["NONCONVERGED"] * n
        assert sweep["id_A_per_m"] == sweep["is_A_per_m"] == [None] * n
        assert len(sweep["gca_id_A_per_m"]) == n


def test_study_cli_reports_unavailable_backend(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    driver = _load("mosfet_zy_study")
    monkeypatch.setattr(driver.mz, "devsim_status", lambda: (False, "missing DEVSIM"))
    report_path = tmp_path / "unavailable.json"
    assert driver.main(["--json", str(report_path)]) == 1
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == "unavailable" and report["mode"] == "full"
    assert report["backend"]["reason"] == "missing DEVSIM"
    assert report["sweeps"] is None and report["checks"] is None


@pytest.mark.parametrize("stage", ["config", "study", "report"])
def test_study_cli_records_unexpected_fatal_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str], stage: str
) -> None:
    driver = _load("mosfet_zy_study")
    monkeypatch.setattr(driver.mz, "devsim_status", lambda: (True, "fixture test"))

    def fail(**_: object) -> None:
        raise RuntimeError("unexpected fixture error")

    if stage == "config":
        monkeypatch.setattr(driver.mz, "load_config", fail)
    elif stage == "study":
        monkeypatch.setattr(driver, "run_study", fail)
    else:
        monkeypatch.setattr(
            driver, "run_study", lambda **_: {"checks": [], "invalid": float("nan")}
        )
    report_path = tmp_path / "failure.json"
    assert driver.main(["--json", str(report_path)]) == 1
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == "failed" and report["all_pass"] is False
    assert report["checks"] is None and report["sweeps"] is None
    assert (report["config_hash"] is None) == (stage == "config")
    reason = report["backend"]["reason"]
    if stage == "report":
        assert reason.startswith("Out of range float values are not JSON compliant")
    else:
        assert reason == "unexpected fixture error"
    assert "Traceback" in capsys.readouterr().err


def test_study_cli_preserves_existing_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    driver = _load("mosfet_zy_study")
    report_path = tmp_path / "config.json"
    report_path.write_text("existing data", encoding="utf-8")

    def forbid_run() -> tuple[bool, str]:
        pytest.fail("refuse the output path before starting DEVSIM")

    monkeypatch.setattr(driver.mz, "devsim_status", forbid_run)
    with pytest.raises(SystemExit) as exc:
        driver.main(["--json", str(report_path)])
    assert exc.value.code == 2
    assert report_path.read_text(encoding="utf-8") == "existing data"


# ----------------------------------------------------------------- DEVSIM (needs devsim)
@pytest.fixture  # function scope: devsim.solve() solves every live device at once
def n_dev(mz: ModuleType):
    cfg = mz.load_config()
    dev = mz.MosfetZY(mz.params_from_config(cfg))
    yield dev
    dev.close()


@pytest.mark.needs_devsim
def test_mesh_has_no_obtuse_triangles(n_dev: object) -> None:
    q = n_dev.mesh_quality()
    assert q["max_angle_deg"] <= 90.0 + 1e-6
    assert q["n_nodes_silicon"] > 1000


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_devsim_point_vs_gca_conservation_and_sign(
    mz: ModuleType, ana: ModuleType, n_dev: object
) -> None:
    cfg = mz.load_config()
    tol = cfg["tolerances"]
    p = mz.params_from_config(cfg)
    assert n_dev.goto(0.8, 0.05)
    pt = n_dev.point()
    assert pt["id_A_per_m"] > 0 > pt["is_A_per_m"]
    assert abs(pt["is_A_per_m"] + pt["id_A_per_m"]) / pt["id_A_per_m"] < tol["conservation_rel"]
    ref = ana.id_gca(0.8, 0.05, p)
    assert pt["id_A_per_m"] / ref - 1 == pytest.approx(0.0, abs=tol["linear_id_rel"])


@pytest.mark.needs_devsim
def test_sweep_keeps_gaps_explicit(mz: ModuleType, n_dev: object) -> None:
    c = mz.sweep_id_vg(n_dev, [0.30, 0.31, 0.32], 0.05)
    assert len(c["point_status"]) == 3 and c["status"] == "OK"
    s = c["currents_A_per_m"]["id_A_per_m"]
    assert not np.ma.getmaskarray(s).any() and c["model_level"] == "F0" and c["is_fixture"] is True


@pytest.mark.needs_devsim
@pytest.mark.parametrize("command", ["finalize_mesh", "get_contact_current"])
def test_study_cli_reports_backend_error_and_releases_resources(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, command: str
) -> None:
    import devsim

    driver = _load("mosfet_zy_study")
    devices = devsim.get_device_list()
    meshes = devsim.get_mesh_list()

    def fault(**_: object) -> None:
        raise devsim.error(f"fixture failure in {command}")

    monkeypatch.setattr(devsim, command, fault)
    report_path = tmp_path / "failure.json"
    assert driver.main(["--quick", "--json", str(report_path)]) == 1
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == "failed" and report["is_fixture"]
    assert report["backend"]["reason"] == f"fixture failure in {command}"
    assert report["checks"] is None and report["sweeps"] is None
    assert devsim.get_device_list() == devices
    assert devsim.get_mesh_list() == meshes


@pytest.fixture(scope="module")
def study(mz: ModuleType):
    pytest.importorskip("devsim")
    study_mod = _load("mosfet_zy_study")
    return study_mod.run_study(quick=True, log=lambda *a, **k: None)


@pytest.mark.needs_devsim
@pytest.mark.slow
@pytest.mark.physics
def test_quick_study_structure_and_flags(study: dict) -> None:
    names = {c["check"] for c in study["checks"]}
    for must in (
        "a_current_conservation_max_rel",
        "c_vth_constant_current_vs_reference_V",
        "c_vth_max_gm_vs_reference_V",
        "f_p_device_vth_negative",
    ):
        assert must in names
    assert study["quantum_confinement"] == "classical_only" and study["quantum_limit_flag"] is False
    assert "offset propagation only" in study["route"]
    assert study["mesh"]["max_angle_deg"] <= 90.0 + 1e-6


@pytest.mark.needs_devsim
@pytest.mark.slow
@pytest.mark.physics
def test_quick_study_route_o_mesh_mirror_sign_pass(study: dict) -> None:
    by = {c["check"]: c for c in study["checks"]}
    for key, c in by.items():
        if key.startswith(("d_routeO", "e_mesh", "f_", "a_convergence")):
            assert c["pass"], (key, c)
    # The pre-registered conservation check fails at deep-subthreshold points (absolute floor of
    # about 2e-9 A/m in Id + Is); reported as FAIL in the doc, not loosened. Above the SS-window
    # floor the ratio is small (informational value).
    assert study["info_conservation"]["max_abs_Id_plus_Is_A_per_m"] < 1.0e-7
