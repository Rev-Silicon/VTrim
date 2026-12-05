# Roadmap: 52 days (3 Dec 2026 → 24 Jan 2027)

Workstreams run in parallel. **Physics validation is the critical path.** The last six days are reserved for freeze, review and delivery. For a plain-language version, see [briefs/00](../briefs/00_project_overview.md).

## Status board (updated 2026-12-04)

### Milestone readiness
| Gate | Due | Readiness | Remaining |
|---|---|---|---|
| G0 | Dec 8 | ☐ needs people | Stage-1 abstract (H-01), submission channel and AI policy (H-02), deadline discrepancy (H-03) |
| G1 | Dec 12 | ◐ | Contract freeze (Phase 2 contract PR), workstream owners (H-05) |
| G2 | Dec 20 | ◐ 3 of 4 | ✅ solver benchmarks incl. polarization · ✅ FE unit tests · ✅ reference inverter: real ngspice 45.2, synthetic level-1 cards, F0 (main smoke run 47449495928 at 6ad0312: 79 passed) · ☐ StrongARM sense amp (E06) |

### Phases
| Phase | Target | State | Depends on |
|---|---|---|---|
| 1 Architecture and portability (ADR 0003 rev. 4, ADR 0004) | Dec 4–5 | **active**: PR #7 reviewed, fixes applied | — |
| 2 Reference snapshots, contract PR, 3 migration PRs | Dec 5–9 | **active**: snapshot capture branch built, CI capture pending | Phase 1 merged |
| 3 Execution layer (config, environment manifest, executor, container, setup docs) | Dec 8–10 | upcoming | Phase 2 circuit PR (both touch the ngspice runner, so they are sequenced) |
| 4 E06 StrongARM sense amplifier | Dec 10–19 | upcoming; netlist work can start Dec 8 | frozen contract (Phase 2), executor (Phase 3) |
| 5 E07 calibration → E08 paired MC → E09 reliability → E10 baselines | Dec 20 – Jan 12 | upcoming | E06, the K→ΔVth compact mapping, sourced parameters |
| 6 Research dashboard | Jan 4–15 | upcoming | executor and manifests (Phase 3), real artifacts |
| 7 Freeze and submit | Jan 18–24 | upcoming | all |

### Pull requests
| PR | Scope | State |
|---|---|---|
| #1–#6 | G1 foundation, polarization, K_psi, Preisach, ngspice runner, review fixes | merged |
| #7 | ADR 0003 rev. 4, ADR 0004, status board, H-09, H-10 | open; independent review: approve after fixes (applied) |
| `test/reference-snapshots` | Snapshot capture, comparison tests, `ubuntu-26.04` pin, `ngspice` CI job | branch pushed; PR after the CI capture succeeds |
| `docs/readme-polish` | README for competition reviewers | reviewed; fixes applied; PR next |
| `docs/q-cir-01` | Q-CIR-01 answer (researcher role) | local branch, not pushed |

### Experiments
All artifacts so far are **synthetic fixtures**; no experiment has produced results.

| Exp | State | Fidelity |
|---|---|---|
| E01 electrostatics | fixtures pass (incl. polarization); sourced geometry and mesh study pending | F1 |
| E02 FE model | MVP relay model; NLS accumulation, stochastic mode and depolarization deferred | F0 |
| E03 coupling | K_psi extracted on fixture geometry; K→ΔVth mapping not started | F1 |
| E04 transistor | level-1 DC sweep only; transport extraction not planned before G3 | F0 |
| E05 inverter | VTC/gain/delay with real ngspice, synthetic cards | F0 |
| E06–E10 | not started | — |

### Blockers and risks
- **G2 (Dec 20):** Phases 2–3 use Dec 5–10, which leaves E06 about 9 days. *Mitigation:* start E06 netlist and offset-search work on Dec 8 against the frozen contract; Phase 3 container/docs work can trail into E06 without blocking it.
- **Jan 24:** the **K_psi → ΔVth compact mapping** is not yet scheduled but E07 needs it. Schedule it right after G2.
- **Jan 24:** all 54 device-config values (`configs/devices/*.yaml`) are `unresolved`. The registry's 28 literature rows are not yet adopted into the configs (H-10). Until a mentor approves them, E08 can only report assumed scenarios.
- **People-blocked:** H-01–H-03 (G0, due Dec 8), H-05 (owners), H-09 (compute platform; needed before E08 at scale), H-10 (sourced device configs).
- **Local tooling:** ngspice is not installed on the lead's laptop; real circuit runs happen only in CI. Installing via WSL2 (Phase 3 docs) removes this dependency.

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
| G2 | Dec 20 | Baseline solver benchmark; FE unit tests; reference inverter / sense-amp runs | ◐ 3 of 4 (see status board) |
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
