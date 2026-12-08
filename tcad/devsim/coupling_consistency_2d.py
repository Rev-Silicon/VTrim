"""2D sanity check (report only): are DEVSIM's Voronoi couplings consistent on the 2D meshes?

For each region of the 2D devices used by route P / M1 / G3 / mosfet_zy it computes
`ratio = sum(EdgeCouple*EdgeLength)/2 / triangle area` (1 to round-off if consistent), the same for
NodeVolume, the number of negative couplings, and the largest triangle angle. It changes nothing in
those modules (they are imported, never edited). A negative-coupling count of 0 is NOT evidence by
itself, because DEVSIM discards negative contributions; the volume ratio is the evidence.

Cases: MosfetZY at mesh_scale 1.0 and 0.5; RoutePDevice with films top+bottom, top, bottom (n
device) and top+bottom (p device). Every case is printed as it finishes, with a status.
Run (WSL): python tcad/devsim/coupling_consistency_2d.py --json docs/software/wall3d_2d_sanity.json
Fidelity F0 numerics; fixture parameters (`is_fixture: true`).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
TOL = 1e-6  # report threshold on |ratio - 1| (finding if exceeded)


def _load(name: str) -> Any:
    key = f"{name}_c2d"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def region_report(device: str, region: str) -> dict[str, Any]:
    import devsim as d
    import numpy as np

    def nodes(name: str) -> Any:
        return np.asarray(d.get_node_model_values(device=device, region=region, name=name))

    x = np.column_stack([nodes("x"), nodes("y")])
    el = np.asarray(d.get_element_node_list(device=device, region=region), dtype=np.int64)
    p = x[el]
    a, b = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    area = 0.5 * np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    ec = np.asarray(d.get_edge_model_values(device=device, region=region, name="EdgeCouple"))
    length = np.asarray(d.get_edge_model_values(device=device, region=region, name="EdgeLength"))
    worst = 0.0
    for k in range(3):
        u, v = p[:, (k + 1) % 3] - p[:, k], p[:, (k + 2) % 3] - p[:, k]
        cos = (u * v).sum(1) / np.linalg.norm(u, axis=1) / np.linalg.norm(v, axis=1)
        worst = max(worst, float(np.degrees(np.arccos(np.clip(cos, -1, 1))).max()))
    ratio = float((ec * length).sum() / 2.0 / area.sum())
    nratio = float(nodes("NodeVolume").sum() / area.sum())
    return {
        "region": region,
        "nodes": int(len(x)),
        "triangles": int(len(el)),
        "edges": int(len(ec)),
        "volume_ratio_minus_1": ratio - 1.0,
        "node_volume_ratio_minus_1": nratio - 1.0,
        "negative_couplings": int((ec < -1e-12 * ec.max()).sum()),
        "max_angle_deg": worst,
        "finding": abs(ratio - 1.0) > TOL or abs(nratio - 1.0) > TOL,
    }


def run(cases: list[str] | None = None, echo: bool = True) -> dict[str, Any]:
    try:
        import devsim as d
    except Exception as exc:
        return {"status": "unavailable", "reason": f"{type(exc).__name__}: {exc}"}
    mz, rp = _load("mosfet_zy"), _load("route_p_zy")
    zcfg, rcfg = mz.load_config(), rp.load_rp_config()
    st = rcfg["stack"]
    n_params, p_params = rp.make_params(zcfg, rcfg, 1), rp.make_params(zcfg, rcfg, -1)

    def route(params: Any, films: tuple[str, ...]) -> Any:
        return rp.RoutePDevice(
            params, films=films, t_fe_m=st["t_fe_m"], eps_r_fe=st["eps_r_fe"], dP_C_m2=0.0
        )

    builders = {
        "MosfetZY n mesh_scale=1.0": lambda: mz.MosfetZY(mz.params_from_config(zcfg), 1.0),
        "MosfetZY n mesh_scale=0.5": lambda: mz.MosfetZY(mz.params_from_config(zcfg), 0.5),
        "RoutePDevice n films=top+bottom": lambda: route(n_params, ("top", "bottom")),
        "RoutePDevice n films=top": lambda: route(n_params, ("top",)),
        "RoutePDevice n films=bottom": lambda: route(n_params, ("bottom",)),
        "RoutePDevice p films=top+bottom": lambda: route(p_params, ("top", "bottom")),
    }
    out: list[dict[str, Any]] = []
    for name, build in builders.items():
        if cases and name not in cases:
            continue
        entry: dict[str, Any] = {"case": name}
        try:
            dev = build()
            try:
                entry["regions"] = [
                    region_report(dev.device, r) for r in d.get_region_list(device=dev.device)
                ]
                entry["status"] = "ok"
            finally:
                dev.close()
        except Exception as exc:  # a status, never a silent skip
            entry.update(status="error", error=f"{type(exc).__name__}: {str(exc)[:200]}")
        out.append(entry)
        if echo:
            if entry["status"] != "ok":
                print(f"[2D sanity] {name}: ERROR {entry['error']}", flush=True)
                continue
            worst = max(abs(r["volume_ratio_minus_1"]) for r in entry["regions"])
            neg = sum(r["negative_couplings"] for r in entry["regions"])
            ang = max(r["max_angle_deg"] for r in entry["regions"])
            print(
                f"[2D sanity] {name}: regions={len(entry['regions'])} "
                f"max|ratio-1|={worst:.1e} negative={neg} max_angle={ang:.2f}",
                flush=True,
            )
    finding = any(r["finding"] for e in out if e["status"] == "ok" for r in e["regions"])
    status = "error" if any(e["status"] != "ok" for e in out) else "finding" if finding else "ok"
    return {"status": status, "tolerance": TOL, "cases": out}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)
    rep = run()
    wp = _load("wall3d_probe")
    rep["provenance"] = wp.provenance({"mode": "2d_sanity", "tolerance": TOL})
    if args.json:
        args.json.write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    return 0 if rep["status"] in {"ok", "unavailable"} else 1


if __name__ == "__main__":
    sys.exit(main())
