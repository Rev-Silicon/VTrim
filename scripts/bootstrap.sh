#!/usr/bin/env bash
# Install the locked Python environment and verify a fresh checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || {
    echo "Install uv first: https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
}
uv sync --locked
uv run --locked vtrim doctor
uv run --locked python scripts/check.py
