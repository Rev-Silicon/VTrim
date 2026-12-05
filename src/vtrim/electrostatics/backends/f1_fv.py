"""``ElectrostaticsBackend`` adapter over the F1 finite-volume solver (ADR 0003 section 3 step 4).

Physics is unchanged: this wraps :func:`vtrim.electrostatics.poisson.factor_dirichlet_grid`.
The adapter only (a) maps retained polarization states onto the grid, (b) reshapes outputs to the
contract (docs/physics/ELECTROSTATICS.md R6: ``phi_V (ny+1, nx+1) -> (n_nodes,)``,
``E (ny, nx, 2) -> (n_cells, 2)``, both row-major in y like ``device.mesh``), and (c) turns solver
failure into a status.

Per ADR 0003 A18 ``solve`` never returns K (``coupling_status`` None); the validated K is
assembled from a mesh study by :mod:`vtrim.electrostatics.coupling_study`.

Polarization: state ``P_C_per_m2`` > 0 points along n_tc (film toward channel). The unit vector
is derived from the geometry alone: from the centroid of the electrode's film regions toward the
centroid of the ``si`` cells that share the film's y-range, which must lie along a mesh axis.
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import numpy.typing as npt

from vtrim.core.interfaces import (
    Bias,
    FieldResult,
    FloatArray,
    Geometry,
    ModelLevel,
    PolarizationState,
    SimStatus,
    require_unique_electrodes,
)
from vtrim.electrostatics.poisson import factor_dirichlet_grid

CHANNEL_MATERIAL = "si"


def _cell_boxes(geometry: Geometry) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
    corners = geometry.coords_m[geometry.cells]  # (n_cells, nodes_per_cell, 2)
    x, y = corners[..., 0], corners[..., 1]
    return x.min(1), x.max(1), y.min(1), y.max(1)


def _film_to_channel_normal(geometry: Geometry, regions: tuple[int, ...]) -> FloatArray:
    """n_tc for one film segment, from geometry alone.

    TODO: unify with ``coupling.trim_to_channel_normal`` (name-based, needs the mesh); the two
    are pinned equal on V1 by tests/physics/test_es_adapter.py. One segment per electrode only.
    """
    if len(regions) != 1:
        raise ValueError(f"per-segment normals are not supported: electrode has {len(regions)}")
    x0, x1, y0, y1 = _cell_boxes(geometry)
    area = (x1 - x0) * (y1 - y0)
    film = np.isin(geometry.region_ids, regions)
    if not film.any():
        raise ValueError(f"electrode regions {regions} are not in the geometry")
    y_lo, y_hi = y0[film].min(), y1[film].max()
    si_ids = [r for r, m in geometry.materials.items() if m == CHANNEL_MATERIAL]
    yc = 0.5 * (y0 + y1)
    channel = np.isin(geometry.region_ids, si_ids) & (yc > y_lo) & (yc < y_hi)
    if not channel.any():
        raise ValueError("no channel cells share the film's y-range")

    def centroid(mask: npt.NDArray[np.bool_]) -> FloatArray:
        w = area[mask]
        out: FloatArray = (
            np.array([(w * 0.5 * (x0 + x1)[mask]).sum(), (w * yc[mask]).sum()]) / w.sum()
        )
        return out

    offset = centroid(channel) - centroid(film)
    axis = int(np.argmax(np.abs(offset)))
    if abs(offset[1 - axis]) > 1e-9 * abs(offset[axis]):
        raise ValueError("film does not face the channel along a mesh axis")
    normal = np.zeros(2)
    normal[axis] = np.sign(offset[axis])
    return normal


def _failed(geometry: Geometry, status: SimStatus) -> FieldResult:
    """Missing result (v0.1.1): None fields and no charges, never zeros."""
    return FieldResult(
        phi_V=None,
        E_V_per_m=None,
        terminal_charge_C_per_m={},
        K_V_m2_per_C=None,
        residuals={},
        model_level=ModelLevel.F1,
        status=status,
        coupling_status=None,
    )


class F1FiniteVolumeBackend:
    """F1 electrostatics on structured interface-aligned grids (``ElectrostaticsBackend``)."""

    model_level = ModelLevel.F1

    def __init__(self, permittivity_F_per_m_by_material: Mapping[str, float]) -> None:
        self._eps = dict(permittivity_F_per_m_by_material)

    def solve(
        self, geometry: Geometry, bias: Bias, polarization: tuple[PolarizationState, ...]
    ) -> FieldResult:
        require_unique_electrodes(polarization)
        x_edges = np.unique(geometry.coords_m[:, 0])
        y_edges = np.unique(geometry.coords_m[:, 1])
        ny, nx = y_edges.size - 1, x_edges.size - 1
        xx, yy = np.meshgrid(x_edges, y_edges)
        if (
            geometry.coords_m.shape[0] != (ny + 1) * (nx + 1)
            or geometry.cells.shape[0] != ny * nx
            or not np.array_equal(geometry.coords_m, np.column_stack((xx.ravel(), yy.ravel())))
        ):
            raise ValueError(
                "geometry layout mismatch: coords_m is not the row-major (y, x) "
                "meshgrid of its edges"
            )  # an input error, not a solver outcome
        missing = {m for m in geometry.materials.values() if m not in self._eps}
        if missing:
            raise ValueError(f"no permittivity for materials {sorted(missing)}")
        eps_by_region = {r: self._eps[m] for r, m in geometry.materials.items()}
        eps = np.vectorize(eps_by_region.__getitem__)(geometry.region_ids).reshape(ny, nx)

        P = np.zeros((ny, nx, 2))
        ids = geometry.region_ids.reshape(ny, nx)
        for state in polarization:
            if state.electrode_id not in geometry.electrode_regions:
                raise ValueError(f"electrode {state.electrode_id!r} has no regions in geometry")
            regions = geometry.electrode_regions[state.electrode_id]
            P[np.isin(ids, regions)] = state.P_C_per_m2 * _film_to_channel_normal(geometry, regions)
        try:
            grid = factor_dirichlet_grid(x_edges, y_edges, eps, dict(geometry.terminals))
            sol = grid.solve(dict(bias.terminal_V), polarization_C_per_m2=P)
        except (FloatingPointError, RuntimeError, np.linalg.LinAlgError):
            return _failed(geometry, SimStatus.FAILED)
        charges = sol.terminal_charge_C_per_m
        total = sum(charges.values())
        scale = sum(abs(q) for q in charges.values())
        return FieldResult(
            phi_V=sol.phi_V.reshape(-1),
            E_V_per_m=sol.E_V_per_m.reshape(-1, 2),
            terminal_charge_C_per_m=charges,
            K_V_m2_per_C=None,
            residuals={
                "charge_balance_C_per_m": abs(total),
                "charge_balance_relative": abs(total) / scale if scale > 0 else 0.0,
            },
            model_level=ModelLevel.F1,
            status=SimStatus.OK,
            coupling_status=None,
        )
