"""Run manifests and artifact directories (spec section 13).

A failed or missing result is ``None``, never a plausible-looking default.
This module holds the contract types only. Reading and writing manifests, hashing and run ids
live in ``vtrim.execution.artifacts`` (ADR 0004 section 1, L3).
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "0.2.0"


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


class ConfigSetting(BaseModel):
    """One resolved execution setting and where it came from (ADR 0004 section 2).

    Paths are recorded repo-relative or ``~``-prefixed, never with a username.
    """

    model_config = ConfigDict(extra="forbid")

    value: str | int | None
    source: Literal["cli", "env", "file", "default"]


class EnvironmentInfo(BaseModel):
    """Environment block (ADR 0004 section 5). ``None`` means not captured, never a default."""

    model_config = ConfigDict(extra="forbid")

    os: str
    machine: str
    cpu_model: str | None = None
    cpu_isa_flags: list[str] | None = None
    python: str
    python_implementation: str
    numpy: str
    scipy: str
    pydantic: str
    vtrim: str
    contract_version: str
    uv_lock_sha256: str | None = None
    blas_lapack: str | None = None
    openblas_num_threads: str | None = None
    omp_num_threads: str | None = None
    openblas_coretype: str | None = None
    numpy_simd: list[str] | None = None
    ngspice: str | None = None
    machine_label: str | None = None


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
    git_dirty: bool | None = None  # None = unknown (no git); never defaulted to False
    config_sha256: str | None = None
    seed: int | None = None
    sample_count_requested: int | None = None
    sample_count_completed: int = 0
    parameter_sources: list[str] = Field(default_factory=list)
    metrics: dict[str, float | None] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    artifacts: dict[str, str] = Field(default_factory=dict)  # relative path -> sha256
    environment: EnvironmentInfo | None = None
    config: dict[str, ConfigSetting] | None = None
    created_utc: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())

    @field_validator("metrics")
    @classmethod
    def _no_nan_metrics(cls, v: dict[str, float | None]) -> dict[str, float | None]:
        bad = [k for k, x in v.items() if x is not None and math.isnan(x)]
        if bad:
            raise ValueError(f"NaN metrics {bad}: a missing value is None with a status")
        return v
