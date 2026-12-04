"""Write reference snapshots of current behavior (ADR 0003 §3.1). Synthetic fixtures, not results.

Run on the reference platform (smoke.yml, workflow_dispatch) so ngspice artifacts are included:
    uv run --locked python scripts/capture_snapshots.py --out snapshots-out
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tests" / "regression"))

from snapshot_cases import write_snapshots  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True, help="output directory")
    out = ap.parse_args().out
    manifest = write_snapshots(
        out, "uv run --locked python scripts/capture_snapshots.py --out <DIR>", REPO_ROOT
    )
    n = len(manifest["files"])
    print(
        f"wrote {n} artifacts + manifest.json to {out} (ngspice: {manifest['ngspice']['status']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
