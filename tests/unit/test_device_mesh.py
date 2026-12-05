"""Analytic rectangle and electrode checks with synthetic inputs (is_fixture: true)."""

import numpy as np
import pytest

from vtrim.core.config import REPO_ROOT
from vtrim.device.geometry import CrossSectionDimensions, TrimWall
from vtrim.device.mesh import build_cfet_mesh
from vtrim.execution.loading import load_yaml

SCALE = 1e-9  # Common fixture unit in metres.
DIMS = CrossSectionDimensions(8 * SCALE, 2 * SCALE, SCALE, SCALE, 3 * SCALE, 2 * SCALE)
WALL = TrimWall(SCALE, 2 * SCALE)


@pytest.mark.parametrize("device_id", ["B0", "B1", "V1"])
@pytest.mark.parametrize("subdivisions", [1, 3])
def test_region_areas_and_terminal_tags(device_id: str, subdivisions: int) -> None:
    mesh = build_cfet_mesh(
        device_id,
        DIMS,
        upper_tier="n",
        subdivisions=subdivisions,
        wall=None if device_id == "B0" else WALL,
    )
    config = load_yaml(REPO_ROOT / "configs" / "devices" / f"{device_id}.yaml", "device")
    geometry = mesh.geometry
    assert set(geometry.terminals) == {"logic_gate", *config["trim"]["electrodes"]}
    terminal_nodes = np.concatenate(list(geometry.terminals.values()))
    assert np.unique(terminal_nodes).size == terminal_nodes.size
    for name, indices in geometry.terminals.items():
        region_ids = [i for i, label in mesh.region_names.items() if label == name]
        cells = geometry.cells[np.isin(geometry.region_ids, region_ids)]
        np.testing.assert_array_equal(indices, np.unique(cells))

    corners = geometry.coords_m[geometry.cells]
    areas = (corners[:, 2, 0] - corners[:, 0, 0]) * (corners[:, 2, 1] - corners[:, 0, 1])
    assert np.all(areas > 0)
    domain_size = np.ptp(geometry.coords_m, axis=0)
    assert float(areas.sum() / SCALE**2) == pytest.approx(float(domain_size.prod() / SCALE**2))
    by_region = {
        label: float(areas[geometry.region_ids == i].sum() / SCALE**2)
        for i, label in mesh.region_names.items()
    }
    assert by_region["channel_n"] == pytest.approx(16)
    assert by_region["channel_p"] == pytest.approx(16)
    if device_id == "V1":
        assert by_region["hzo_n"] == pytest.approx(4)
        assert by_region["hzo_p"] == pytest.approx(4)
    if device_id == "B1":
        assert by_region["passive_wall_n"] == pytest.approx(8)
    logic_sides = {name for name in mesh.region_names.values() if name.startswith("oxide_")}
    assert ("oxide_right_n" in logic_sides) == (device_id == "B0")
    assert {"oxide_left_n", "oxide_top_n", "oxide_bottom_n"} <= logic_sides


def test_tier_order_swaps_trim_placement() -> None:
    mesh = build_cfet_mesh("V1", DIMS, wall=WALL, upper_tier="p")
    geometry = mesh.geometry
    assert geometry.coords_m[geometry.terminals["trim_n"], 1].max() < (
        geometry.coords_m[geometry.terminals["trim_p"], 1].min()
    )


@pytest.mark.parametrize(
    ("device_id", "wall", "subdivisions", "message"),
    [
        ("V1", None, 1, "requires"),
        ("B0", WALL, 1, "does not"),
        ("V2", WALL, 1, "unsupported"),
        ("B1", WALL, 0, "subdivisions"),
    ],
)
def test_rejects_missing_or_unsupported_geometry_inputs(
    device_id: str, wall: TrimWall | None, subdivisions: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        build_cfet_mesh(device_id, DIMS, wall=wall, upper_tier="n", subdivisions=subdivisions)


@pytest.mark.parametrize("width", [0.0, -1.0, np.inf, np.nan])
def test_invalid_dimensions_fail(width: float) -> None:
    with pytest.raises(ValueError, match="width_m"):
        CrossSectionDimensions(width, SCALE, SCALE, SCALE, SCALE, SCALE)
