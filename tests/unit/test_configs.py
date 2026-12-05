"""Every committed config must validate against its schema."""

from __future__ import annotations

from pathlib import Path

import pytest

from vtrim.core.config import REPO_ROOT, ConfigError
from vtrim.core.provenance import Parameter
from vtrim.execution.loading import load_yaml, validate

CASES = [
    *[(p, "device") for p in sorted((REPO_ROOT / "configs/devices").glob("*.yaml"))],
    *[(p, "material") for p in sorted((REPO_ROOT / "configs/materials").glob("*.yaml"))],
    *[(p, "experiment") for p in sorted((REPO_ROOT / "configs/experiments").glob("*.yaml"))],
]


@pytest.mark.parametrize(("path", "schema"), CASES, ids=[f"{s}:{p.stem}" for p, s in CASES])
def test_config_validates(path: Path, schema: str) -> None:
    data = load_yaml(path, schema)
    for raw in data.get("parameters", []):
        Parameter.model_validate(raw)  # units must be known


def test_all_device_variants_present() -> None:
    ids = {p.stem for p in (REPO_ROOT / "configs/devices").glob("*.yaml")}
    assert ids == {"B0", "B1", "B2", "V1", "V2", "UB"}


def test_literature_parameter_requires_source() -> None:
    bad = {
        "parameter_id": "hzo.remanent_polarization",
        "value": 0.2,
        "unit": "C/m^2",
        "classification": "literature",
        "source": None,
        "uncertainty": None,
    }
    with pytest.raises(ConfigError):
        validate(bad, "parameter")
