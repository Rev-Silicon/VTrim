"""L1 assembly of a mesh-validated K from a refinement study (ADR 0003 A18).

Pure computation, no I/O. The caller (L3) runs :func:`extract_coupling` at >= 3 refinement
levels; the finest is the production mesh whose ``FieldResult`` is passed as ``field_fine``.
The convergence ``limit`` is a required argument (it comes from the experiment config).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import replace

import numpy as np

from vtrim.core.interfaces import (
    CouplingQuantity,
    FieldResult,
    MeshConvergence,
    ModelLevel,
    SimStatus,
)
from vtrim.electrostatics.coupling import CouplingResult, grid_convergence

K_METRIC = "M1_area_mean_phi"
SHARED_ID = "shared"


def assemble_validated_coupling(
    field_fine: FieldResult,
    levels: Sequence[CouplingResult],
    refinement_ratio: float,
    limit: float,
    *,
    column_map: Mapping[str, str] | None = None,
) -> FieldResult:
    """Return ``field_fine`` with K attached iff the mesh study passes, else NONCONVERGED.

    ``levels`` runs coarse to fine (>= 3, successive ratio ``refinement_ratio``); the last entry
    is the production mesh. ``column_map`` renames internal control labels to real electrode ids
    (e.g. ``{"shared": "trim_shared"}``); an unmapped ``"shared"`` label raises. The Roache GCI
    uses the last three levels. ``gci_fine_max`` is max_ij |GCI_ij * K_ij| / max|K_fine|;
    the sequence is monotone/asymptotic only if every entry is. On failure K stays None and the
    ``MeshConvergence`` evidence is attached; ``field_fine.status`` not OK gives FAILED.
    """
    if len(levels) < 3:
        raise ValueError("a mesh study needs at least three refinement levels")
    fine = levels[-1]
    for lv in levels:
        if (lv.rows, lv.columns) != (fine.rows, fine.columns) or (
            lv.K_psi_V_m2_per_C.shape != fine.K_psi_V_m2_per_C.shape
        ):
            raise ValueError("all levels must share rows and columns")
    cmap = dict(column_map or {})
    if SHARED_ID in fine.columns and SHARED_ID not in cmap:
        raise ValueError("internal 'shared' column needs a real electrode id in column_map")
    columns = tuple(cmap.get(c, c) for c in fine.columns)
    if field_fine.status is not SimStatus.OK:
        return replace(field_fine, coupling_status=SimStatus.FAILED)
    if field_fine.model_level is not ModelLevel.F1:
        raise ValueError("coupling study levels are F1")

    c, m, f = (lv.K_psi_V_m2_per_C for lv in levels[-3:])
    gcis = [
        grid_convergence(float(c[i, j]), float(m[i, j]), float(f[i, j]), refinement_ratio)
        for i in range(f.shape[0])
        for j in range(f.shape[1])
    ]
    monotone = all(g.monotone for g in gcis)
    asymptotic = all(g.asymptotic for g in gcis)
    k_scale = float(np.abs(f).max())
    gci_max: float | None = None
    if asymptotic and k_scale > 0 and math.isfinite(k_scale):
        absolute = [g.gci_fine * abs(v) for g, v in zip(gcis, f.ravel(), strict=True)]
        gci_max = max(absolute) / k_scale
    evidence = MeshConvergence(
        "K_psi_V_m2_per_C", len(levels), refinement_ratio, monotone, asymptotic, gci_max, limit
    )
    if not evidence.passed:
        return replace(field_fine, coupling_status=SimStatus.NONCONVERGED, K_convergence=evidence)
    return replace(
        field_fine,
        K_V_m2_per_C=f,
        K_rows=fine.rows,
        K_columns=columns,
        K_quantity=CouplingQuantity.CHANNEL_POTENTIAL,
        K_metric=K_METRIC,
        alpha_g=fine.alpha_g,
        K_singular_values=fine.singular_values_V_m2_per_C,
        K_rank=fine.rank,
        K_condition_number=fine.condition_number,
        coupling_status=SimStatus.OK,
        K_convergence=evidence,
    )
