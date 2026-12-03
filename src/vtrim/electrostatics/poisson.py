"""F1 finite-volume electrostatics on structured, interface-aligned grids."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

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
) -> PlateSolution:
    """Solve ∇·(ε∇φ) = 0 on an interface-aligned Cartesian grid.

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
) -> DirichletSolution:
    """Solve ∇·(ε∇φ) = 0 with fixed electrode voltages and insulating outer edges.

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
    if not terminals or terminals.keys() != terminal_voltage_V.keys():
        raise ValueError("terminal names must match the supplied voltages")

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
    reference_V = min(terminal_voltage_V.values())
    fixed_voltages = np.concatenate(
        [
            np.full(nodes.size, terminal_voltage_V[tag], dtype=np.float64)
            for tag, nodes in terminals.items()
        ]
    )
    relative_voltages = fixed_voltages - reference_V
    if not np.all(np.isfinite(relative_voltages)):
        raise ValueError("terminal voltages and their differences must be finite")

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

    # Remove the common-mode voltage before solving and evaluating fluxes.
    relative_phi = np.zeros(nodes.size)
    relative_phi[fixed] = relative_voltages
    free = np.ones(nodes.size, dtype=np.bool_)
    free[fixed] = False
    interior = np.flatnonzero(free)
    if interior.size:
        rhs = -(laplacian[interior] @ relative_phi)
        relative_phi[interior] = splu(laplacian[interior][:, interior].tocsc()).solve(rhs)

    grid = relative_phi.reshape(nodes.shape)
    grad_x = np.diff(grid, axis=1) / dx[None, :]
    grad_y = np.diff(grid, axis=0) / dy[:, None]
    field = -0.5 * np.stack((grad_x[:-1] + grad_x[1:], grad_y[:, :-1] + grad_y[:, 1:]), axis=-1)
    phi_V = relative_phi + reference_V
    phi_V[fixed] = fixed_voltages
    edge_charge = conductance * (relative_phi[left] - relative_phi[right])
    node_charge = np.bincount(left, weights=edge_charge, minlength=nodes.size) - np.bincount(
        right, weights=edge_charge, minlength=nodes.size
    )
    charges = {tag: float(node_charge[indices].sum()) for tag, indices in terminals.items()}
    if (
        not np.all(np.isfinite(phi_V))
        or not np.all(np.isfinite(field))
        or not np.all(np.isfinite(list(charges.values())))
    ):
        raise FloatingPointError("fixed-voltage solve produced nonfinite values")
    return DirichletSolution(phi_V.reshape(nodes.shape), field, charges)
