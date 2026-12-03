"""Exercise the E01 fixture through its documented command-line entry point."""

import json
import subprocess
import sys

import pytest

from vtrim.core.config import REPO_ROOT

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("variant", ["B0", "B1", "V1"])
def test_e01_fixture_reports_only_available_outputs(variant: str) -> None:
    result = subprocess.run(
        [sys.executable, "scripts/e01_fixture.py", "--variant", variant, "--subdivisions", "2"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(result.stdout)
    assert data["is_fixture"] is True
    assert data["classification"] == "assumed"
    assert data["variant"] == variant
    assert data["cell_count"] > 0
    assert data["region_area_m2"]["channel_n"] > 0
    assert set(data["terminal_node_counts"]) == (
        {"logic_gate", "trim_n", "trim_p"} if variant == "V1" else {"logic_gate"}
    )
    if variant == "V1":
        assert data["field_status"] == "ok"
        assert data["field"]["model_level"] == "F1_electrostatic"
        assert data["field"]["potential_span_V"] == pytest.approx(1)
        assert data["field"]["terminal_charge_C_per_m"]["trim_n"] > 0
    else:
        assert data["field_status"] == "not_run"
        assert data["field"] is None
