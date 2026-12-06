"""Run VTrim's development checks from the locked Python environment."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PYTHON_DIRS = ("src", "tests", "apps", "scripts", "tcad")
CHECKS = (
    ("ruff", "check", *PYTHON_DIRS),
    ("ruff", "format", "--check", *PYTHON_DIRS),
    ("mypy",),
    ("pytest", "-q", "-m", "not slow"),
)


def main() -> int:
    commands = [("-m", *check) for check in CHECKS]
    commands.append(("scripts/check_agents.py",))
    for command in commands:
        print(f"> python {' '.join(command)}", flush=True)
        result = subprocess.run([sys.executable, *command], cwd=REPO_ROOT, check=False)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
