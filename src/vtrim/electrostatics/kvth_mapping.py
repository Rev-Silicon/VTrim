"""F1-informed polarization -> signed-threshold mapping (INTERIM, UNVALIDATED).

Implements the derivation in ``research/KPSI_THRESHOLD.md`` and the record fields of ADR 0005
section 7, outside the shared contract (this record is module-local, not in ``interfaces.py``).

Relation (psi = channel *electrostatic potential*, V, the same quantity for n and p; Vth signed)::

    dVth = -diag(alpha_g)^-1 K_psi dP,        sign_applied = +1 for every row

``K_psi[i, j] = d psi_i / d P_j`` (V m^2/C, P in C/m^2 along n_tc), ``alpha_g,i = d psi_i / d V_g``
(dimensionless). A rigid +dpsi lowers Vth_n and makes Vth_p MORE NEGATIVE (|Vth_p| grows);
conversion to |Vth_p| or V_SG flips the reported sign at the user-facing boundary only.

alpha_g comes from the F1 solver by a centred finite difference in V_g about the stated bias
point, step ``gate_step_V``, over the same gate set as K_psi (the ``logic_gate`` terminal). It is
not hard-coded.

Read conditions (``trim_read_condition``):

* ``grounded``/``clamped``: the direct form. F1 has no mobile charge, so the problem is linear and
  K, alpha_g do not depend on the absolute trim voltage; the clamp voltage is recorded and the
  derivatives are evaluated at it.
* ``floating``: each floating conductor group f keeps its free charge Q_f constant,
  ``0 = C_ff dV_f + C_fg dV_g + Q_fP dP``. Eliminating dV_f with A = d psi / d V_f gives
  ``K_eff = K - A C_ff^-1 Q_fP`` and ``alpha_eff = alpha_g - A C_ff^-1 C_fg``. An optional
  parasitic capacitance to a fixed reference (the note's c_x, per metre here) adds to diag(C_ff).
  In the one-node series limit this reproduces K_eff = K c_x/(c_x + c_t) (see
  :func:`series_floating_factor`).

Fidelity: F1 (fixed-charge, linear electrostatics). No I-V, SS or DIBL is implied. ``area_mean``
psi (metric M1) is used; the ADR 0005 spread test that would invalidate it for non-uniform paths
has no pre-registered threshold yet, so the record states ``area_mean_validity`` as unchecked.
``flux_weighted_psi_eff`` is provided as a helper but not wired to the grid solve.

The record is ``mapping_status = "unvalidated_mapping"`` (ADR 0006 route P not yet passed,
``agreement`` is None): consumers must label results ``F1-informed F0``, never F2.
Failures return a record whose numeric fields are None and whose ``status`` names the cause;
a failure is never zero. Non-finite or out-of-range arguments and bad floating groups give status
``invalid_input``; non-finite or overflowing results give ``nonfinite``. Record metadata that
echoes an invalid argument (bias point, clamp, parasitic capacitance) is sanitised to None, so
every record, failed or not, serialises with ``json.dumps(allow_nan=False)``.

Provenance (ADR 0003 A18): K computed from one mesh is a DIAGNOSTIC. ``downstream_use_allowed``
is False by default and becomes True only if the caller passes ``coupling_provenance``, a
``FieldResult`` from ``assemble_validated_coupling`` with ``coupling_status`` OK and passing
``K_convergence``, whose K and alpha_g match this record's (rtol 1e-6), whose rows, exact ordered
columns (after ``provenance_column_map``), ``K_quantity`` (channel potential), ``K_metric`` and
F1 level agree, so the same geometry is established only by that numerical match; and
the read condition is not floating (the convergence evidence covers the grounded K, not the
constant-charge elimination). The ``unvalidated_mapping`` label is kept in every case.

Floating boundary condition: trim terminals not listed in any floating group are held at 0 V
(grounded) in every solve; the logic gate may not be in a group.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np

from vtrim.core.interfaces import (
    CouplingQuantity,
    FieldResult,
    FloatArray,
    IntArray,
    ModelLevel,
    SimStatus,
)
from vtrim.device.mesh import RectilinearMesh
from vtrim.electrostatics.coupling import (
    ROWS,
    V1_CONTROLS,
    _region_mask,
    channel_potential,
    extract_coupling,
    trim_to_channel_normal,
)
from vtrim.electrostatics.coupling_study import K_METRIC
from vtrim.electrostatics.poisson import factor_dirichlet_grid

MODEL_LEVEL = "F1"
MAPPING_STATUS = "unvalidated_mapping"
PSI_METRIC = "area_mean"
QUANTUM_THICKNESS_M = 4e-9  # flag threshold from the note (ADR 0005 M8): NOT a validated limit
UNITS = {
    "K_psi_V_m2_per_C": "V m^2/C",
    "K_Vth_V_m2_per_C": "V m^2/C",
    "alpha_g": "1 (d psi / d V_g)",
    "delta_P_C_per_m2": "C/m^2",
    "delta_Vth_V": "V (signed; Vth_p < 0)",
    "singular_values_V_m2_per_C": "V m^2/C",
    "parasitic_F_per_m": "F/m (per unit channel length)",
}


class ReadCondition(StrEnum):
    GROUNDED = "grounded"
    CLAMPED = "clamped"
    FLOATING = "floating"


class MappingRunStatus(StrEnum):
    OK = "ok"
    ALPHA_G_SINGULAR = "alpha_g_singular"  # non-finite or |alpha_g| below alpha_min
    COUPLING_FAILED = "coupling_failed"  # the F1 solve raised or produced non-finite values
    FLOATING_SINGULAR = "floating_singular"  # C_ff not invertible
    NONFINITE = "nonfinite"
    INVALID_INPUT = "invalid_input"


@dataclass(frozen=True)
class KVthMappingResult:
    """Interim K -> dVth record. Numeric fields are None unless ``status`` is OK."""

    status: MappingRunStatus
    status_detail: str
    model_level: str
    mapping_status: str
    trim_read_condition: ReadCondition
    psi_metric: str
    area_mean_validity: str
    alpha_g_source: str
    bias_point_V: Mapping[str, float | None]  # None where the argument was non-finite
    gate_set: tuple[str, ...]
    rows: tuple[str, ...]
    columns: tuple[str, ...]
    sign_applied: tuple[int, ...]
    is_fixture: bool
    classification: str
    quantum_limit_flag: bool
    quantum_confinement: str
    min_sheet_thickness_m: float
    K_psi_V_m2_per_C: FloatArray | None
    alpha_g: FloatArray | None
    K_Vth_V_m2_per_C: FloatArray | None
    singular_values_V_m2_per_C: FloatArray | None
    singular_value_floor_V_m2_per_C: float | None
    controllable_directions: int | None
    delta_P_C_per_m2: FloatArray | None
    delta_psi_V: FloatArray | None
    delta_Vth_V: FloatArray | None
    extrapolated: bool | None  # None: no linear range supplied
    floating_groups: Mapping[str, tuple[str, ...]] | None
    parasitic_F_per_m: float | None
    trim_voltage_V: float | None
    temperature_K: float | None = None  # F1 has no temperature
    downstream_use_allowed: bool = False  # True only with converged-coupling provenance
    provenance_detail: str = "diagnostic: no converged mesh-validated coupling provenance supplied"
    agreement: None = None  # no direct extraction: not validated (ADR 0005 M2)
    units: Mapping[str, str] = field(default_factory=lambda: dict(UNITS))


def series_floating_factor(c_x: float, c_t: float) -> float:
    """c_x / (c_x + c_t): fraction of the clamped shift kept by a floating plate (series limit)."""
    if not (np.isfinite(c_x) and np.isfinite(c_t)) or c_x < 0 or c_t <= 0:
        raise ValueError("need finite c_x >= 0 and c_t > 0")
    return c_x / (c_x + c_t)


def flux_weighted_psi_eff(
    psi_paths_V: FloatArray, weights: FloatArray, *, s: int, thermal_voltage_V: float
) -> float:
    """psi_eff = s U_T ln sum_k w_k exp(s psi_k / U_T), s=+1 electrons, -1 holes (note, V)."""
    if s not in (1, -1) or thermal_voltage_V <= 0:
        raise ValueError("s must be +/-1 and U_T positive")
    w = np.asarray(weights, dtype=float)
    if np.any(w < 0) or not np.isclose(w.sum(), 1.0):
        raise ValueError("weights must be non-negative and sum to 1")
    x = s * np.asarray(psi_paths_V, dtype=float) / thermal_voltage_V
    m = x.max()
    return float(s * thermal_voltage_V * (m + np.log(np.sum(w * np.exp(x - m)))))


def threshold_map(K_psi: FloatArray, alpha_g: FloatArray, *, alpha_min: float) -> FloatArray | None:
    """-diag(alpha_g)^-1 K_psi, or None if any alpha is non-finite or |alpha| < alpha_min."""
    alpha = np.asarray(alpha_g, dtype=float)
    if not (np.all(np.isfinite(alpha)) and np.all(np.abs(alpha) >= alpha_min)):
        return None
    return np.asarray(-np.asarray(K_psi, dtype=float) / alpha[:, None], dtype=float)


def eliminate_floating(
    K_psi: FloatArray,
    alpha_g: FloatArray,
    A: FloatArray,
    C_ff: FloatArray,
    C_fg: FloatArray,
    Q_fP: FloatArray,
) -> tuple[FloatArray, FloatArray]:
    """Constant-Q_f elimination: (K - A Cff^-1 Q_fP, alpha - A Cff^-1 C_fg)."""
    Cinv_QfP = np.linalg.solve(C_ff, Q_fP)
    Cinv_Cfg = np.linalg.solve(C_ff, C_fg)
    return K_psi - A @ Cinv_QfP, alpha_g - A @ Cinv_Cfg


def _finite_or_none(x: float) -> float | None:
    return float(x) if np.isfinite(x) else None


def _min_sheet_thickness_m(mesh: RectilinearMesh, ids: IntArray) -> float:
    """Thinnest contiguous run of y rows occupied by any tier's channel (separated sheets apart)."""
    dy = np.diff(mesh.y_edges_m)
    out: list[float] = []
    for tier in ROWS:
        rid = [r for r, n in mesh.region_names.items() if n == f"channel_{tier}"]
        rows = np.isin(ids, rid).any(axis=1)
        run = 0.0
        for occupied, h in zip(rows, dy, strict=True):
            if occupied:
                run += float(h)
            elif run:
                out.append(run)
                run = 0.0
        if run:
            out.append(run)
    return min(out)


def _failed(status: MappingRunStatus, detail: str, base: Mapping[str, object]) -> KVthMappingResult:
    nulls = dict.fromkeys(
        (
            "K_psi_V_m2_per_C",
            "alpha_g",
            "K_Vth_V_m2_per_C",
            "singular_values_V_m2_per_C",
            "singular_value_floor_V_m2_per_C",
            "controllable_directions",
            "delta_P_C_per_m2",
            "delta_psi_V",
            "delta_Vth_V",
            "extrapolated",
        )  # fmt: skip
    )
    return KVthMappingResult(status=status, status_detail=detail, **{**base, **nulls})  # type: ignore[arg-type]


def map_polarization_to_vth(
    mesh: RectilinearMesh,
    permittivity_F_per_m: FloatArray,
    *,
    subdivisions: int,
    is_fixture: bool,
    delta_P_C_per_m2: Sequence[float] | None = None,
    controls: Mapping[str, Sequence[str]] = V1_CONTROLS,
    read_condition: ReadCondition = ReadCondition.GROUNDED,
    trim_voltage_V: float = 0.0,
    gate_terminal: str = "logic_gate",
    gate_bias_V: float = 0.0,
    gate_step_V: float = 1e-3,
    floating_groups: Mapping[str, Sequence[str]] | None = None,
    parasitic_F_per_m: float = 0.0,
    linear_range_dP_C_per_m2: tuple[float, float] | None = None,
    alpha_min: float = 1e-6,
    rank_rtol: float = 1e-9,
    quantum_thickness_m: float = QUANTUM_THICKNESS_M,
    classification: str = "assumed",
    coupling_provenance: FieldResult | None = None,
    provenance_column_map: Mapping[str, str] | None = None,
) -> KVthMappingResult:
    """Map dP to signed dVth for rows ("n", "p") at the stated bias point (F1, unvalidated).

    ``controls`` maps column labels to driven tiers (as :func:`extract_coupling`). ``floating``
    needs ``floating_groups`` (conductor name -> tied trim terminals; default one group per
    ``trim_*`` terminal); ``V2`` shared trim: ``{"trim": ("trim_n", "trim_p")}``. Input misuse
    raises ValueError; numerical failures return a null record with a status.
    """
    read_condition = ReadCondition(read_condition)
    ny, nx = mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1
    ids = mesh.geometry.region_ids.reshape(ny, nx)
    terminals = mesh.geometry.terminals
    columns = tuple(controls)
    floating = read_condition is ReadCondition.FLOATING
    trim_names = tuple(t for t in terminals if t.startswith("trim_"))
    groups = {
        k: tuple(v)
        for k, v in (
            floating_groups if floating_groups is not None else {t: (t,) for t in trim_names}
        ).items()
    }
    clamp = trim_voltage_V if read_condition is not ReadCondition.GROUNDED else 0.0
    thickness = _min_sheet_thickness_m(mesh, ids)
    # Metadata is sanitised (non-finite -> None) so every record, failed or not, is strict JSON.
    bias = {gate_terminal: _finite_or_none(gate_bias_V)} | (
        {} if floating else dict.fromkeys(trim_names, _finite_or_none(clamp))
    )
    base: dict[str, object] = {
        "model_level": MODEL_LEVEL, "mapping_status": MAPPING_STATUS,
        "trim_read_condition": read_condition, "psi_metric": PSI_METRIC,
        "area_mean_validity": "unchecked: no pre-registered spread threshold (ADR 0005 section 7)",
        "alpha_g_source": f"centred finite difference in V_g, step {gate_step_V:g} V",
        "bias_point_V": bias, "gate_set": (gate_terminal,), "rows": ROWS, "columns": columns,
        "sign_applied": (1,) * len(ROWS), "is_fixture": is_fixture,
        "classification": classification,
        "quantum_limit_flag": thickness < quantum_thickness_m,
        "quantum_confinement": "classical_only", "min_sheet_thickness_m": thickness,
        "floating_groups": groups if floating else None,
        "parasitic_F_per_m": _finite_or_none(parasitic_F_per_m) if floating else None,
        "trim_voltage_V": (
            _finite_or_none(clamp) if read_condition is ReadCondition.CLAMPED else None
        ),
    }  # fmt: skip

    dP = None if delta_P_C_per_m2 is None else np.asarray(delta_P_C_per_m2, dtype=float)
    problem = _validate(
        terminals, gate_terminal, columns, dP, groups if floating else None, subdivisions,
        scalars={
            "gate_bias_V": gate_bias_V, "trim_voltage_V": trim_voltage_V,
            "gate_step_V": gate_step_V, "parasitic_F_per_m": parasitic_F_per_m,
            "alpha_min": alpha_min, "rank_rtol": rank_rtol,
            "quantum_thickness_m": quantum_thickness_m,
        },
        linear_range=linear_range_dP_C_per_m2,
    )  # fmt: skip
    if problem:
        return _failed(MappingRunStatus.INVALID_INPUT, problem, base)

    try:
        K = extract_coupling(
            mesh, permittivity_F_per_m, subdivisions=subdivisions, is_fixture=is_fixture,
            controls=controls, gate_terminal=gate_terminal,
        ).K_psi_V_m2_per_C  # fmt: skip
        grid = factor_dirichlet_grid(
            mesh.x_edges_m, mesh.y_edges_m, permittivity_F_per_m, terminals
        )
        zero = dict.fromkeys(terminals, 0.0)

        def psi(v: Mapping[str, float]) -> FloatArray:
            phi = grid.solve({**zero, **v}).phi_V
            return np.array([channel_potential(mesh, ids, phi, t) for t in ROWS])

        h = gate_step_V
        solve_bias = {t: 0.0 if floating else clamp for t in trim_names}  # validated finite
        alpha = (
            psi({**solve_bias, gate_terminal: gate_bias_V + h})
            - psi({**solve_bias, gate_terminal: gate_bias_V - h})
        ) / (2 * h)
        if not (np.all(np.isfinite(K)) and np.all(np.isfinite(alpha))):
            return _failed(MappingRunStatus.NONFINITE, "non-finite K_psi or alpha_g", base)
        K_grounded, alpha_grounded = K, alpha
        if floating:
            K, alpha = _floating_effective(
                mesh, ids, grid, zero, groups, controls, K, alpha, gate_terminal,
                parasitic_F_per_m,
            )  # fmt: skip
    except np.linalg.LinAlgError as exc:
        return _failed(MappingRunStatus.FLOATING_SINGULAR, f"C_ff not invertible: {exc}", base)
    except (ValueError, FloatingPointError, KeyError) as exc:
        return _failed(MappingRunStatus.COUPLING_FAILED, str(exc), base)

    try:
        with np.errstate(all="raise"):
            K_Vth = threshold_map(K, alpha, alpha_min=alpha_min)
            if K_Vth is None:
                detail = f"alpha_g={alpha.tolist()} not finite or below alpha_min={alpha_min:g}"
                return _failed(MappingRunStatus.ALPHA_G_SINGULAR, detail, base)
            sigma = np.zeros(len(ROWS))
            s = np.linalg.svd(K_Vth, compute_uv=False)
            sigma[: s.size] = s
            floor = rank_rtol * float(sigma[0])
            dpsi = None if dP is None else K @ dP
            dvth = None if dP is None else K_Vth @ dP
    except (FloatingPointError, np.linalg.LinAlgError) as exc:
        return _failed(MappingRunStatus.NONFINITE, f"overflow or SVD failure: {exc}", base)
    finite = [K_Vth, sigma, dpsi, dvth]
    if not all(x is None or np.all(np.isfinite(x)) for x in finite):
        return _failed(MappingRunStatus.NONFINITE, "non-finite mapped quantity", base)
    extrapolated = None
    if dP is not None and linear_range_dP_C_per_m2 is not None:
        lo, hi = linear_range_dP_C_per_m2
        extrapolated = bool(np.any((dP < lo) | (dP > hi)))
    allowed, detail = _provenance(
        coupling_provenance, K_grounded, alpha_grounded, columns, floating, provenance_column_map
    )
    return KVthMappingResult(
        status=MappingRunStatus.OK, status_detail="", K_psi_V_m2_per_C=K, alpha_g=alpha,
        K_Vth_V_m2_per_C=K_Vth, singular_values_V_m2_per_C=sigma,
        singular_value_floor_V_m2_per_C=floor,
        controllable_directions=int(np.count_nonzero(sigma > floor)),
        delta_P_C_per_m2=dP, delta_psi_V=dpsi, delta_Vth_V=dvth, extrapolated=extrapolated,
        downstream_use_allowed=allowed, provenance_detail=detail,
        **base,  # type: ignore[arg-type]
    )  # fmt: skip


def _validate(
    terminals: Mapping[str, object],
    gate_terminal: str,
    columns: tuple[str, ...],
    dP: FloatArray | None,
    groups: Mapping[str, tuple[str, ...]] | None,
    subdivisions: int,
    *,
    scalars: Mapping[str, float],
    linear_range: tuple[float, float] | None,
) -> str:
    """Return a description of the first invalid argument, or the empty string."""
    if gate_terminal not in terminals:
        return f"gate terminal {gate_terminal!r} is not in the mesh"
    bad = [k for k, v in scalars.items() if not np.isfinite(v)]
    if bad:
        return f"non-finite argument(s): {bad}"
    if scalars["gate_step_V"] <= 0 or scalars["alpha_min"] <= 0:
        return "gate_step_V and alpha_min must be positive"
    if scalars["quantum_thickness_m"] <= 0 or not 0 < scalars["rank_rtol"] < 1:
        return "quantum_thickness_m must be positive and rank_rtol in (0, 1)"
    if scalars["parasitic_F_per_m"] < 0:
        return "parasitic capacitance must be non-negative"
    if isinstance(subdivisions, bool) or subdivisions < 1:
        return "subdivisions must be an integer >= 1"
    if dP is not None:
        if dP.shape != (len(columns),):
            return f"delta_P must have shape ({len(columns)},)"
        if not np.all(np.isfinite(dP)):
            return "delta_P must be finite"
    if linear_range is not None:
        lo, hi = linear_range
        if not (np.isfinite(lo) and np.isfinite(hi) and lo <= hi):
            return "linear_range_dP_C_per_m2 must be finite with lo <= hi"
    if groups is not None:
        used: list[str] = []
        for name, members in groups.items():
            if not members:
                return f"floating group {name!r} is empty"
            if gate_terminal in members:
                return f"floating group {name!r} contains the gate terminal {gate_terminal!r}"
            used.extend(members)
        if not groups:
            return "floating read needs at least one floating group"
        if len(set(used)) != len(used) or not set(used) <= set(terminals):
            return "floating groups must be disjoint existing terminals"
    return ""


def _provenance(
    field: FieldResult | None,
    K: FloatArray,
    alpha: FloatArray,
    columns: tuple[str, ...],
    floating: bool,
    column_map: Mapping[str, str] | None,
) -> tuple[bool, str]:
    """(downstream_use_allowed, detail): True only for converged, mesh-validated, matching K."""
    if field is None:
        return False, "diagnostic: no converged mesh-validated coupling provenance supplied"
    if floating:
        return False, "diagnostic: convergence evidence covers the grounded K, not floating"
    conv = field.K_convergence
    if (
        field.coupling_status is not SimStatus.OK
        or field.K_V_m2_per_C is None
        or field.alpha_g is None
        or conv is None
        or not conv.passed
    ):
        return False, "diagnostic: supplied coupling is not OK with passing mesh convergence"
    if (
        field.K_rows != ROWS
        or field.K_V_m2_per_C.shape != K.shape
        or field.alpha_g.shape != alpha.shape
        or field.K_columns != tuple((column_map or {}).get(c, c) for c in columns)
        or field.K_quantity is not CouplingQuantity.CHANNEL_POTENTIAL
        or field.K_metric != K_METRIC
        or field.model_level is not ModelLevel.F1
        or conv.quantity != "K_psi_V_m2_per_C+alpha_g"
        or not np.allclose(field.K_V_m2_per_C, K, rtol=1e-6, atol=0.0)
        or not np.allclose(field.alpha_g, alpha, rtol=1e-6, atol=0.0)
    ):
        return False, "diagnostic: supplied coupling does not match this mapping's K and alpha_g"
    return True, "K and alpha_g match a converged mesh-validated coupling result"


def _floating_effective(
    mesh: RectilinearMesh,
    ids: IntArray,
    grid: object,
    zero: Mapping[str, float],
    groups: Mapping[str, tuple[str, ...]],
    controls: Mapping[str, Sequence[str]],
    K: FloatArray,
    alpha: FloatArray,
    gate_terminal: str,
    parasitic_F_per_m: float,
) -> tuple[FloatArray, FloatArray]:
    names = list(groups)
    nf = len(names)
    probe = 0.1  # C/m^2; the problem is linear, so the value cancels

    def charges(sol_terminal_charge: Mapping[str, float]) -> FloatArray:
        return np.array([sum(sol_terminal_charge[t] for t in groups[g]) for g in names])

    def psi_of(phi: FloatArray) -> FloatArray:
        return np.array([channel_potential(mesh, ids, phi, t) for t in ROWS])

    A = np.empty((len(ROWS), nf))
    C_ff = np.empty((nf, nf))
    for b, g in enumerate(names):
        sol = grid.solve({**zero, **dict.fromkeys(groups[g], 1.0)})  # type: ignore[attr-defined]
        A[:, b] = psi_of(sol.phi_V)
        C_ff[:, b] = charges(sol.terminal_charge_C_per_m)
    C_ff = 0.5 * (C_ff + C_ff.T) + parasitic_F_per_m * np.eye(nf)  # reciprocity; add c_x
    g_hi = grid.solve({**zero, gate_terminal: 1.0})  # type: ignore[attr-defined]
    C_fg = charges(g_hi.terminal_charge_C_per_m)
    ny, nx = ids.shape
    Q_fP = np.empty((nf, len(controls)))
    for j, tiers in enumerate(controls.values()):
        P = np.zeros((ny, nx, 2))
        for tier in tiers:
            normal = trim_to_channel_normal(mesh, ids, tier)
            P[_region_mask(mesh, ids, f"hzo_{tier}")] = probe * normal
        sol = grid.solve(dict(zero), polarization_C_per_m2=P)  # type: ignore[attr-defined]
        Q_fP[:, j] = charges(sol.terminal_charge_C_per_m) / probe
    if not (np.all(np.isfinite(C_ff)) and np.linalg.cond(C_ff) < 1e12):
        raise np.linalg.LinAlgError("floating capacitance matrix is singular or ill-conditioned")
    K_eff, alpha_eff = eliminate_floating(K, alpha, A, C_ff, C_fg, Q_fP)
    return K_eff, alpha_eff
