"""Mesh-refinement study for the Gmsh -> DEVSIM oxide-on-silicon stack (F0 numerics check).

Runs `stack_capacitance` on a sequence of mesh sizes, for the unstructured mesh and for a
transfinite right-triangle control, and reports the relative error against the analytic series
capacitor, the effective mesh size h_eff = sqrt(area / n_nodes), the mesh quality, the observed
order between consecutive levels and a Roache GCI (Fs = 1.25) only if the error sequence is
strictly monotone and above the round-off floor. Units: cm, V, F/cm.
"""

from __future__ import annotations

import importlib.util
import math
import tempfile
from pathlib import Path
from types import ModuleType
from typing import Any

HERE = Path(__file__).resolve().parent
ROUNDOFF_FLOOR = 1.0e-12  # errors below this are floating-point noise, not discretisation
FS = 1.25  # Roache safety factor for three or more grids


def _load(relpath: str, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, HERE.parent / relpath)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def observed_orders(h: list[float], err: list[float]) -> list[float | None]:
    """Pairwise p = ln(e_i/e_{i+1}) / ln(h_i/h_{i+1}); None where an error is not positive."""
    return [
        math.log(e1 / e2) / math.log(h1 / h2) if e1 > 0 and e2 > 0 else None
        for h1, h2, e1, e2 in zip(h, h[1:], err, err[1:], strict=False)
    ]


def is_monotone_resolved(err: list[float]) -> bool:
    """True if errors strictly decrease with refinement and all exceed the round-off floor."""
    return all(e > ROUNDOFF_FLOOR for e in err) and all(
        a > b for a, b in zip(err, err[1:], strict=False)
    )


def gci_fine(h: list[float], err: list[float]) -> float | None:
    """Roache GCI on the finest grid from the last observed order; None unless monotone."""
    if not is_monotone_resolved(err):
        return None
    p = observed_orders(h, err)[-1]
    if p is None or p <= 0:
        return None
    r = h[-2] / h[-1]
    return FS * err[-1] / (r**p - 1.0)


def refinement_study(
    sizes_cm: tuple[float, ...] = (1.0e-7, 5.0e-8, 2.5e-8),
    width_cm: float = 1.0e-5,
    t_si_cm: float = 1.0e-6,
    t_ox_cm: float = 2.0e-7,
    workdir: Path | None = None,
) -> dict[str, Any]:
    mesh_mod = _load("gmsh/oxide_on_silicon.py", "stack_mesh_refine")
    cap_mod = _load("devsim/gmsh_stack_capacitance.py", "stack_cap_refine")
    geo = {"width_cm": width_cm, "t_si_cm": t_si_cm, "t_ox_cm": t_ox_cm}
    area = width_cm * (t_si_cm + t_ox_cm)
    out: dict[str, Any] = {"sizes_cm": list(sizes_cm), "geometry_cm": geo}
    tmp = workdir or Path(tempfile.mkdtemp(prefix="vtrim_refine_"))
    for kind, builder in (
        ("unstructured", mesh_mod.build_stack_mesh),
        ("structured", mesh_mod.build_structured_stack_mesh),
    ):
        rows = []
        for h in sizes_cm:
            msh = builder(tmp / f"{kind}_{h:.3g}.msh", mesh_size_cm=h, **geo)
            q = mesh_mod.mesh_quality(msh)
            r = cap_mod.stack_capacitance(msh, **geo)
            rows.append(
                {
                    "mesh_size_cm": h,
                    "h_eff_cm": math.sqrt(area / q["n_nodes"]),
                    "rel_error": r["rel_error"],
                    **q,
                }
            )
        h_eff = [row["h_eff_cm"] for row in rows]
        err = [row["rel_error"] for row in rows]
        out[kind] = {
            "rows": rows,
            "observed_orders": observed_orders(h_eff, err),
            "monotone_resolved": is_monotone_resolved(err),
            "gci_fine": gci_fine(h_eff, err),
        }
    return out


if __name__ == "__main__":
    import json

    print(json.dumps(refinement_study(sizes_cm=(2.0e-7, 1.0e-7, 5.0e-8, 2.5e-8)), indent=1))
