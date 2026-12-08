"""Pre-registered follow-ups (a)-(d) to the frozen z-y DEVSIM MOSFET record (ADR 0006, PR #39).

Fidelity F0, classical, assumed fixture (`is_fixture: true`). Every tolerance, window, control and
the mobility model is in `mosfet_zy_deviations_config.json`, committed before the first run
(see docs/software/DEVSIM_MOSFET_ZY.md, section Deviation register). Nothing is tuned here; a
failed check is reported as a failed check. A missing value is `None` with a status.

Items
  a  absolute floor for |Id + Is| from separate numerical-resolution controls, then the mixed bound
  b  fresh gate lengths with internal-voltage (quasi-Fermi) extraction for Id-Vg at Vds = 0.8 V
  c  series access resistance fitted on low-field runs only, applied to held-out Id-Vd
  d  separate fixture with Philips surface mobility, max-gm extraction

Run: `uv run --locked python tcad/devsim/mosfet_zy_deviations.py --json report.json [--only a,b]`.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
import traceback
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import numpy as np
from scipy.interpolate import CubicSpline, RectBivariateSpline
from scipy.optimize import brentq, minimize_scalar

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "mosfet_zy_deviations_config.json"
PARENT_BLOB = "a66bb891afbb5308634fab638f66da61751e3501"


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
study = _load("mosfet_zy_study")


# ------------------------------------------------------------------------------------ config
def git_blob_sha1(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()  # noqa: S324


def load_configs() -> tuple[dict[str, Any], dict[str, Any]]:
    """Parent (frozen) config and this registration. Refuses a parent that is not blob a66bb89."""
    parent_path = HERE / "mosfet_zy_config.json"
    if git_blob_sha1(parent_path) != PARENT_BLOB:
        raise RuntimeError("parent config is not the frozen blob a66bb89")
    reg = json.loads(CONFIG_PATH.read_text())
    if reg.get("is_fixture") is not True or reg.get("classification") != "assumed":
        raise ValueError("registration must be an assumed fixture")
    return json.loads(parent_path.read_text()), reg


def config_sha256(reg: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(reg, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def grid(spec: dict[str, Any]) -> list[float]:
    n = (
        round((spec["stop"] - spec["start"]) / spec["step"]) + 1
        if "step" in spec
        else spec["n_points"]
    )
    return [
        round(spec["start"] + (spec["stop"] - spec["start"]) * k / (n - 1), 10) for k in range(n)
    ]


def _row(
    check: str, measured: float | None, criterion: str, passed: bool, note: str = ""
) -> dict[str, Any]:
    ok = measured is not None and math.isfinite(measured) and bool(passed)
    return {
        "check": check,
        "measured": None if measured is None or not math.isfinite(measured) else float(measured),
        "criterion": criterion,
        "pass": ok,
        "note": note,
    }


def _lst(a: Any) -> list[float | None]:
    m = np.ma.asarray(a)
    mask = np.ma.getmaskarray(m)
    return [None if mask[i] else float(m.data[i]) for i in range(len(m))]


# ------------------------------------------------------------------------- tabulated analytic GCA
class GcaTable:
    """Id(Vg, Vds) of `ana.id_n` for L_g = 1 m scaling, tabulated and interpolated (items b, c).

    Id = (mu / L) * integral_0^Vds Qn(Vg, v) dv. Qn is tabulated from the frozen analytic module,
    integrated in v by a cubic-spline antiderivative and interpolated bicubically in (Vg, Vds).
    """

    def __init__(self, params: Any, spec: dict[str, Any]) -> None:
        self.p = params
        self.vg = np.arange(spec["vg_range_V"][0], spec["vg_range_V"][1] + 1e-9, spec["vg_step_V"])
        self.v = np.arange(spec["v_range_V"][0], spec["v_range_V"][1] + 1e-9, spec["v_step_V"])
        tab = np.zeros((len(self.vg), len(self.v)))
        for i, vg in enumerate(self.vg):
            q = np.array([ana.inversion_charge(float(vg), float(v), params) for v in self.v])
            tab[i] = CubicSpline(self.v, q).antiderivative()(self.v)
        self._tab = tab * params.mu_channel_m2_Vs  # per unit 1/L
        self._spl = RectBivariateSpline(self.vg, self.v, self._tab, kx=3, ky=3)

    def id_A_per_m(self, vg: float, vds: float, l_g_m: float) -> float:
        if vds <= 0.0:
            return 0.0
        if not (self.vg[0] <= vg <= self.vg[-1] and vds <= self.v[-1] + 1e-12):
            raise ValueError(f"GCA table domain exceeded at Vg={vg}, Vds={vds}")
        return float(self._spl(vg, vds, grid=False)) / l_g_m

    def series_current(self, vg: float, vds: float, r_ohm_m: float, l_g_m: float) -> float:
        """I = GCA(vg - I Rs, vds - I (Rs + Rd)), Rs = Rd = R/2, solved by bracketing."""
        i_max = self.id_A_per_m(vg, vds, l_g_m)
        if r_ohm_m == 0.0 or i_max == 0.0:
            return i_max

        def f(i: float) -> float:
            vg_i = max(vg - 0.5 * r_ohm_m * i, float(self.vg[0]))
            return self.id_A_per_m(vg_i, max(vds - r_ohm_m * i, 0.0), l_g_m) - i

        return float(brentq(f, 0.0, i_max, xtol=1e-14, rtol=1e-12))


def table_accuracy(table: GcaTable, spec: dict[str, Any], l_g_m: float) -> dict[str, Any]:
    pairs = [(0.55, 0.05), (0.8, 0.05), (1.1, 0.05), (0.6, 0.8), (0.9, 0.5), (1.1, 1.0)]
    rows = []
    for vg, vds in pairs:
        direct = ana.id_gca(vg, vds, table.p)  # table.p carries L_g = l_g_m
        tab = table.id_A_per_m(vg, vds, l_g_m)
        rows.append(
            {
                "vg_V": vg,
                "vds_V": vds,
                "direct": direct,
                "table": tab,
                "rel_err": abs(tab / direct - 1.0),
            }
        )
    worst = max(r["rel_err"] for r in rows)
    return {
        "rows": rows,
        "max_rel_err": worst,
        "gate": spec["accuracy_gate_rel"],
        "pass": worst <= spec["accuracy_gate_rel"],
    }


# ------------------------------------------------------------------------------- sweep helpers
def _id_vg_with_internal(
    dev: Any, vg_grid: list[float], vd: float, x_src_m: float, x_drn_m: float
) -> dict[str, Any]:
    """Id-Vg at fixed vd, with per-point status and quasi-Fermi potentials at the gate edges."""
    n = len(vg_grid)
    rec: dict[str, list[Any]] = {k: [None] * n for k in ("id", "is", "phi_s", "phi_d")}
    status = ["NONCONVERGED"] * n
    ok0 = dev.goto(vg_grid[0], 0.0) and dev.goto(vg_grid[0], vd)
    for i, vg in enumerate(vg_grid):
        good = ok0 if i == 0 else dev.advance(vg, vd)
        if not good:
            continue
        pt = dev.point()
        if not (math.isfinite(pt["id_A_per_m"]) and math.isfinite(pt["is_A_per_m"])):
            status[i] = "FAILED"
            continue
        rec["id"][i], rec["is"][i] = pt["id_A_per_m"], pt["is_A_per_m"]
        rec["phi_s"][i] = dev.quasi_fermi_V(x_src_m)["phi_n_V"]
        rec["phi_d"][i] = dev.quasi_fermi_V(x_drn_m)["phi_n_V"]
        status[i] = "OK"
    return {"vg_V": vg_grid, "vd_V": vd, "status": status, **rec}


def _max_rel(pairs: list[tuple[float, float]]) -> float | None:
    return max((abs(a / b - 1.0) for a, b in pairs), default=None)


# ------------------------------------------------------------------------------------- item (a)
def run_a(
    parent: dict[str, Any], reg: dict[str, Any], stack: ExitStack, log: Any
) -> dict[str, Any]:
    spec = reg["a_conservation"]
    ctl = spec["controls"]
    p = mz.params_from_config(parent)
    vgs = ctl["vg_V"]
    nrm = parent["normalisation"]
    i0_crit = (
        ext.criterion_current_A(nrm["I0_per_W_over_L_A"], nrm["W_eff_m"], parent["device"]["L_g_m"])
        / nrm["W_eff_m"]
    )
    t0 = time.time()
    dev = mz.MosfetZY(p)
    stack.callback(dev.close)

    # C1 equilibrium
    c1 = []
    for vg in vgs:
        ok = dev.goto(vg, 0.0)
        pt = dev.point() if ok else None
        c1.append(
            {
                "vg_V": vg,
                "ok": ok,
                "id": None if pt is None else pt["id_A_per_m"],
                "is": None if pt is None else pt["is_A_per_m"],
            }
        )
    c1_ok = all(r["ok"] for r in c1)
    c1_measure = max(
        (max(abs(r["id"]), abs(r["is"]), abs(r["id"] + r["is"])) for r in c1 if r["ok"]),
        default=None,
    )
    # C2 reversal at vd, C3 solver precision on the ascending pass
    vd = ctl["C2_bias_reversal"]["vd_V"]
    c3 = ctl["C3_solver_precision"]
    levels = c3["tight_relative_error_levels"]
    ok_up = dev.goto(vgs[0], 0.0) and dev.goto(vgs[0], vd)
    up: list[dict[str, Any]] = []
    for i, vg in enumerate(vgs):
        ok = ok_up if i == 0 else dev.advance(vg, vd)
        row: dict[str, Any] = {"vg_V": vg, "ok": ok}
        if ok:
            b = dev.point()
            row.update(id=b["id_A_per_m"], is_=b["is_A_per_m"], tight={})
            for lev in levels:
                conv = dev.resolve(lev, c3["maximum_iterations"])
                if conv:
                    t = dev.point()
                    row["tight"][str(lev)] = {
                        "converged": True,
                        "id": t["id_A_per_m"],
                        "is": t["is_A_per_m"],
                    }
                else:
                    row["tight"][str(lev)] = {"converged": False}
        up.append(row)
    down: list[dict[str, Any]] = []
    for vg in reversed(vgs):
        ok = dev.advance(vg, vd)
        row = {"vg_V": vg, "ok": ok}
        if ok:
            b = dev.point()
            row.update(id=b["id_A_per_m"], is_=b["is_A_per_m"])
        down.append(row)
    down_by_vg = {r["vg_V"]: r for r in down}
    c2_terms: list[float] = []
    c2_ok = True
    for r in up:
        d = down_by_vg[r["vg_V"]]
        if not (r["ok"] and d["ok"]):
            c2_ok = False
            continue
        c2_terms += [abs(r["id"] - d["id"]), abs((r["id"] + r["is_"]) - (d["id"] + d["is_"]))]
    c2_measure = max(c2_terms) if c2_terms else None
    c3_terms: list[float] = []
    n_conv = 0
    for r in up:
        if not r["ok"]:
            continue
        for tt in r["tight"].values():
            if tt["converged"]:
                n_conv += 1
                c3_terms += [
                    abs(tt["id"] - r["id"]),
                    abs((tt["id"] + tt["is"]) - (r["id"] + r["is_"])),
                ]
    c3_measure = max(c3_terms) if c3_terms else None
    controls_ok = c1_ok and c2_ok and n_conv > 0
    measures = [m for m in (c1_measure, c2_measure, c3_measure) if m is not None]
    fr = spec["floor_rule"]
    a_floor = fr["safety_factor"] * max(measures) if controls_ok and measures else None
    guard = 1.0e-3 * i0_crit
    guard_ok = a_floor is not None and a_floor <= guard
    t_ctl = time.time() - t0
    log(
        f"[a] controls done {t_ctl:.0f}s: C1={c1_measure} C2={c2_measure} C3={c3_measure} "
        f"floor={a_floor} guard={guard:.3g}"
    )
    dev.close()

    # Evaluation set: the frozen five sweeps (floor is already fixed above).
    t1 = time.time()
    g = study.grids(parent)
    sw = parent["sweeps"]
    dev = mz.MosfetZY(p)
    stack.callback(dev.close)
    curves: dict[str, dict[str, Any]] = {
        "idvg_low": mz.sweep_id_vg(dev, g["vg"], nrm["linear_Vds_V"]),
        "idvg_high": mz.sweep_id_vg(dev, g["vg"], nrm["high_Vds_V"]),
    }
    for vgv in sw["idvd_vg_V"]:
        dev.goto(vgv, 0.0)
        curves[f"idvd_vg{vgv}"] = mz.sweep_id_vd(dev, g["vd"], vgv)
    dev.close()
    pts: list[dict[str, Any]] = []
    n_gap = 0
    for label, c in curves.items():
        n_gap += len(c["point_status"]) - c["point_status"].count("OK")
        s = c["currents_A_per_m"]
        if s is None:
            continue
        for i in range(len(c["point_status"])):
            if np.ma.is_masked(s["id_A_per_m"][i]):
                continue
            a_, b_ = float(s["id_A_per_m"][i]), float(s["is_A_per_m"][i])
            pts.append({"where": f"{label}[{i}]", "id": a_, "is": b_, "r": abs(a_ + b_)})
    rel = parent["tolerances"]["conservation_rel"]
    metric = None
    worst_where = ""
    rel_worst = None
    rel_where = ""
    near_cutoff: dict[str, Any] = {}
    if a_floor is not None:
        for q in pts:
            m = q["r"] / (a_floor + rel * abs(q["id"]))
            if metric is None or m > metric:
                metric, worst_where = m, q["where"]
    for q in pts:
        if q["id"] != 0.0:
            r_ = q["r"] / abs(q["id"])
            if rel_worst is None or r_ > rel_worst:
                rel_worst, rel_where = r_, q["where"]
    for k in range(5):
        sel = [q["r"] / abs(q["id"]) for q in pts if abs(q["id"]) >= i0_crit * 10.0**-k]
        near_cutoff[f"abs_Id_ge_I0_1e-{k}"] = {"n": len(sel), "max_rel": max(sel, default=None)}
    abs_max = max((q["r"] for q in pts), default=None)
    t_eval = time.time() - t1
    checks = [
        _row(
            "a1_controls_and_floor_established",
            a_floor,
            "controls complete and A_floor finite",
            controls_ok,
            f"C1 {c1_measure}, C2 {c2_measure}, C3 {c3_measure}, converged tight solves {n_conv}",
        ),
        _row("a2_floor_non_vacuity_guard_A_per_m", a_floor, f"A_floor <= {guard:.4g}", guard_ok),
        _row(
            "a3_mixed_bound_max_ratio",
            metric,
            "max |Id+Is| / (A_floor + 1e-3 |Id|) <= 1.0",
            metric is not None and guard_ok and metric <= 1.0,
            worst_where,
        ),
        _row("a4_convergence_gaps", float(n_gap), "0 gaps", n_gap == 0),
    ]
    return {
        "checks": checks,
        "controls": {
            "I0_crit_A_per_m": i0_crit,
            "C1_equilibrium": {"rows": c1, "measure_A_per_m": c1_measure},
            "C2_bias_reversal": {"up": up, "down": down, "measure_A_per_m": c2_measure},
            "C3_solver_precision": {
                "levels": levels,
                "measure_A_per_m": c3_measure,
                "n_converged_tight_solves": n_conv,
            },
            "A_floor_A_per_m": a_floor,
            "safety_factor": fr["safety_factor"],
            "guard_A_per_m": guard,
        },
        "original_relative_residual": {
            "max_rel": rel_worst,
            "where": rel_where,
            "frozen_tolerance": rel,
            "near_cutoff": near_cutoff,
            "max_abs_Id_plus_Is_A_per_m": abs_max,
            "n_points": len(pts),
        },
        "evaluation_point_status": {k: list(c["point_status"]) for k, c in curves.items()},
        "timings_s": {"controls": t_ctl, "evaluation": t_eval},
    }


# ------------------------------------------------------------------------------------- item (b)
def run_b(
    parent: dict[str, Any], reg: dict[str, Any], table: GcaTable, stack: ExitStack, log: Any
) -> dict[str, Any]:
    spec = reg["b_length_series"]
    tol = spec["tolerances"]["internal_voltage_max_rel"]
    vgs = grid(spec["vg_grid_V"])
    vds = spec["vds_V"]
    nrm = parent["normalisation"]
    i0 = nrm["I0_per_W_over_L_A"]
    checks: list[dict[str, Any]] = []
    out: dict[str, Any] = {"lengths": {}}
    devs: dict[float, float | None] = {}
    t0 = time.time()
    for lg in spec["lengths_m"]:
        t = time.time()
        p = mz.params_from_config(parent, L_g_m=lg)
        ls = p.L_sd_m
        # GCA constant-current Vth (L independent: both Id and the criterion scale as 1/L)
        crit = i0 / lg
        vth_ref = brentq(
            lambda v, lg=lg, crit=crit: (
                math.log(table.id_A_per_m(v, nrm["linear_Vds_V"], lg)) - math.log(crit)
            ),
            0.2,
            0.6,
        )
        evaluable = vth_ref + 0.2 <= vgs[0] + 1e-12
        dev = mz.MosfetZY(p)
        stack.callback(dev.close)
        res = _id_vg_with_internal(dev, vgs, vds, ls, ls + lg)
        # boundary check of the quasi-Fermi extraction, at the last converged bias
        bc = {
            "source_contact_phi_n_V": dev.quasi_fermi_V(0.0)["phi_n_V"],
            "drain_contact_phi_n_V": dev.quasi_fermi_V(2 * ls + lg)["phi_n_V"],
            "drain_bias_V": vds,
        }
        bc_ok = (
            abs(bc["source_contact_phi_n_V"]) <= 1e-6
            and abs(bc["drain_contact_phi_n_V"] - vds) <= 1e-6
        )
        mesh = dev.mesh_quality()
        dev.close()
        unc: list[tuple[float, float]] = []
        cor: list[tuple[float, float]] = []
        rows = []
        for i, vg in enumerate(vgs):
            if res["status"][i] != "OK":
                rows.append({"vg_V": vg, "status": res["status"][i]})
                continue
            idv = res["id"][i]
            vds_int = res["phi_d"][i] - res["phi_s"][i]
            vgs_int = vg - res["phi_s"][i]
            ref_u = table.id_A_per_m(vg, vds, lg)
            ref_c = table.id_A_per_m(vgs_int, vds_int, lg)
            unc.append((idv, ref_u))
            cor.append((idv, ref_c))
            rows.append(
                {
                    "vg_V": vg,
                    "status": "OK",
                    "id": idv,
                    "gca_uncorrected": ref_u,
                    "gca_internal": ref_c,
                    "vds_int_V": vds_int,
                    "vgs_int_V": vgs_int,
                    "ratio_uncorrected": idv / ref_u,
                    "ratio_internal": idv / ref_c,
                }
            )
        n_ok = len(cor)
        dev_u, dev_c = _max_rel(unc), _max_rel(cor)
        complete = n_ok == len(vgs) and evaluable and bc_ok
        devs[lg] = dev_c if complete else None
        out["lengths"][f"{lg * 1e9:.0f}nm"] = {
            "L_g_m": lg,
            "vth_gca_cc_V": vth_ref,
            "evaluable": evaluable,
            "boundary_check": bc,
            "boundary_check_pass": bc_ok,
            "max_rel_uncorrected": dev_u,
            "max_rel_internal": dev_c,
            "n_ok": n_ok,
            "rows": rows,
            "mesh": mesh,
            "runtime_s": time.time() - t,
        }
        nm = f"{lg * 1e9:.0f} nm"
        idx = "b1" if lg == spec["lengths_m"][0] else "b2"
        checks.append(
            _row(
                f"{idx}_internal_voltage_max_rel_{nm.replace(' ', '')}",
                dev_c,
                f"<= {tol}",
                complete and dev_c is not None and dev_c <= tol,
                f"uncorrected {dev_u}; evaluable={evaluable}; boundary_check={bc_ok}; "
                f"{n_ok}/{len(vgs)} points",
            )
        )
        log(f"[b] L={nm}: uncorrected {dev_u} internal {dev_c} ({time.time() - t:.0f}s)")
    d450, d900 = devs[spec["lengths_m"][0]], devs[spec["lengths_m"][1]]
    checks.append(
        _row(
            "b3_trend_900_not_worse_than_450",
            None if d900 is None or d450 is None else d900 - d450,
            "dev(900) - dev(450) <= 0",
            d900 is not None and d450 is not None and d900 <= d450,
        )
    )
    out["checks"] = checks
    out["timings_s"] = {"total": time.time() - t0}
    return out


# ------------------------------------------------------------------------------------- item (c)
def fit_access_resistance(
    table: GcaTable, data: list[dict[str, float]], l_g_m: float, spec: dict[str, Any]
) -> dict[str, Any]:
    """Fit R on low-field points only. Rejects any point above the registered Vds limit."""
    vmax = spec["fit_data_low_field"]["max_vds_allowed_in_fit_V"]
    if any(q["vds_V"] > vmax + 1e-12 for q in data):
        raise ValueError("hold-out violation: fit point above the registered low-field limit")
    if not data:
        raise ValueError("no fit data")

    def cost(r: float) -> float:
        return float(
            sum(
                (
                    math.log(table.series_current(q["vg_V"], q["vds_V"], r, l_g_m))
                    - math.log(q["id"])
                )
                ** 2
                for q in data
            )
        )

    res = minimize_scalar(cost, bounds=(0.0, 1.0e-4), method="bounded", options={"xatol": 1e-9})
    r = float(res.x)
    resid = [
        math.log(table.series_current(q["vg_V"], q["vds_V"], r, l_g_m) / q["id"]) for q in data
    ]
    return {
        "R_ohm_m": r,
        "cost": float(res.fun),
        "max_abs_log_residual": max(abs(x) for x in resid),
        "interior": 1e-8 < r < 1.0e-4 - 1e-8,
        "n_points": len(data),
    }


def run_c(
    parent: dict[str, Any], reg: dict[str, Any], table: GcaTable, stack: ExitStack, log: Any
) -> dict[str, Any]:
    spec = reg["c_access_resistance"]
    fit_spec = spec["fit_data_low_field"]
    lg = parent["device"]["L_g_m"]
    p = mz.params_from_config(parent)
    t0 = time.time()
    dev = mz.MosfetZY(p)
    stack.callback(dev.close)
    vgs = grid(fit_spec["vg_grid_V"])
    low: list[dict[str, Any]] = []
    fit_data: list[dict[str, float]] = []
    for vds in fit_spec["vds_V"]:
        c = mz.sweep_id_vg(dev, vgs, vds)
        s = c["currents_A_per_m"]
        for i, vg in enumerate(vgs):
            ok = c["point_status"][i] == "OK"
            low.append(
                {
                    "vg_V": vg,
                    "vds_V": vds,
                    "status": c["point_status"][i],
                    "id": float(s["id_A_per_m"][i]) if ok else None,
                }
            )
            if ok:
                fit_data.append({"vg_V": vg, "vds_V": vds, "id": float(s["id_A_per_m"][i])})
    n_expected = len(vgs) * len(fit_spec["vds_V"])
    fit = fit_access_resistance(table, fit_data, lg, spec)
    r_fit = fit["R_ohm_m"]
    frozen_at = time.time()  # R is fixed here, before any held-out sweep runs
    log(
        f"[c] R_fit={r_fit:.4g} ohm m, {len(fit_data)}/{n_expected} points "
        f"({time.time() - t0:.0f}s)"
    )
    # ---- held-out Id-Vd (run only after the fit above) ----
    ho = spec["hold_out"]
    vds_grid = grid(ho["vd_grid_V"])
    rows: dict[str, Any] = {}
    unc: list[float] = []
    cor: list[float] = []
    where_u = where_c = ""
    n_gap = 0
    for vgv in ho["vg_V"]:
        dev.goto(vgv, 0.0)
        c = mz.sweep_id_vd(dev, vds_grid, vgv)
        s = c["currents_A_per_m"]
        n_gap += len(c["point_status"]) - c["point_status"].count("OK")
        pr = []
        for i, vd in enumerate(vds_grid):
            if vd == 0.0 or c["point_status"][i] != "OK":
                continue
            idv = float(s["id_A_per_m"][i])
            r_u = table.id_A_per_m(vgv, vd, lg)
            r_c = table.series_current(vgv, vd, r_fit, lg)
            du, dc = abs(idv / r_u - 1.0), abs(idv / r_c - 1.0)
            pr.append(
                {
                    "vd_V": vd,
                    "id": idv,
                    "model_uncorrected": r_u,
                    "model_corrected": r_c,
                    "dev_uncorrected": du,
                    "dev_corrected": dc,
                }
            )
            if not unc or du > max(unc):
                where_u = f"Vg={vgv} Vd={vd}"
            if not cor or dc > max(cor):
                where_c = f"Vg={vgv} Vd={vd}"
            unc.append(du)
            cor.append(dc)
        rows[f"vg{vgv}"] = {"points": pr, "status": list(c["point_status"])}
    dev.close()
    tol = spec["tolerances"]["corrected_max_rel"]
    mu_, mc_ = (max(unc) if unc else None), (max(cor) if cor else None)
    guards = n_gap == 0 and len(fit_data) == n_expected and fit["interior"]
    checks = [
        _row(
            "c0_fit_valid",
            r_fit,
            "R interior to (0, 1e-4) ohm m and 24/24 low-field points",
            guards,
            f"{len(fit_data)}/{n_expected} points, interior={fit['interior']}, "
            f"gaps in hold-out {n_gap}",
        ),
        _row(
            "c1_corrected_idvd_max_rel",
            mc_,
            f"<= {tol}",
            guards and mc_ is not None and mc_ <= tol,
            f"worst {where_c}; uncorrected {mu_} at {where_u}",
        ),
        _row(
            "c2_corrected_not_worse_than_uncorrected",
            None if mc_ is None or mu_ is None else mc_ - mu_,
            "corrected - uncorrected <= 0",
            mc_ is not None and mu_ is not None and mc_ <= mu_,
        ),
    ]
    return {
        "checks": checks,
        "R_fit": fit,
        "low_field_points": low,
        "hold_out": rows,
        "fit_frozen_before_holdout": True,
        "fit_frozen_unix_s": frozen_at,
        "timings_s": {"total": time.time() - t0},
    }


# ------------------------------------------------------------------------------------- item (d)
def _gm_cc(curve: dict[str, Any], parent: dict[str, Any], vds: float, h: str) -> dict[str, Any]:
    nrm = parent["normalisation"]
    cur = study._current(curve)
    return {
        "max_gm": ext.extract_vth_max_gm(
            curve["sweep_V"],
            cur,
            polarity=1,
            vds_V=vds,
            window=parent["sweeps"]["gm_fit_window_points"],
        ),
        "cc": ext.extract_vth_constant_current(
            curve["sweep_V"],
            cur,
            polarity=1,
            i0_per_w_over_l_A=nrm["I0_per_W_over_L_A"],
            w_eff_m=nrm["W_eff_m"],
            l_g_m=parent["device"]["L_g_m"],
            cfg_hash=h,
        ),
    }


def run_d(
    parent: dict[str, Any], reg: dict[str, Any], stack: ExitStack, log: Any
) -> dict[str, Any]:
    spec = reg["d_mobility_rolloff"]
    sw = spec["sweep"]
    vgs = grid(sw["vg_grid_V"])
    vds = sw["vds_V"]
    p = mz.params_from_config(parent)
    h = ext.config_hash(parent)
    t0 = time.time()
    res: dict[str, Any] = {}
    curves: dict[str, Any] = {}
    for name, mob in (("philips_surface", "philips_surface"), ("constant_control", "constant")):
        t = time.time()
        dev = mz.MosfetZY(p, mobility=mob)
        stack.callback(dev.close)
        c = mz.sweep_id_vg(dev, vgs, vds)
        dev.close()
        curves[name] = c
        res[name] = {
            **_gm_cc(c, parent, vds, h),
            "n_ok": c["point_status"].count("OK"),
            "point_status": list(c["point_status"]),
            "id_A_per_m": _lst(study._current(c)),
            "runtime_s": time.time() - t,
        }
        log(
            f"[d] {name}: gm {res[name]['max_gm']['status']} {res[name]['max_gm'].get('Vth_V')} "
            f"cc {res[name]['max_gm'] and res[name]['cc']['Vth_V']} ({time.time() - t:.0f}s)"
        )
    gm = res["philips_surface"]["max_gm"]
    ctl = res["constant_control"]["max_gm"]
    win = gm.get("fit_window_V")
    n_all = res["philips_surface"]["n_ok"] + res["constant_control"]["n_ok"]
    resid = gm.get("residual")
    checks = [
        _row(
            "d1_max_gm_status_OK",
            None if gm["Vth_V"] is None else gm["Vth_V"],
            "status OK",
            gm["status"] == "OK",
            f"status {gm['status']} {gm.get('reason', '')}",
        ),
        _row(
            "d2_peak_margin_window_V",
            None if win is None else win[0],
            "window start >= 0.2 V and end <= 2.3 V",
            win is not None and win[0] >= 0.2 - 1e-9 and win[1] <= 2.3 + 1e-9,
            f"window {win}",
        ),
        _row("d3_fit_residual", resid, "<= 0.02", resid is not None and resid <= 0.02),
        _row(
            "d4_constant_control_status_AMBIGUOUS",
            float(ctl["status"] == "AMBIGUOUS"),
            "constant-mobility max-gm status AMBIGUOUS",
            ctl["status"] == "AMBIGUOUS",
            f"status {ctl['status']} {ctl.get('reason', '')} Vth {ctl['Vth_V']}",
        ),
        _row(
            "d5_all_points_converged",
            float(n_all),
            f"{2 * len(vgs)} of {2 * len(vgs)}",
            n_all == 2 * len(vgs),
        ),
    ]
    ph, cn = res["philips_surface"], res["constant_control"]
    mu_ratio = None
    try:
        i1 = vgs.index(1.1)
        a, b = ph["id_A_per_m"][i1], cn["id_A_per_m"][i1]
        mu_ratio = None if a is None or b is None else a / b
    except ValueError:
        pass
    info = {
        "vth_max_gm_V": gm["Vth_V"],
        "vth_cc_V": ph["cc"]["Vth_V"],
        "vth_difference_V": None
        if gm["Vth_V"] is None or ph["cc"]["Vth_V"] is None
        else gm["Vth_V"] - ph["cc"]["Vth_V"],
        "id_ratio_philips_over_constant_at_1p1V": mu_ratio,
        "constant_control_cc_Vth_V": cn["cc"]["Vth_V"],
    }
    from devsim.python_packages import Klaassen  # defaults read from the installed package

    pk = Path(Klaassen.__file__)
    return {
        "checks": checks,
        "devices": res,
        "informational": info,
        "mobility_source": {
            "file": pk.name,
            "sha256": hashlib.sha256(pk.read_bytes()).hexdigest(),
            "registered_sha256": spec["mobility_model"]["parameters"]
            .split("sha256 ")[-1]
            .rstrip("."),
        },
        "timings_s": {"total": time.time() - t0},
    }


# ------------------------------------------------------------------------------------- driver
def run(only: str, log: Any = print) -> dict[str, Any]:
    parent, reg = load_configs()
    items = {s.strip() for s in only.split(",") if s.strip()}
    out: dict[str, Any] = {
        "registration_sha256": config_sha256(reg),
        "parent_blob": PARENT_BLOB,
        "parent_config_hash": ext.config_hash(parent),
        "backend": {"name": "devsim", "version": mz.devsim_status()[1]},
        "fidelity": "F0",
        "is_fixture": True,
        "classification": "assumed",
        "quantum_confinement": "classical_only",
        "items": {},
        "checks": [],
    }
    t_all = time.time()
    with ExitStack() as stack:
        table: GcaTable | None = None
        if items & {"b", "c"}:
            t = time.time()
            p = mz.params_from_config(parent)
            table = GcaTable(p, reg["gca_table"])
            acc = table_accuracy(table, reg["gca_table"], p.L_g_m)
            out["gca_table"] = {**acc, "build_s": time.time() - t}
            log(f"[gca] table built, max rel err {acc['max_rel_err']:.2e} ({time.time() - t:.0f}s)")
            if not acc["pass"]:
                out["checks"].append(
                    _row("gca_table_accuracy", acc["max_rel_err"], f"<= {acc['gate']}", False)
                )
                items -= {"b", "c"}
        for key, fn in (
            ("a", lambda: run_a(parent, reg, stack, log)),
            ("b", lambda: run_b(parent, reg, table, stack, log)),
            ("c", lambda: run_c(parent, reg, table, stack, log)),
            ("d", lambda: run_d(parent, reg, stack, log)),
        ):
            if key not in items:
                continue
            res = fn()
            out["items"][key] = res
            out["checks"].extend(res["checks"])
    out["all_pass"] = bool(out["checks"]) and all(c["pass"] for c in out["checks"])
    out["status"] = "passed" if out["all_pass"] else "failed"
    out["total_s"] = time.time() - t_all
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", type=Path, required=True)
    ap.add_argument("--only", default="a,b,c,d")
    a = ap.parse_args(argv)
    ok, ver = mz.devsim_status()
    if not ok:
        a.json.write_text(
            json.dumps({"status": "unavailable", "reason": ver, "checks": None}, indent=2)
        )
        return 1
    try:
        res = run(a.only)
    except Exception as exc:  # report, never default
        traceback.print_exc()
        a.json.write_text(
            json.dumps(
                {"status": "failed", "reason": f"{type(exc).__name__}: {exc}", "checks": None},
                indent=2,
            )
        )
        return 1
    a.json.write_text(json.dumps(res, indent=2, default=lambda o: None))
    for c in res["checks"]:
        print(
            f"{'PASS' if c['pass'] else 'FAIL'}  {c['check']}  measured={c['measured']}  "
            f"criterion={c['criterion']}  {c['note']}"
        )
    print(f"status {res['status']} in {res['total_s']:.0f} s")
    return 0 if res["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
