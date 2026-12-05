"""Architecture import rules (spec section 11), checked statically."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "vtrim"
DOMAINS = {
    "device",
    "electrostatics",
    "ferroelectric",
    "compact",
    "circuit",
    "calibration",
    "reliability",
    "experiments",
    "analysis",
}
PHYSICS = {"device", "electrostatics", "ferroelectric", "compact"}
UI = {"streamlit"}


def _imports(pkg: str) -> set[str]:
    names: set[str] = set()
    for f in (SRC / pkg).rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module)
    return names


def test_core_imports_no_domain_module() -> None:
    bad = {
        n for n in _imports("core") if n.split(".")[:2][-1] in DOMAINS and n.startswith("vtrim.")
    }
    assert not bad, f"vtrim.core must not import domain modules: {bad}"


@pytest.mark.parametrize("pkg", sorted(PHYSICS))
def test_physics_never_imports_ui(pkg: str) -> None:
    bad = {n for n in _imports(pkg) if n.split(".")[0] in UI}
    assert not bad, f"{pkg} imports UI: {bad}"


def test_calibration_has_no_hidden_mismatch_access() -> None:
    bad = {
        n
        for n in _imports("calibration")
        if n.startswith("vtrim.reliability.variability") or n.startswith("vtrim.experiments")
    }
    assert not bad, f"controller must see observations only: {bad}"


def test_controllers_never_receive_compact_params() -> None:
    """ADR 0003 A7: CompactParams carries the latent ``dVth_mismatch_V``."""
    for f in (SRC / "calibration").rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "CompactParams" not in text, f"{f.name} references CompactParams"
        assert "dVth_mismatch_V" not in text, f.name


def test_consumers_never_reference_diagnostic_artifacts() -> None:
    """Unconverged K stays out of FieldResult; consumers see FieldResult only (ADR 0003 A18)."""
    for pkg in ("compact", "circuit", "calibration"):
        for f in (SRC / pkg).rglob("*.py"):
            assert "validated" not in f.read_text(encoding="utf-8"), f"{pkg}/{f.name}"
