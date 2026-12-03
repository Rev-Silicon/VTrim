"""F1 finite-volume electrostatics on structured, interface-aligned grids.

Equations and units (spec §04; docs/physics/ELECTROSTATICS.md §3, §5): E = −∇φ, D = εE + P,
∇·D = ρ_free, i.e. ∇·(ε∇φ) = ∇·P − ρ_free. SI throughout, per cell: background ε in F/m,
switchable P = (P_x, P_y) in C/m², ρ_free in C/m³. Charges and fluxes are per metre out of plane
(C/m). Arrays are indexed [y, x]: ε, ρ_free (ny, nx); P (ny, nx, 2); φ (ny+1, nx+1).

Vertex-centred box method (§5.2). A node's control volume is bounded by its cells' mid-lines,
so the dual face crossing edge i→j (length h, unit vector t from i to j) splits into one
half-cell piece per adjoining cell c, of length ℓ_c. Each piece lies in one cell, where ε_c and
P_c are constant, so the D-flux from i to j is

    F_ij = Σ_c ℓ_c [ε_c (φ_i − φ_j)/h + P_c·t]   (C/m),   Σ_j F_ij = Q_i at free nodes,

with Q_i = Σ_c ρ_c A_c / 4, the free charge in the quarter of each cell the node's volume holds.
Interfaces lie on mesh lines, so no piece crosses one. Normal-D continuity across an interface
is the balance of the interface node f: in 1D, −ε_L(φ_f − φ_L)/h_L + P_L = −ε_R(φ_R − φ_f)/h_R
+ P_R. Eliminating φ_f gives the harmonic-mean ε̄ and the inverse-ε-weighted P̄ of §5.1, so the
P weighting is consistent with the harmonic ε (not the arithmetic mean of the §5.1 pitfall) and
layered stacks are exact to round-off.

Bound charge is counted once, only through the P·t terms: a node's net outward P-flux is minus
its bound charge, so uniform P cancels at every node it surrounds and only P discontinuities act
as sources. Terminal charge is the conductor's free charge: the net outward D-flux of its nodes,
P included (§5.3 item 4), minus the enclosed ρ_free. Signs: at P = 0 the higher-potential
electrode is positive. P pointing away from an electrode raises the potential beyond the
polarized layer; with both electrodes grounded and the film on electrode A,
φ_interface = P_n / (C_1 + C_2) > 0 (§7 B3). For a trim, P_n = P·n̂_tc > 0 (toward the channel)
raises the channel potential (§7 B4).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

import numpy as np
from scipy.sparse import coo_matrix  # type: ignore[import-untyped]
from scipy.sparse.linalg import splu  # type: ignore[import-untyped]

from vtrim.core.interfaces import FloatArray, IntArray, ModelLevel


@dataclass(frozen=True)
class PlateSolution:
    """Potential at grid nodes and (Ex, Ey) at cell centers, indexed [y, x]."""

    phi_V: FloatArray
    E_V_per_m: FloatArray
    bottom_charge_C_per_m: float
    top_charge_C_per_m: float
    model_level: ClassVar[ModelLevel] = ModelLevel.F1


@dataclass(frozen=True)
class DirichletSolution:
    """Node potentials, cell-centred (Ex, Ey) and signed conductor charge per metre."""

    phi_V: FloatArray
    E_V_per_m: FloatArray
    terminal_charge_C_per_m: dict[str, float]
    model_level: ClassVar[ModelLevel] = ModelLevel.F1


@dataclass(frozen=True, eq=False)
class DirichletGrid:
    """Box-method operator assembled and factored once by :func:`factor_dirichlet_grid`."""

    dx_m: FloatArray
    dy_m: FloatArray
    terminals: dict[str, IntArray]
    fixed: IntArray
    left: IntArray
    right: IntArray
    conductance: FloatArray
    interior: IntArray
    coupling: Any  # scipy.sparse CSR rows of the interior nodes
    factor: Any  # scipy SuperLU of the interior block, None if every node is fixed

    def solve(
        self,
        terminal_voltage_V: Mapping[str, float],
        *,
        polarization_C_per_m2: FloatArray | None = None,
        free_charge_C_per_m3: FloatArray | None = None,
    ) -> DirichletSolution:
        """Solve for one right-hand side, reusing the factorization (§5.6)."""
        return _solve_factored(
            self, terminal_voltage_V, polarization_C_per_m2, free_charge_C_per_m3
        )


def _cell_widths(edges_m: FloatArray, axis: str) -> FloatArray:
    if edges_m.ndim != 1 or edges_m.size < 2:
        raise ValueError(f"{axis} edges must be a vector of at least two positions")
    widths = np.diff(edges_m)
    if not np.all(np.isfinite(edges_m)) or not np.all(np.isfinite(widths)):
        raise ValueError(f"{axis} positions and widths must be finite")
    if np.any(widths <= 0):
        raise ValueError(f"{axis} edges must be strictly increasing")
    return widths


def solve_parallel_plates(
    x_edges_m: FloatArray,
    y_edges_m: FloatArray,
    permittivity_F_per_m: FloatArray,
    *,
    bottom_V: float,
    top_V: float,
    polarization_C_per_m2: FloatArray | None = None,
    free_charge_C_per_m3: FloatArray | None = None,
) -> PlateSolution:
    """Solve ∇·(ε∇φ) = ∇·P − ρ_free on an interface-aligned Cartesian grid.

    Each cell has a positive absolute permittivity. The horizontal edges
    of the domain are fixed-voltage plates. The vertical edges have zero
    normal displacement. Charge is reported per metre out of plane.
    """
    nx = x_edges_m.size
    top_start = (y_edges_m.size - 1) * nx
    result = solve_dirichlet_grid(
        x_edges_m,
        y_edges_m,
        permittivity_F_per_m,
        {
            "bottom": np.arange(nx, dtype=np.int64),
            "top": np.arange(top_start, top_start + nx, dtype=np.int64),
        },
        {"bottom": bottom_V, "top": top_V},
        polarization_C_per_m2=polarization_C_per_m2,
        free_charge_C_per_m3=free_charge_C_per_m3,
    )
    return PlateSolution(
        result.phi_V,
        result.E_V_per_m,
        result.terminal_charge_C_per_m["bottom"],
        result.terminal_charge_C_per_m["top"],
    )


def solve_dirichlet_grid(
    x_edges_m: FloatArray,
    y_edges_m: FloatArray,
    permittivity_F_per_m: FloatArray,
    terminals: Mapping[str, IntArray],
    terminal_voltage_V: Mapping[str, float],
    *,
    polarization_C_per_m2: FloatArray | None = None,
    free_charge_C_per_m3: FloatArray | None = None,
) -> DirichletSolution:
    """Solve ∇·(ε∇φ) = ∇·P − ρ_free with fixed electrode voltages and insulating outer edges.

    One-shot :func:`factor_dirichlet_grid` + :meth:`DirichletGrid.solve`. ``None`` (or zero)
    sources give the Laplace solve.
    """
    return factor_dirichlet_grid(x_edges_m, y_edges_m, permittivity_F_per_m, terminals).solve(
        terminal_voltage_V,
        polarization_C_per_m2=polarization_C_per_m2,
        free_charge_C_per_m3=free_charge_C_per_m3,
    )


def factor_dirichlet_grid(
    x_edges_m: FloatArray,
    y_edges_m: FloatArray,
    permittivity_F_per_m: FloatArray,
    terminals: Mapping[str, IntArray],
) -> DirichletGrid:
    """Assemble and factor the operator once for many voltage, P and ρ_free solves.

    Each terminal names a disjoint, nonempty set of row-major node indices.
    Boundary nodes outside the terminal sets have zero outward flux.
    """
    dx = _cell_widths(x_edges_m, "x")
    dy = _cell_widths(y_edges_m, "y")
    ny, nx = dy.size, dx.size
    if permittivity_F_per_m.shape != (ny, nx):
        raise ValueError(f"permittivity shape must be {(ny, nx)} in (y, x) order")
    if not np.all(np.isfinite(permittivity_F_per_m) & (permittivity_F_per_m > 0)):
        raise ValueError("permittivity must be finite and positive in every cell")
    if not terminals:
        raise ValueError("at least one terminal is required")

    node_count = (ny + 1) * (nx + 1)
    for tag, indices in terminals.items():
        if (
            indices.ndim != 1
            or indices.size == 0
            or indices.dtype.kind not in "iu"
            or np.any(indices < 0)
            or np.any(indices >= node_count)
        ):
            raise ValueError(f"terminal {tag!r} requires valid row-major node indices")
    fixed = np.concatenate(list(terminals.values()))
    if np.unique(fixed).size != fixed.size:
        raise ValueError("terminal node lists must not share or repeat indices")

    # The dual face through each edge receives a half-cell contribution from
    # each adjoining cell. Domain boundaries contribute only one half-cell.
    horizontal_g = np.zeros((ny + 1, nx))
    vertical_g = np.zeros((ny, nx + 1))
    gx_half = 0.5 * permittivity_F_per_m * (dy[:, None] / dx[None, :])
    gy_half = 0.5 * permittivity_F_per_m * (dx[None, :] / dy[:, None])
    horizontal_g[:-1] += gx_half
    horizontal_g[1:] += gx_half
    vertical_g[:, :-1] += gy_half
    vertical_g[:, 1:] += gy_half

    nodes = np.arange(node_count, dtype=np.int64).reshape(ny + 1, nx + 1)
    left = np.concatenate((nodes[:, :-1].ravel(), nodes[:-1, :].ravel()))
    right = np.concatenate((nodes[:, 1:].ravel(), nodes[1:, :].ravel()))
    conductance = np.concatenate((horizontal_g.ravel(), vertical_g.ravel()))
    if not np.all(np.isfinite(conductance) & (conductance > 0)):
        raise ValueError("grid and permittivity must yield finite, positive edge coefficients")
    laplacian = coo_matrix(
        (
            np.concatenate((conductance, conductance, -conductance, -conductance)),
            (
                np.concatenate((left, right, left, right)),
                np.concatenate((left, right, right, left)),
            ),
        ),
        shape=(nodes.size, nodes.size),
    ).tocsr()
    free = np.ones(nodes.size, dtype=np.bool_)
    free[fixed] = False
    interior = np.flatnonzero(free)
    coupling = laplacian[interior]
    factor = splu(coupling[:, interior].tocsc()) if interior.size else None
    return DirichletGrid(
        dx, dy, dict(terminals), fixed, left, right, conductance, interior, coupling, factor
    )


def _solve_factored(
    grid: DirichletGrid,
    terminal_voltage_V: Mapping[str, float],
    polarization_C_per_m2: FloatArray | None,
    free_charge_C_per_m3: FloatArray | None,
) -> DirichletSolution:
    if terminal_voltage_V.keys() != grid.terminals.keys():
        raise ValueError("terminal names must match the supplied voltages")
    reference_V = min(terminal_voltage_V.values())
    fixed_voltages = np.concatenate(
        [
            np.full(nodes.size, terminal_voltage_V[tag], dtype=np.float64)
            for tag, nodes in grid.terminals.items()
        ]
    )
    relative_voltages = fixed_voltages - reference_V
    if not np.all(np.isfinite(relative_voltages)):
        raise ValueError("terminal voltages and their differences must be finite")

    dx, dy, left, right = grid.dx_m, grid.dy_m, grid.left, grid.right
    ny, nx = dy.size, dx.size
    node_count = (ny + 1) * (nx + 1)
    # Polarization flux ℓ_c P_c·t of each half-cell piece, in the same edge order as g.
    edge_P = np.zeros_like(grid.conductance)
    if polarization_C_per_m2 is not None:
        P = _cell_array("polarization", polarization_C_per_m2, (ny, nx, 2))
        horizontal_P = np.zeros((ny + 1, nx))
        vertical_P = np.zeros((ny, nx + 1))
        Px_half = 0.5 * P[..., 0] * dy[:, None]
        Py_half = 0.5 * P[..., 1] * dx[None, :]
        horizontal_P[:-1] += Px_half
        horizontal_P[1:] += Px_half
        vertical_P[:, :-1] += Py_half
        vertical_P[:, 1:] += Py_half
        edge_P = np.concatenate((horizontal_P.ravel(), vertical_P.ravel()))
    # Free charge: a quarter of each cell's ρ·A lies in each corner node's control volume.
    node_free_charge = np.zeros((ny + 1, nx + 1))
    if free_charge_C_per_m3 is not None:
        rho = _cell_array("free charge", free_charge_C_per_m3, (ny, nx))
        quarter = 0.25 * rho * dy[:, None] * dx[None, :]
        for rows in (slice(None, -1), slice(1, None)):
            for cols in (slice(None, -1), slice(1, None)):
                node_free_charge[rows, cols] += quarter
    free_charge = node_free_charge.ravel()
    outward_P = np.bincount(left, edge_P, node_count) - np.bincount(right, edge_P, node_count)

    # Remove the common-mode voltage before solving and evaluating fluxes.
    relative_phi = np.zeros(node_count)
    relative_phi[grid.fixed] = relative_voltages
    interior = grid.interior
    if interior.size:
        rhs = (free_charge - outward_P)[interior] - grid.coupling @ relative_phi
        relative_phi[interior] = grid.factor.solve(rhs)

    phi_grid = relative_phi.reshape(ny + 1, nx + 1)
    grad_x = np.diff(phi_grid, axis=1) / dx[None, :]
    grad_y = np.diff(phi_grid, axis=0) / dy[:, None]
    field = -0.5 * np.stack((grad_x[:-1] + grad_x[1:], grad_y[:, :-1] + grad_y[:, 1:]), axis=-1)
    phi_V = relative_phi + reference_V
    phi_V[grid.fixed] = fixed_voltages
    # Terminal charge: net outward D-flux (P included) minus the enclosed free charge.
    edge_charge = grid.conductance * (relative_phi[left] - relative_phi[right]) + edge_P
    node_charge = np.bincount(left, weights=edge_charge, minlength=node_count) - np.bincount(
        right, weights=edge_charge, minlength=node_count
    )
    node_charge -= free_charge
    charges = {tag: float(node_charge[indices].sum()) for tag, indices in grid.terminals.items()}
    if (
        not np.all(np.isfinite(phi_V))
        or not np.all(np.isfinite(field))
        or not np.all(np.isfinite(list(charges.values())))
    ):
        raise FloatingPointError("fixed-voltage solve produced nonfinite values")
    return DirichletSolution(phi_V.reshape(ny + 1, nx + 1), field, charges)


def _cell_array(name: str, values: FloatArray, shape: tuple[int, ...]) -> FloatArray:
    array = np.asarray(values, dtype=np.float64)
    if array.shape != shape:
        raise ValueError(f"{name} shape must be {shape} in (y, x) order")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must be finite in every cell")
    return array


def region_polarization(
    region_ids: IntArray, polarization_C_per_m2: Mapping[int, tuple[float, float]]
) -> FloatArray:
    """Expand per-region (P_x, P_y) in C/m² to an (ny, nx, 2) cell array; others get P = 0.

    ``region_ids`` is the (ny, nx) region grid, e.g. ``Geometry.region_ids`` reshaped.
    """
    if region_ids.ndim != 2:
        raise ValueError("region_ids must be the (ny, nx) cell grid")
    unknown = set(polarization_C_per_m2) - set(np.unique(region_ids).tolist())
    if unknown:
        raise ValueError(f"polarized regions {sorted(unknown)} are not in the mesh")
    polarization = np.zeros((*region_ids.shape, 2))
    for region, vector in polarization_C_per_m2.items():
        polarization[region_ids == region] = vector
    return _cell_array("polarization", polarization, polarization.shape)
