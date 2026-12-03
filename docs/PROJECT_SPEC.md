# Project specification (summary)

The authoritative baseline is the PDF [spec/VTrim_Stage2_Engineering_Specification.pdf](spec/VTrim_Stage2_Engineering_Specification.pdf) (v0.1, 3 Dec 2026). The exact Stage-1 submitted abstract, once recovered, overrides it on project statement and terminology. This page summarises the spec and indexes it by section.

## Mission
Build a reproducible simulation prototype that tests (1) whether a programmable HZO calibration wall can compensate CFET mismatch and (2) whether that improves sense-amplifier offset under realistic constraints.

## Hypotheses
- **H1** A retained polarization creates a useful, controllable channel potential / Vth shift after accounting for screening and reduced logic-gate coverage.
- **H2** The adjustment reduces input-referred offset of a clocked differential sense amplifier under a bounded pulse budget.
- **H3** The reduction survives read bias and modeled drift with acceptable delay, leakage and routing overhead.

## Scope
**In:** 2D electrostatics, stateful FE surrogate, compact model, ngspice circuits, closed-loop calibration, paired Monte Carlo, baseline comparison, demo.
**Out:** fabricated CFET, production PDK, full-chip AI tuning, quantitative yield claims, proof of patent novelty.

## Execution modes
| Mode | Content |
|---|---|
| MVP (open-source) | Python numerical electrostatics + stateful FE surrogate + ngspice compact circuit + reproducible experiments |
| Enhanced | DEVSIM charge/transport or licensed TCAD extraction; optional calibrated BSIM-CMG |
| Demonstration | Consume saved results or run bounded live experiments; never substitute synthetic results for failed simulations |

CPU-first, offline-capable; no proprietary licence, GPU, cloud or database on the default path.

## Section index
| Spec § | Topic | Repo docs |
|---|---|---|
| 01 | Brief & competition | [briefs/00](../briefs/00_project_overview.md) |
| 02 | System architecture | [ARCHITECTURE.md](ARCHITECTURE.md) |
| 03 | Device geometry & baselines | [physics/ELECTROSTATICS.md](physics/ELECTROSTATICS.md), `configs/devices/` |
| 04 | Electrostatics engine | [physics/ELECTROSTATICS.md](physics/ELECTROSTATICS.md) |
| 05 | Ferroelectric state | [physics/FERROELECTRIC.md](physics/FERROELECTRIC.md) |
| 06 | Coupling & compact model | [physics/COMPACT_MODEL.md](physics/COMPACT_MODEL.md) |
| 07 | Circuit & measurement | [METHODOLOGY.md](METHODOLOGY.md) |
| 08 | Calibration controller | [METHODOLOGY.md](METHODOLOGY.md) |
| 09 | Experiment & validation matrix | [VALIDATION.md](VALIDATION.md) |
| 10–11 | Repository & package boundaries | [ARCHITECTURE.md](ARCHITECTURE.md) |
| 12 | Typed APIs | [INTERFACES.md](INTERFACES.md) |
| 13 | Provenance & results | [INTERFACES.md](INTERFACES.md), [VALIDATION.md](VALIDATION.md) |
| 14 | Agent & Git workflow | [../AGENTS.md](../AGENTS.md), [../agents/](../agents/README.md) |
| 15 | Toolchain & CI | [ARCHITECTURE.md](ARCHITECTURE.md) |
| 16 | Roadmap | [ROADMAP.md](ROADMAP.md) |
| 17 | Demo, risks, final claims | [LIMITATIONS.md](LIMITATIONS.md) |
| 18 | Resources | [REFERENCES.md](REFERENCES.md), [PRIOR_ART.md](PRIOR_ART.md) |

## Unresolved decisions
Exact Stage-1 abstract; n/p ordering and trim segmentation; model-card access; actual HZO properties; sense-amplifier topology; target offset and overhead; team roles; organizer policy on AI assistance, submission channel (email vs portal) and IP.
