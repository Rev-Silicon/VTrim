# Roadmap: 52 days (3 Dec 2026 → 24 Jan 2027)

Workstreams run in parallel. **Physics validation is the critical path.** The last six days are reserved for freeze, review and delivery. For a plain-language version, see [briefs/00](../briefs/00_project_overview.md).

## Status board (updated 2026-12-05)

### Milestone readiness
| Gate | Due | Readiness | Remaining |
|---|---|---|---|
| G0 | Dec 8 | ☐ needs people | Stage-1 abstract (H-01), submission channel and AI policy (H-02), deadline discrepancy (H-03) |
| G1 | Dec 12 | ◐ | ✅ contract frozen (v0.1.0, patched to v0.1.1 with project-lead approval) · ☐ workstream owners (H-05) |
| G2 | Dec 20 | ◐ 4 of 4 built; topology unconfirmed | ✅ solver benchmarks incl. polarization · ✅ FE unit tests · ✅ reference inverter: real ngspice 45.2, synthetic level-1 cards, F0 · ◐ StrongARM sense amp (E06): reference waveforms and offset-search validation via `vtrim run E06`, F0 fixture; topology `assumed` until H-08 is confirmed |

### Phases
| Phase | Target | State | Depends on |
|---|---|---|---|
| 1 Architecture (ADR 0003 rev. 4, ADR 0004) | Dec 4–5 | ✅ done (#7, #8) | — |
| 2 Reference snapshots, contract, FE/ES/circuit migrations | Dec 5–9 | ✅ done Dec 5 (#9–#13) | — |
| 3 Execution layer: config, environment manifest, executor, SimulatorRuntime, doctor, container, setup docs | Dec 8–10 | ✅ done Dec 5 (#15–#17); `ProcessExecutor` deferred (serial only) | Phase 2 |
| 4 E06 StrongARM sense amplifier | Dec 10–19 | ◐ built Dec 5 (#19, #20); awaiting H-08 topology confirmation | frozen contract ✅, executor ✅ |
| 5 E07 calibration → E08 paired MC → E09 reliability → E10 baselines | Dec 20 – Jan 12 | upcoming | E06, the K→ΔVth compact mapping, sourced parameters (H-10) |
| 6 Research dashboard | Jan 4–15 | upcoming | executor and manifests ✅, real artifacts |
| 7 Freeze and submit | Jan 18–24 | upcoming | all |

### Pull requests
| PR | Scope | State |
|---|---|---|
| #1–#6 | G1 foundation, polarization, K_psi, Preisach, ngspice runner, review fixes | merged |
| #7, #8 | ADR 0003 rev. 4 + ADR 0004 + status board; README | merged |
| #9 | Reference snapshots (ubuntu-26.04), per-PR `ngspice` CI job | merged |
| #10 | Contract v0.1.0 (four review rounds; project-lead approval) | merged |
| #11–#13 | FE, electrostatics (+ contract v0.1.1), circuit migrations | merged |
| #14 | Status board: Phase 2 complete | merged |
| #15 | Execution layer 1: config precedence, environment block, `vtrim doctor`, layer rules (RunManifest 0.2.0, project-lead approval) | merged |
| #16 | Optional container (pinned ubuntu 26.04, ngspice, uv), devcontainer, SETUP.md for Windows, WSL2, Linux and remote hosts | merged |
| #17 | Execution layer 2: injected `SimulatorRuntime`, executor, per-sample seeds, run directory and `vtrim run` lifecycle; layer-rule allowlist empty (`created_utc` required, project-lead approval) | merged |
| #18 | Status board: Phase 3 complete | merged |
| #19 | E06 StrongARM netlist, rail-to-rail decision readout, bisection offset search (F0, topology assumed, A-059) | merged |
| #20 | E06 wired into `vtrim run`: reference waveforms, offset metrics, registry-declared fidelity/fixture labels, typed target output | merged |
| `docs/q-cir-01` | Q-CIR-01 answer (researcher role) | local branch, not pushed |

### Experiments
All artifacts so far are **synthetic fixtures**; no experiment has produced results.

| Exp | State | Fidelity |
|---|---|---|
| E01 electrostatics | F1 solver and adapter; fixtures pass; sourced geometry and mesh study pending | F1 |
| E02 FE model | relay model behind the `FerroelectricBackend` contract; NLS accumulation, stochastic mode and depolarization deferred | F0 |
| E03 coupling | validated-K assembly with mesh-convergence evidence. Observed on the V1 fixture: not converged at subdivisions (1,2,4) or (2,4,8); converged at (4,8,16) with matrix-scale GCI ≈ 3e-3 (fixture only). K→ΔVth mapping not started | F1 |
| E04 transistor | level-1 DC sweep only | F0 |
| E05 inverter | `CircuitBackend` adapter with per-metric status; real ngspice in CI; synthetic cards | F0 |
| E06 sense amp | `vtrim run E06` produces a run directory with reference waveforms and an offset-search validation (injected input-pair ΔVth recovered with correct sign, monotone in ΔVth, within a pre-registered 30% magnitude tolerance; validates the search plumbing, not precision; CI run 47580318267). Synthetic level-1 cards, assumed topology and sizing (A-059); a fixture, not device evidence | F0 |
| E07–E10 | not started | — |

### Blockers and risks
- **G2 (Dec 20):** the E06 software is built (Dec 5). G2 now waits on **H-08**: the team or mentor must confirm the StrongARM topology (and n/p order, trim segmentation). If they choose a different topology, the netlist and its tests change; the offset search and runner stay.
- **Jan 24:** the **K_psi → ΔVth compact mapping** is unscheduled but E07 needs it. Schedule it right after G2.
- **Jan 24:** all 54 device-config values are `unresolved` (H-10). Until a mentor approves sourced values, E08 can only report assumed scenarios.
- **People-blocked:** H-01–H-03 (G0, due Dec 8), H-05 (owners), H-09 (compute platform), H-10 (sourced device configs).
- **Local tooling:** ngspice is not installed on the lead's Windows machine. Real circuit runs happen in CI, or on WSL2, Linux or the optional container as described in [SETUP.md](SETUP.md).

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
| G1 | Dec 12 | Repo scaffold, interfaces, schemas, test fixtures, parameter registry, tool check | ◐ scaffold done; contract frozen (v0.1.1); registry seeded; owners pending (H-05) |
| G2 | Dec 20 | Baseline solver benchmark; FE unit tests; reference inverter / sense-amp runs | ◐ 4 of 4 built; H-08 pending (see status board) |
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
