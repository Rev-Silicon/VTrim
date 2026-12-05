"""Interface-aligned quadrilateral grids for the CFET cross-sections."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from vtrim.core.interfaces import FloatArray, Geometry, IntArray
from vtrim.device.geometry import (
    CrossSectionDimensions,
    Tier,
    TrimWall,
    cross_section_regions,
)


@dataclass(frozen=True)
class RectilinearMesh:
    geometry: Geometry
    x_edges_m: FloatArray
    y_edges_m: FloatArray
    region_names: dict[int, str]


def _refine(coordinates: FloatArray, subdivisions: int) -> FloatArray:
    positions = np.unique(coordinates)
    intervals = [
        np.linspace(start, stop, subdivisions, endpoint=False)
        for start, stop in zip(positions[:-1], positions[1:], strict=True)
    ]
    edges = np.concatenate((*intervals, positions[-1:]))
    if not np.all(np.isfinite(edges)) or np.any(np.diff(edges) <= 0):
        raise ValueError("mesh edge positions must be finite and strictly increasing")
    return edges


def build_cfet_mesh(
    device_id: str,
    dimensions: CrossSectionDimensions,
    *,
    upper_tier: Tier,
    wall: TrimWall | None,
    subdivisions: int = 1,
) -> RectilinearMesh:
    """Create a mesh whose node order is row-major in y and whose cells are CCW."""
    if type(subdivisions) is not int or subdivisions < 1:
        raise ValueError("subdivisions must be a positive integer")
    rectangles = cross_section_regions(device_id, dimensions, upper_tier=upper_tier, wall=wall)
    padding = dimensions.padding_m
    x = np.array([edge for r in rectangles for edge in (r.x0_m, r.x1_m)])
    y = np.array([edge for r in rectangles for edge in (r.y0_m, r.y1_m)])
    x_edges = _refine(np.r_[x.min() - padding, x, x.max() + padding], subdivisions)
    y_edges = _refine(np.r_[y.min() - padding, y, y.max() + padding], subdivisions)

    xx, yy = np.meshgrid(x_edges, y_edges)
    coords = np.column_stack((xx.ravel(), yy.ravel()))
    nodes = np.arange(coords.shape[0], dtype=np.int64).reshape(xx.shape)
    cells = np.stack((nodes[:-1, :-1], nodes[:-1, 1:], nodes[1:, 1:], nodes[1:, :-1]), axis=-1)
    region_grid = np.zeros(cells.shape[:2], dtype=np.int64)
    materials = {0: "sio2"}
    names = {0: "dielectric_fill"}
    terminal_cells: dict[str, list[IntArray]] = {}
    electrode_regions: dict[str, list[int]] = {}
    for i, rectangle in enumerate(rectangles, 1):
        x0, x1 = np.searchsorted(x_edges, [rectangle.x0_m, rectangle.x1_m])
        y0, y1 = np.searchsorted(y_edges, [rectangle.y0_m, rectangle.y1_m])
        region = region_grid[y0:y1, x0:x1]
        if region.size == 0 or np.any(region):
            raise ValueError(f"degenerate or overlapping region {rectangle.name!r}")
        region[:] = i
        materials[i] = rectangle.material
        names[i] = rectangle.name
        if rectangle.name.startswith("hzo_"):  # V1 segmented film of tier t drives trim_<t> (A3)
            electrode_regions.setdefault(f"trim_{rectangle.name[4:]}", []).append(i)
        if rectangle.terminal is not None:
            terminal_cells.setdefault(rectangle.terminal, []).append(cells[y0:y1, x0:x1].ravel())

    terminals = {tag: np.unique(np.concatenate(parts)) for tag, parts in terminal_cells.items()}
    all_terminal_nodes = np.concatenate(list(terminals.values()))
    if np.unique(all_terminal_nodes).size != all_terminal_nodes.size:
        raise ValueError("distinct conductors share mesh nodes")
    geometry = Geometry(
        device_id,
        coords,
        cells.reshape(-1, 4),
        region_grid.ravel(),
        materials,
        terminals,
        electrode_regions={k: tuple(v) for k, v in electrode_regions.items()},
    )
    return RectilinearMesh(geometry, x_edges, y_edges, names)
