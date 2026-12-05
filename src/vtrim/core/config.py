"""Pure config validation of already-loaded data (no file I/O).

Unknown units or missing required values are errors. Reading schema and YAML files and hashing
them lives in ``vtrim.execution.loading`` (ADR 0004 section 1, L3).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import jsonschema
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_DIR = REPO_ROOT / "schemas"


class ConfigError(ValueError):
    pass


def validate_document(data: Any, schema: Mapping[str, Any], documents: list[Any]) -> None:
    """Validate ``data`` against an already-loaded ``schema``; raise ConfigError.

    ``documents`` are all loaded schema documents, used to resolve ``$ref`` by ``$id``.
    """
    registry: Registry[Any] = Registry().with_resources(
        [
            (d["$id"], Resource.from_contents(d, default_specification=DRAFT202012))
            for d in documents
        ]
    )
    validator = jsonschema.Draft202012Validator(dict(schema), registry=registry)
    errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    if errors:
        e = errors[0]
        where = "/".join(str(x) for x in e.path) or "<root>"
        raise ConfigError(f"{where}: {e.message}")
