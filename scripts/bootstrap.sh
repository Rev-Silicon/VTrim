#!/usr/bin/env bash
# One-time setup on a fresh checkout (Linux/WSL/macOS/Git Bash).
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo "install uv: https://docs.astral.sh/uv/"; exit 1; }
uv sync --locked
uv run vtrim doctor || true
command -v ngspice >/dev/null || echo "note: ngspice not found (needed for circuit work)"
uv run pytest -q
