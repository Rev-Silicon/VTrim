"""F1 coupling K_psi = Δψ/P (V·m²/C) on a synthetic V1 fixture (ELECTROSTATICS.md §9–§10).

FIXTURE ONLY: the permittivities and dimensions are synthetic (``is_fixture=True``), so the numbers
printed here are method diagnostics, not device results. K_psi is potential leverage, not ΔVth.
"""

from __future__ import annotations

from functools import cache

import numpy as np
import pytest

from vtrim.core.interfaces import FloatArray
from vtrim.device.geometry import CrossSectionDimensions, Tier, TrimWall
from vtrim.device.mesh import RectilinearMesh, build_cfet_mesh
from vtrim.electrostatics.coupling import (
    SHARED_CONTROL,
    CouplingResult,
    extract_coupling,
    grid_convergence,
)

pytestmark = pytest.mark.physics

# Synthetic per-material permittivity (F/m), metals 1e-11; same fixture as test_polarization.py.
EPS_BY_MATERIAL = {"si": 7e-11, "hfo2": 5e-11, "sio2": 2e-11, "hzo": 3e-11}
NM = 1e-9


def fixture_mesh(
    subdivisions: int, padding_nm: float = 2, isolation_nm: float = 3, upper_tier: Tier = "n"
) -> tuple[RectilinearMesh, FloatArray]:
    dims = CrossSectionDimensions(8 * NM, 2 * NM, NM, NM, isolation_nm * NM, padding_nm * NM)
    mesh = build_cfet_mesh(
        "V1", dims, upper_tier=upper_tier, wall=TrimWall(NM, 2 * NM), subdivisions=subdivisions
    )
    ids = mesh.geometry.region_ids.reshape(mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
    eps = np.vectorize(lambda r: EPS_BY_MATERIAL.get(mesh.geometry.materials[int(r)], 1e-11))(ids)
    return mesh, eps


@cache
def coupling(subdivisions: int, **kwargs: float) -> CouplingResult:
    mesh, eps = fixture_mesh(subdivisions, **kwargs)  # type: ignore[arg-type]
    return extract_coupling(mesh, eps, subdivisions=subdivisions, is_fixture=True)


def test_K_is_independent_of_probe_magnitude() -> None:
    mesh, eps = fixture_mesh(2)
    small, large = (
        extract_coupling(mesh, eps, subdivisions=2, is_fixture=True, probe_P_C_per_m2=P)
        for P in (1e-3, 0.3)
    )
    np.testing.assert_allclose(small.K_psi_V_m2_per_C, large.K_psi_V_m2_per_C, rtol=1e-9)


def test_K_signs_crosstalk_and_metadata() -> None:
    result = coupling(4)
    K = result.K_psi_V_m2_per_C
    assert K.shape == (2, 2) and result.rows == ("n", "p")
    assert result.columns == ("trim_n", "trim_p")
    assert np.all(np.diag(K) > 0)  # P along n̂_tc raises ψ of its own tier (§7 B4)
    assert np.all((result.alpha_g > 0) & (result.alpha_g < 1))
    crosstalk = np.abs(K[[1, 0], [0, 1]]) / np.abs(np.diag(K))
    print(f"[fixture] K_psi={K.tolist()} V·m²/C, crosstalk={crosstalk.tolist()}")
    assert np.all(crosstalk < 1)  # diagonal dominance only; no physical target asserted
    assert result.rank == 2 and np.isfinite(result.condition_number)
    assert result.fidelity == "F1_electrostatic" and result.is_fixture
    assert "area-weighted" in result.metric and result.subdivisions == 4


@pytest.mark.parametrize("subdivisions", [1, 2, 4])
def test_K_permutes_under_n_p_mirror(subdivisions: int) -> None:
    K = coupling(subdivisions).K_psi_V_m2_per_C
    scale = np.abs(K).max()
    np.testing.assert_allclose(K, K[::-1, ::-1], atol=1e-12 * scale, rtol=0)  # symmetric stack
    mesh, eps = fixture_mesh(subdivisions, upper_tier="p")
    swapped = extract_coupling(mesh, eps, subdivisions=subdivisions, is_fixture=True)
    np.testing.assert_allclose(swapped.K_psi_V_m2_per_C, K, atol=1e-12 * scale, rtol=0)


def test_K_mesh_refinement_and_two_refinement_gate() -> None:
    # Subdivisions 2 (< the 4-cell thin-film rule, R12) is pre-asymptotic: report, don't gate.
    K = {s: coupling(s).K_psi_V_m2_per_C for s in (2, 4, 8, 16)}
    early = grid_convergence(K[2][0, 0], K[4][0, 0], K[8][0, 0])
    late = grid_convergence(K[4][0, 0], K[8][0, 0], K[16][0, 0])
    print(f"[fixture] K_nn 2/4/8: {early}\n[fixture] K_nn 4/8/16: {late}")
    assert early.monotone and late.monotone and late.asymptotic
    assert 0 < late.gci_fine < 0.02
    # Spec §04 gate: < 2% change over two refinements, off-diagonal normalized by max|K| (§6.6).
    scale = np.abs(K[16]).max()
    for coarse, fine in ((4, 8), (8, 16)):
        assert np.abs(K[fine] - K[coarse]).max() < 0.02 * scale


def test_shared_control_is_rank_one() -> None:
    mesh, eps = fixture_mesh(2)
    shared = extract_coupling(mesh, eps, subdivisions=2, is_fixture=True, controls=SHARED_CONTROL)
    K = coupling(2).K_psi_V_m2_per_C
    assert shared.K_psi_V_m2_per_C.shape == (2, 1) and shared.columns == ("shared",)
    np.testing.assert_allclose(shared.K_psi_V_m2_per_C[:, 0], K.sum(axis=1), rtol=1e-9)
    assert shared.rank == 1 and shared.condition_number == np.inf
    assert shared.singular_values_V_m2_per_C[1] == 0


def test_offdiagonal_sensitivity_to_padding_and_isolation() -> None:
    # R9/R11: report K_np vs domain padding and tier isolation; values are fixture-only.
    table = {
        (pad, iso): coupling(4, padding_nm=pad, isolation_nm=iso).K_psi_V_m2_per_C[0, 1]
        for pad in (2, 4, 8)
        for iso in (3, 6)
    }
    print(f"[fixture] K_np(padding_nm, isolation_nm) V·m²/C: {table}")
    assert all(np.isfinite(v) and v > 0 for v in table.values())


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"probe_P_C_per_m2": 0.0}, "nonzero"),
        ({"controls": {}}, "at least one"),
        ({"controls": {"x": ("q",)}}, "unknown tier"),
        ({"gate_terminal": "nope"}, "gate terminal"),
    ],
)
def test_rejects_bad_inputs(kwargs: dict[str, object], message: str) -> None:
    mesh, eps = fixture_mesh(1)
    with pytest.raises(ValueError, match=message):
        extract_coupling(mesh, eps, subdivisions=1, is_fixture=True, **kwargs)  # type: ignore[arg-type]


def test_grid_convergence_exactly_converged_sequence() -> None:
    gc = grid_convergence(0.5, 0.5, 0.5)
    assert gc.monotone and gc.asymptotic
    assert gc.observed_order is None and gc.gci_fine == 0.0 and gc.richardson == 0.5


def test_grid_convergence_zero_fine_value_gives_inf_not_error() -> None:
    """A monotone sequence ending at exactly zero has no relative GCI: inf, not an error."""
    g = grid_convergence(3e-3, 1e-3, 0.0)
    assert g.asymptotic and g.gci_fine == float("inf")
