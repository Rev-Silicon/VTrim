from __future__ import annotations

import os
import shutil

import pytest

REQUIRE_NGSPICE = os.environ.get("VTRIM_REQUIRE_NGSPICE") == "1"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if shutil.which("ngspice") or REQUIRE_NGSPICE:
        return  # in require mode the setup hook below fails instead of skipping
    skip = pytest.mark.skip(reason="ngspice not on PATH")
    for item in items:
        if "needs_ngspice" in item.keywords:
            item.add_marker(skip)


def pytest_runtest_setup(item: pytest.Item) -> None:
    if REQUIRE_NGSPICE and "needs_ngspice" in item.keywords and not shutil.which("ngspice"):
        pytest.fail("VTRIM_REQUIRE_NGSPICE=1 but ngspice is not on PATH", pytrace=False)
