"""3D wall feasibility probe (tcad/devsim/wall3d_probe.py): smoke and status handling.

Feasibility only: nothing here asserts a G3 result. The 3D parallel-plate
benchmark W0 (limit 2 %) and the nonlinear W0b are asserted on the Kuhn tensor-product mesh with
stock DEVSIM couplings (needs DEVSIM only); on Gmsh tets the stock couplings fail and the P1-FEM
override is the cross-check (root cause in tcad/devsim/WALL3D_PILOT.md section 3).
Tests needing DEVSIM are marked `needs_devsim`, those needing Gmsh too `needs_gmsh`
(skipped when absent; VTRIM_REQUIRE_TCAD=1 fails instead, as in CI).
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

DEV = Path(__file__).resolve().parents[2] / "tcad" / "devsim"


def _load(name: str = "wall3d_probe") -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"{name}_t", DEV / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_unavailable_backend_is_a_status_not_an_error(tmp_path: Path) -> None:
    probe = _load()
    probe.backend_status = lambda: {  # type: ignore[assignment]
        "gmsh": {"available": True, "version": "x"},
        "devsim": {"available": False, "reason": "absent"},
    }
    rep = probe.run_probe(2.0, tmp_path)
    assert rep["status"] == "unavailable"
    assert "mesh" not in rep and "solve" not in rep
    assert probe.w0_refinement(tmp_path)["status"] == "unavailable"
    assert probe.w0b_run(tmp_path)["status"] == "unavailable"


def _parse_msh(path: Path) -> tuple[np.ndarray, np.ndarray]:
    lines = path.read_text(encoding="ascii").splitlines()
    i = lines.index("$Nodes")
    n = int(lines[i + 1])
    pts = np.array([[float(v) for v in ln.split()[1:]] for ln in lines[i + 2 : i + 2 + n]])
    j = lines.index("$Elements")
    tets = [
        [int(v) - 1 for v in ln.split()[-4:]]
        for ln in lines[j + 2 : lines.index("$EndElements")]
        if ln.split()[1] == "4"
    ]
    return pts, np.array(tets)


def test_kuhn_mesh_is_conforming_delaunay_and_exact_volume(tmp_path: Path) -> None:
    """Numpy only: graded grid with a void block. Exact volume, face multiplicity 1 or 2,
    empty circumspheres, and all P1 off-diagonals <= 0 (dihedral angles <= 90 deg)."""
    km = _load("kuhn_mesh")
    xs = km.geometric_lines(0.0, 10.0, 1.0, 1.4, fine_at="a")
    ys = km.geometric_lines(0.0, 6.0, 0.7, 1.3, fine_at="b")
    zs = km.merge_lines(km.uniform_lines(0.0, 2.0, 1.0), km.geometric_lines(2.0, 9.0, 0.5, 1.5))

    def material(cx: float, cy: float, cz: float) -> str | None:
        if cx > 5.0 and cy > 3.0:
            return None  # void block: free faces, non-convex outline
        return "a" if cz < 2.0 else "b"

    msh = tmp_path / "k.msh"
    stats = km.write_kuhn_mesh(msh, xs, ys, zs, material, lambda m, ax, sd, c: None)
    pts, tets = _parse_msh(msh)
    assert len(tets) == stats["tets"] == 6 * stats["cells"]
    p = pts[tets] / km.NM_TO_CM
    vol = np.linalg.det(p[:, 1:, :] - p[:, :1, :]) / 6.0
    expect = 0.0
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            for k in range(len(zs) - 1):
                c = (
                    0.5 * (xs[i] + xs[i + 1]),
                    0.5 * (ys[j] + ys[j + 1]),
                    0.5 * (zs[k] + zs[k + 1]),
                )
                if material(*c) is not None:
                    expect += (xs[i + 1] - xs[i]) * (ys[j + 1] - ys[j]) * (zs[k + 1] - zs[k])
    assert abs(np.abs(vol).sum() - expect) < 1e-9 * expect
    mat = np.concatenate([np.ones((len(p), 4, 1)), p], axis=2)
    grad = np.transpose(np.linalg.inv(mat)[:, 1:, :], (0, 2, 1))
    stiff = np.abs(vol)[:, None, None] * np.einsum("tik,tjk->tij", grad, grad)
    # conforming: every tet face is shared by exactly 2 tets (interior) or 1 (boundary), never 3+
    faces = np.sort(tets[:, [[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]]], axis=2).reshape(-1, 3)
    _, mult = np.unique(faces, axis=0, return_counts=True)
    assert set(mult) <= {1, 2} and 2 in set(mult)
    # empty circumsphere: no node strictly inside any tet's circumsphere (Delaunay, degenerate ok)
    a0 = p[:, 0]
    rows = 2.0 * (p[:, 1:] - a0[:, None])
    rhs = (p[:, 1:] ** 2).sum(2) - (a0**2).sum(1)[:, None]
    centre = np.linalg.solve(rows, rhs[..., None])[..., 0]
    r2 = ((centre - a0) ** 2).sum(1)
    nodes_nm = pts / km.NM_TO_CM
    d2 = ((nodes_nm[None, :, :] - centre[:, None, :]) ** 2).sum(2)
    assert (d2 - r2[:, None]).min() > -1e-9 * r2.max()
    off = stiff[:, ~np.eye(4, dtype=bool)]
    assert off.max() <= 1e-9 * np.abs(vol).max() ** (1 / 3)  # no positive off-diagonal entry


def test_geometry_inputs_are_classified_and_fixture_flagged() -> None:
    probe = _load()
    fields = set(probe.WallGeometry.__dataclass_fields__)
    assert fields == set(probe.WALL_CLASSIFICATION)
    assert all(v.startswith(("assumed", "derived")) for v in probe.WALL_CLASSIFICATION.values())
    assert probe.FIXTURE["is_fixture"] is True


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_probe_meshes_and_solves_equilibrium_poisson_on_kuhn_mesh(tmp_path: Path) -> None:
    probe = _load()
    rep = probe.run_probe(3.0, tmp_path)
    assert rep["status"] == "converged", rep.get("error") or rep.get("solve")
    assert rep["mesh"]["nodes"] > 100 and rep["mesh"]["tets"] > 100
    assert rep["mesh"]["contacts"] == ["drain", "gate", "source", "trim"]
    assert len(rep["mesh"]["interfaces"]) == 3
    assert rep["solve"]["psi_finite"] is True and rep["solve"]["coupling"] == "devsim"
    assert math.isfinite(rep["solve"]["solve_seconds"])
    assert "dVth" not in str(rep.keys())  # the probe computes no threshold shift
    assert rep["plate_check"]["passed"] is True
    for c in rep["solve"]["coupling_diagnostics"]:  # stock couplings consistent on Kuhn tets
        assert abs(c["volume_ratio"] - 1.0) < 1e-9 and c["negative_edges"] == 0, c


@pytest.mark.needs_devsim
@pytest.mark.physics
@pytest.mark.parametrize("grade", [1.0, 1.4])
def test_w0_kuhn_plate_and_linear_slab_with_stock_couplings(tmp_path: Path, grade: float) -> None:
    """W0 (primary path): within 2 % at every refinement; uniform slab exactly linear."""
    probe = _load()
    for h in (4.0, 2.0, 1.0):
        plate = probe.plate_check(tmp_path, h_nm=h, grade=grade)
        assert plate["coupling"] == "devsim" and plate["mesh_kind"] == "kuhn"
        assert plate["rel_error"] < probe.PLATE_TOL, plate
        assert (
            all(abs(v - 1.0) < 1e-9 for v in plate["volume_ratio"]) and plate["negative_edges"] == 0
        )
        slab = probe.plate_check(tmp_path, h_nm=h, grade=grade, same_eps=True)
        assert slab["max_dev_from_exact_mV"] < 1e-6, slab  # P1-like exactness on a linear field


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_w0b_mos_capacitor_meets_preregistered_criteria(tmp_path: Path) -> None:
    """W0b criteria are fixed in WALL3D_PILOT.md before the first run; no tuning here."""
    probe = _load()
    rep = probe.w0b_run(tmp_path)
    assert rep["status"] == "MET", rep["rows"]
    assert [r["vg_V"] for r in rep["rows"]] == list(probe.W0B["vgs_V"])


@pytest.mark.needs_gmsh
@pytest.mark.physics
@pytest.mark.parametrize("structured", [False, True])
def test_w0_gmsh_contrast_and_p1fem_cross_check(tmp_path: Path, structured: bool) -> None:
    """Gmsh tets: stock couplings fail (root cause); the P1-FEM cross-check passes."""
    probe = _load()
    kw = {"h_nm": 2.0, "mesh_kind": "gmsh", "structured": structured}
    stock = probe.plate_check(tmp_path, coupling="devsim", **kw)
    assert stock["rel_error"] > probe.PLATE_TOL
    assert max(abs(v - 1.0) for v in stock["volume_ratio"]) > 0.05
    fem = probe.plate_check(tmp_path, coupling="p1fem", **kw)
    assert fem["rel_error"] < probe.PLATE_TOL
    slab = probe.plate_check(tmp_path, coupling="p1fem", same_eps=True, **kw)
    assert slab["max_dev_from_exact_mV"] < 1e-6
    with pytest.raises(ValueError, match="coupling"):
        probe.plate_check(tmp_path, coupling="bogus")


@pytest.mark.needs_gmsh
@pytest.mark.physics
def test_wall_crosscheck_reports_both_discretisations(tmp_path: Path) -> None:
    """Two-way wall Poisson at one h (Kuhn+stock vs Gmsh+P1-FEM). Only the status and finite
    differences are asserted: the meshes differ and no refinement trend or tolerance is claimed."""
    probe = _load()
    rep = probe.wall_crosscheck(tmp_path, 3.0)
    assert rep["status"] == "ok", rep
    assert len(rep["diff_mV"]) == len(rep["points_nm"])
    assert all(
        math.isfinite(v) for v in rep["diff_mV"]
    )  # agreement level is reported, not asserted


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_2d_meshes_have_consistent_voronoi_couplings() -> None:
    """2D sanity: volume ratio 1 to round-off on every region of every 2D case (all print)."""
    mod = _load("coupling_consistency_2d")
    rep = mod.run(echo=False)
    assert rep["status"] == "ok", [c for c in rep["cases"] if c["status"] != "ok"]
    assert len(rep["cases"]) == 6
    for case in rep["cases"]:
        for r in case["regions"]:
            assert abs(r["volume_ratio_minus_1"]) < 1e-9, (case["case"], r)
            assert abs(r["node_volume_ratio_minus_1"]) < 1e-9, (case["case"], r)
            assert r["max_angle_deg"] < 90.0 + 1e-6  # right triangles: Delaunay
