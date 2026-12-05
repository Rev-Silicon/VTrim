# VTrim

A simulation study of nonvolatile, post-fabrication threshold-voltage (Vth) trimming for vertically stacked complementary FETs (CFETs), using a localized HZO ferroelectric trim electrode, and of its effect on clocked sense-amplifier input-referred offset.

*Status: v0.1 foundation, simulation only. No experiment (E01–E10) has produced results yet; current outputs are synthetic test fixtures. Details in [briefs/00_project_overview.md](briefs/00_project_overview.md).*

Submission to the SEMI Foundation Chip the Future Challenge, Stage 2. This repository is private pending team and IP review.

## Contents

1. [Overview](#overview)
2. [Research questions](#research-questions)
3. [Approach](#approach)
4. [Device variants compared](#device-variants-compared)
5. [Evaluation plan](#evaluation-plan)
6. [Scientific integrity](#scientific-integrity)
7. [Positioning relative to prior art](#positioning-relative-to-prior-art)
8. [Repository structure](#repository-structure)
9. [Getting started](#getting-started)
10. [Documentation map](#documentation-map)
11. [Competition context](#competition-context)
12. [Citation and license](#citation-and-license)

## Overview

**Problem.** A CFET stacks an nFET directly on a pFET to save area. Devices intended to be identical differ in threshold voltage, and in the two-tier stack the n and p tiers vary together and must be handled in the same structure. In a sense amplifier, the circuit that resolves a small differential signal into a logic value, this Vth mismatch appears as an input-referred offset, a built-in bias toward one outcome. Today offset is reduced with larger transistors, extra trim circuitry, or calibration logic, each of which costs area, energy, speed or design effort.

**Concept.** VTrim adds a thin HZO (hafnium zirconium oxide) ferroelectric layer and a separate trim electrode on one face of each nanosheet, next to the logic gate. A programming pulse on the trim electrode sets the ferroelectric polarization, and the retained polarization shifts the channel Vth after fabrication. A closed-loop procedure measures the offset of each sense amplifier and applies program/verify pulses until it is acceptably small. The logic gate stays electrically separate from the trim path, at the price of covering one gate face less.

VTrim is a computational study. It asks whether this mechanism survives screening, reduced gate coverage, n/p cross-coupling, read bias and drift, and what it costs. A null or negative answer is a valid outcome and will be reported as such.

## Research questions

| ID | Hypothesis |
|---|---|
| H1 | A retained polarization state produces a useful, controllable channel potential and Vth shift after screening and reduced logic-gate coverage. |
| H2 | That shift reduces sense-amplifier input-referred offset under a bounded pulse budget. |
| H3 | The reduction survives read bias and modeled drift with acceptable delay, leakage and routing overhead. |

## Approach

```mermaid
flowchart TD
  P["Geometry and material parameters<br/>configs/, SI units, provenance-tracked"] --> ES["Electrostatics<br/>potential, field, coupling matrix K"]
  ES --> FE["Ferroelectric state<br/>pulse history to polarization"]
  FE --> CM["Compact model<br/>signed delta-Vth"]
  ES --> CM
  CM --> CIR["ngspice circuit<br/>inverter, then sense amplifier"]
  CIR --> CAL["Closed-loop calibration<br/>measure, pulse, verify"]
  CAL -. reprogram .-> FE
  CAL --> MC["Paired Monte Carlo<br/>statistics, baselines, demo"]
```

| Stage | What it does | Status |
|---|---|---|
| Electrostatics | Solves the 2D cross-section for potential and field, and extracts the coupling matrix K from each trim electrode to the n and p channels. | F1 solver verified against analytic fixtures; device geometry pending sourced dimensions |
| Ferroelectric state | A multi-domain (Preisach-style) HZO model maps pulse history to retained polarization, with retention scenarios. | F0 relay model, unit-tested; retention planned |
| Coupling and compact model | Maps polarization through K to a signed Vth shift in a compact transistor model, labeled by fidelity level. | K extraction on fixture geometry; compact mapping planned |
| ngspice circuit | Builds inverter and sense-amplifier netlists and measures input-referred offset in batch runs. | Inverter runs in real ngspice with synthetic level-1 cards (F0); sense amplifier planned (E06) |
| Closed-loop calibration | A program/verify controller that sees circuit observations only, never the hidden mismatch. | Planned |
| Paired Monte Carlo | Runs every device variant on identical mismatch samples and reports paired statistics with failures retained. | Planned |

Design details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/PHYSICS.md](docs/PHYSICS.md), [docs/METHODOLOGY.md](docs/METHODOLOGY.md).

## Device variants compared

All variants are evaluated on the same mismatch samples.

| ID | Device | Role |
|---|---|---|
| B0 | Conventional four-sided gate, no trim | Reference |
| B1 | Three-sided gate with passive wall | Isolates the cost of giving up one gate face |
| B2 | Three-sided gate with biased, non-ferroelectric trim | Volatile alternative that needs constant bias |
| V1 | Ferroelectric wall with separate n and p trim electrodes | The VTrim proposal |
| V2 | Ferroelectric wall with one shared electrode | Simpler wiring, less control |
| UB | Ideal correction | Upper bound only, not a physical device |

Comparing B0 with B1 separates the geometry penalty from the benefit of retained polarization (V1 versus B1).

## Evaluation plan

Metrics:

- Input-referred offset distribution before and after calibration.
- Calibration success rate and failure modes, with the pulse budget used.
- Delay, energy and leakage overhead relative to the baselines.
- Offset residual after read bias, voltage and temperature corners, and modeled retention and drift scenarios.
- Conditioning of K, and segmented versus shared electrode comparison.

Method:

- Paired comparison of all variants on identical mismatch samples and seeds.
- Bootstrapped paired differences with confidence intervals, not point estimates.
- Nonconverged and failed runs are counted and reported, never dropped.
- Each result carries its fidelity level, run id and configuration hash.

Retention, imprint, fatigue and disturb are treated as scenarios unless fitted to external data. See [docs/VALIDATION.md](docs/VALIDATION.md) and [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Scientific integrity

- **Fidelity levels.** Every result is labeled F0 (analytical or surrogate), F1 (electrostatic), F2 (transport, a stretch goal) or F3 (calibrated to external evidence). A pipeline result carries the lowest fidelity of any stage that produced it.
- **Provenance.** Parameters live in a registry with sources; unresolved or assumed values are marked as such and are not given plausible defaults.
- **No fabricated results.** A missing or failed result is recorded as `null` with a status. Fixtures are flagged and never presented as experiment output.
- **Failures retained.** Negative, null and nonconverged outcomes are preserved in the manifests.
- **Simulation is not experimental validation.** Nothing here claims a measured or fabricated device.

Early exploratory estimates from project discussion are treated as unreproduced hypotheses and are not cited as evidence. Full rules: [AGENTS.md](AGENTS.md), [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Positioning relative to prior art

VTrim builds on established lines of work: dual-port FeFETs that separate a ferroelectric write gate from the read gate, post-fabrication offset trimming of sense amplifiers, and the use of a programmed ferroelectric state as a nonvolatile offset trim in a 28 nm voltage-to-time converter reported in an October 2026 preprint. VTrim tests, in simulation, whether such a trim can be carried into a stacked CFET by placing an HZO electrode on one face of each nanosheet tier, and quantifies the trim range, n/p cross-coupling and gate-control penalty this requires. The search behind this positioning was limited and is documented, with its gaps, in [docs/PRIOR_ART.md](docs/PRIOR_ART.md). It is not a novelty or patentability opinion.

## Repository structure

| Path | Purpose |
|---|---|
| `briefs/` | Short plain-language explainers and the project overview |
| `docs/` | Specification summary, architecture, physics, methodology, validation, limitations, prior art, ADRs |
| `src/vtrim/core` | Contracts, SI units, provenance, run manifests, config validation |
| `src/vtrim/{device,electrostatics}` | Geometry, mesh, Poisson solver, coupling matrix K |
| `src/vtrim/{ferroelectric,reliability}` | HZO state model, pulses, retention scenarios |
| `src/vtrim/{compact,circuit}` | Compact model, ngspice netlists, offset measurement |
| `src/vtrim/calibration` | Program/verify controller |
| `src/vtrim/{experiments,analysis}`, `apps/demo` | Runner, Monte Carlo, statistics, demo |
| `configs/`, `schemas/` | Device variants, materials, experiments; JSON Schemas for configs, parameters and run manifests |
| `research/` | Parameter registry, references (links only), open questions |
| `tests/`, `scripts/` | Test suite and the project check script |
| `submission/` | Report, slides and pitch material |
| `agents/` | Role definitions for human and AI contributors |

## Getting started

v0.1 runs from a source checkout; it is not yet packaged for installation. The code has no hardcoded hosts or machine paths. CI runs it on Ubuntu (`ubuntu-26.04`), including real ngspice simulations; setup notes for Windows, WSL2, native Ubuntu, remote Linux and an optional container are in [docs/SETUP.md](docs/SETUP.md). Only Ubuntu is tested in CI. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then from the repository root:

```bash
uv sync --locked
uv run --locked vtrim doctor
uv run --locked python scripts/check.py
```

`vtrim doctor` reports which optional backends (for example ngspice) are available; missing ones are reported as unavailable rather than failing silently. Running an experiment that is not yet implemented writes a manifest with `status: unavailable` and no numbers. Per-OS instructions are in [docs/SETUP.md](docs/SETUP.md).

## Documentation map

| Where | What |
|---|---|
| [briefs/00_project_overview.md](briefs/00_project_overview.md) | Five-minute overview, phases and gates; start here |
| [briefs/README.md](briefs/README.md) | Index of the plain-language briefs on CFETs, HZO, calibration and statistics |
| [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md) | Summary of the engineering specification ([PDF](docs/spec/VTrim_Stage2_Engineering_Specification.pdf)) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/INTERFACES.md](docs/INTERFACES.md) | Module layout and shared contracts |
| [docs/PHYSICS.md](docs/PHYSICS.md), [docs/METHODOLOGY.md](docs/METHODOLOGY.md) | Models and experiment design |
| [docs/VALIDATION.md](docs/VALIDATION.md), [docs/LIMITATIONS.md](docs/LIMITATIONS.md) | Benchmarks, fidelity ladder and claim boundaries |
| [docs/PRIOR_ART.md](docs/PRIOR_ART.md), [docs/INDUSTRY_RELEVANCE.md](docs/INDUSTRY_RELEVANCE.md) | Positioning and industry context |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phases and gates |
| [docs/decisions/](docs/decisions/) | Architecture decision records |
| [AGENTS.md](AGENTS.md), [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution and integrity rules |

## Competition context

VTrim is prepared for the SEMI Foundation Chip the Future Challenge, Stage 2, with submission due 24 January 2027. Deliverables are simulation evidence, 8 to 12 PDF slides, a recorded pitch of at most seven minutes, and documented code. Submitted work is the team's own; any AI assistance will be disclosed according to the organizer's policy once it is confirmed.

## Citation and license

Cite via [CITATION.cff](CITATION.cff). Individual authors will be added after team and IP review.

License: to be determined after team/IP review; private repository.
