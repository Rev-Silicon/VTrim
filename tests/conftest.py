from __future__ import annotations

import importlib
import os
import shutil

import pytest

from vtrim.circuit.ngspice import SimulatorRuntime
from vtrim.execution.config import resolve_config
from vtrim.execution.runtime import simulator_runtime

REQUIRE_NGSPICE = os.environ.get("VTRIM_REQUIRE_NGSPICE") == "1"
TCAD_MARKERS = {"needs_devsim": ("devsim",), "needs_gmsh": ("gmsh", "devsim")}


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    _apply_tcad_skips(items)
    if shutil.which("ngspice") or REQUIRE_NGSPICE:
        return  # in require mode the setup hook below fails instead of skipping
    skip = pytest.mark.skip(reason="ngspice not on PATH")
    for item in items:
        if "needs_ngspice" in item.keywords:
            item.add_marker(skip)


def pytest_runtest_setup(item: pytest.Item) -> None:
    _enforce_tcad_required(item)
    if REQUIRE_NGSPICE and "needs_ngspice" in item.keywords and not shutil.which("ngspice"):
        pytest.fail("VTRIM_REQUIRE_NGSPICE=1 but ngspice is not on PATH", pytrace=False)


def _importable(module: str) -> bool:
    """True if the module imports; a broken install (e.g. devsim without BLAS) counts as missing."""
    try:
        importlib.import_module(module)
    except Exception:
        return False
    return True


def _apply_tcad_skips(items: list[pytest.Item]) -> None:
    if os.environ.get("VTRIM_REQUIRE_TCAD") == "1":
        return  # require mode: the setup hook fails instead of skipping
    for marker, modules in TCAD_MARKERS.items():
        if all(_importable(m) for m in modules):
            continue
        skip = pytest.mark.skip(reason=f"{' and '.join(modules)} not importable ({marker})")
        for item in items:
            if marker in item.keywords:
                item.add_marker(skip)


def _enforce_tcad_required(item: pytest.Item) -> None:
    if os.environ.get("VTRIM_REQUIRE_TCAD") != "1":
        return
    for marker, modules in TCAD_MARKERS.items():
        if marker in item.keywords and not all(_importable(m) for m in modules):
            pytest.fail(f"VTRIM_REQUIRE_TCAD=1 but {modules} not importable", pytrace=False)


@pytest.fixture
def ngspice_runtime() -> SimulatorRuntime:
    """Runtime resolved from the execution config (as `vtrim run` does), for real-ngspice tests."""
    return simulator_runtime(resolve_config({}, os.environ))
