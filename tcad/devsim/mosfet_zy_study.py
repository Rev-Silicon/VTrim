"""Verification study driver for the z-y DEVSIM MOSFET (ADR 0006 step 1). Fixture parameters only.

Every tolerance lives in `mosfet_zy_config.json` (key `tolerances`) and was committed before the
first run (see docs/software/DEVSIM_MOSFET_ZY.md for the commit SHA). Checks return
(name, measured, tolerance, pass); a missing or failed measurement is `None` with status `FAIL`
(never a default). Run: `uv run python tcad/devsim/mosfet_zy_study.py [--quick]`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
import traceback
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import numpy as np

HERE = Path(__file__).resolve().parent


def _load(name: str) -> Any:
    key = f"{name}_loaded"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


mz = _load("mosfet_zy")
ana, ext = mz.ana, mz.ext


def grids(cfg: dict[str, Any]) -> dict[str, list[float]]:
    sw = cfg["sweeps"]
    vg = [round(sw["idvg_start_V"] + sw["idvg_step_V"] * k, 10) for k in range(sw["idvg_points"])]
    vd = [
        round(sw["idvd_stop_V"] * k / (sw["idvd_points"] - 1), 10) for k in range(sw["idvd_points"])
    ]
    return {"vg": vg, "vg_sub": vg[8:29], "vd": vd}  # sub-grid 0.14 ... 0.74 V, 21 points


def _gca_curve(vg: list[float], vds: float, p: Any) -> np.ndarray:
    return np.array([ana.id_gca(v, vds, p) for v in vg])


def _current(curve: dict[str, Any], key: str = "id_A_per_m") -> np.ma.MaskedArray:
    series = curve["currents_A_per_m"]
    if series is None:
        return np.ma.masked_all(len(curve["sweep_V"]))
    return series[key]


def _curve_evidence(curve: dict[str, Any], reference: np.ndarray) -> dict[str, Any]:
    return {
        "swept_terminal": curve["swept_terminal"],
        "sweep_V": curve["sweep_V"].tolist(),
        "fixed_bias_V": curve["fixed_bias_V"],
        "id_A_per_m": _current(curve).tolist(),
        "is_A_per_m": _current(curve, "is_A_per_m").tolist(),
        "gca_id_A_per_m": reference.tolist(),
        "point_status": list(curve["point_status"]),
        "status": curve["status"],
    }


def _extract_cc(
    curve: dict[str, Any], cfg: dict[str, Any], polarity: int, h: str
) -> dict[str, Any]:
    nrm = cfg["normalisation"]
    return ext.extract_vth_constant_current(
        curve["sweep_V"],
        _current(curve),
        polarity=polarity,
        i0_per_w_over_l_A=nrm["I0_per_W_over_L_A"],
        w_eff_m=nrm["W_eff_m"],
        l_g_m=cfg["device"]["L_g_m"],
        cfg_hash=h,
    )


def _extract_gm(
    curve: dict[str, Any], cfg: dict[str, Any], polarity: int, vds: float
) -> dict[str, Any]:
    return ext.extract_vth_max_gm(
        curve["sweep_V"],
        _current(curve),
        polarity=polarity,
        vds_V=vds,
        window=cfg["sweeps"]["gm_fit_window_points"],
    )


def _check(name: str, measured: float | None, tol: float, note: str = "") -> dict[str, Any]:
    value = float(measured) if measured is not None and np.isfinite(measured) else None
    passed = value is not None and abs(value) <= tol
    return {"check": name, "measured": value, "tolerance": tol, "pass": passed, "note": note}


def run_study(
    cfg: dict[str, Any] | None = None, quick: bool = False, log: Any = print
) -> dict[str, Any]:
    if cfg is None:
        cfg = mz.load_config()
    if cfg.get("is_fixture") is not True or cfg.get("classification") != "assumed":
        raise ValueError("the z-y study requires an assumed fixture configuration")
    with ExitStack() as resources:
        return _run_study(cfg, quick, resources)


def _run_study(cfg: dict[str, Any], quick: bool, resources: ExitStack) -> dict[str, Any]:
    def create_device(params: Any, mesh_scale: float = 1.0) -> Any:
        device = mz.MosfetZY(params, mesh_scale=mesh_scale)
        resources.callback(device.close)
        return device

    tol = cfg["tolerances"]
    nrm = cfg["normalisation"]
    h = ext.config_hash(cfg)
    g = grids(cfg)
    p_n = mz.params_from_config(cfg)
    flags = mz.quantum_flags(p_n, cfg)
    t_all = time.time()
    timings: dict[str, float] = {}
    out: dict[str, Any] = {
        "config_hash": h,
        "backend": {"name": "devsim", "version": mz.devsim_status()[1]},
        "fidelity": "F0",
        "is_fixture": True,
        "classification": "assumed",
        "mode": "quick" if quick else "full",
        "route": "O (offset propagation only, not an independent K-to-Vth mapping test)",
        **flags,
        "checks": [],
        "notes": [],
    }
    checks = out["checks"]
    vg_full = g["vg"] if not quick else g["vg_sub"]
    vd_grid = g["vd"] if not quick else g["vd"][::4]

    # ---------------- n-device sweeps ----------------
    t = time.time()
    dev = create_device(p_n)
    out["mesh"] = dev.mesh_quality()
    timings["build_s"] = time.time() - t
    t = time.time()
    c_lin = mz.sweep_id_vg(dev, vg_full, nrm["linear_Vds_V"])
    timings["idvg_low_s"] = time.time() - t
    t = time.time()
    c_hi = mz.sweep_id_vg(dev, vg_full, nrm["high_Vds_V"])
    timings["idvg_high_s"] = time.time() - t
    t = time.time()
    c_vd = {}
    for vg in cfg["sweeps"]["idvd_vg_V"]:
        dev.goto(vg, 0.0)
        c_vd[vg] = mz.sweep_id_vd(dev, vd_grid, vg)
    dev.close()
    timings["idvd_s"] = time.time() - t
    out["point_status_counts"] = {
        "idvg_low": _counts(c_lin),
        "idvg_high": _counts(c_hi),
        **{f"idvd_vg{vg}": _counts(c) for vg, c in c_vd.items()},
    }

    # ---------------- (a) conservation ----------------
    worst: float | None = None
    worst_where = ""
    for label, c in [
        ("idvg_low", c_lin),
        ("idvg_high", c_hi),
        *[(f"idvd_{v}", c) for v, c in c_vd.items()],
    ]:
        s = c["currents_A_per_m"]
        if s is None:
            continue
        idv, isv = s["id_A_per_m"], s["is_A_per_m"]
        for i in range(len(idv)):
            if np.ma.is_masked(idv[i]) or float(idv[i]) == 0.0:
                continue
            r = abs(float(isv[i]) + float(idv[i])) / abs(float(idv[i]))
            if worst is None or r > worst:
                worst, worst_where = r, f"{label}[{i}]"
    # informational (NOT a replacement for the pre-registered check above): same ratio restricted to
    # points with |Id| above the fit-window floor I0 * 10^-4 used by the SS extraction
    floor = (
        ext.criterion_current_A(nrm["I0_per_W_over_L_A"], nrm["W_eff_m"], cfg["device"]["L_g_m"])
        / nrm["W_eff_m"]
        * 1.0e-4
    )
    worst_hi: float | None = None
    abs_diff: float | None = None
    for c in [c_lin, c_hi, *c_vd.values()]:
        s_ = c["currents_A_per_m"]
        if s_ is None:
            continue
        for i in range(len(s_["id_A_per_m"])):
            if np.ma.is_masked(s_["id_A_per_m"][i]):
                continue
            a_, b_ = float(s_["id_A_per_m"][i]), float(s_["is_A_per_m"][i])
            residual = abs(a_ + b_)
            abs_diff = residual if abs_diff is None else max(abs_diff, residual)
            if abs(a_) >= floor:
                relative = residual / abs(a_)
                worst_hi = relative if worst_hi is None else max(worst_hi, relative)
    out["info_conservation"] = {
        "max_rel_for_abs_Id_above_I0_1e-4": worst_hi,
        "floor_A_per_m": floor,
        "max_abs_Id_plus_Is_A_per_m": abs_diff,
        "note": "informational only; the pre-registered check above is unchanged",
    }
    n_gap = sum(
        len(c["point_status"]) - c["point_status"].count("OK")
        for c in [c_lin, c_hi, *c_vd.values()]
    )
    checks.append(
        _check("a_current_conservation_max_rel", worst, tol["conservation_rel"], worst_where)
    )
    checks.append(
        {
            "check": "a_convergence_gaps",
            "measured": n_gap,
            "tolerance": 0,
            "pass": n_gap == 0,
            "note": "points without valid currents",
        }
    )

    # ---------------- reference curves ----------------
    t = time.time()
    ref_lin = _gca_curve(vg_full, nrm["linear_Vds_V"], p_n)
    ref_hi = _gca_curve(vg_full, nrm["high_Vds_V"], p_n)
    ref_vd = {vg: _gca_curve_vd(vg, vd_grid, p_n) for vg in cfg["sweeps"]["idvd_vg_V"]}
    timings["gca_reference_s"] = time.time() - t
    out["sweeps"] = {
        "idvg_low": _curve_evidence(c_lin, ref_lin),
        "idvg_high": _curve_evidence(c_hi, ref_hi),
        **{f"idvd_vg{vg}": _curve_evidence(c, ref_vd[vg]) for vg, c in c_vd.items()},
    }

    # ---------------- (c) Vth, SS ----------------
    cc_dev = _extract_cc(c_lin, cfg, 1, h)
    cc_ref = ext.extract_vth_constant_current(
        vg_full,
        np.ma.array(ref_lin),
        polarity=1,
        i0_per_w_over_l_A=nrm["I0_per_W_over_L_A"],
        w_eff_m=nrm["W_eff_m"],
        l_g_m=cfg["device"]["L_g_m"],
        cfg_hash=h,
    )
    gm_dev = _extract_gm(c_lin, cfg, 1, nrm["linear_Vds_V"])
    gm_ref = ext.extract_vth_max_gm(
        vg_full,
        np.ma.array(ref_lin),
        polarity=1,
        vds_V=nrm["linear_Vds_V"],
        window=cfg["sweeps"]["gm_fit_window_points"],
    )
    out["vth"] = {
        "cc_devsim": cc_dev,
        "cc_reference": cc_ref,
        "gm_devsim": gm_dev,
        "gm_reference": gm_ref,
    }
    crit_per_m = (
        ext.criterion_current_A(nrm["I0_per_W_over_L_A"], nrm["W_eff_m"], cfg["device"]["L_g_m"])
        / nrm["W_eff_m"]
    )
    out["I0_criterion_A_per_m"] = crit_per_m

    def _dv(a: dict[str, Any], b: dict[str, Any]) -> float | None:
        if a["Vth_V"] is None or b["Vth_V"] is None:
            return None
        return a["Vth_V"] - b["Vth_V"]

    checks.append(
        _check(
            "c_vth_constant_current_vs_reference_V",
            _dv(cc_dev, cc_ref),
            tol["vth_cc_vs_reference_V"],
            f"devsim {cc_dev['Vth_V']} {cc_dev['status']}; "
            f"ref {cc_ref['Vth_V']} {cc_ref['status']}",
        )
    )
    checks.append(
        _check(
            "c_vth_max_gm_vs_reference_V",
            _dv(gm_dev, gm_ref),
            tol["vth_gm_vs_reference_V"],
            f"devsim {gm_dev['Vth_V']} {gm_dev['status']}; "
            f"ref {gm_ref['Vth_V']} {gm_ref['status']}",
        )
    )
    ss_dev = ext.subthreshold_swing_mV_per_dec(
        c_lin["sweep_V"],
        _current(c_lin),
        crit_per_m=crit_per_m,
        decades_below=tuple(cfg["sweeps"]["ss_window_decades_below_I0"]),
    )
    ss_ref = ext.subthreshold_swing_mV_per_dec(
        vg_full,
        np.ma.array(ref_lin),
        crit_per_m=crit_per_m,
        decades_below=tuple(cfg["sweeps"]["ss_window_decades_below_I0"]),
    )
    out["ss"] = {
        "devsim": ss_dev,
        "reference": ss_ref,
        "ideal_mV_per_dec": ana.ss_ideal_mV_per_dec(p_n),
    }
    if ss_dev["SS_mV_per_dec"] is not None and ss_ref["SS_mV_per_dec"] is not None:
        checks.append(
            _check(
                "b_ss_devsim_vs_reference_rel",
                ss_dev["SS_mV_per_dec"] / ss_ref["SS_mV_per_dec"] - 1,
                tol["ss_rel"],
                f"devsim {ss_dev['SS_mV_per_dec']:.3f} ref {ss_ref['SS_mV_per_dec']:.3f} "
                f"ideal {ana.ss_ideal_mV_per_dec(p_n):.3f} mV/dec",
            )
        )
        checks.append(
            _check(
                "b_ss_devsim_vs_ideal_rel",
                ss_dev["SS_mV_per_dec"] / ana.ss_ideal_mV_per_dec(p_n) - 1,
                tol["ss_rel"],
                "ideal = (kT/q) ln10 (C_dep/C_ox -> 0)",
            )
        )
    else:
        checks.append(
            _check("b_ss_devsim_vs_reference_rel", None, tol["ss_rel"], f"{ss_dev} {ss_ref}")
        )
        checks.append(_check("b_ss_devsim_vs_ideal_rel", None, tol["ss_rel"], f"{ss_dev}"))

    # ---------------- (b) analytic Id comparisons ----------------
    vth_ref = cc_ref["Vth_V"]

    def _rel_dev(
        curve: dict[str, Any], ref: np.ndarray, vgs: list[float], vmin: float
    ) -> tuple[float | None, str]:
        s = curve["currents_A_per_m"]
        if s is None or vmin is None:
            return None, "no data"
        m = 0.0
        n = 0
        for i, v in enumerate(vgs):
            if v < vmin or np.ma.is_masked(s["id_A_per_m"][i]):
                continue
            m = max(m, abs(float(s["id_A_per_m"][i]) / ref[i] - 1.0))
            n += 1
        return (m if n else None), f"{n} points with Vg >= {vmin:.3f} V"

    vmin = None if vth_ref is None else vth_ref + tol["linear_id_min_overdrive_V"]
    m, note = _rel_dev(c_lin, ref_lin, vg_full, vmin)
    checks.append(
        _check(
            "b_linear_id_vs_gca_max_rel",
            m,
            tol["linear_id_rel"],
            note + f", Vds={nrm['linear_Vds_V']} V",
        )
    )
    m, note = _rel_dev(c_hi, ref_hi, vg_full, vmin)
    checks.append(
        _check(
            "b_idvg_high_vs_gca_max_rel",
            m,
            tol["idvg_high_rel"],
            note + f", Vds={nrm['high_Vds_V']} V",
        )
    )
    worst_vd: float | None = None
    where = ""
    for vg, c in c_vd.items():
        s = c["currents_A_per_m"]
        for i, v in enumerate(vd_grid):
            if v == 0.0 or s is None or np.ma.is_masked(s["id_A_per_m"][i]):
                continue
            r = abs(float(s["id_A_per_m"][i]) / ref_vd[vg][i] - 1.0)
            if worst_vd is None or r > worst_vd:
                worst_vd, where = r, f"Vg={vg} Vd={v}"
    checks.append(_check("b_idvd_vs_gca_max_rel", worst_vd, tol["idvd_rel"], where))
    # relative deviation profile for the diagnosis in the doc
    id_linear = _current(c_lin)
    out["id_ratio_linear"] = {
        "vg_V": vg_full,
        "devsim_over_gca": [
            None
            if np.ma.is_masked(id_linear[i]) or ref_lin[i] == 0.0
            else float(id_linear[i]) / ref_lin[i]
            for i in range(len(vg_full))
        ],
    }
    out["curves"] = {
        "vg": vg_full,
        "id_linear_A_per_m": id_linear.tolist(),
        "gca_linear_A_per_m": [float(x) for x in ref_lin],
    }

    sub = g["vg_sub"]

    # ---------------- (d) route O ----------------
    t = time.time()
    dphi = tol["route_O_dphi_V"]
    sub_vths: dict[float, float | None] = {}
    for d_phi in (0.0, dphi, -dphi):
        pp = replace(p_n, dphi_gate_V=d_phi)
        dv = create_device(pp)
        c = mz.sweep_id_vg(dv, sub, nrm["linear_Vds_V"])
        sub_vths[d_phi] = _extract_cc(c, cfg, 1, h)["Vth_V"]
        dv.close()
    timings["route_O_s"] = time.time() - t
    out["route_O_vth"] = sub_vths
    for d_phi in (dphi, -dphi):
        v0, v1 = sub_vths[0.0], sub_vths[d_phi]
        meas = None if v0 is None or v1 is None else (v1 - v0) - d_phi
        checks.append(
            _check(
                f"d_routeO_dVth_minus_dPhi_V[dPhi={d_phi:+.3f}]",
                meas,
                tol["route_O_offset_V"],
                "route O: offset propagation only, not an independent mapping test",
            )
        )

    # ---------------- (e) mesh refinement ----------------
    t = time.time()
    dev_f = create_device(p_n, mesh_scale=0.5)
    out["mesh_refined"] = dev_f.mesh_quality()
    c_f = mz.sweep_id_vg(dev_f, sub, nrm["linear_Vds_V"])
    timings["mesh_refined_s"] = time.time() - t
    vth_f = _extract_cc(c_f, cfg, 1, h)["Vth_V"]
    idx = [vg_full.index(v) for v in sub]
    c_base_sub = {
        "sweep_V": np.array(sub),
        "currents_A_per_m": {"id_A_per_m": id_linear[idx]},
    }
    vth_b = _extract_cc(c_base_sub, cfg, 1, h)["Vth_V"]
    checks.append(
        _check(
            "e_mesh_vth_refined_minus_base_V",
            None if vth_f is None or vth_b is None else vth_f - vth_b,
            tol["mesh_vth_V"],
            "stability under refinement only, not an accuracy claim",
        )
    )
    worst_m: float | None = None
    base_sub, fine_sub = _current(c_base_sub), _current(c_f)
    for k in range(len(sub)):
        a, b = base_sub[k], fine_sub[k]
        if np.ma.is_masked(a) or np.ma.is_masked(b) or float(a) == 0.0:
            worst_m = None
            break
        relative = abs(float(b) / float(a) - 1.0)
        worst_m = relative if worst_m is None else max(worst_m, relative)
    checks.append(
        _check(
            "e_mesh_id_refined_vs_base_max_rel",
            worst_m,
            tol["mesh_id_rel"],
            f"{len(sub)} Vg points",
        )
    )
    dev_f.close()

    # ---------------- (f) mirrored p-MOSFET ----------------
    t = time.time()
    p_p = p_n.mirrored()
    dev_p = create_device(p_p)
    vg_p = [-v for v in sub]
    c_p = mz.sweep_id_vg(dev_p, vg_p, -nrm["linear_Vds_V"])
    timings["p_device_s"] = time.time() - t
    cc_p = _extract_cc(c_p, cfg, -1, h)
    p_ids = _current(c_p)
    neg_ok = bool(not np.ma.getmaskarray(p_ids).any() and np.all(p_ids < 0.0))
    checks.append(
        {
            "check": "f_p_device_id_negative_all_points",
            "measured": neg_ok,
            "tolerance": True,
            "pass": neg_ok,
            "note": "",
        }
    )
    vth_p = cc_p["Vth_V"]
    checks.append(
        {
            "check": "f_p_device_vth_negative",
            "measured": vth_p,
            "tolerance": "< 0",
            "pass": vth_p is not None and vth_p < 0,
            "note": f"status {cc_p['status']}",
        }
    )
    checks.append(
        _check(
            "f_mirror_vth_sum_V",
            None if vth_p is None or vth_b is None else vth_p + vth_b,
            tol["mirror_vth_V"],
            "Vth_p + Vth_n for the exactly mirrored fixture",
        )
    )
    worst_p: float | None = None
    for k in range(len(sub)):
        a, b = base_sub[k], p_ids[k]
        if np.ma.is_masked(a) or np.ma.is_masked(b) or float(a) == 0.0:
            worst_p = None
            break
        relative = abs(float(a) + float(b)) / abs(float(a))
        worst_p = relative if worst_p is None else max(worst_p, relative)
    checks.append(
        _check("f_mirror_id_max_rel", worst_p, tol["mirror_id_rel"], "|Id_p + Id_n| / |Id_n|")
    )
    dev_p.close()

    # ---------------- L-scaling diagnostic (informational, no pass/fail) ----------------
    if not quick:
        t = time.time()
        rows = []
        for lg in (cfg["device"]["L_g_m"], 2 * cfg["device"]["L_g_m"]):
            pl = replace(p_n, L_g_m=lg)
            dv = create_device(pl)
            c = mz.sweep_id_vg(dv, sub, nrm["linear_Vds_V"])
            ref = _gca_curve(sub, nrm["linear_Vds_V"], pl)
            s = _current(c)
            rows.append(
                {
                    "L_g_nm": lg * 1e9,
                    "devsim_over_gca": [
                        None if np.ma.is_masked(s[i]) or ref[i] == 0.0 else float(s[i]) / ref[i]
                        for i in range(len(sub))
                    ],
                }
            )
            dv.close()
        out["L_scaling_diagnostic"] = {
            "vg_V": sub,
            "rows": rows,
            "note": "informational, not pass/fail: DEVSIM/GCA ratio versus L",
        }
        timings["L_scaling_s"] = time.time() - t
    timings["total_s"] = time.time() - t_all
    out["timings_s"] = timings
    out["all_pass"] = all(c["pass"] for c in checks)
    out["status"] = "passed" if out["all_pass"] else "failed"
    return out


def _counts(c: dict[str, Any]) -> dict[str, int]:
    ps = c["point_status"]
    return {
        "OK": ps.count("OK"),
        "NONCONVERGED": ps.count("NONCONVERGED"),
        "FAILED": ps.count("FAILED"),
        "n": len(ps),
    }


def _gca_curve_vd(vg: float, vds: list[float], p: Any) -> np.ndarray:
    return np.array([ana.id_gca(vg, v, p) for v in vds])


def format_table(res: dict[str, Any]) -> str:
    lines = ["| check | measured | tolerance | pass |", "|---|---|---|---|"]
    for c in res["checks"]:
        m = c["measured"]
        ms = "None" if m is None else (f"{m:.4g}" if isinstance(m, float) else str(m))
        ts = f"{c['tolerance']:.3g}" if isinstance(c["tolerance"], float) else str(c["tolerance"])
        lines.append(f"| {c['check']} | {ms} | {ts} | {'PASS' if c['pass'] else 'FAIL'} |")
    return "\n".join(lines)


def _backend_failure(
    status: Literal["failed", "unavailable"],
    version: str | None,
    reason: str,
    quick: bool,
    config_hash: str | None,
) -> dict[str, Any]:
    return {
        "status": status,
        "all_pass": False,
        "is_fixture": True,
        "fidelity": "F0",
        "classification": "assumed",
        "mode": "quick" if quick else "full",
        "backend": {"name": "devsim", "version": version, "reason": reason},
        "config_hash": config_hash,
        "checks": None,
        "sweeps": None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="use the reduced fixture sweeps")
    parser.add_argument("--json", dest="report_path", type=Path, help="save to a new report file")
    args = parser.parse_args(argv)
    if args.report_path is not None:
        if not args.report_path.parent.is_dir():
            parser.error("the report directory must exist")
        if args.report_path.exists():
            parser.error("the report file already exists")
    config_hash = version = payload = None
    try:
        cfg = mz.load_config()
        config_hash = ext.config_hash(cfg)
        available, detail = mz.devsim_status()
        if available:
            version = detail
            report = run_study(cfg=cfg, quick=args.quick)
            if args.report_path is not None:
                payload = json.dumps(report, indent=2, allow_nan=False) + "\n"
            print(format_table(report))
        else:
            report = _backend_failure("unavailable", None, detail, args.quick, config_hash)
            print(f"DEVSIM unavailable: {detail}")
    except Exception as exc:
        # The CLI records fatal failures. Continuation only retries DEVSIM's own errors.
        traceback.print_exc()
        report = _backend_failure("failed", version, str(exc), args.quick, config_hash)
        payload = None
    if args.report_path is not None:
        if payload is None:
            payload = json.dumps(report, indent=2, allow_nan=False) + "\n"
        with args.report_path.open("x", encoding="utf-8") as file:
            file.write(payload)
    print(f"Fixture status: {report['status']}")
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
