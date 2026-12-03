# VTrim

Simulation prototype for **nonvolatile post-fabrication threshold-voltage trimming of vertically stacked complementary FETs (CFETs)** using a localized HZO ferroelectric trim electrode, and its effect on clocked sense-amplifier input-referred offset.

> **Status: scaffold (gate G1).** Interfaces, schemas, configs and tests exist; no physics, circuit or calibration pipeline is implemented and **no simulation results exist yet**. All material and geometry parameters in `configs/` are `unresolved`.
> Simulation is not experimental validation. Keep this repository private until team/IP approval.

- New here? Start with [briefs/00_project_overview.md](briefs/00_project_overview.md).
- Design baseline: [docs/spec/VTrim_Stage2_Engineering_Specification.pdf](docs/spec/VTrim_Stage2_Engineering_Specification.pdf) (v0.1, 3 Dec 2026).
- Competition deadline: **24 Jan 2027**.

## Hypotheses

- **H1** A retained polarization state produces a useful, controllable channel potential / Vth shift after screening and reduced logic-gate coverage.
- **H2** That shift reduces sense-amplifier input-referred offset under a bounded pulse budget.
- **H3** The reduction survives read bias and modeled drift with acceptable delay, leakage and routing overhead.

## Quick start

Requires [uv](https://docs.astral.sh/uv/) (Python 3.12 is fetched automatically). ngspice is needed for circuit work.

```bash
uv sync --locked          # pinned environment
uv run vtrim doctor       # toolchain check (optional backends report "unavailable")
uv run vtrim list         # experiments E01–E10
uv run pytest -q          # unit + schema + import-rule tests
make check                # ruff + mypy + tests
```

Planned once pipelines exist:

```bash
uv run vtrim run E01 --config configs/experiments/E01.yaml
uv run vtrim run E08 --seed 42 --samples 1000
uv run vtrim reproduce --manifest results/<run>/manifest.json
uv run streamlit run apps/demo/app.py
```

Running an unimplemented experiment writes a manifest with `status: unavailable`. It never writes placeholder numbers.

## Layout

| Path | Purpose |
|---|---|
| `briefs/` | Short plain-language explainers: project overview, phases, research summaries |
| `agents/` | General agent roles (researcher, modeler, engineer, …) and how they work |
| `src/vtrim/core` | Contracts (`interfaces.py`), SI units, provenance, run manifests, config validation |
| `src/vtrim/{device,electrostatics}` | Workstream A: geometry, mesh, Poisson solver, coupling matrix K |
| `src/vtrim/{ferroelectric,reliability}` | Workstream B: Preisach-style HZO state, pulses, retention scenarios |
| `src/vtrim/{compact,circuit}` | Workstream C: compact model, ngspice netlists, offset measurement |
| `src/vtrim/calibration` | Workstream D: program/verify controller (observations only) |
| `src/vtrim/{experiments,analysis}`, `apps/demo` | Workstream E: runner, Monte Carlo, statistics, demo |
| `configs/` | Device variants (B0 B1 B2 V1 V2 UB), materials, experiments |
| `schemas/` | JSON Schemas for parameters, devices, materials, experiments, manifests |
| `docs/` | Architecture, physics, interfaces, methodology, validation, prior art, ADRs |
| `research/` | Parameter registry, references (links only, no paywalled copies) |
| `results/` | Run outputs (git-ignored except selected reference manifests) |
| `submission/` | Report, slides, pitch, demo recording |

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [AGENTS.md](AGENTS.md) before contributing.
