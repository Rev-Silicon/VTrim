"""Mesh-refinement study for the Gmsh -> DEVSIM oxide-on-silicon stack (F0 numerics check).

Runs `stack_capacitance` on a sequence of mesh sizes, for the unstructured mesh and for a
transfinite right-triangle control. Each result reports the relative error against the analytic
series capacitor, effective mesh size h_eff = sqrt(area / n_nodes), and triangle quality.
Units: cm, V, F/cm.
"""

from __future__ import annotations

import importlib.util
import math
import tempfile
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType
from typing import Any

HERE = Path(__file__).resolve().parent


def _load(relpath: str, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, HERE.parent / relpath)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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
    directory = (
        tempfile.TemporaryDirectory(prefix="vtrim_refine_")
        if workdir is None
        else nullcontext(workdir)
    )
    with directory as directory_name:
        tmp = Path(directory_name)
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
            out[kind] = {"rows": rows}
    return out


if __name__ == "__main__":
    import json

    print(json.dumps(refinement_study(sizes_cm=(2.0e-7, 1.0e-7, 5.0e-8, 2.5e-8)), indent=1))
