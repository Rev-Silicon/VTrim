"""F1 electrostatic benchmarks using synthetic inputs (is_fixture: true)."""

from __future__ import annotations

import numpy as np
import pytest

from vtrim.core.interfaces import ModelLevel
from vtrim.electrostatics.poisson import solve_parallel_plates

pytestmark = pytest.mark.physics


@pytest.mark.parametrize("refinement", [1, 2, 4])
@pytest.mark.parametrize(("bottom_V", "top_V"), [(0.2, 1.1), (1.1, 0.2), (0.8, 0.8)])
def test_parallel_plate_capacitor_within_2pct(
    refinement: int, bottom_V: float, top_V: float
) -> None:
    width_m, gap_m, epsilon = 4e-9, 3e-9, 2e-11
    x = np.linspace(0, width_m, 3 * refinement + 1)
    y = np.linspace(0, gap_m, 2 * refinement + 1)
    result = solve_parallel_plates(
        x, y, np.full((y.size - 1, x.size - 1), epsilon), bottom_V=bottom_V, top_V=top_V
    )
    delta_V = top_V - bottom_V
    expected_phi = bottom_V + delta_V * y[:, None] / gap_m
    np.testing.assert_allclose(
        result.phi_V, np.broadcast_to(expected_phi, (y.size, x.size)), atol=1e-12, rtol=0
    )
    assert result.model_level is ModelLevel.F1
    np.testing.assert_allclose(result.E_V_per_m[..., 0], 0, atol=1e-5)
    np.testing.assert_allclose(result.E_V_per_m[..., 1], -delta_V / gap_m, rtol=0.02, atol=1e-5)
    expected_C_per_m = epsilon * width_m / gap_m
    if delta_V != 0:
        assert result.top_charge_C_per_m / delta_V == pytest.approx(
            expected_C_per_m, rel=0.02, abs=0
        )
    else:
        assert result.top_charge_C_per_m == pytest.approx(0, abs=1e-23)
    assert result.bottom_charge_C_per_m + result.top_charge_C_per_m == pytest.approx(0, abs=1e-23)


def test_dielectric_interface_normal_D_continuity() -> None:
    x = np.array([0, 1, 3, 4], dtype=np.float64) * 1e-9
    y = np.array([0, 1, 2, 5], dtype=np.float64) * 1e-9
    eps = np.broadcast_to(np.array([2e-11, 2e-11, 7e-11])[:, None], (3, 3))
    result = solve_parallel_plates(x, y, eps, bottom_V=1.0, top_V=0.0)

    expected_C_per_m2 = 1 / (2e-9 / 2e-11 + 3e-9 / 7e-11)
    np.testing.assert_allclose(result.E_V_per_m[..., 1] * eps, expected_C_per_m2, rtol=0.02)
    expected_q = expected_C_per_m2 * (x[-1] - x[0])
    assert result.bottom_charge_C_per_m == pytest.approx(expected_q, rel=0.02, abs=0)
    assert result.top_charge_C_per_m == pytest.approx(-expected_q, rel=0.02, abs=0)


def test_single_row_has_two_fixed_plates_and_no_interior_nodes() -> None:
    result = solve_parallel_plates(
        np.array([0.0, 1.0, 3.0]),
        np.array([0.0, 4.0]),
        np.array([[2e-11, 3e-11]]),
        bottom_V=0.0,
        top_V=2.0,
    )
    np.testing.assert_equal(result.phi_V, [[0.0, 0.0, 0.0], [2.0, 2.0, 2.0]])
    np.testing.assert_allclose(result.E_V_per_m, [[[0.0, -0.5], [0.0, -0.5]]])
    assert result.top_charge_C_per_m == pytest.approx((2e-11 + 2 * 3e-11) / 2, rel=1e-12, abs=0)


def test_lateral_flux_balances_with_nonuniform_permittivity() -> None:
    # Four cells with one high-permittivity corner give horizontal as well as vertical flux.
    result = solve_parallel_plates(
        np.array([0.0, 1.0, 2.0]),
        np.array([0.0, 1.0, 2.0]),
        1e-11 * np.array([[3.0, 1.0], [1.0, 1.0]]),
        bottom_V=0.0,
        top_V=1.0,
    )
    # Node balances after scaling by 1e-11 F: 4a-2b=.5, -2a+6b-c=1, -b+2c=.5.
    np.testing.assert_allclose(result.phi_V[1], np.array([7.0, 8.0, 10.0]) / 24, atol=1e-12)
    assert result.bottom_charge_C_per_m + result.top_charge_C_per_m == pytest.approx(0, abs=1e-23)


@pytest.mark.parametrize(
    ("edge", "message"),
    [([0.0], "at least two"), ([0.0, 0.0], "increasing"), ([0.0, np.inf], "finite")],
)
def test_rejects_invalid_grid_edges(edge: list[float], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        solve_parallel_plates(
            np.array(edge), np.array([0.0, 1.0]), np.ones((1, 1)), bottom_V=0.0, top_V=1.0
        )


@pytest.mark.parametrize("epsilon", [0.0, -1.0, np.nan])
def test_rejects_invalid_permittivity(epsilon: float) -> None:
    with pytest.raises(ValueError, match="permittivity"):
        solve_parallel_plates(
            np.array([0.0, 1.0]),
            np.array([0.0, 1.0]),
            np.array([[epsilon]]),
            bottom_V=0.0,
            top_V=1.0,
        )


def test_rejects_uncoupled_input_shapes_and_nonfinite_bias() -> None:
    x = y = np.array([0.0, 1.0])
    with pytest.raises(ValueError, match="shape"):
        solve_parallel_plates(x, y, np.ones((2, 1)), bottom_V=0.0, top_V=1.0)
    with pytest.raises(ValueError, match="voltage"):
        solve_parallel_plates(x, y, np.ones((1, 1)), bottom_V=0.0, top_V=np.inf)
