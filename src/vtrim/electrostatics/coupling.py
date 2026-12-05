"""F1 coupling from trim polarization to channel potential (docs/physics/ELECTROSTATICS.md §9–§10).

This is **potential leverage**, not a threshold shift. The extracted matrix is

    K_psi[i, j] = Δψ_i / P_j   (V·m²/C),   i ∈ rows ("n", "p"), j ∈ control columns,

the §8 quantity L_ij = ∂ψ_i/∂P_j. It is not ΔVth and is never mapped to one here. The logic-gate
leverage α_g,i = ∂ψ_i/∂V_g (dimensionless) is reported beside it, so a later step can form the
electrostatic gate-equivalent shift −K_psi/α_g (§9) once a fidelity level justifies it.

Channel metric (M1 ``psi_avg``, §9): ψ_i is the area-weighted mean of φ over the cells of region
``channel_<tier>``, using the bilinear interpolant of the node potentials, whose integral over a
rectangular cell is its area times the mean of its four corner potentials.

Control and sign convention: control j drives the HZO region(s) ``hzo_<tier>`` listed for it with
a uniform P = P_probe · n̂_tc, where n̂_tc is the unit vector from that film toward the channel of
the same tier (−x̂ for the V1 wall on the +x face). P_j > 0 therefore points toward the channel,
which raises the channel potential (§7 B4), so the diagonal of K_psi is positive.

Read operating point (§10.2): every terminal grounded (logic gate and trim metals at 0 V), S0
channel (Si as a dielectric with the caller's ε), reference state P⁽⁰⁾ = 0. The problem is
linear, so one back-substitution per control with the stored factorization gives an exact column,
Δψ = ψ(P_probe) − ψ(0) = ψ(P_probe), and the column does not depend on P_probe (B8).

SVD diagnostics (§10.7) are taken over channel space: the singular values of K_psi are padded
with zeros to the number of rows, so a single shared control (V2, 2×1) shows σ₂ = 0, rank 1 and
an infinite condition number. Numerical rank counts σ_k > ``rank_rtol`` · σ₁, a round-off floor
only; mesh and parameter uncertainty (§10.6) are not propagated yet.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from vtrim.core.interfaces import FloatArray, IntArray
from vtrim.device.mesh import RectilinearMesh
from vtrim.electrostatics.poisson import factor_dirichlet_grid

CHANNEL_METRIC = "M1 psi_avg: area-weighted mean of the bilinear node potential over channel_<tier>"
FIDELITY = "F1_electrostatic"
ROWS = ("n", "p")
UNITS = {
    "K_psi_V_m2_per_C": "V·m²/C (Δψ per unit P along n̂_tc)",
    "alpha_g": "1 (∂ψ/∂V_g)",
    "singular_values_V_m2_per_C": "V·m²/C",
    "probe_P_C_per_m2": "C/m²",
}
V1_CONTROLS: Mapping[str, tuple[str, ...]] = {"trim_n": ("n",), "trim_p": ("p",)}
SHARED_CONTROL: Mapping[str, tuple[str, ...]] = {"shared": ("n", "p")}


@dataclass(frozen=True)
class CouplingResult:
    """Trim-polarization → channel-potential leverage at the grounded S0 read point."""

    K_psi_V_m2_per_C: FloatArray  # (len(rows), len(columns))
    rows: tuple[str, ...]
    columns: tuple[str, ...]
    alpha_g: FloatArray  # (len(rows),), ∂ψ_i/∂V_g
    singular_values_V_m2_per_C: FloatArray  # (len(rows),), zero-padded, descending
    rank: int
    condition_number: float  # σ₁/σ_min over channel space; inf if rank-deficient
    subdivisions: int
    probe_P_C_per_m2: float
    is_fixture: bool
    metric: str = CHANNEL_METRIC
    fidelity: str = FIDELITY
    units: Mapping[str, str] = field(default_factory=lambda: dict(UNITS))


def _region_mask(mesh: RectilinearMesh, ids: IntArray, name: str) -> npt.NDArray[np.bool_]:
    mask = np.isin(ids, [r for r, n in mesh.region_names.items() if n == name])
    if not mask.any():
        raise ValueError(f"region {name!r} is not in the mesh")
    return mask


def channel_potential(mesh: RectilinearMesh, ids: IntArray, phi_V: FloatArray, tier: str) -> float:
    """Metric M1: area-weighted mean φ over ``channel_<tier>`` (V)."""
    cell_phi = 0.25 * (phi_V[:-1, :-1] + phi_V[:-1, 1:] + phi_V[1:, :-1] + phi_V[1:, 1:])
    area = np.outer(np.diff(mesh.y_edges_m), np.diff(mesh.x_edges_m))
    mask = _region_mask(mesh, ids, f"channel_{tier}")
    return float((cell_phi * area)[mask].sum() / area[mask].sum())


def trim_to_channel_normal(mesh: RectilinearMesh, ids: IntArray, tier: str) -> FloatArray:
    """Unit n̂_tc from the ``hzo_<tier>`` centroid toward the ``channel_<tier>`` centroid.

    The wall must face the channel along a mesh axis; a skewed offset raises.
    """
    xc = 0.5 * (mesh.x_edges_m[:-1] + mesh.x_edges_m[1:])
    yc = 0.5 * (mesh.y_edges_m[:-1] + mesh.y_edges_m[1:])
    area = np.outer(np.diff(mesh.y_edges_m), np.diff(mesh.x_edges_m))
    centroids = []
    for name in (f"hzo_{tier}", f"channel_{tier}"):
        w = area * _region_mask(mesh, ids, name)
        centroids.append(np.array([(w * xc).sum(), (w * yc[:, None]).sum()]) / w.sum())
    offset = centroids[1] - centroids[0]
    axis = int(np.argmax(np.abs(offset)))
    if abs(offset[1 - axis]) > 1e-9 * abs(offset[axis]):
        raise ValueError(f"hzo_{tier} does not face channel_{tier} along a mesh axis")
    normal = np.zeros(2)
    normal[axis] = np.sign(offset[axis])
    return normal


def extract_coupling(
    mesh: RectilinearMesh,
    permittivity_F_per_m: FloatArray,
    *,
    subdivisions: int,
    is_fixture: bool,
    controls: Mapping[str, Sequence[str]] = V1_CONTROLS,
    probe_P_C_per_m2: float = 0.1,
    gate_terminal: str = "logic_gate",
    rank_rtol: float = 1e-9,
) -> CouplingResult:
    """Extract K_psi and α_g with one factorization: one solve per control plus one for V_g.

    ``controls`` maps a column label to the tiers whose HZO films it drives with one shared P
    (``V1_CONTROLS`` is segmented; ``SHARED_CONTROL`` is the V2-style single state applied to
    both V1 films). ``subdivisions`` is recorded, not used; it must match the mesh build.
    """
    if not np.isfinite(probe_P_C_per_m2) or probe_P_C_per_m2 == 0:
        raise ValueError("probe polarization must be finite and nonzero")
    if not controls:
        raise ValueError("at least one control is required")
    ny, nx = mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1
    ids = mesh.geometry.region_ids.reshape(ny, nx)
    terminals = mesh.geometry.terminals
    if gate_terminal not in terminals:
        raise ValueError(f"gate terminal {gate_terminal!r} is not in the mesh")
    grid = factor_dirichlet_grid(mesh.x_edges_m, mesh.y_edges_m, permittivity_F_per_m, terminals)
    grounded = dict.fromkeys(terminals, 0.0)

    def psi(phi: FloatArray) -> FloatArray:
        return np.array([channel_potential(mesh, ids, phi, tier) for tier in ROWS])

    K = np.empty((len(ROWS), len(controls)))
    for j, tiers in enumerate(controls.values()):
        P = np.zeros((ny, nx, 2))
        for tier in tiers:
            if tier not in ROWS:
                raise ValueError(f"unknown tier {tier!r}")
            normal = trim_to_channel_normal(mesh, ids, tier)
            P[_region_mask(mesh, ids, f"hzo_{tier}")] = probe_P_C_per_m2 * normal
        solution = grid.solve(grounded, polarization_C_per_m2=P)
        K[:, j] = psi(solution.phi_V) / probe_P_C_per_m2
    gate = grid.solve({**grounded, gate_terminal: 1.0})
    alpha_g = psi(gate.phi_V) / 1.0

    sigma = np.zeros(len(ROWS))
    s = np.linalg.svd(K, compute_uv=False)
    sigma[: s.size] = s
    rank = int(np.count_nonzero(sigma > rank_rtol * sigma[0])) if sigma[0] > 0 else 0
    cond = float(sigma[0] / sigma[-1]) if rank == len(ROWS) else float("inf")
    if not (np.all(np.isfinite(K)) and np.all(np.isfinite(alpha_g))):
        raise FloatingPointError("coupling extraction produced nonfinite values")
    return CouplingResult(
        K, ROWS, tuple(controls), alpha_g, sigma, rank, cond, subdivisions,
        probe_P_C_per_m2, is_fixture,
    )  # fmt: skip


@dataclass(frozen=True)
class GridConvergence:
    """Roache observed order and GCI from three grids with ratio r (§6 item 5).

    ``monotone``: successive differences share a sign. ``asymptotic``: they also shrink (p > 0);
    only then are the Richardson value and the fine-grid GCI (F_s = 1.25, relative) defined.
    """

    values: tuple[float, float, float]  # (coarse, medium, fine)
    monotone: bool
    asymptotic: bool
    observed_order: float | None
    richardson: float
    gci_fine: float


def grid_convergence(coarse: float, medium: float, fine: float, r: float = 2.0) -> GridConvergence:
    e21, e32 = fine - medium, medium - coarse
    nan = float("nan")
    scale = max(abs(coarse), abs(medium), abs(fine))
    if max(abs(e21), abs(e32)) <= 1e-14 * scale:  # exactly converged: no order is defined
        return GridConvergence((coarse, medium, fine), True, True, None, fine, 0.0)
    monotone = bool(e21 * e32 > 0)
    p = float(np.log(e32 / e21) / np.log(r)) if monotone else nan
    if not (monotone and p > 0):
        return GridConvergence((coarse, medium, fine), monotone, False, p, nan, nan)
    # Relative GCI is undefined for a zero fine value: report inf rather than divide by zero.
    gci = float(1.25 * abs(e21) / abs(fine) / (r**p - 1)) if fine != 0.0 else float("inf")
    return GridConvergence((coarse, medium, fine), True, True, p, fine + e21 / (r**p - 1), gci)
