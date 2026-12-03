"""Validate shared VTrim roles and their checked-in tool adapters."""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path
from typing import Final

REPO_ROOT: Final = Path(__file__).resolve().parents[1]
SHARED_DIR: Final = REPO_ROOT / "agents"
CLAUDE_DIR: Final = REPO_ROOT / ".claude" / "agents"
CODEX_DIR: Final = REPO_ROOT / ".codex" / "agents"
REQUIRED_CODEX_FIELDS: Final = {"name", "description", "developer_instructions"}


def _role_names(directory: Path, suffix: str) -> set[str]:
    return {path.stem for path in directory.glob(f"*{suffix}") if path.stem.casefold() != "readme"}


def validate_agents() -> list[str]:
    """Return human-readable consistency errors; an empty list means valid."""
    errors: list[str] = []
    shared = _role_names(SHARED_DIR, ".md")
    claude = _role_names(CLAUDE_DIR, ".md")
    codex = _role_names(CODEX_DIR, ".toml")

    if claude != shared:
        errors.append(
            f"Claude roles differ from shared roles: missing={sorted(shared - claude)}, "
            f"extra={sorted(claude - shared)}"
        )
    if codex != shared:
        errors.append(
            f"Codex roles differ from shared roles: missing={sorted(shared - codex)}, "
            f"extra={sorted(codex - shared)}"
        )

    for role in sorted(shared & claude):
        shared_bytes = (SHARED_DIR / f"{role}.md").read_bytes()
        claude_bytes = (CLAUDE_DIR / f"{role}.md").read_bytes()
        if claude_bytes != shared_bytes:
            errors.append(f".claude/agents/{role}.md is stale; run `make agents` to re-sync it")

    for role in sorted(shared & codex):
        path = CODEX_DIR / f"{role}.toml"
        try:
            config = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            errors.append(f"{path.relative_to(REPO_ROOT)} is invalid TOML: {exc}")
            continue

        missing = REQUIRED_CODEX_FIELDS - config.keys()
        if missing:
            errors.append(f"{path.relative_to(REPO_ROOT)} lacks required fields: {sorted(missing)}")
        if config.get("name") != role:
            errors.append(
                f"{path.relative_to(REPO_ROOT)} has name={config.get('name')!r}; expected {role!r}"
            )
        canonical_reference = f"agents/{role}.md"
        instructions = config.get("developer_instructions")
        if not isinstance(instructions, str) or canonical_reference not in instructions:
            errors.append(f"{path.relative_to(REPO_ROOT)} must reference {canonical_reference}")

    return errors


def main() -> int:
    errors = validate_agents()
    if errors:
        for error in errors:
            print(f"agent config error: {error}", file=sys.stderr)
        return 1
    print("agent configs: shared, Claude and Codex roles are aligned")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
