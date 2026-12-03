# ADR 0001: Python monorepo with typed contracts and an open-source default path

- **Status:** proposed (adopt at G1)
- **Date:** 2026-12-03

## Context
Five workstreams (device, materials, circuit, control, integration) and several coding agents must develop in parallel for 52 days. The results must be reproducible and auditable by judges. Commercial TCAD access is unconfirmed.

## Decision
- A single Python 3.12 package `vtrim` (src layout), locked with uv.
- Contracts are dataclasses + `typing.Protocol` in `vtrim.core.interfaces`. On-disk formats use JSON Schema, validated on load.
- Every scientific parameter carries provenance. Unresolved values are `null` and refuse use.
- Every run writes an atomic manifest with commit, config hash, seed, fidelity and status.
- The default path is CPU-only and open source (SciPy, ngspice). DEVSIM/TCAD/BSIM-CMG are optional lazy backends.
- `argparse` for the CLI (no extra dependency). Pydantic for manifests and parameters.

## Alternatives considered
- **Separate repos per workstream:** rejected. Contract drift and harder reproduction.
- **Commercial TCAD as primary:** rejected. Licence unconfirmed, and judges can't reproduce it.
- **Typer/Click CLI:** deferrable. argparse is sufficient for four commands.

## Consequences
- Agents can work against fixtures with no physics implemented.
- Interface changes are deliberately slow (owner approval + migration note).
- Claims are bounded by fidelity labels F0–F3.
