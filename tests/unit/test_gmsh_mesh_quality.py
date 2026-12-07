"""Planar MSH 2.2 mesh-quality parsing runs without optional simulator packages."""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path
from types import ModuleType

import pytest

BASE_MESH = """$MeshFormat
2.2 0 8
$EndMeshFormat
$PhysicalNames
1
2 1 "surface"
$EndPhysicalNames
$Nodes
3
10 0 0 0
20 1 0 0
30 0 1 0
$EndNodes
$Elements
3
1 15 0 10
2 1 1 55 10 20
3 2 2 1 2 10 20 30
$EndElements
"""


@pytest.fixture(scope="module")
def gmsh_stack() -> ModuleType:
    script = Path(__file__).resolve().parents[2] / "tcad" / "gmsh" / "oxide_on_silicon.py"
    spec = importlib.util.spec_from_file_location("gmsh_mesh_quality_fixture", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_mesh(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "stack.msh"
    path.write_text(content, encoding="utf-8")
    return path


def test_mesh_quality_counts_only_triangles(gmsh_stack: ModuleType, tmp_path: Path) -> None:
    # A common nonzero z-coordinate still describes an XY plane. IDs need not be dense.
    mesh = BASE_MESH.replace("10 0 0 0\n20 1 0 0\n30 0 1 0", "10 0 0 1\n20 1 0 1\n30 0 1 1")
    assert gmsh_stack.mesh_quality(write_mesh(tmp_path, mesh)) == {
        "n_nodes": 3.0,
        "n_triangles": 1.0,
        "max_angle_deg": 90.0,
        "n_obtuse": 0.0,
    }


@pytest.mark.parametrize(("angle", "obtuse"), [(90 + 0.5e-6, 0), (90 + 2e-6, 1), (135.0, 1)])
def test_mesh_quality_preserves_obtuse_tolerance(
    gmsh_stack: ModuleType, tmp_path: Path, angle: float, obtuse: int
) -> None:
    theta = math.radians(angle)
    mesh = BASE_MESH.replace("30 0 1 0", f"30 {math.cos(theta)} {math.sin(theta)} 0")
    quality = gmsh_stack.mesh_quality(write_mesh(tmp_path, mesh))
    assert quality["max_angle_deg"] == pytest.approx(angle, rel=0, abs=1e-10)
    assert quality["n_obtuse"] == obtuse


@pytest.mark.parametrize("scale", ["1e-200", "1e200"])
def test_mesh_quality_handles_coordinate_scale(
    gmsh_stack: ModuleType, tmp_path: Path, scale: str
) -> None:
    mesh = BASE_MESH.replace("20 1 0 0", f"20 {scale} 0 0").replace("30 0 1 0", f"30 0 {scale} 0")
    assert gmsh_stack.mesh_quality(write_mesh(tmp_path, mesh))["max_angle_deg"] == 90.0


@pytest.mark.parametrize(
    ("nodes", "angle", "obtuse"),
    [
        ("10 0 0 0\n20 1e300 0 0\n30 0 1e-300 0", 90.0, 0),
        ("10 -1e308 0 0\n20 1e308 0 0\n30 0 1e308 0", 90.0, 0),
        ("10 0 0 0\n20 1e300 0 0\n30 -1e300 1e-300 0", 180.0, 1),
    ],
)
def test_mesh_quality_preserves_nonzero_area_at_extreme_scales(
    gmsh_stack: ModuleType, tmp_path: Path, nodes: str, angle: float, obtuse: int
) -> None:
    mesh = BASE_MESH.replace("10 0 0 0\n20 1 0 0\n30 0 1 0", nodes)
    quality = gmsh_stack.mesh_quality(write_mesh(tmp_path, mesh))
    assert quality["n_triangles"] == 1
    assert quality["max_angle_deg"] == angle
    assert quality["n_obtuse"] == obtuse


@pytest.mark.parametrize(
    ("original", "replacement", "reason"),
    [
        ("2.2 0 8", "4.1 0 8", "MSH 2.2 ASCII"),
        ("2.2 0 8", "2.2 1 8", "MSH 2.2 ASCII"),
        ("$EndPhysicalNames\n", "", r"missing \$EndPhysicalNames"),
        ("$EndElements\n", "", r"missing \$EndElements"),
        ("$Nodes\n3", "$Nodes\n4", r"\$Nodes count does not match"),
        ("$Nodes\n3", "$Nodes\n-3", r"invalid \$Nodes count"),
        ("$Elements\n3", "$Elements\n2", r"\$Elements count does not match"),
        ("$EndNodes\n", "$EndNodes\n$Nodes\n0\n$EndNodes\n", r"duplicate \$Nodes"),
        ("30 0 1 0", "30 0 1", "invalid node record"),
        ("30 0 1 0", "node 0 1 0", "invalid node record"),
        ("30 0 1 0", "30 NaN 1 0", "nonfinite coordinates"),
        ("30 0 1 0", "30 0 1 inf", "nonfinite coordinates"),
        ("30 0 1 0", "20 0 1 0", "duplicate node"),
        ("30 0 1 0", "30 1 0 0", "duplicate node"),
        ("30 0 1 0", "30 0 1 1", "one XY plane"),
        ("3 2 2 1 2 10 20 30", "3 1 0 20 30", "no first-order triangles"),
        ("3 2 2 1 2 10 20 30", "3 2", "invalid element record"),
        ("3 2 2 1 2 10 20 30", "3 2 -1 10 20 30", "invalid element ID or tag count"),
        ("3 2 2 1 2 10 20 30", "3 2 5 1 2 10 20 30", "invalid element ID or tag count"),
        ("3 2 2 1 2 10 20 30", "2 2 0 10 20 30", "invalid element ID or tag count"),
        ("1 15 0 10", "1 3 0 10 20 30 10", "unsupported element type 3"),
        ("1 15 0 10", "1 9 0 10 20 30 10 20 30", "unsupported element type 9"),
        ("1 15 0 10", "1 999 0 10", "unsupported element type 999"),
        ("3 2 2 1 2 10 20 30", "3 2 0 10 20", "invalid node connectivity"),
        ("3 2 2 1 2 10 20 30", "3 2 0 10 20 30 10", "invalid node connectivity"),
        ("3 2 2 1 2 10 20 30", "3 2 0 10 20 40", "invalid node connectivity"),
        ("3 2 2 1 2 10 20 30", "3 2 0 10 20 20", "duplicate triangle or vertex"),
        ("1 15 0 10", "1 2 0 30 20 10", "duplicate triangle or vertex"),
        ("30 0 1 0", "30 2 0 0", "zero-area triangle"),
    ],
)
def test_mesh_quality_rejects_invalid_mesh(
    gmsh_stack: ModuleType, tmp_path: Path, original: str, replacement: str, reason: str
) -> None:
    mesh = BASE_MESH.replace(original, replacement)
    assert mesh != BASE_MESH
    with pytest.raises(ValueError, match=reason):
        gmsh_stack.mesh_quality(write_mesh(tmp_path, mesh))
