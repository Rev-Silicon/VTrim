"""F0 verification of both fixed-polarization interfaces against a closed-form stack."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

F0_POLARIZATION = 0.2  # C/m², the assumed magnitude in test_polarization.py
# Fix the error budget before running the backend. An interface-aligned, piecewise-linear
# solution has no spatial truncation error here. Allow 1e-9 of each characteristic scale
# for numerical round-off and the native solver. Absolute comparisons also cover exact zeros.
V_SCALE = F0_POLARIZATION * 2e-9 / 3e-10
V_ATOL = 1e-9 * V_SCALE
E_ATOL = 1e-9 * V_SCALE / 1.5e-9
CHARGE_ATOL = 1e-9 * F0_POLARIZATION

pytestmark = pytest.mark.physics


@pytest.fixture(scope="module")
def model() -> ModuleType:
    root = Path(__file__).resolve().parents[2]
    source = root / "tcad" / "devsim" / "polarized_stack_1d.py"
    spec = importlib.util.spec_from_file_location("polarized_stack_fixture", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.needs_devsim
@pytest.mark.parametrize(
    ("polarization", "left_V", "right_V"),
    [
        (F0_POLARIZATION, 0.0, 0.0),
        (-F0_POLARIZATION, 0.0, 0.0),
        (F0_POLARIZATION, 0.3, -0.4),
        (0.0, 0.3, -0.4),
        (0.0, 0.0, 0.0),
        (F0_POLARIZATION, 0.0, V_SCALE),  # bias exactly cancels the electrode displacement
    ],
    ids=[
        "grounded-positive",
        "grounded-negative",
        "biased-polarized",
        "biased-laplace",
        "zero",
        "cancelled-D",
    ],
)
def test_polarized_stack_matches_closed_form(
    model: ModuleType, polarization: float, left_V: float, right_V: float
) -> None:
    import devsim as d

    devices, meshes = d.get_device_list(), d.get_mesh_list()
    result = model.solve_stack(polarization, left_V, right_V)
    assert d.get_device_list() == devices
    assert d.get_mesh_list() == meshes
    assert (result.fidelity, result.is_fixture, result.classification) == ("F0", True, "assumed")

    # Geometry and the analytic values are specified independently of the DEVSIM result.
    t = np.array((1.5e-9, 2e-9, 1.5e-9))
    eps = np.array((5e-11, 3e-10, 5e-11))
    p = np.array((0.0, polarization, 0.0))
    displacement = (left_V - right_V + polarization * t[1] / eps[1]) / sum(t / eps)
    field = (displacement - p) / eps
    boundaries = np.r_[0.0, np.cumsum(t)]
    potentials = left_V - np.r_[0.0, np.cumsum(field * t)]
    measured_eps_e: list[float] = []
    for i, layer in enumerate(result.layers):
        x = np.array(layer.x_m)
        assert x.size >= 2 and len(layer.electric_field_V_per_m) == x.size - 1
        assert (float(x.min()), float(x.max())) == pytest.approx(boundaries[i : i + 2], abs=1e-18)
        np.testing.assert_allclose(
            layer.potential_V, potentials[i] - field[i] * (x - boundaries[i]), atol=V_ATOL, rtol=0
        )
        np.testing.assert_allclose(layer.electric_field_V_per_m, field[i], atol=E_ATOL, rtol=0)
        np.testing.assert_allclose(
            layer.displacement_C_per_m2, displacement, atol=CHARGE_ATOL, rtol=0
        )
        measured_eps_e.append(eps[i] * layer.electric_field_V_per_m[0])
    assert len(measured_eps_e) == 3
    np.testing.assert_allclose(
        np.diff(measured_eps_e), [-polarization, polarization], atol=CHARGE_ATOL, rtol=0
    )
    assert result.left_charge_C_per_m2 == pytest.approx(displacement, abs=CHARGE_ATOL, rel=0)
    assert result.right_charge_C_per_m2 == pytest.approx(-displacement, abs=CHARGE_ATOL, rel=0)
    assert abs(result.left_charge_C_per_m2 + result.right_charge_C_per_m2) <= CHARGE_ATOL


@pytest.mark.parametrize("values", [(np.nan, 0.0, 0.0), (0.0, np.inf, 0.0), (0.0, 0.0, -np.inf)])
def test_nonfinite_input_fails_before_loading_backend(
    model: ModuleType, values: tuple[float, float, float]
) -> None:
    with pytest.raises(ValueError, match="must be finite"):
        model.solve_stack(*values)


@pytest.mark.needs_devsim
@pytest.mark.parametrize("command", ["finalize_mesh", "solve"])
def test_solver_failure_releases_owned_resources(
    model: ModuleType, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    import devsim as d

    devices, meshes = d.get_device_list(), d.get_mesh_list()

    def fail(**_: object) -> None:
        raise RuntimeError(command)

    monkeypatch.setattr(d, command, fail)
    with pytest.raises(RuntimeError, match=command):
        model.solve_stack(F0_POLARIZATION, 0.0, 0.0)
    assert d.get_device_list() == devices
    assert d.get_mesh_list() == meshes
