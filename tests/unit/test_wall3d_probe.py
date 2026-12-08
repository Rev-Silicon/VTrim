"""3D wall feasibility probe (tcad/devsim/wall3d_probe.py): smoke and status handling.

Feasibility only: nothing here asserts a physics accuracy or a G3 result. The 3D parallel-plate
benchmark W0 (limit 2 %) is asserted below with P1-FEM edge couplings; the unmodified DEVSIM
Voronoi couplings fail it on Gmsh tets (root cause in tcad/devsim/WALL3D_PILOT.md section 3).
Tests needing Gmsh and DEVSIM are marked `needs_gmsh` (skipped when absent; VTRIM_REQUIRE_TCAD=1
fails instead, as in CI).
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from types import ModuleType

import pytest

DEV = Path(__file__).resolve().parents[2] / "tcad" / "devsim"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("wall3d_probe_t", DEV / "wall3d_probe.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_unavailable_backend_is_a_status_not_an_error(tmp_path: Path) -> None:
    probe = _load()
    probe.backend_status = lambda: {  # type: ignore[assignment]
        "gmsh": {"available": False, "reason": "absent"},
        "devsim": {"available": True, "version": "x"},
    }
    rep = probe.run_probe(2.0, tmp_path)
    assert rep["status"] == "unavailable"
    assert "mesh" not in rep and "solve" not in rep


def test_geometry_inputs_are_classified_and_fixture_flagged() -> None:
    probe = _load()
    fields = set(probe.WallGeometry.__dataclass_fields__)
    assert fields == set(probe.WALL_CLASSIFICATION)
    assert all(v.startswith(("assumed", "derived")) for v in probe.WALL_CLASSIFICATION.values())
    assert probe.FIXTURE["is_fixture"] is True


@pytest.mark.needs_gmsh
@pytest.mark.physics
def test_probe_meshes_and_solves_equilibrium_poisson(tmp_path: Path) -> None:
    probe = _load()
    rep = probe.run_probe(3.0, tmp_path)
    assert rep["status"] == "converged", rep.get("error") or rep.get("solve")
    assert rep["mesh"]["nodes"] > 100 and rep["mesh"]["tets"] > 100
    assert rep["mesh"]["contacts"] == ["drain", "gate", "source", "trim"]
    assert len(rep["mesh"]["interfaces"]) == 3
    assert rep["solve"]["psi_finite"] is True
    assert math.isfinite(rep["solve"]["solve_seconds"])
    assert "dVth" not in str(rep.keys())  # the probe computes no threshold shift
    assert rep["plate_check"]["passed"] is True
    assert rep["solve"]["coupling"] == "fem"


@pytest.mark.needs_gmsh
@pytest.mark.physics
@pytest.mark.parametrize("structured", [False, True])
def test_w0_plate_benchmark_and_linear_slab(tmp_path: Path, structured: bool) -> None:
    """W0: two-slab plate within 2 % at every refinement; uniform slab exactly linear."""
    probe = _load()
    for h in (4.0, 2.0, 1.0):
        plate = probe.plate_check(tmp_path, h_nm=h, structured=structured)
        assert plate["rel_error"] < probe.PLATE_TOL, plate
        slab = probe.plate_check(tmp_path, h_nm=h, structured=structured, same_eps=True)
        assert slab["max_dev_from_exact_mV"] < 1e-6, slab  # P1 is exact for a linear field


@pytest.mark.needs_gmsh
@pytest.mark.physics
def test_w0_control_unmodified_devsim_couplings_fail_on_gmsh_tets(tmp_path: Path) -> None:
    """Control: documents the root cause (DEVSIM Voronoi couplings on non-Delaunay tets)."""
    probe = _load()
    plate = probe.plate_check(tmp_path, h_nm=2.0, structured=True, coupling="devsim")
    assert plate["rel_error"] > probe.PLATE_TOL
    with pytest.raises(ValueError, match="coupling"):
        probe.plate_check(tmp_path, coupling="bogus")
