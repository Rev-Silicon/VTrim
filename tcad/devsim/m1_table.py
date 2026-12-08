"""Generate the M1 dVth(dP) lookup table (G3 "Downstream use" plan).

Fidelity: F1-informed F0, DEVSIM-derived, unvalidated for walls. All inputs are fixtures
(`is_fixture: true`, `classification: assumed`). Not experimental validation.

M1 is the large-signal constant-psi_eff map of `g3_single_film.py` (imported, never edited):
for the case geometry with film polarization dP, find the gate bias Vg* that restores the
baseline flux-weighted psi_eff on the mid-gate column, dVth_map = Vg* - Vg_read. This script
only runs that map on a dP grid and stores the result; it adds no physics and no fit.

Geometries: n/p x top-only/bottom-only films on the z-y gate-stack cut (grid +-2 uC/cm^2,
21 points, step 0.2) and the n both-film case (grid +-1 uC/cm^2, the range of the G3A5
regression). A point whose root find does not converge is stored as null with its status;
the reader returns null for it, never an interpolation across the gap.

Units: SI in the table (dP in C/m^2, dVth in V, signed; Vth_p < 0 convention of the device).
Run (WSL, DEVSIM): uv run --locked --extra tcad --extra mesh python tcad/devsim/m1_table.py
"""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
UC = 1.0e-2  # C/m^2 per uC/cm^2
DEFAULT_OUT = REPO / "data" / "mappings" / "m1_dvth_table.json"
LABEL = "F1-informed F0, DEVSIM-derived, unvalidated for walls"
SCHEMA_VERSION = "1.0.0"

# geometry id -> (films, polarity, half-range in uC/cm^2)
GEOMETRIES: dict[str, tuple[tuple[str, ...], int, float]] = {
    "n_top": (("top",), 1, 2.0),
    "n_bottom": (("bottom",), 1, 2.0),
    "p_top": (("top",), -1, 2.0),
    "p_bottom": (("bottom",), -1, 2.0),
    "n_both": (("top", "bottom"), 1, 1.0),
}
STEP_UC = 0.2


def _load(name: str, fname: str) -> Any:
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, HERE / fname)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


g3 = _load("g3_single_film_m1tab", "g3_single_film.py")
rp = g3.rp
ext = g3.ext
zy = g3.zy


def grid_uc(half: float) -> list[float]:
    n = round(half / STEP_UC)
    return [round(i * STEP_UC, 10) for i in range(-n, n + 1)]


def canonical_sha256(obj: Any) -> str:
    """sha256 of the canonical JSON (sorted keys, compact separators)."""
    s = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(s.encode()).hexdigest()


def run_geometry(
    name: str, zcfg: dict[str, Any], rcfg: dict[str, Any], gcfg: dict[str, Any]
) -> dict[str, Any]:
    t0 = time.time()
    films, pol, half = GEOMETRIES[name]
    levels = grid_uc(half)
    try:
        case = rp.Case(zcfg, rcfg, films, pol, mesh_scale=1.0)
        case.locate()
        v0 = case.vth(0.0).get("Vth_V")
        if v0 is None:
            return {"error": "baseline Vth unavailable", "geometry": name}
        d0 = case.device(0.0)
        try:
            base = case._psi_at(d0, v0)
        finally:
            d0.close()
        if base is None:
            return {"error": "baseline psi_eff not converged", "geometry": name}
        pts = [g3.solve_m1(case, x, v0, base["psi_eff_V"], gcfg) for x in levels]
    except BaseException as exc:  # a failed geometry is a status, never a default
        return {"error": f"{type(exc).__name__}: {exc}", "geometry": name}
    return {
        "geometry": name,
        "films": list(films),
        "polarity": pol,
        "baseline_Vth_V": v0,
        "psi_target_V": base["psi_eff_V"],
        "dP_C_per_m2": [round(x * UC, 12) for x in levels],
        "dVth_V": [p["dVth_map_V"] for p in pts],
        "status": [p["status"] for p in pts],
        "final_psi_residual_V": [p["final_psi_residual_V"] for p in pts],
        "seconds": round(time.time() - t0, 1),
    }


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, text=True, check=False
    ).stdout.strip()


def build(jobs: int, mesh_scale: float = 1.0) -> dict[str, Any]:
    import multiprocessing as mp

    zcfg, rcfg, gcfg = zy.load_config(), rp.load_rp_config(), g3.load_g3_config()
    ok, ver = zy.devsim_status()
    t0 = time.time()
    res: dict[str, Any] = {}
    with ProcessPoolExecutor(max_workers=jobs, mp_context=mp.get_context("spawn")) as ex:
        futs = {n: ex.submit(run_geometry, n, zcfg, rcfg, gcfg) for n in GEOMETRIES}
        for n, f in futs.items():
            res[n] = f.result()
    geoms: dict[str, Any] = {}
    for n, r in res.items():
        if "error" in r:
            geoms[n] = {"status": "FAILED", "detail": r["error"]}
        else:
            r.pop("geometry")
            r.pop("seconds")
            geoms[n] = r
    body: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "table_id": "m1_dvth_table",
        "label": LABEL,
        "is_fixture": True,
        "classification": "assumed",
        "fidelity": "F1-informed F0 (classical 2D z-y DEVSIM, fixed-polarization film)",
        "scope": (
            "z-y gate-stack film on one side (or both) of the cut, low Vds clamped read, classical, "
            "fixture parameters. Not valid for lateral-wall films (3D pilot), floating or "
            "separately biased trim, operating Vds, switching, quantum effects or any measured device."
        ),
        "mapping": "M1 large-signal constant-psi_eff (docs/software/G3_SINGLE_FILM.md)",
        "units": {"dP": "C/m^2", "dVth": "V (signed; same sign convention as the device Vth)"},
        "interpolation": "monotone PCHIP (Fritsch-Carlson) per geometry, evaluated by the reader",
        "assumed_parameters": {
            "inherits": "tcad/devsim/g3_single_film_config.json, route_p_config.json, mosfet_zy_config.json",
            "stack": rcfg.get("stack"),
            "read_condition": rcfg.get("read_condition"),
            "note": "every device and film value is a fixture assumed input (ADR 0006, H-10 proposal)",
        },
        "provenance": {
            "generator": "tcad/devsim/m1_table.py",
            "git_commit": _git("rev-parse", "HEAD"),
            "git_dirty": bool(_git("status", "--porcelain", "--", "tcad", "src")),
            "g3_config_sha256": ext.config_hash(gcfg),
            "route_p_config_sha256": ext.config_hash(rcfg),
            "mosfet_zy_config_sha256": ext.config_hash(zcfg),
            "devsim_available": ok,
            "devsim_version": ver,
            "mesh_scale": mesh_scale,
            "grid_step_uC_cm2": STEP_UC,
            "wall_seconds": round(time.time() - t0, 1),
        },
        "geometries": geoms,
    }
    body["content_sha256"] = canonical_sha256(body)
    return body


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--jobs", type=int, default=5)
    a = ap.parse_args(argv)
    tab = build(a.jobs)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(tab, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    for n, g in tab["geometries"].items():
        st = g.get("status")
        bad = st if isinstance(st, str) else sum(1 for s in st if s != "OK")
        print(f"{n:10s} not-OK points: {bad}")
    print("content_sha256", tab["content_sha256"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
