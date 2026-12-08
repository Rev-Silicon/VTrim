"""Tensor-product Kuhn (path-simplex) tetrahedral mesh writer for DEVSIM (numpy only, no Gmsh).

Why: DEVSIM's 3D finite volume uses Voronoi (circumcentre) edge couplings, which are consistent
(non-negative, volumes sum exactly) only on Delaunay-compatible tets (WALL3D_PILOT.md section 3).
Every box cell of a rectilinear grid is split into the 6 Kuhn tets (the 6 monotone lattice paths
from corner 000 to corner 111, same diagonal direction in every cell). All 6 tets of a cell share
the cell's circumsphere, whose interior holds no other grid node (each other node lies outside the
cell's interval on at least one axis, and on the others at least as far as the cell faces), so the
mesh is Delaunay (degenerate, cospherical). Non-uniform spacing and void cells keep this property;
faces are shared exactly between neighbours, so the mesh is conforming.

Units: coordinates in nm in, written to the file in cm (DEVSIM). Output is gmsh 2.2 ASCII, read by
`devsim.create_gmsh_mesh`, with one physical group per material (volumes), per interface
`if_<a>_<b>` (names sorted) and per contact (surfaces).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

NM_TO_CM = 1.0e-7
_PERMS = np.array(list(itertools.permutations(range(3))), dtype=np.int64)  # (6, 3)


def uniform_lines(a: float, b: float, h: float) -> np.ndarray:
    """Grid lines from a to b with n = ceil((b-a)/h) equal cells (at least one)."""
    n = max(1, math.ceil((b - a) / h - 1e-9))
    return np.linspace(a, b, n + 1)


def geometric_lines(a: float, b: float, h0: float, ratio: float, fine_at: str = "a") -> np.ndarray:
    """Grid lines from a to b, first cell about h0 at the `fine_at` end, growing by `ratio`.

    The count is chosen so the cumulative sum reaches b; the cell sizes are then rescaled to hit b
    exactly (the realised ratio is therefore about, not exactly, `ratio`).
    """
    if ratio < 1.0:
        raise ValueError("ratio must be >= 1")
    length = b - a
    if ratio == 1.0:
        return uniform_lines(a, b, h0)
    n, total = 1, h0
    while total < length - 1e-12:
        n += 1
        total = h0 * (ratio**n - 1.0) / (ratio - 1.0)
    sizes = h0 * ratio ** np.arange(n)
    sizes = sizes * (length / sizes.sum())
    if fine_at == "b":
        sizes = sizes[::-1]
    return np.concatenate([[a], a + np.cumsum(sizes)])


def merge_lines(*parts: np.ndarray, tol: float = 1e-9) -> np.ndarray:
    """Concatenate consecutive line sets sharing end points; drop duplicates."""
    pts = np.concatenate(parts)
    pts = np.sort(pts)
    keep = np.concatenate([[True], np.diff(pts) > tol])
    return pts[keep]


def write_kuhn_mesh(
    out_file: Path,
    xs: Sequence[float],
    ys: Sequence[float],
    zs: Sequence[float],
    material_of_cell: Callable[[float, float, float], str | None],
    contact_of_face: Callable[[str, int, int, float], str | None],
) -> dict[str, Any]:
    """Write the Kuhn mesh. Coordinates in nm; file in cm.

    `material_of_cell(cx, cy, cz)` returns the material name of a cell (centre, nm) or None for a
    void. `contact_of_face(material, axis, side, coord_nm)` is called for each exterior face of a
    material cell (neighbour is void; side is -1 or +1; coord is the face position on `axis`) and
    returns a contact name or None for a free (zero-flux) face.
    """
    grids = [np.asarray(g, dtype=float) for g in (xs, ys, zs)]
    shape = tuple(len(g) - 1 for g in grids)
    centres = [0.5 * (g[:-1] + g[1:]) for g in grids]
    names: list[str] = []
    mat = np.zeros(shape, dtype=np.int64)  # 0 = void
    for i in range(shape[0]):
        for j in range(shape[1]):
            for k in range(shape[2]):
                m = material_of_cell(centres[0][i], centres[1][j], centres[2][k])
                if m is None:
                    continue
                if m not in names:
                    names.append(m)
                mat[i, j, k] = names.index(m) + 1
    n1 = [s + 1 for s in shape]

    def node_id(i: Any, j: Any, k: Any) -> Any:
        return i + n1[0] * (j + n1[1] * k)

    idx = np.argwhere(mat > 0)  # (nc, 3)
    tets: list[np.ndarray] = []
    tet_tag: list[np.ndarray] = []
    for p in _PERMS:
        c = idx.copy()
        cols = [node_id(c[:, 0], c[:, 1], c[:, 2])]
        for ax in p:
            c[:, ax] += 1
            cols.append(node_id(c[:, 0], c[:, 1], c[:, 2]))
        tets.append(np.stack(cols, axis=1))
        tet_tag.append(mat[idx[:, 0], idx[:, 1], idx[:, 2]])
    tets_a = np.concatenate(tets)
    tet_tag_a = np.concatenate(tet_tag)

    # surface triangles: group name -> list of node triples
    surf: dict[str, list[np.ndarray]] = {}

    def add_face(group: str, cell: np.ndarray, axis: int, hi: int) -> None:
        a, b = [ax for ax in range(3) if ax != axis]  # a < b: diagonal (a0,b0)-(a1,b1)
        base = cell.copy()
        base[:, axis] += hi

        def nid(da: int, db: int) -> np.ndarray:
            c = base.copy()
            c[:, a] += da
            c[:, b] += db
            return node_id(c[:, 0], c[:, 1], c[:, 2])

        n00, n10, n11, n01 = nid(0, 0), nid(1, 0), nid(1, 1), nid(0, 1)
        surf.setdefault(group, []).append(np.stack([n00, n10, n11], axis=1))
        surf[group].append(np.stack([n00, n11, n01], axis=1))

    for axis in range(3):
        pad_shape = list(shape)
        pad_shape[axis] += 2
        padded = np.zeros(pad_shape, dtype=np.int64)
        sl = [slice(None)] * 3
        sl[axis] = slice(1, shape[axis] + 1)
        padded[tuple(sl)] = mat
        lo_sl, hi_sl = [slice(None)] * 3, [slice(None)] * 3
        lo_sl[axis] = slice(0, shape[axis] + 1)  # cell to the - side of each face plane
        hi_sl[axis] = slice(1, shape[axis] + 2)  # cell to the + side
        lo, hi = padded[tuple(lo_sl)], padded[tuple(hi_sl)]
        for f in np.argwhere(lo != hi):  # f[axis] is the face plane index
            m_lo, m_hi = int(lo[tuple(f)]), int(hi[tuple(f)])
            plane = float(grids[axis][f[axis]])
            if m_lo and m_hi:
                a_, b_ = sorted((names[m_lo - 1], names[m_hi - 1]))
                cell = f.copy()
                cell[axis] = f[axis] - 1
                add_face(f"if_{a_}_{b_}", cell[None, :], axis, 1)
            else:
                cell = f.copy()
                if m_lo:  # exterior face on the + side of the material cell
                    cell[axis] = f[axis] - 1
                    cname = contact_of_face(names[m_lo - 1], axis, +1, plane)
                    hi_flag = 1
                else:
                    cname = contact_of_face(names[m_hi - 1], axis, -1, plane)
                    hi_flag = 0
                if cname is not None:
                    add_face(cname, cell[None, :], axis, hi_flag)

    used = np.unique(tets_a)
    remap = np.full(int(np.prod(n1)), -1, dtype=np.int64)
    remap[used] = np.arange(1, len(used) + 1)
    ii = used % n1[0]
    jj = (used // n1[0]) % n1[1]
    kk = used // (n1[0] * n1[1])
    xyz = np.stack([grids[0][ii], grids[1][jj], grids[2][kk]], axis=1) * NM_TO_CM

    groups3 = list(names)
    groups2 = sorted(surf)
    tags = {n: t + 1 for t, n in enumerate(groups3)}
    tags.update({n: len(groups3) + t + 1 for t, n in enumerate(groups2)})
    n_elem = len(tets_a) + sum(len(np.concatenate(v)) for v in surf.values())
    lines: list[str] = ["$MeshFormat", "2.2 0 8", "$EndMeshFormat", "$PhysicalNames"]
    lines.append(str(len(tags)))
    lines += [f'3 {tags[n]} "{n}"' for n in groups3]
    lines += [f'2 {tags[n]} "{n}"' for n in groups2]
    lines += ["$EndPhysicalNames", "$Nodes", str(len(used))]
    lines += [f"{i + 1} {x!r} {y!r} {z!r}" for i, (x, y, z) in enumerate(xyz.tolist())]
    lines += ["$EndNodes", "$Elements", str(n_elem)]
    e = 1
    for name in groups2:
        t = tags[name]
        for tri in remap[np.concatenate(surf[name])]:
            lines.append(f"{e} 2 2 {t} {t} {tri[0]} {tri[1]} {tri[2]}")
            e += 1
    for tet, tg in zip(remap[tets_a], tet_tag_a, strict=True):
        t = tags[names[tg - 1]]
        lines.append(f"{e} 4 2 {t} {t} {tet[0]} {tet[1]} {tet[2]} {tet[3]}")
        e += 1
    lines.append("$EndElements")
    Path(out_file).write_text("\n".join(lines) + "\n", encoding="ascii")
    return {
        "nodes": int(len(used)),
        "tets": int(len(tets_a)),
        "cells": int(len(idx)),
        "regions": groups3,
        "interfaces": [g for g in groups2 if g.startswith("if_")],
        "contacts": [g for g in groups2 if not g.startswith("if_")],
        "grid_cells": list(shape),
    }
