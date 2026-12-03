"""Physics acceptance gates (spec section 4). Each is xfail until implemented.

Remove the xfail marker only when the benchmark genuinely passes.
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.physics

GATES = [
    "parallel_plate_capacitor_within_2pct",
    "dielectric_interface_normal_D_continuity",
    "coupling_converged_within_2pct_over_two_refinements",
    "zero_polarization_symmetry_no_invented_shift",
    "fe_zero_field_state_unchanged",
    "fe_pulse_sweep_bounded_history_saturation",
    "fe_serialization_identical_next_pulse",
]


@pytest.mark.xfail(reason="not implemented", strict=True, raises=NotImplementedError)
@pytest.mark.parametrize("gate", GATES)
def test_gate(gate: str) -> None:
    raise NotImplementedError(gate)
