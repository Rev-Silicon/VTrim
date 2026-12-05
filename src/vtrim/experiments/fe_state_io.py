"""File I/O for ``vtrim.fe_state`` documents (L3). The pure conversion lives in L1.

ADR 0004 section 1: ferroelectric (L1) does no file I/O. Files are strict JSON (no NaN or
Infinity tokens) and are written atomically.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, NoReturn

from vtrim.core.interfaces import PolarizationState
from vtrim.execution.artifacts import write_json_atomic
from vtrim.ferroelectric.preisach import (
    PreisachRelayBackend,
    fe_state_from_doc,
    fe_state_to_doc,
)


def save_fe_state(path: Path, backend: PreisachRelayBackend, state: PolarizationState) -> None:
    """Write one layout-v1 ``vtrim.fe_state`` JSON document, atomically."""
    write_json_atomic(path, fe_state_to_doc(backend, state))


def _reject_constant(token: str) -> NoReturn:
    raise ValueError(f"fe_state is strict JSON; found {token!r}")


def load_fe_state(path: Path) -> tuple[PreisachRelayBackend, PolarizationState]:
    """Read a ``vtrim.fe_state`` document; unknown keys, units or a bad hash raise."""
    doc: Any = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)
    if not isinstance(doc, dict):
        raise ValueError("fe_state must be a JSON object")
    return fe_state_from_doc(doc)
