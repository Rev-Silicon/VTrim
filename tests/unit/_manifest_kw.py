"""Required 0.3.0 manifest fields for tests that build a RunManifest directly."""

from __future__ import annotations

from typing import Any

from vtrim.core.interfaces import RunPurpose
from vtrim.core.results import RunProfile

NEW: dict[str, Any] = {
    "run_purpose": RunPurpose.DEVELOPMENT,
    "profile": RunProfile(name="test", sha256="0" * 64),
}
