# Roadmap: 52 days (3 Dec 2026 → 24 Jan 2027)

Workstreams run in parallel. **Physics validation is the critical path.** The last six days are reserved for freeze, review and delivery. For a plain-language version, see [briefs/00](../briefs/00_project_overview.md).

```mermaid
gantt
  dateFormat YYYY-MM-DD
  axisFormat %b %d
  section Admin
  G0 participation, abstract, policy     :milestone, 2026-12-08, 0d
  section Build
  Foundation (scaffold, contracts)       :f, 2026-12-03, 2026-12-12
  Physics + FE                           :p, 2026-12-08, 2026-12-20
  Circuit baseline                       :c, 2026-12-10, 2026-12-20
  Coupling + calibration                 :k, 2026-12-20, 2027-01-03
  Monte Carlo + limits                   :m, 2027-01-03, 2027-01-13
  Demo + narrative                       :d, 2027-01-13, 2027-01-18
  Freeze + submit                        :s, 2027-01-18, 2027-01-24
```

## Gates
| Gate | Date | Exit criteria | Status |
|---|---|---|---|
| G0 | Dec 8 | Participation confirmed; exact abstract recovered; team, mentor, AI/IP policy clarified | ☐ |
| G1 | Dec 12 | Repo scaffold, interfaces, schemas, test fixtures, parameter registry, tool check | ◐ scaffold done; contracts not frozen; registry seeded |
| G2 | Dec 20 | Baseline solver benchmark; FE unit tests; reference inverter / sense-amp runs | ☐ |
| G3 | Jan 3 | Coupling sensitivity results; compact mapping (calibrated vs surrogate labels); pulse controller integrated | ☐ |
| G4 | Jan 13 | Paired Monte Carlo, failure accounting, retention scenarios, B0/B1/B2 comparison | ☐ |
| G5 | Jan 18 | Demo consumes verified artifacts; claims and figures mapped to evidence; mentor review | ☐ |
| G6 | Jan 21–24 | Freeze release, clean-checkout rerun, record pitch, PDF slides, submit, verify receipt | ☐ |

Early E01 progress: the F1 parallel-plate and two-layer dielectric fixtures pass. Region-tagged
B0, B1 and V1 meshes and a zero-polarization V1 field fixture are runnable. The full E01 gate
still needs sourced dimensions and permittivities, followed by a mesh and dimension study.
See [setup and workflow](SETUP.md) for the fixture command and environment setup.

## Suggested first issues (G1 → G2)
| # | Issue | Role | Acceptance |
|---|---|---|---|
| 1 | Freeze interfaces v0.1 | orchestrator + engineer | INTERFACES.md migration log signed |
| 2 | Structured 2D mesh + region tags for B0/B1/V1 | modeler (A) | unit tests on region areas & terminal tags |
| 3 | FV Poisson solver + parallel-plate and two-layer benchmarks | modeler (A) | `tests/physics` gates pass (≤ 2%) |
| 4 | Preisach relay FE model + serialization | modeler (B) | FE gates pass (zero-field, bounded, round-trip) |
| 5 | ngspice runner + log capture + statuses | engineer (C) | inverter DC smoke runs in CI |
| 6 | Netlist templates: inverter, StrongARM SA | modeler (C) | known injected offset recovered by bisection |
| 7 | Seed registry + paired sample generator | engineer (E) | identical streams across variants test |
| 8 | Run-directory writer + `vtrim run` lifecycle | engineer (E) | crash → `failed` manifest test |
| 9 | Source HZO + dielectric parameters | researcher (B) | registry rows with DOI + fig/table |

## Critical fallbacks
- **Transport/TCAD not working by Dec 20:** ship validated electrostatics plus a separately labeled compact sensitivity sweep.
- **Independent trimming ill-conditioned:** investigate shared-wall or single-branch compensation rather than forcing perfect correction.
- **Circuit runs slow:** smaller paired samples, with confidence intervals and runtime reported.
- Under no circumstances are fabricated fill-in results acceptable.
