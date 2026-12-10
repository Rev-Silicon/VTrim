"""Run manifests and artifact directories (spec section 13).

A failed or missing result is ``None``, never a plausible-looking default.
This module holds the contract types only. Reading and writing manifests, hashing and run ids
live in ``vtrim.execution.artifacts`` (ADR 0004 section 1, L3).
"""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_serializer,
    model_validator,
)

from vtrim.core.interfaces import RunPurpose

SCHEMA_VERSION = "0.3.0"
LEGACY_SCHEMA_VERSIONS = ("0.2.0",)  # readable; run_purpose / profile were not recorded
_PROFILE_NAME_RE = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"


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


class RunProfile(BaseModel):
    """Named, hashed run profile (RunManifest 0.3.0).

    ``name`` is the label the user gave with ``--profile``. ``sha256`` identifies the inputs the
    profile stands for (experiment id, experiment config file hash, overrides with units), so the
    same name with a different hash means the inputs changed. Seed and sample count are recorded
    separately in the manifest and are not part of the hash.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=_PROFILE_NAME_RE)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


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
    # 0.3.0: required for new runs (None only on legacy 0.2.0 manifests, never defaulted).
    run_purpose: RunPurpose | None = None
    profile: RunProfile | None = None
    production_approval: str | None = None  # lead approval reference; required iff production
    created_utc: str  # required (schema already requires it); set by L3, never defaulted here

    @field_validator("metrics")
    @classmethod
    def _no_nan_metrics(cls, v: dict[str, float | None]) -> dict[str, float | None]:
        bad = [k for k, x in v.items() if x is not None and math.isnan(x)]
        if bad:
            raise ValueError(f"NaN metrics {bad}: a missing value is None with a status")
        return v

    @model_serializer(mode="wrap")
    def _omit_new_fields_on_legacy(self, handler: Any) -> dict[str, Any]:
        """A 0.2.0 manifest round-trips without the 0.3.0 keys (its schema forbids them)."""
        out: dict[str, Any] = handler(self)
        if self.schema_version in LEGACY_SCHEMA_VERSIONS:
            for key in ("run_purpose", "profile", "production_approval"):
                out.pop(key, None)
        return out

    @model_validator(mode="after")
    def _purpose_rules(self) -> RunManifest:
        if self.schema_version in LEGACY_SCHEMA_VERSIONS:
            if (self.run_purpose, self.profile, self.production_approval) != (None, None, None):
                raise ValueError(f"schema {self.schema_version} has no run_purpose or profile")
            return self
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported manifest schema_version {self.schema_version!r}")
        if self.run_purpose is None or self.profile is None:
            raise ValueError("run_purpose and profile are required (never defaulted)")
        approved = bool(self.production_approval and self.production_approval.strip())
        if self.run_purpose is RunPurpose.PRODUCTION and not approved:
            raise ValueError("run_purpose production requires production_approval")
        if self.run_purpose is not RunPurpose.PRODUCTION and self.production_approval is not None:
            raise ValueError("production_approval is only valid with run_purpose production")
        return self


def migrate_manifest(
    doc: dict[str, object], *, run_purpose: RunPurpose, profile: RunProfile
) -> dict[str, object]:
    """Upgrade a legacy 0.2.0 manifest dict to 0.3.0 with an explicitly supplied purpose/profile.

    Nothing is inferred: the caller states the purpose and profile, or the manifest stays 0.2.0.
    The result is a new document; artifact checksums in ``artifacts`` still describe the files, and
    manifest.json itself is not hashed, so they stay valid. ``production`` is not allowed here.
    """
    if doc.get("schema_version") not in LEGACY_SCHEMA_VERSIONS:
        raise ValueError(f"not a legacy manifest: schema_version {doc.get('schema_version')!r}")
    if run_purpose is RunPurpose.PRODUCTION:
        raise ValueError("a legacy run cannot be migrated to production")
    return {
        **doc,
        "schema_version": SCHEMA_VERSION,
        "run_purpose": run_purpose.value,
        "profile": profile.model_dump(mode="json"),
        "production_approval": None,
    }
