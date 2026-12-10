"""Mesh study of K_psi[n,trim_n] and alpha_g[n] with and without the SiO2 interlayer (F1 fixture).

Levels 4, 8, 16 (the E01/E07 study) plus 32 as an extra check that the 0.35 nm layer is resolved.
Prints JSON. Usage: ``uv run python scripts/gate_stack_mesh_study.py``.
"""

from __future__ import annotations

import json

from vtrim.electrostatics.coupling import extract_coupling, grid_convergence
from vtrim.experiments import _electrostatics as es

LEVELS = (4, 8, 16, 32)


def study(single_layer: bool) -> dict:  # type: ignore[type-arg]
    k, a = [], []
    for sub in LEVELS:
        mesh, eps = es.build_mesh(sub, single_layer=single_layer)
        r = extract_coupling(mesh, eps, subdivisions=sub, is_fixture=True)
        k.append(float(r.K_psi_V_m2_per_C[0, 0]))
        a.append(float(r.alpha_g[0]))
    out: dict = {"levels": LEVELS, "K_nn": k, "alpha_g_n": a}  # type: ignore[type-arg]
    for name, v in (("K_nn", k), ("alpha_g_n", a)):
        for lo in (0, 1):
            g = grid_convergence(v[lo], v[lo + 1], v[lo + 2], 2.0)
            out[f"{name}_gci_fine_levels_{LEVELS[lo]}_{LEVELS[lo + 1]}_{LEVELS[lo + 2]}"] = (
                g.gci_fine,
                g.observed_order,
                g.richardson,
            )
    return out


print(json.dumps({"two_layer": study(False), "single_layer_before": study(True)}, indent=1))
