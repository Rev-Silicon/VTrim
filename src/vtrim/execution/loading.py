"""Schema and YAML loading and file hashing (L3; ADR 0004 section 1)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from vtrim.core.config import SCHEMA_DIR, ConfigError, validate_document


def load_schema(name: str) -> dict[str, Any]:
    path = SCHEMA_DIR / f"{name}.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _all_schemas() -> list[Any]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in SCHEMA_DIR.glob("*.schema.json")]


def validate(data: Any, schema: str) -> None:
    """Validate ``data`` against ``schemas/<schema>.schema.json``; raise ConfigError."""
    validate_document(data, load_schema(schema), _all_schemas())


def load_yaml(path: Path, schema: str | None = None) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    if schema is not None:
        try:
            validate(data, schema)
        except ConfigError as exc:
            raise ConfigError(f"{path}: {exc}") from exc
    return data


def config_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
