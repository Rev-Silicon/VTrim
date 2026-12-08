"""G3 single-film mapping (ADR 0006 gate G3): large-signal constant-psi_eff map vs transport.

Fidelity: F1-informed F0 (classical 2D z-y DEVSIM, fixed-polarization film). All values are
fixtures (`is_fixture: true`, `classification: assumed`). Criteria are frozen in
`g3_single_film_config.json` and `docs/software/G3_SINGLE_FILM.md` (committed before any run).
`route_p_zy.py` and `mosfet_zy.py` are imported, never edited.

Primary map M1 (gated): for the case geometry with film polarization dP, find the gate bias Vg*
that restores the baseline flux-weighted psi_eff on the mid-gate column,
psi_eff(Vg*; dP) = psi_eff(Vg_read; 0); dVth_map = Vg* - Vg_read. No linearisation, no K or
alpha_g, no fit; the transport dVth is never an input. Informational: M0 (route-P K map),
M2 (one-sided quadratic), M3 (large-signal dpsi / small-signal alpha_g).
Units: SI at the interface (V, C/m^2); polarization levels in uC/cm^2 (1e-2 C/m^2 each).
"""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
UC = 1.0e-2  # C/m^2 per uC/cm^2


def _load_rp() -> Any:
    key = "route_p_zy_g3"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, HERE / "route_p_zy.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


rp = _load_rp()
zy = rp.zy
ext = rp.ext


def load_g3_config(path: Path | None = None) -> dict[str, Any]:
    return json.loads((path or HERE / "g3_single_film_config.json").read_text())


# ------------------------------------------------------------------------------ pure logic
def secant_root(
    f: Callable[[float], float | None], x0: float, x1: float, tol: float, max_iter: int,
    f0: float | None = None,
) -> dict[str, Any]:  # fmt: skip
    """Secant root find. A failed evaluation (None) gives status EVAL_FAILED, never a value."""
    fa = f(x0) if f0 is None else f0
    if fa is None:
        return {"status": "EVAL_FAILED", "x": None, "iterations": 0, "f": None}
    if abs(fa) <= tol:
        return {"status": "OK", "x": x0, "iterations": 0, "f": fa}
    fb = f(x1)
    if fb is None:
        return {"status": "EVAL_FAILED", "x": None, "iterations": 1, "f": None}
    for k in range(1, max_iter + 1):
        if abs(fb) <= tol:
            return {"status": "OK", "x": x1, "iterations": k, "f": fb}
        if fb == fa:
            return {"status": "ROOT_NOT_CONVERGED", "x": None, "iterations": k, "f": fb}
        x2 = x1 - fb * (x1 - x0) / (fb - fa)
        if not math.isfinite(x2) or abs(x2 - x1) > 1.0:
            return {"status": "ROOT_NOT_CONVERGED", "x": None, "iterations": k, "f": fb}
        x0, fa = x1, fb
        x1 = x2
        v = f(x1)
        if v is None:
            return {"status": "EVAL_FAILED", "x": None, "iterations": k + 1, "f": None}
        fb = v
    if abs(fb) <= tol:
        return {"status": "OK", "x": x1, "iterations": max_iter + 1, "f": fb}
    return {"status": "ROOT_NOT_CONVERGED", "x": None, "iterations": max_iter + 1, "f": fb}


def m2_quadratic(
    k1: float | None, psi_p: float | None, psi_m: float | None, psi0: float | None,
    h_uc: float, alpha: float | None, dP_uC: float,
) -> float | None:  # fmt: skip
    """dVth = -(K1 dP + K2 dP^2)/alpha_g, K2 = (psi(+h) + psi(-h) - 2 psi0)/(2 h^2), SI."""
    if None in (k1, psi_p, psi_m, psi0, alpha) or not alpha:
        return None
    h = h_uc * UC
    k2 = (psi_p + psi_m - 2.0 * psi0) / (2.0 * h * h)  # type: ignore[operator]
    d = dP_uC * UC
    return -(k1 * d + k2 * d * d) / alpha  # type: ignore[operator]


def m3_dpsi(psi_dp: float | None, psi0: float | None, alpha: float | None) -> float | None:
    if None in (psi_dp, psi0, alpha) or not alpha:
        return None
    return -(psi_dp - psi0) / alpha  # type: ignore[operator]


# ----------------------------------------------------------------------------- device runs
def solve_m1(
    case: Any, dP_uC: float, vg_read: float, psi_target: float, g3: dict[str, Any]
) -> dict[str, Any]:
    """M1 root find on a fresh device for (case, dP). Also returns psi_eff(Vg_read; dP) for M3."""
    tol = g3["tolerances"]["root_psi_V"]
    dev = case.device(dP_uC)
    t0 = time.time()
    first: dict[str, float] = {}
    try:

        def f(vg: float) -> float | None:
            if not first:
                r = case._psi_at(dev, vg)
            else:
                r = dev.psi_metrics() if dev.goto(vg, case.vd) else None
            if r is None:
                return None
            if not first:
                first.update(r)
            return float(r["psi_eff_V"]) - psi_target

        sgn = 1.0 if dP_uC > 0 else -1.0
        res = secant_root(f, vg_read, vg_read - 0.05 * sgn, tol, 15)
    finally:
        dev.close()
    out = {
        "status": res["status"], "iterations": res["iterations"], "final_psi_residual_V": res["f"],
        "psi_eff_at_read_V": first.get("psi_eff_V"), "seconds": round(time.time() - t0, 1),
    }  # fmt: skip
    out["dVth_map_V"] = (res["x"] - vg_read) if res["status"] == "OK" else None
    return out


def _run_group(
    name: str, zcfg: dict[str, Any], rcfg: dict[str, Any], g3: dict[str, Any]
) -> dict[str, Any]:
    t0 = time.time()
    grid = g3["dP_grid_uC_cm2"]
    levels = sorted(
        set(grid["core_gated"] + grid["extended_gated_not_required_for_G3"] + grid["identity"])
    )
    ms, films, pol = 1.0, ("top",), 1
    if name in ("n_top", "n_bottom", "p_top", "p_bottom"):
        pol = 1 if name[0] == "n" else -1
        films = ("top",) if name.endswith("top") else ("bottom",)
    elif name == "n_both":
        films, levels = ("top", "bottom"), g3["cases"]["n_both_regression"]["levels_uC_cm2"]
    elif name in ("mesh_coarse", "mesh_fine"):
        ms = g3["cases"]["mesh_levels_n_top"]["mesh_scale"][0 if name == "mesh_coarse" else 1]
        levels = g3["cases"]["mesh_levels_n_top"]["levels_uC_cm2"]
    else:
        raise ValueError(name)
    case = rp.Case(zcfg, rcfg, films, pol, mesh_scale=ms)
    out: dict[str, Any] = {"group": name, "films": list(films), "polarity": pol, "mesh_scale": ms}
    out["locate"] = case.locate()
    out["transport"] = {str(x): case.vth(x) for x in levels}
    v0 = out["transport"]["0.0"].get("Vth_V")
    if v0 is None:
        out["error"] = "baseline Vth unavailable"
        return out
    d0 = case.device(0.0)
    try:
        base = case._psi_at(d0, v0)
    finally:
        d0.close()
    if base is None:
        out["error"] = "baseline psi_eff not converged"
        return out
    out["psi_target_V"] = base["psi_eff_V"]
    out["vg_read_V"] = v0
    if name in ("n_both", "mesh_coarse", "mesh_fine"):
        ka = case.k_alpha(v0) if name == "n_both" else None
    else:
        ka = case.k_alpha(v0)
    out["k_alpha"] = ka
    out["m1"] = {str(x): solve_m1(case, x, v0, base["psi_eff_V"], g3) for x in levels}
    out["seconds"] = round(time.time() - t0, 1)
    return out


def run_group(
    name: str, zcfg: dict[str, Any], rcfg: dict[str, Any], g3: dict[str, Any]
) -> dict[str, Any]:
    t0 = time.time()
    try:
        return _run_group(name, zcfg, rcfg, g3)
    except BaseException as exc:
        return {
            "group": name,
            "error": f"{type(exc).__name__}: {exc}",
            "seconds": round(time.time() - t0, 1),
        }


# ----------------------------------------------------------------------------- evaluation
def tol_ok(measured: float | None, ref: float | None, g3: dict[str, Any]) -> bool | None:
    t = g3["tolerances"]
    if measured is None or ref is None:
        return None
    return rp.tol_ok(
        measured - ref, ref, t["map_abs_V"], t["map_rel"]
    )  # residual vs max(abs, rel*|map|)


def table(g: dict[str, Any], g3: dict[str, Any]) -> list[dict[str, Any]]:
    """Per-level rows: transport, M1, M0, M2, M3 and the A11-rule residual of each (diff vs transport)."""
    if "m1" not in g:
        return []
    v0 = g["transport"].get("0.0", {}).get("Vth_V")
    ka = g.get("k_alpha") or {}
    ok_ka = ka.get("status") == "OK"
    h = g3["mapping"]["informational"]["M2_one_sided_quadratic"]  # documentation only
    del h
    psi = {x: g["m1"][x].get("psi_eff_at_read_V") for x in g["m1"]}
    psi0 = g.get("psi_target_V")
    rows = []
    for x in sorted(g["m1"], key=float):
        dP = float(x)
        tv = g["transport"][x].get("Vth_V")
        tr = None if (tv is None or v0 is None) else tv - v0
        m1 = g["m1"][x].get("dVth_map_V")
        m0 = (
            rp.map_dvth(ka.get("K_psi_V_m2_per_C"), ka.get("alpha_g"), dP, ka.get("status", "NA"))
            if ok_ka
            else None
        )
        m3 = m3_dpsi(psi[x], psi0, ka.get("alpha_g")) if ok_ka else None
        m2 = (
            m2_quadratic(
                ka.get("K_psi_V_m2_per_C"),
                psi.get("0.5"),
                psi.get("-0.5"),
                psi0,
                0.5,
                ka.get("alpha_g"),
                dP,
            )
            if ok_ka and "0.5" in psi and "-0.5" in psi
            else None
        )
        rows.append({
            "dP": dP, "transport_V": tr, "M1_V": m1, "M0_oldK_V": m0, "M2_quad_V": m2, "M3_dpsi_V": m3,
            "M1_residual_V": None if (tr is None or m1 is None) else tr - m1,
            "M0_residual_V": None if (tr is None or m0 is None) else tr - m0,
            "M1_pass": tol_ok(tr, m1, g3), "M0_pass": tol_ok(tr, m0, g3),
            "M2_pass": tol_ok(tr, m2, g3), "M3_pass": tol_ok(tr, m3, g3),
            "m1_status": g["m1"][x]["status"],
        })  # fmt: skip
    return rows


def _row(rows: list[dict[str, Any]], dP: float) -> dict[str, Any] | None:
    return next((r for r in rows if r["dP"] == dP), None)


def _res(cid: str, status: str, measured: Any, note: str = "") -> dict[str, Any]:
    return {"id": cid, "status": status, "measured": measured, "note": note}


def _all(vals: list[bool | None]) -> str:
    if any(v is None for v in vals) or not vals:
        return "NOT_EVALUATED"
    return "PASS" if all(vals) else "FAIL"


def evaluate(res: dict[str, Any], g3: dict[str, Any]) -> list[dict[str, Any]]:  # noqa: C901
    core = g3["dP_grid_uC_cm2"]["core_gated"]
    ext_lv = g3["dP_grid_uC_cm2"]["extended_gated_not_required_for_G3"]
    t = g3["tolerances"]
    tabs = {k: table(v, g3) for k, v in res.items()}
    out: list[dict[str, Any]] = []

    def agree(names: list[str], lvls: list[float]) -> tuple[str, dict[str, Any]]:
        vals: list[bool | None] = []
        meas: dict[str, Any] = {}
        for n in names:
            for x in lvls:
                r = _row(tabs.get(n, []), x)
                vals.append(None if r is None else r["M1_pass"])
                meas[f"{n}@{x}"] = None if r is None else r["M1_residual_V"]
        return _all(vals), meas

    ident = []
    for n in ("n_top", "n_bottom", "p_top", "p_bottom"):
        r = _row(tabs.get(n, []), 0.0)
        ident.append(None if r is None or r["M1_V"] is None else abs(r["M1_V"]) <= t["root_psi_V"])
    out.append(_res("G3A1_identity", _all(ident), None))
    s, m = agree(["n_top", "n_bottom"], core)
    out.append(_res("G3A2_single_film_agreement_n", s, m))
    s, m = agree(["p_top", "p_bottom"], core)
    out.append(_res("G3A3_single_film_agreement_p", s, m))
    s, m = agree(["n_top", "n_bottom", "p_top", "p_bottom"], ext_lv)
    out.append(_res("G3A4_extended_levels", s, m, "reported; not required for G3"))
    s, m = agree(["n_both"], [-1.0, 1.0])
    out.append(_res("G3A5_both_film_regression", s, m))

    mir: list[bool | None] = []
    mm: dict[str, Any] = {}
    for a, b in (("n_top", "n_bottom"), ("p_top", "p_bottom")):
        for x in core + ext_lv:
            ra, rb = _row(tabs.get(a, []), x), _row(tabs.get(b, []), x)
            for key in ("M1_V", "transport_V"):
                va, vb = (None, None) if ra is None or rb is None else (ra[key], rb[key])
                d = None if va is None or vb is None else abs(va - vb)
                mm[f"{a}/{b}@{x}:{key}"] = d
                if x in core:
                    mir.append(None if d is None else d <= t["mirror_top_bottom_V"])
    out.append(_res("G3A6_top_bottom_mirror", _all(mir), mm))

    npm: list[bool | None] = []
    nm: dict[str, Any] = {}
    for side in ("top", "bottom"):
        for x in core:
            rp_, rn = _row(tabs.get(f"p_{side}", []), x), _row(tabs.get(f"n_{side}", []), -x)
            va, vb = (None, None) if rp_ is None or rn is None else (rp_["M1_V"], rn["M1_V"])
            d = None if va is None or vb is None else abs(va + vb)
            nm[f"{side}@{x}"] = d
            npm.append(None if d is None else d <= t["mirror_np_V"])
    out.append(_res("G3A7_np_mirror", _all(npm), nm))

    sg: list[bool | None] = []
    for n in ("n_top", "n_bottom", "p_top", "p_bottom"):
        for x in core:
            r = _row(tabs.get(n, []), x)
            ok = None
            if r is not None and r["M1_V"] is not None and r["transport_V"] is not None:
                want = -math.copysign(1.0, x)
                ok = (
                    math.copysign(1.0, r["M1_V"]) == want
                    and math.copysign(1.0, r["transport_V"]) == want
                )
            sg.append(ok)
    out.append(_res("G3A8_sign", _all(sg), None))

    mesh: list[bool | None] = []
    mmeas: dict[str, Any] = {}
    maps = []
    for n in ("mesh_coarse", "mesh_fine"):
        r = _row(tabs.get(n, []), 1.0)
        mesh.append(None if r is None else r["M1_pass"])
        maps.append(None if r is None else r["M1_V"])
        mmeas[n] = None if r is None else r["M1_residual_V"]
    d = None if None in maps else abs(maps[0] - maps[1])
    mesh.append(None if d is None else d <= t["mesh_map_change_V"])
    mmeas["map_change_V"] = d
    out.append(_res("G3A9_mesh", _all(mesh), mmeas))

    stat: list[bool | None] = []
    for g in res.values():
        stat.append(None if ("error" in g or "m1" not in g) else True)
        if "m1" in g:
            stat.extend(True if v["status"] == "OK" else None for v in g["m1"].values())
            stat.extend(True if v["status"] == "OK" else None for v in g["transport"].values())
    out.append(_res("G3A10_status", _all(stat), None))
    return out


GROUPS = ("n_top", "n_bottom", "p_top", "p_bottom", "n_both", "mesh_coarse", "mesh_fine")
REQUIRED = ("G3A1_identity", "G3A2_single_film_agreement_n", "G3A3_single_film_agreement_p",
            "G3A5_both_film_regression", "G3A6_top_bottom_mirror", "G3A7_np_mirror",
            "G3A8_sign", "G3A9_mesh", "G3A10_status")  # fmt: skip


def g3_verdict(checks: list[dict[str, Any]]) -> str:
    st = {c["id"]: c["status"] for c in checks}
    return "MET" if all(st.get(k) == "PASS" for k in REQUIRED) else "NOT_MET"


def run_all(jobs: int, groups: tuple[str, ...] = GROUPS) -> dict[str, Any]:
    import multiprocessing as mp

    zcfg, rcfg, g3 = zy.load_config(), rp.load_rp_config(), load_g3_config()
    t0 = time.time()
    res: dict[str, Any] = {}
    with ProcessPoolExecutor(max_workers=jobs, mp_context=mp.get_context("spawn")) as ex:
        futs = {g: ex.submit(run_group, g, zcfg, rcfg, g3) for g in groups}
        for g, f in futs.items():
            try:
                res[g] = f.result()
            except BaseException as exc:
                res[g] = {"group": g, "error": f"{type(exc).__name__}: {exc}"}
    checks = evaluate(res, g3)
    ok, ver = zy.devsim_status()
    return {
        "is_fixture": True, "classification": "assumed", "model_level": "F1-informed F0",
        "backend": {"name": "devsim", "available": ok, "version": ver},
        "g3_config_sha256": ext.config_hash(g3), "route_p_config_sha256": ext.config_hash(rcfg),
        "mosfet_zy_config_sha256": ext.config_hash(zcfg),
        "groups": res, "tables": {k: table(v, g3) for k, v in res.items()},
        "checks": checks, "g3_single_film_verdict": g3_verdict(checks),
        "wall_seconds": round(time.time() - t0, 1), "claims_scope": g3["claims_scope"],
    }  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--groups", default=",".join(GROUPS))
    a = ap.parse_args(argv)
    rep = run_all(a.jobs, tuple(a.groups.split(",")))
    a.json.write_text(json.dumps(rep, indent=1, default=str, allow_nan=False))
    for c in rep["checks"]:
        print(f"{c['id']:36s} {c['status']}")
    print(
        "G3 single-film verdict:",
        rep["g3_single_film_verdict"],
        "wall_seconds",
        rep["wall_seconds"],
    )
    return 0 if rep["g3_single_film_verdict"] == "MET" else 1


if __name__ == "__main__":
    raise SystemExit(main())
