"""DEVSIM and Gmsh verification against analytic capacitances (F0 numerics check, not physics).

Tolerances were fixed before the first run: 1e-6 relative for the exact 1D linear problem
(solver relative_error is 1e-10), 1e-3 for the 2D gmsh stack. The 1e-3 value was set before the
runs and is not derived from a discretisation-error estimate; the observed 3.2e-5 residual is
attributed to unstructured-mesh finite-volume discretisation, which the Phase 2 refinement study
(`test_stack_refinement_study`) did NOT confirm: the error is non-monotone in h and vanishes to
round-off on meshes without obtuse triangles. Skipped when devsim/gmsh are not importable
(VTRIM_REQUIRE_TCAD=1 fails instead).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

TCAD = Path(__file__).resolve().parents[2] / "tcad"
TOL_1D = 1e-6
TOL_2D = 1e-3


def _load(relpath: str, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, TCAD / relpath)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_status_functions_never_raise() -> None:
    ok, info = _load("devsim/examples/cap1d_reference.py", "cap1d_ref").devsim_status()
    assert isinstance(ok, bool) and info
    ok, info = _load("gmsh/oxide_on_silicon.py", "stack_mesh").gmsh_status()
    assert isinstance(ok, bool) and info


@pytest.mark.needs_devsim
@pytest.mark.physics
def test_cap1d_matches_parallel_plate() -> None:
    mod = _load("devsim/examples/cap1d_reference.py", "cap1d_ref")
    r = mod.capacitance_1d()
    print(r)
    assert r["rel_error"] < TOL_1D
    assert r["contact1_charge_C_per_cm2"] == pytest.approx(
        -r["contact2_charge_C_per_cm2"], rel=TOL_1D
    )


@pytest.mark.needs_gmsh
@pytest.mark.physics
def test_gmsh_stack_matches_series_capacitor(tmp_path: Path) -> None:
    geo = {"width_cm": 1.0e-5, "t_si_cm": 1.0e-6, "t_ox_cm": 2.0e-7}
    msh = _load("gmsh/oxide_on_silicon.py", "stack_mesh").build_stack_mesh(
        tmp_path / "stack.msh", **geo
    )
    r = _load("devsim/gmsh_stack_capacitance.py", "stack_cap").stack_capacitance(msh, **geo)
    print(r)
    assert r["rel_error"] < TOL_2D
    assert r["gate_charge_C_per_cm"] == pytest.approx(-r["body_charge_C_per_cm"], rel=TOL_2D)


TOL_STRUCTURED = 1e-10
# Stated for the refinement study. TOL_2D (1e-3) was fixed before any run. TOL_STRUCTURED was set
# after an exploratory run showed ~1e-15 on right-triangle meshes; it is a 5-orders-of-margin
# round-off bound, not a fitted value.


@pytest.mark.slow
@pytest.mark.needs_gmsh
@pytest.mark.physics
def test_stack_refinement_study(tmp_path: Path) -> None:
    """Four mesh sizes (h, h/2, h/4, h/8): the data do not show first or second order decay."""
    study = _load("devsim/stack_refinement.py", "stack_refine").refinement_study(
        sizes_cm=(2.0e-7, 1.0e-7, 5.0e-8, 2.5e-8), workdir=tmp_path
    )
    print(study)
    uns, stru = study["unstructured"], study["structured"]
    # (1) every unstructured level meets the pre-set tolerance
    assert all(r["rel_error"] < TOL_2D for r in uns["rows"])
    # (2) structured right-triangle control reproduces the exact 1D solution to round-off
    assert all(r["n_obtuse"] == 0 and r["rel_error"] < TOL_STRUCTURED for r in stru["rows"])
    # (3) unstructured meshes without obtuse triangles are also exact: the residual tracks mesh
    #     quality, not h
    assert all(r["rel_error"] < TOL_STRUCTURED for r in uns["rows"] if r["n_obtuse"] == 0)
    # (4) no GCI is reported for a non-monotone sequence
    assert not uns["monotone_resolved"] and uns["gci_fine"] is None
