# VTrim

A simulation study of nonvolatile, post-fabrication threshold-voltage (Vth) trimming for vertically stacked complementary FETs (CFETs), using a localized HZO ferroelectric trim electrode, and of its effect on clocked sense-amplifier input-referred offset.

![Conceptual VTrim CFET architecture](docs/figures/device/vtrim_cfet_hero.png)

*Conceptual proposed VTrim device architecture. Not to scale. Final geometry and physical feasibility remain subject to simulation and validation.*

Submission to the SEMI Foundation Chip the Future Challenge, Stage 2. This repository is private pending team and IP review. Status: v0.1 foundation, simulation only; see [Current status](#current-status).

## How to read the figures

| Kind | Meaning | Where it appears |
|---|---|---|
| Proposed geometry | The VTrim device idea under study; details unresolved (H-08) | Hero image, `docs/figures/device/` |
| Implemented geometry | Rectangular B0, B1 and V1 cross-sections with synthetic fixture dimensions | `src/vtrim/device/geometry.py` |
| Numerical results | None yet; every output so far is a synthetic fixture | `docs/figures/{validation,results,demo}/` are reserved for figures made from run artifacts |
| Conceptual illustration | Hand-drawn schematics; colors are conventions only, with no dimensions or data | `docs/figures/`, registry in [docs/figures/FIGURES.md](docs/figures/FIGURES.md) |

## Problem

A CFET stacks an nFET directly on a pFET to save area. Devices intended to be identical differ in threshold voltage, and in the two-tier stack the n and p tiers vary together and must be handled in the same structure. In a sense amplifier, the circuit that resolves a small differential signal into a logic value, this Vth mismatch appears as an input-referred offset, a built-in bias toward one outcome. Today offset is reduced with larger transistors, extra trim circuitry, or calibration logic, each of which costs area, energy, speed or design effort.

## Mechanism

VTrim adds a thin HZO (hafnium zirconium oxide) ferroelectric layer and a separate trim electrode on one face of each nanosheet, next to the logic gate. A programming pulse on the trim electrode sets the ferroelectric polarization, and the retained polarization shifts the channel Vth after fabrication. A closed-loop procedure measures the offset of each sense amplifier and applies program/verify pulses until it is acceptably small. The logic gate stays electrically separate from the trim path, at the price of covering one gate face less.

![Polarization to channel potential](docs/figures/methodology/polarization_channel_coupling.png)

*Conceptual illustration of the proposed VTrim mechanism. Not to scale; no numerical results are shown. Details remain subject to simulation and validation.*

The mapping from the channel-potential shift to a threshold shift is under investigation and its sign convention is to be established ([docs/figures/methodology/vth_correction_mechanism.png](docs/figures/methodology/vth_correction_mechanism.png)). VTrim is a computational study. It asks whether this mechanism survives screening, reduced gate coverage, n/p cross-coupling, read bias and drift, and what it costs. A null or negative answer is a valid outcome and will be reported as such.

## Conventional versus VTrim

All variants are evaluated on the same mismatch samples.

![B0, B1 and V1 cross-sections](docs/figures/device/cfet_comparison.png)

*Conceptual proposed VTrim device architecture. Not to scale. Final geometry and physical feasibility remain subject to simulation and validation.*

| ID | Device | Role |
|---|---|---|
| B0 | Conventional four-sided gate, no trim | Reference |
| B1 | Three-sided gate with passive wall | Isolates the cost of giving up one gate face |
| B2 | Three-sided gate with biased, non-ferroelectric trim | Volatile alternative that needs constant bias |
| V1 | Ferroelectric wall with separate n and p trim electrodes | The VTrim proposal |
| V2 | Ferroelectric wall with one shared electrode | Simpler wiring, less control |
| UB | Ideal correction | Upper bound only, not a physical device |

Comparing B0 with B1 separates the geometry penalty from the benefit of retained polarization (V1 versus B1). The drawings show n over p and one sheet per tier as illustrative choices: stacking order, sheets per tier and trim segmentation are unresolved (H-08). More views: [exploded view](docs/figures/device/vtrim_exploded.png), [V1 cross-section](docs/figures/device/vtrim_cfet_xsec.png), [B0 cross-section](docs/figures/device/conventional_cfet_xsec.png), [StrongARM baseline versus VTrim](docs/figures/methodology/strongarm_baseline_vs_vtrim.png).

## Hypotheses

| ID | Hypothesis |
|---|---|
| H1 | A retained polarization state produces a useful, controllable channel potential and Vth shift after screening and reduced logic-gate coverage. |
| H2 | That shift reduces sense-amplifier input-referred offset under a bounded pulse budget. |
| H3 | The reduction survives read bias and modeled drift with acceptable delay, leakage and routing overhead. |

Early exploratory estimates from project discussion are treated as unreproduced hypotheses and are not cited as evidence.

## Simulation architecture

![Proposed simulation architecture](docs/figures/architecture/software_integration.png)

*Conceptual proposed VTrim simulation architecture. Not to scale; no numerical results are shown. Details remain subject to simulation and validation.*

Solid boxes and links exist today; dashed ones are planned.

| Stage | What it does | Status |
|---|---|---|
| Electrostatics | Solves the 2D cross-section for potential and field, and extracts the coupling matrix K from each trim electrode to the n and p channels. | F1 solver verified against analytic fixtures; device geometry pending sourced dimensions |
| Ferroelectric state | A multi-domain (Preisach-style) HZO model maps pulse history to retained polarization, with retention scenarios. | F0 relay model, unit-tested; retention planned |
| Coupling and compact model | Maps polarization through K to a signed Vth shift in a compact transistor model, labeled by fidelity level. | K extraction on fixture geometry; compact mapping planned |
| ngspice circuit | Builds inverter and sense-amplifier netlists and measures input-referred offset in batch runs. | Inverter and StrongARM sense amplifier run in real ngspice with synthetic level-1 cards (F0); topology assumed (H-08) |
| Closed-loop calibration | A program/verify controller that sees circuit observations only, never the hidden mismatch. | Planned |
| Paired Monte Carlo | Runs every device variant on identical mismatch samples and reports paired statistics with failures retained. | Planned |

Design details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/PHYSICS.md](docs/PHYSICS.md), [docs/METHODOLOGY.md](docs/METHODOLOGY.md).

## Software stack

Python with NumPy, SciPy and Matplotlib for the solver, run lifecycle and figures; ngspice for circuits; Gmsh, DEVSIM, FerroX, BSIM-CMG and OpenVAF are optional or planned and report `unavailable` when absent. See [docs/SOFTWARE_STACK.md](docs/SOFTWARE_STACK.md).

## Experiments

| ID | Title | Status |
|---|---|---|
| E01 | Geometry and electrostatics | F1 solver and fixtures; sourced geometry and mesh study pending |
| E02 | FE model | F0 relay model; further physics deferred |
| E03 | Threshold/coupling | K extraction on the V1 fixture; K to Vth mapping not started |
| E04 | Transistor characterization | Level-1 DC sweep only |
| E05 | Inverter | Circuit adapter; real ngspice with synthetic cards |
| E06 | Sense amplifier | Runs via `vtrim run E06` (F0 fixture, assumed topology) |
| E07 | Calibration | Not started |
| E08 | Paired Monte Carlo | Not started |
| E09 | Reliability sensitivity | Not started |
| E10 | Baseline comparison | Not started |

Experiment definitions: `configs/experiments/`. Phases and gates: [docs/ROADMAP.md](docs/ROADMAP.md).

## Current status

v0.1 foundation, simulation only. Be clear about what this means:

- **All artifacts are synthetic fixtures.** Dimensions, material values and model cards are labeled `is_fixture: true` and are not device evidence.
- **Only E06 runs end to end** through the run lifecycle; other experiments report `unavailable` or exist as unit-tested components.
- **There are no numerical results** for H1 to H3, and no literature or experimental validation.
- Open decisions (H-08, H-10): stacking order, sheets per tier, trim segmentation, StrongARM topology and sourced parameter values.

## Getting started

v0.1 runs from a source checkout; it is not yet packaged for installation. The code has no hardcoded hosts or machine paths. CI runs it on Ubuntu (`ubuntu-26.04`), including real ngspice simulations; setup notes for Windows, WSL2, native Ubuntu, remote Linux and an optional container are in [docs/SETUP.md](docs/SETUP.md). Only Ubuntu is tested in CI. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then from the repository root:

```bash
uv sync --locked
uv run --locked vtrim doctor
uv run --locked python scripts/check.py
```

`vtrim doctor` reports which optional backends (for example ngspice) are available; missing ones are reported as unavailable rather than failing silently. Running an experiment that is not yet implemented writes a manifest with `status: unavailable` and no numbers. To regenerate the conceptual figures: `uv run --locked python scripts/figures/build_all.py`.

## Repository organization

| Path | Purpose |
|---|---|
| `briefs/` | Short plain-language explainers and the project overview |
| `docs/` | Specification summary, architecture, physics, methodology, validation, limitations, prior art, ADRs |
| `docs/figures/` | Conceptual figures (SVG, PNG, PDF) and the [registry](docs/figures/FIGURES.md); `validation/`, `results/`, `demo/` are reserved for artifact-generated figures |
| `src/vtrim/core` | Contracts, SI units, provenance, run manifests, config validation |
| `src/vtrim/{device,electrostatics}` | Geometry, mesh, Poisson solver, coupling matrix K |
| `src/vtrim/{ferroelectric,reliability}` | HZO state model, pulses, retention scenarios |
| `src/vtrim/{compact,circuit}` | Compact model, ngspice netlists, offset measurement |
| `src/vtrim/calibration` | Program/verify controller |
| `src/vtrim/{experiments,analysis}`, `apps/demo` | Runner, Monte Carlo, statistics, demo |
| `configs/`, `schemas/` | Device variants, materials, experiments; JSON Schemas for configs, parameters and run manifests |
| `research/` | Parameter registry, references (links only), open questions |
| `tests/`, `scripts/` | Test suite, the project check script and `scripts/figures/` |
| `submission/` | Report, slides and pitch material |
| `agents/` | Role definitions for human and AI contributors |

## Limitations

- Simulation is not experimental validation. Nothing here claims a measured or fabricated device.
- Geometry is rectangular and two-dimensional with synthetic dimensions; the transport direction is not simulated at F1.
- Retention, imprint, fatigue and disturb are scenarios unless fitted to external data.
- Every result carries a fidelity level (F0 analytical or surrogate, F1 electrostatic, F2 transport, F3 calibrated); a pipeline result carries the lowest fidelity of any stage.
- Missing or failed results are recorded as `null` with a status; failures are retained in manifests.
- The prior-art search was limited and is not a novelty or patentability opinion ([docs/PRIOR_ART.md](docs/PRIOR_ART.md)).

Full statements: [docs/LIMITATIONS.md](docs/LIMITATIONS.md), [docs/VALIDATION.md](docs/VALIDATION.md), [AGENTS.md](AGENTS.md).

## Further reading

| Where | What |
|---|---|
| [docs/KNOWLEDGE_BASE.md](docs/KNOWLEDGE_BASE.md) | Project knowledge base |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phases and gates |
| [docs/METHODOLOGY.md](docs/METHODOLOGY.md) | Models and experiment design |
| [briefs/00_project_overview.md](briefs/00_project_overview.md) | Five-minute overview; start here |
| [briefs/README.md](briefs/README.md) | Index of the plain-language briefs |
| [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md) | Summary of the engineering specification ([PDF](docs/spec/VTrim_Stage2_Engineering_Specification.pdf)) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/INTERFACES.md](docs/INTERFACES.md) | Module layout and shared contracts |
| [docs/PHYSICS.md](docs/PHYSICS.md) | Physical models |
| [docs/PRIOR_ART.md](docs/PRIOR_ART.md), [docs/INDUSTRY_RELEVANCE.md](docs/INDUSTRY_RELEVANCE.md) | Positioning and industry context |
| [docs/decisions/](docs/decisions/) | Architecture decision records |
| [AGENTS.md](AGENTS.md), [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution and integrity rules |

## Competition context, citation and license

Prepared for the SEMI Foundation Chip the Future Challenge, Stage 2, with submission due 24 January 2027. Deliverables are simulation evidence, 8 to 12 PDF slides, a recorded pitch of at most seven minutes, and documented code. Submitted work is the team's own; any AI assistance will be disclosed according to the organizer's policy once it is confirmed.

Cite via [CITATION.cff](CITATION.cff). Individual authors will be added after team and IP review. License: to be determined after team/IP review; private repository.
