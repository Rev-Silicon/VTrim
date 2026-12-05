"""Run manifests and artifact directories (spec section 13).

A failed or missing result is ``None``, never a plausible-looking default.
Manifests are written atomically.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "0.1.0"


class RunStatus(StrEnum):
    NOT_RUN = "not_run"
    RUNNING = "running"
    PASSED = "passed"
    PARTIAL = "partial"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


class Fidelity(StrEnum):
    F0_SURROGATE = "F0_surrogate"  # analytical: scenario / sensitivity only
    F1_ELECTROSTATIC = "F1_electrostatic"  # field and coupling, not transistor I-V
    F2_TRANSPORT = "F2_transport"  # device characteristics within simulated assumptions
    F3_CALIBRATED = "F3_calibrated"  # fit to external evidence, with uncertainty
    F4_EXPERIMENTAL = "F4_experimental"  # measurements of a real device (not planned)


class RunManifest(BaseModel):
    # +-inf serialize as "Infinity"/"-Infinity" (never silently null); NaN is rejected.
    model_config = ConfigDict(extra="forbid", ser_json_inf_nan="strings")

    schema_version: str = SCHEMA_VERSION
    experiment_id: str
    run_id: str
    status: RunStatus = RunStatus.NOT_RUN
    model_fidelity: Fidelity = Fidelity.F0_SURROGATE
    is_fixture: bool = False
    git_commit: str | None = None
    config_sha256: str | None = None
    seed: int | None = None
    sample_count_requested: int | None = None
    sample_count_completed: int = 0
    parameter_sources: list[str] = Field(default_factory=list)
    metrics: dict[str, float | None] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    artifacts: dict[str, str] = Field(default_factory=dict)  # relative path -> sha256
    created_utc: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())

    @field_validator("metrics")
    @classmethod
    def _no_nan_metrics(cls, v: dict[str, float | None]) -> dict[str, float | None]:
        bad = [k for k, x in v.items() if x is not None and math.isnan(x)]
        if bad:
            raise ValueError(f"NaN metrics {bad}: a missing value is None with a status")
        return v


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_text_atomic(path: Path, text: str) -> None:
    """Write text so readers never observe a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_json_atomic(path: Path, data: Any) -> None:
    """Write strict JSON atomically; NaN/Infinity tokens are refused (allow_nan=False)."""
    _write_text_atomic(path, json.dumps(data, indent=2, allow_nan=False) + "\n")


def write_manifest(run_dir: Path, manifest: RunManifest) -> Path:
    """Strict JSON on disk: +-inf metrics become the strings "Infinity" and "-Infinity"."""
    path = run_dir / "manifest.json"
    _write_text_atomic(path, manifest.model_dump_json(indent=2) + "\n")
    return path


def read_manifest(path: Path) -> RunManifest:
    return RunManifest.model_validate_json(path.read_text(encoding="utf-8"))


def new_run_id(experiment_id: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{experiment_id}-{stamp}-{os.urandom(3).hex()}"
