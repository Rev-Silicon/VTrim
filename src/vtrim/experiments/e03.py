"""E03 pipeline target: trim-to-channel coupling matrix K with a mesh-convergence (GCI) gate.

F1 extraction on the V1 mesh at ``LEVELS`` (ratio 2); K_psi (channel potential per unit trim
polarization, V m^2/C) and alpha_g (gate leverage) are accepted only if both pass the Roache GCI
gate (``assemble_validated_coupling``, limit ``GCI_LIMIT``). Otherwise K metrics are None and the
job is FAILED (never zero); per-level diagnostic values stay in ``data`` marked ``validated:
false``. Labels: F1, fixture, assumed permittivities and H-10 geometry; the K -> dVth map is the
``unvalidated_mapping`` interim (ADR 0006 route P pending) and its metrics are reported only
when the converged coupling allows downstream use.

Metrics (SI suffix last): ``K_psi_V_m2_per_C.<row>.<col>``, ``alpha_g.<row>``,
``K_Vth_V_m2_per_C.<row>.<col>`` (signed), ``singular_value_V_m2_per_C.<i>``,
``condition_number``, ``gci_fine_max``, ``gci_limit``, ``converged`` (1.0/0.0).
"""

from __future__ import annotations

import math
from typing import Any

from vtrim.core.interfaces import Bias, FieldResult
from vtrim.electrostatics.backends.f1_fv import F1FiniteVolumeBackend
from vtrim.electrostatics.coupling_study import assemble_validated_coupling
from vtrim.electrostatics.kvth_mapping import map_polarization_to_vth
from vtrim.execution.executor import TargetOutput
from vtrim.experiments._electrostatics import (
    EPS0,
    EPS_KEYS,
    EPS_R,
    GCI_LIMIT,
    LEVELS,
    REFINEMENT_RATIO,
    build_mesh,
    coupling_levels,
    eps_r_table,
)
from vtrim.experiments.sweep import resolve_inputs

SWEEPABLE: dict[str, str] = dict.fromkeys(EPS_KEYS, "1")  # relative permittivities (assumed)
LABELS = {
    "fidelity": "F1",
    "is_fixture": True,
    "mapping_status": "unvalidated_mapping",
    "parameters": "H-10 geometry; relative permittivities assumed; not experiment evidence",
}


def _fin(x: float) -> float | None:
    return x if math.isfinite(x) else None


def run(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    p = resolve_inputs(
        inputs,
        {k: EPS_R[m] for k, m in EPS_KEYS.items()},
        positive=tuple(EPS_KEYS),
        bounds=dict.fromkeys(EPS_KEYS, (1.0, 1e4)),  # eps_r >= 1
    )
    table = eps_r_table(p)
    levels = coupling_levels(tuple(sorted(p.items()))).levels
    mesh, eps = build_mesh(LEVELS[-1], table)
    backend = F1FiniteVolumeBackend(
        {m: table.get(m, 3.9) * EPS0 for m in mesh.geometry.materials.values()}
    )
    base = backend.solve(
        mesh.geometry, Bias(dict.fromkeys(mesh.geometry.terminals, 0.0), 300.0), ()
    )
    field: FieldResult = assemble_validated_coupling(base, levels, REFINEMENT_RATIO, GCI_LIMIT)
    conv = field.K_convergence
    ok = field.K_V_m2_per_C is not None
    fine = levels[-1]
    metrics: dict[str, float | None] = {
        "converged": 1.0 if ok else 0.0,
        "gci_fine_max": None if conv is None else conv.gci_fine_max,
        "gci_limit": GCI_LIMIT,
        "condition_number": _fin(fine.condition_number) if ok else None,
    }
    for i, r in enumerate(fine.rows):
        for j, c in enumerate(fine.columns):
            metrics[f"K_psi_V_m2_per_C.{r}.{c}"] = (
                float(field.K_V_m2_per_C[i, j]) if field.K_V_m2_per_C is not None else None
            )
        metrics[f"alpha_g.{r}"] = float(field.alpha_g[i]) if field.alpha_g is not None else None
    for i, s in enumerate(fine.singular_values_V_m2_per_C):
        metrics[f"singular_value_V_m2_per_C.{i}"] = float(s) if ok else None
    mapping_info: dict[str, Any] = {"downstream_use_allowed": False}
    if ok:
        m = map_polarization_to_vth(
            mesh, eps, subdivisions=LEVELS[-1], is_fixture=True, coupling_provenance=field
        )
        mapping_info = {
            "status": m.status.value,
            "mapping_status": m.mapping_status,
            "downstream_use_allowed": m.downstream_use_allowed,
            "provenance_detail": m.provenance_detail,
        }
        if m.downstream_use_allowed and m.K_Vth_V_m2_per_C is not None:
            for i, r in enumerate(m.rows):
                for j, c in enumerate(m.columns):
                    metrics[f"K_Vth_V_m2_per_C.{r}.{c}"] = float(m.K_Vth_V_m2_per_C[i, j])
    failed: tuple[str, ...] = ()
    if not ok:
        failed = (
            f"nonconverged: coupling mesh study not accepted (status {field.coupling_status})",
        )
    diag = [
        {
            "subdivisions": lv.subdivisions,
            "validated": False,
            "K_psi_V_m2_per_C": lv.K_psi_V_m2_per_C.tolist(),
            "alpha_g": lv.alpha_g.tolist(),
        }
        for lv in levels
    ]
    data = {
        "labels": LABELS,
        "inputs": p,
        "rows": list(fine.rows),
        "columns": list(fine.columns),
        "mapping": mapping_info,
        "levels_diagnostic": diag,
    }
    return TargetOutput(metrics, {}, failed, data)
