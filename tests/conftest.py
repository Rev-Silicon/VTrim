from __future__ import annotations

import shutil

import pytest


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if shutil.which("ngspice"):
        return
    skip = pytest.mark.skip(reason="ngspice not on PATH")
    for item in items:
        if "needs_ngspice" in item.keywords:
            item.add_marker(skip)
