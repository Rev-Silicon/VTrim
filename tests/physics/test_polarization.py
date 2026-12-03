"""F1 polarization and free-charge benchmarks (ELECTROSTATICS.md §7 B3, B5, B6, B8, B9).

Every value here is a synthetic fixture (is_fixture: true, classification: assumed), not a
material parameter. Layered stacks on an interface-aligned grid are reproduced to round-off,
so those checks use a 1e-9 relative tolerance (§0.3 R1).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from vtrim.core.interfaces import FloatArray
from vtrim.device.geometry import CrossSectionDimensions, TrimWall
from vtrim.device.mesh import RectilinearMesh, build_cfet_mesh
from vtrim.electrostatics.poisson import (
    DirichletGrid,
    DirichletSolution,
    PlateSolution,
    factor_dirichlet_grid,
    region_polarization,
    solve_dirichlet_grid,
    solve_parallel_plates,
)

pytestmark = pytest.mark.physics

RTOL = 1e-9
# Synthetic two-layer stack: layer 1 (polarized film) sits on the bottom electrode.
T1_M, T2_M = 2e-9, 3e-9
EPS1, EPS2 = 3e-10, 5e-11
P_C_PER_M2 = 0.2
X_EDGES = np.array([0.0, 1.0, 2.5, 4.0]) * 1e-9
Y_EDGES = np.array([0.0, 0.5, 1.2, 2.0, 2.4, 3.5, 5.0]) * 1e-9  # interface at row 3
IN_FILM = 0.5 * (Y_EDGES[1:] + Y_EDGES[:-1]) < T1_M
WIDTH_M = X_EDGES[-1]


def stack(P_y: float, bottom_V: float = 0.0, top_V: float = 0.0) -> PlateSolution:
    eps = np.where(IN_FILM, EPS1, EPS2)[:, None] * np.ones((6, 3))
    P = np.zeros((6, 3, 2))
    P[IN_FILM, :, 1] = P_y
    return solve_parallel_plates(
        X_EDGES, Y_EDGES, eps, bottom_V=bottom_V, top_V=top_V, polarization_C_per_m2=P
    )


def closed_form(P: float, bottom_V: float = 0.0, top_V: float = 0.0) -> tuple[float, FloatArray]:
    """B3: D = (V_A − V_B + P/C1)/(1/C1 + 1/C2); E_k = (D − P_k)/ε_k; φ piecewise linear."""
    c1, c2 = EPS1 / T1_M, EPS2 / T2_M
    D = (bottom_V - top_V + P / c1) / (1 / c1 + 1 / c2)
    film = bottom_V - (D - P) / EPS1 * Y_EDGES
    dielectric = bottom_V - (D - P) / c1 - D / EPS2 * (Y_EDGES - T1_M)
    return D, np.where(Y_EDGES <= T1_M, film, dielectric)


@pytest.mark.parametrize("P", [P_C_PER_M2, -P_C_PER_M2])
def test_mfim_stack_matches_closed_form(P: float) -> None:
    result = stack(P)
    D, phi = closed_form(P)
    phi_int = P / (EPS1 / T1_M + EPS2 / T2_M)
    assert phi[3] == pytest.approx(phi_int, rel=1e-12)
    np.testing.assert_allclose(
        result.phi_V, np.broadcast_to(phi[:, None], (7, 4)), atol=RTOL * abs(phi_int), rtol=0
    )
    E_y = result.E_V_per_m[..., 1]
    D_y = np.where(IN_FILM, EPS1, EPS2)[:, None] * E_y + P * IN_FILM[:, None]
    np.testing.assert_allclose(D_y, D, rtol=RTOL)  # normal-D continuity with P
    depolarization = -P / (EPS1 * (1 + (EPS2 / T2_M) / (EPS1 / T1_M)))
    np.testing.assert_allclose(E_y[IN_FILM], depolarization, rtol=RTOL)
    np.testing.assert_allclose(result.E_V_per_m[..., 0], 0, atol=RTOL * abs(depolarization))
    assert result.bottom_charge_C_per_m == pytest.approx(D * WIDTH_M, rel=RTOL, abs=0)
    assert result.top_charge_C_per_m == pytest.approx(-D * WIDTH_M, rel=RTOL, abs=0)


def test_applied_voltage_superposes_with_polarization() -> None:
    bottom_V, top_V = 0.3, -0.4
    both, bias, pol = (
        stack(P_C_PER_M2, bottom_V, top_V),
        stack(0, bottom_V, top_V),
        stack(P_C_PER_M2),
    )
    scale = float(np.abs(both.phi_V).max())
    np.testing.assert_allclose(both.phi_V, bias.phi_V + pol.phi_V, atol=RTOL * scale, rtol=0)
    for result, P in ((both, P_C_PER_M2), (bias, 0.0)):
        D, phi = closed_form(P, bottom_V, top_V)
        np.testing.assert_allclose(result.phi_V[:, 0], phi, atol=RTOL * scale, rtol=0)
        assert result.bottom_charge_C_per_m == pytest.approx(D * WIDTH_M, rel=RTOL, abs=0)
    total = bias.bottom_charge_C_per_m + pol.bottom_charge_C_per_m
    assert both.bottom_charge_C_per_m == pytest.approx(total, rel=RTOL, abs=0)


# Synthetic per-material permittivity (F/m), metals 1e-11, to exercise dielectric contrast.
EPS_BY_MATERIAL = {"si": 7e-11, "hfo2": 5e-11, "sio2": 2e-11, "hzo": 3e-11}
FILM_M = 2e-9
ZERO_V = {"logic_gate": 0.0, "trim_n": 0.0, "trim_p": 0.0}


def v1(subdivisions: int) -> tuple[RectilinearMesh, DirichletGrid, Any]:
    unit = 1e-9
    mesh = build_cfet_mesh(
        "V1",
        CrossSectionDimensions(8 * unit, 2 * unit, unit, unit, 3 * unit, 2 * unit),
        upper_tier="n",
        wall=TrimWall(unit, FILM_M),
        subdivisions=subdivisions,
    )
    ids = mesh.geometry.region_ids.reshape(mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
    eps = np.vectorize(lambda r: EPS_BY_MATERIAL.get(mesh.geometry.materials[int(r)], 1e-11))(ids)
    return (
        mesh,
        factor_dirichlet_grid(mesh.x_edges_m, mesh.y_edges_m, eps, mesh.geometry.terminals),
        ids,
    )


def solve_with(
    mesh: RectilinearMesh, grid: DirichletGrid, ids: Any, region: str, P: tuple[float, float]
) -> DirichletSolution:
    regions = {r: P for r, name in mesh.region_names.items() if name == region}
    return grid.solve(ZERO_V, polarization_C_per_m2=region_polarization(ids, regions))


def region_mean(mesh: RectilinearMesh, ids: Any, phi: FloatArray, region: str) -> float:
    cell_phi = 0.25 * (phi[:-1, :-1] + phi[:-1, 1:] + phi[1:, :-1] + phi[1:, 1:])
    area = np.outer(np.diff(mesh.y_edges_m), np.diff(mesh.x_edges_m))
    mask = np.isin(ids, [r for r, name in mesh.region_names.items() if name == region])
    return float((cell_phi * area)[mask].sum() / area[mask].sum())


def test_zero_polarization_and_free_charge_reproduce_laplace_exactly() -> None:
    # B6 "no invented shift": P = 0 and ρ = 0 give bit-identical results to P = None.
    x = y = np.array([0.0, 1.0, 2.0])
    eps = 1e-11 * np.array([[3.0, 1.0], [1.0, 1.0]])
    zeros = {"polarization_C_per_m2": np.zeros((2, 2, 2)), "free_charge_C_per_m3": np.zeros((2, 2))}
    zero = solve_parallel_plates(x, y, eps, bottom_V=0.0, top_V=1.0, **zeros)
    none = solve_parallel_plates(x, y, eps, bottom_V=0.0, top_V=1.0)
    np.testing.assert_allclose(zero.phi_V[1], np.array([7.0, 8.0, 10.0]) / 24, atol=1e-12)
    np.testing.assert_array_equal(zero.phi_V, none.phi_V)
    np.testing.assert_array_equal(zero.E_V_per_m, none.E_V_per_m)
    assert zero.top_charge_C_per_m == none.top_charge_C_per_m
    mesh, grid, ids = v1(2)
    bias = {"logic_gate": 0.1, "trim_n": 0.7, "trim_p": -0.2}
    plain = grid.solve(bias)
    zero_v1 = grid.solve(bias, polarization_C_per_m2=np.zeros((*ids.shape, 2)))
    np.testing.assert_array_equal(plain.phi_V, zero_v1.phi_V)
    assert plain.terminal_charge_C_per_m == zero_v1.terminal_charge_C_per_m


def test_uniform_polarization_creates_no_bulk_source() -> None:
    # Uniform P across two dielectrics in a grounded box: no P discontinuity inside, so φ ≡ 0.
    x, y = np.array([0.0, 0.7, 1.5, 3.0]) * 1e-9, np.array([0.0, 0.4, 1.0, 2.2, 3.0]) * 1e-9
    nodes = np.arange(20).reshape(5, 4)
    box = np.unique(np.r_[nodes[0], nodes[-1], nodes[:, 0], nodes[:, -1]])
    eps = np.where(np.arange(4)[:, None] < 2, EPS1, EPS2) * np.ones((4, 3))
    P = np.broadcast_to(np.array([0.3, -0.2]) * P_C_PER_M2, (4, 3, 2))
    result = solve_dirichlet_grid(x, y, eps, {"box": box}, {"box": 0.0}, polarization_C_per_m2=P)
    np.testing.assert_allclose(result.phi_V, 0, atol=1e-12 * P_C_PER_M2 * 3e-9 / EPS1)
    assert result.terminal_charge_C_per_m["box"] == pytest.approx(0, abs=1e-12 * P_C_PER_M2 * 3e-9)


def test_free_charge_matches_parabola_and_balances_terminals() -> None:
    # B9 with ρ_free: grounded plates, uniform ρ gives φ = ρ y (d − y) / (2ε) at the nodes.
    rho, d = 2e6, Y_EDGES[-1]
    result = solve_parallel_plates(
        X_EDGES,
        Y_EDGES,
        np.full((6, 3), EPS2),
        bottom_V=0.0,
        top_V=0.0,
        free_charge_C_per_m3=np.full((6, 3), rho),
    )
    expected = rho * Y_EDGES * (d - Y_EDGES) / (2 * EPS2)
    np.testing.assert_allclose(result.phi_V[:, 0], expected, atol=RTOL * expected.max(), rtol=0)
    for q in (result.bottom_charge_C_per_m, result.top_charge_C_per_m):
        assert q == pytest.approx(-rho * d * WIDTH_M / 2, rel=RTOL, abs=0)


def test_bound_charge_is_counted_once() -> None:
    # B5: P in the D-flux ≈ the ±P sheets smeared over thin rows as ρ_free; both = double count.
    delta = 1e-3 * T1_M
    y = np.array([0.0, delta, T1_M - delta, T1_M, T1_M + T2_M])
    x, eps = np.array([0.0, 1e-9]), np.array([[EPS1], [EPS1], [EPS1], [EPS2]])
    P = np.zeros((4, 1, 2))
    P[:3, 0, 1] = P_C_PER_M2
    rho = np.array([[-1.0], [0.0], [1.0], [0.0]]) * P_C_PER_M2 / delta
    as_P, as_rho, both = (
        solve_parallel_plates(x, y, eps, bottom_V=0.0, top_V=0.0, **kw).phi_V[3, 0]
        for kw in (
            {"polarization_C_per_m2": P},
            {"free_charge_C_per_m3": rho},
            {"polarization_C_per_m2": P, "free_charge_C_per_m3": rho},
        )
    )
    phi_int = P_C_PER_M2 / (EPS1 / T1_M + EPS2 / T2_M)
    assert as_P == pytest.approx(phi_int, rel=RTOL)
    assert as_rho == pytest.approx(phi_int, rel=2 * delta / T1_M)
    assert both == pytest.approx(2 * phi_int, rel=2 * delta / T1_M)


def test_polarization_toward_channel_raises_channel_potential() -> None:
    # P along +y points from the bottom (trim-like) electrode toward the far layer.
    assert stack(P_C_PER_M2).phi_V[3:-1].min() > 0
    assert stack(-P_C_PER_M2).phi_V[3:-1].max() < 0
    # V1: the trim wall is on the +x face of each sheet, so n̂_tc = −x̂ and P_n > 0 means P_x < 0.
    mesh, grid, ids = v1(1)
    result = solve_with(mesh, grid, ids, "hzo_n", (-P_C_PER_M2, 0.0))
    assert region_mean(mesh, ids, result.phi_V, "channel_n") > 0


@pytest.mark.parametrize("subdivisions", [1, 2, 4])
def test_v1_trim_polarization_is_bounded_and_mirrored(subdivisions: int) -> None:
    mesh, grid, ids = v1(subdivisions)
    bound = P_C_PER_M2 * FILM_M / EPS_BY_MATERIAL["hzo"]  # 1D equivalent trim voltage P/C_f
    upper = solve_with(mesh, grid, ids, "hzo_n", (-P_C_PER_M2, 0.0))
    lower = solve_with(mesh, grid, ids, "hzo_p", (-P_C_PER_M2, 0.0))
    np.testing.assert_allclose(upper.phi_V, lower.phi_V[::-1], atol=1e-12 * bound, rtol=0)
    tilted = solve_with(mesh, grid, ids, "hzo_n", (0.0, P_C_PER_M2))
    mirror = solve_with(mesh, grid, ids, "hzo_p", (0.0, -P_C_PER_M2))
    np.testing.assert_allclose(tilted.phi_V, mirror.phi_V[::-1], atol=1e-12 * bound, rtol=0)

    shift_n = region_mean(mesh, ids, upper.phi_V, "channel_n")
    shift_p = region_mean(mesh, ids, upper.phi_V, "channel_p")
    assert np.isfinite(shift_n) and 0 < shift_n < bound
    assert abs(shift_p) < shift_n
    assert np.abs(upper.phi_V).max() < bound
    charges = upper.terminal_charge_C_per_m
    assert abs(sum(charges.values())) < 1e-10 * max(abs(q) for q in charges.values())


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"polarization_C_per_m2": np.zeros((2, 2))}, "polarization shape"),
        ({"polarization_C_per_m2": np.full((2, 2, 2), np.nan)}, "polarization must be finite"),
        ({"free_charge_C_per_m3": np.zeros((2, 3))}, "free charge shape"),
    ],
)
def test_rejects_bad_source_inputs(kwargs: dict[str, FloatArray], message: str) -> None:
    x = np.array([0.0, 1.0, 2.0])
    with pytest.raises(ValueError, match=message):
        solve_parallel_plates(x, x, np.ones((2, 2)), bottom_V=0.0, top_V=1.0, **kwargs)
    with pytest.raises(ValueError, match="region"):
        region_polarization(np.zeros((2, 2), dtype=np.int64), {5: (0.0, 1.0)})
