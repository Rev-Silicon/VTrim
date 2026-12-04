# Reference snapshots

Snapshots of VTrim's current behavior, taken before the interface-migration PRs (ADR 0003 §3).
They are **synthetic fixtures** (`is_fixture: true`, fidelity F0/F1), captured on the reference
platform (GitHub Actions `ubuntu-24.04`). They detect behavior changes. They are not results.

## Regenerate
1. Dispatch `.github/workflows/smoke.yml` (job `capture-snapshots`).
2. Download the `reference-snapshots` artifact.
3. Replace the contents of this directory with it (keep this README) and commit.

Locally: `uv run --locked python scripts/capture_snapshots.py --out <dir>` (ngspice artifacts
are omitted, with status `unavailable`, when ngspice is not on PATH).

## Tiers (ADR 0004 §6; `manifest.json` records the tier per file)
- `exact`: decks, FE domain states, `fe_state` JSON, seeds. Byte-equal everywhere.
- `solver_float`: phi, charges, K_psi, alpha_g, FE P traces, tie margins. Bitwise on the manifest
  environment, else `rtol=1e-10`, `atol=1e-12*max|ref|`.
- `ngspice`: inverter waveforms and metrics. `rtol=1e-6`, `atol=1e-9`, only with the same ngspice
  version; otherwise reported "not comparable".

Tests: `tests/regression/test_snapshots.py` (skipped until `manifest.json` exists here).
