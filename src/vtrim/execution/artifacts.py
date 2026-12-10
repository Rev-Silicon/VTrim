"""Run-artifact I/O (L3): atomic writes, manifests, hashing, run ids (ADR 0004 section 1)."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vtrim.core.results import RunManifest


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_text_atomic(path: Path, text: str) -> None:
    """Write text so readers never observe a partial file."""
    write_bytes_atomic(path, text.encode("utf-8"))


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Write bytes so readers never observe a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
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


def profile_sha256(experiment_id: str, config_sha256: str | None, overrides: dict[str, Any]) -> str:
    """Hash of the inputs a run profile stands for (canonical JSON, sorted keys)."""
    doc = {"experiment_id": experiment_id, "config_sha256": config_sha256, "overrides": overrides}
    return hashlib.sha256(
        json.dumps(doc, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def utc_now_iso() -> str:
    """Wall-clock timestamp for ``created_utc`` and events; L3 is the only place that reads it."""
    return datetime.now(UTC).isoformat()


def new_run_id(experiment_id: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{experiment_id}-{stamp}-{os.urandom(3).hex()}"
