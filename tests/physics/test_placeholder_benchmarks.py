"""Physics acceptance gates (spec section 4). Each is xfail until implemented.

Remove the xfail marker only when the benchmark genuinely passes.
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.physics

# Empty: every catalogued placeholder now has a real test. Add new gates here as strict xfails.
GATES: list[str] = []


@pytest.mark.xfail(reason="not implemented", strict=True, raises=NotImplementedError)
@pytest.mark.parametrize("gate", GATES)
def test_gate(gate: str) -> None:
    raise NotImplementedError(gate)
