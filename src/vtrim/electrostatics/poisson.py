"""F1 finite-volume solver for the zero-charge parallel-plate benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

import numpy as np
from scipy.sparse import coo_matrix  # type: ignore[import-untyped]
from scipy.sparse.linalg import splu  # type: ignore[import-untyped]

from vtrim.core.interfaces import FloatArray, ModelLevel


@dataclass(frozen=True)
class PlateSolution:
    """Potential at grid nodes and (Ex, Ey) at cell centers, indexed [y, x]."""

    phi_V: FloatArray
    E_V_per_m: FloatArray
    bottom_charge_C_per_m: float
    top_charge_C_per_m: float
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
    dx = _cell_widths(x_edges_m, "x")
    dy = _cell_widths(y_edges_m, "y")
    ny, nx = dy.size, dx.size
    if permittivity_F_per_m.shape != (ny, nx):
        raise ValueError(f"permittivity shape must be {(ny, nx)} in (y, x) order")
    if not np.all(np.isfinite(permittivity_F_per_m) & (permittivity_F_per_m > 0)):
        raise ValueError("permittivity must be finite and positive in every cell")
    delta_V = top_V - bottom_V
    if not np.all(np.isfinite([bottom_V, top_V, delta_V])):
        raise ValueError("plate voltages and their difference must be finite")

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

    nodes = np.arange((ny + 1) * (nx + 1)).reshape(ny + 1, nx + 1)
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

    # Assemble the Dirichlet right-hand side in a gauge relative to the bottom
    # plate so fields and charges are independent of the common-mode voltage.
    relative_phi = np.zeros(nodes.size)
    relative_phi[nodes[-1]] = delta_V
    interior = nodes[1:-1].ravel()
    if interior.size:
        rhs = -(laplacian[interior] @ relative_phi)
        relative_phi[interior] = splu(laplacian[interior][:, interior].tocsc()).solve(rhs)

    grid = relative_phi.reshape(nodes.shape)
    grad_x = np.diff(grid, axis=1) / dx[None, :]
    grad_y = np.diff(grid, axis=0) / dy[:, None]
    field = -0.5 * np.stack((grad_x[:-1] + grad_x[1:], grad_y[:, :-1] + grad_y[:, 1:]), axis=-1)
    phi_V = grid + bottom_V
    phi_V[-1] = top_V
    bottom_charge = float(-np.dot(vertical_g[0], grid[1] - grid[0]))
    top_charge = float(np.dot(vertical_g[-1], grid[-1] - grid[-2]))
    if (
        not np.all(np.isfinite(phi_V))
        or not np.all(np.isfinite(field))
        or not np.all(np.isfinite([bottom_charge, top_charge]))
    ):
        raise FloatingPointError("parallel-plate solve produced nonfinite values")
    return PlateSolution(phi_V, field, bottom_charge, top_charge)
