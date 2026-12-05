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
    FloatArray,
    MeshConvergence,
    ModelLevel,
    SimStatus,
)
from vtrim.electrostatics.coupling import CouplingResult, GridConvergence, grid_convergence

K_METRIC = "M1_area_mean_phi"
SHARED_ID = "shared"


def _abs_gci(g: GridConvergence, r: float) -> float:
    """Absolute fine-grid GCI, 1.25 |e21| / (r^p - 1); 0 if exactly converged (no division)."""
    if g.observed_order is None:
        return 0.0
    return float(1.25 * abs(g.values[2] - g.values[1]) / (r**g.observed_order - 1))


def _scaled_gci(
    coarse: FloatArray, medium: FloatArray, fine: FloatArray, r: float
) -> tuple[bool, bool, float | None]:
    """(monotone, asymptotic, max absolute GCI / max|fine|) over all entries of one quantity."""
    gcis = [
        grid_convergence(float(c), float(m), float(f), r)
        for c, m, f in zip(coarse.ravel(), medium.ravel(), fine.ravel(), strict=True)
    ]
    monotone = all(g.monotone for g in gcis)
    asymptotic = all(g.asymptotic for g in gcis)
    scale = float(np.abs(fine).max())
    if not asymptotic or not scale > 0 or not math.isfinite(scale):
        return monotone, asymptotic, None
    return monotone, asymptotic, float(max(_abs_gci(g, r) for g in gcis) / scale)


def assemble_validated_coupling(
    field_fine: FieldResult,
    levels: Sequence[CouplingResult],
    refinement_ratio: float,
    limit: float,
    *,
    column_map: Mapping[str, str] | None = None,
) -> FieldResult:
    """Return ``field_fine`` with K attached iff the mesh study passes, else NONCONVERGED.

    ``levels`` runs coarse to fine (>= 3); their ``subdivisions`` must strictly increase with a
    constant ratio equal to ``refinement_ratio``, else ValueError. The last entry is the
    production mesh. With more than three levels only the last three feed the GCI (the evidence
    still records ``levels = len(levels)``). ``column_map`` renames internal control labels to
    real electrode ids (e.g. ``{"shared": "trim_shared"}``); an unmapped ``"shared"`` raises.

    Both K and the gate leverage alpha_g (ADR 0003 A14) must converge: the Roache GCI is taken
    per entry of each, scaled by the max magnitude of that quantity's fine values, and
    ``gci_fine_max`` is the larger of the two. The sequence is monotone/asymptotic only if every
    entry of both is. On failure K stays None and the ``MeshConvergence`` evidence is attached;
    ``field_fine.status`` not OK gives coupling_status FAILED.
    """
    if len(levels) < 3:
        raise ValueError("a mesh study needs at least three refinement levels")
    fine = levels[-1]
    for lv in levels:
        if (lv.rows, lv.columns) != (fine.rows, fine.columns) or (
            lv.K_psi_V_m2_per_C.shape != fine.K_psi_V_m2_per_C.shape
        ):
            raise ValueError("all levels must share rows and columns")
    sub = [lv.subdivisions for lv in levels]
    if any(b <= a for a, b in zip(sub, sub[1:], strict=False)):
        raise ValueError(f"subdivisions must strictly increase, got {sub}")
    ratios = [b / a for a, b in zip(sub, sub[1:], strict=False)]
    if any(not math.isclose(q, refinement_ratio, rel_tol=1e-9) for q in ratios):
        raise ValueError(f"subdivision ratios {ratios} must all equal {refinement_ratio}")
    cmap = dict(column_map or {})
    if SHARED_ID in fine.columns and SHARED_ID not in cmap:
        raise ValueError("internal 'shared' column needs a real electrode id in column_map")
    columns = tuple(cmap.get(c, c) for c in fine.columns)
    if field_fine.status is not SimStatus.OK:
        return replace(field_fine, coupling_status=SimStatus.FAILED)
    if field_fine.model_level is not ModelLevel.F1:
        raise ValueError("coupling study levels are F1")

    last3 = levels[-3:]
    parts = [
        _scaled_gci(c, m, f, refinement_ratio)
        for c, m, f in (
            tuple(lv.K_psi_V_m2_per_C for lv in last3),
            tuple(lv.alpha_g for lv in last3),
        )
    ]
    monotone = all(p[0] for p in parts)
    asymptotic = all(p[1] for p in parts)
    gci_max: float | None = None
    if asymptotic and all(p[2] is not None for p in parts):
        gci_max = float(max(p[2] for p in parts if p[2] is not None))
    evidence = MeshConvergence(
        "K_psi_V_m2_per_C+alpha_g",
        len(levels),
        refinement_ratio,
        monotone,
        asymptotic,
        gci_max,
        limit,
    )
    if not evidence.passed:
        return replace(field_fine, coupling_status=SimStatus.NONCONVERGED, K_convergence=evidence)
    return replace(
        field_fine,
        K_V_m2_per_C=fine.K_psi_V_m2_per_C,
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
