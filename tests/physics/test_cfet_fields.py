"""F1 fixed-voltage tests on a synthetic V1 geometry (is_fixture: true)."""

from __future__ import annotations

import numpy as np
import pytest

from vtrim.device.geometry import CrossSectionDimensions, TrimWall
from vtrim.device.mesh import build_cfet_mesh
from vtrim.electrostatics.poisson import DirichletSolution, solve_dirichlet_grid

pytestmark = pytest.mark.physics


@pytest.mark.parametrize("subdivisions", [1, 2, 3])
def test_v1_zero_differential_voltage_and_mirrored_trim(subdivisions: int) -> None:
    unit = 1e-9
    mesh = build_cfet_mesh(
        "V1",
        CrossSectionDimensions(8 * unit, 2 * unit, unit, unit, 3 * unit, 2 * unit),
        upper_tier="n",
        wall=TrimWall(unit, 2 * unit),
        subdivisions=subdivisions,
    )
    terminals = mesh.geometry.terminals
    shape = (mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
    eps = np.full(shape, 2e-11)

    def solve(a: float, b: float, c: float) -> DirichletSolution:
        return solve_dirichlet_grid(
            mesh.x_edges_m,
            mesh.y_edges_m,
            eps,
            terminals,
            {"logic_gate": a, "trim_n": b, "trim_p": c},
        )

    zero = solve(0.5, 0.5, 0.5)
    np.testing.assert_array_equal(zero.phi_V, np.full_like(zero.phi_V, 0.5))
    np.testing.assert_array_equal(zero.E_V_per_m, np.zeros_like(zero.E_V_per_m))
    assert set(zero.terminal_charge_C_per_m.values()) == {0.0}

    top = solve(0, 1, 0)
    bottom = solve(0, 0, 1)
    np.testing.assert_allclose(top.phi_V, bottom.phi_V[::-1], atol=1e-12)
    for name, voltage in {"logic_gate": 0, "trim_n": 1, "trim_p": 0}.items():
        np.testing.assert_array_equal(top.phi_V.ravel()[terminals[name]], voltage)
    charges = top.terminal_charge_C_per_m
    assert abs(sum(charges.values())) < max(abs(q) for q in charges.values()) * 1e-10
    assert charges["trim_n"] > 0
    assert charges["trim_p"] < 0
    assert charges["trim_n"] == pytest.approx(
        bottom.terminal_charge_C_per_m["trim_p"], rel=1e-10, abs=0
    )


def test_invalid_terminal_assignments_fail() -> None:
    x = np.array([0.0, 1.0])
    eps = np.ones((1, 1))
    tags = {"a": np.array([0, 1]), "b": np.array([2, 3])}
    with pytest.raises(ValueError, match="match"):
        solve_dirichlet_grid(x, x, eps, tags, {"a": 0})
    with pytest.raises(ValueError, match="share"):
        solve_dirichlet_grid(x, x, eps, {**tags, "b": np.array([1, 2])}, {"a": 0, "b": 1})
    for bad in (np.array([-1]), np.array([4]), np.array([], dtype=np.int64)):
        with pytest.raises(ValueError, match="node"):
            solve_dirichlet_grid(x, x, eps, {**tags, "b": bad}, {"a": 0, "b": 1})
