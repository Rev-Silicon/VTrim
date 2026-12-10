# Roadmap: 52 days (3 Dec 2026 → 24 Jan 2027)

Workstreams run in parallel. **Physics validation is the critical path.** The last six days are reserved for freeze, review and delivery. For a plain-language version, see [briefs/00](../briefs/00_project_overview.md).

## Status board (updated 2026-12-10, main at 322963b)

**Status facts (2026-12-10).** No validated VTrim scientific result exists; every artifact is a fixture or an assumed-input scenario, and the results in [results/PRELIMINARY_RESULTS.md](results/PRELIMINARY_RESULTS.md) are preliminary. The F1 solver is verified on 1D-exact cases. K_psi is mesh-convergent on a synthetic fixture. An F1-informed K to ΔVth mapping exists (#42) but is `unvalidated_mapping`. DEVSIM and Gmsh remain optional extras; DEVSIM reference studies (#39, #51, #52) ran on fixture parameters. Route P did not pass G3 (single-film mapping fails, #52). The DEVSIM large-signal single-film map M1 matches transport in the z-y cut (#56), but the lateral-wall 3D Tier P pilot for V1 is NOT MET (#68); the Tier T 3D drift-diffusion check is not merged and has no result, and a 3D wall map is pending it. E01 to E10 all have `vtrim run` targets (fixtures, no verdict). Production runs are not authorized: see [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md). See [KNOWLEDGE_BASE.md](KNOWLEDGE_BASE.md), [SCIENTIFIC_RISKS.md](SCIENTIFIC_RISKS.md) and [CLAIMS_AND_EVIDENCE.md](CLAIMS_AND_EVIDENCE.md).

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
| 3 Execution layer: config, environment manifest, executor, SimulatorRuntime, doctor, container, setup docs | Dec 8–10 | ✅ done Dec 5 (#15–#17); `ProcessExecutor` added later (parallel, serial-identical) | Phase 2 |
| 4 E06 StrongARM sense amplifier | Dec 10–19 | ◐ built Dec 5 (#19, #20); awaiting H-08 topology confirmation | frozen contract ✅, executor ✅ |
| 5 E07 calibration → E08 paired MC → E09 reliability → E10 baselines | Dec 20 – Jan 12 | ◐ E07 built (#46, F0 fixture plant, unvalidated mapping; #67 probes both polarities); E08 built (#57); E09 built (#61; F0 fixture, scenario inputs assumed; time-dependent read disturb under both HZO kinetics sets added, A-062); E10 built (#65; F0 fixture, no verdict; delay, energy and leakage from the ASAP7 inverter table when a load is given, #77) | E06 ✅, K→ΔVth mapping (interim, unvalidated), sourced parameters (H-10) |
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
| #39 | z–y DEVSIM double-gate MOSFET reference (ADR 0006 step 1): 13/17 pre-registered checks pass, 4 fail, reported | merged |
| #40 | DEVSIM polarized-stack verification (fixed polarization across both film faces) | merged |
| #41 | Configs wired from lead-approved H-10 inputs (54 values) | merged |
| #42 | F1-informed K→ΔVth mapping, `unvalidated_mapping` | merged |
| #47 | OPEN_QUESTIONS: H-10 adoption status recorded | merged |
| #43, #44 | OSDI build scratch cleanup and native header check; Gmsh obtuse-angle preflight (rejects invalid or unsupported meshes) | merged |
| #45, #50 | `ProcessExecutor` (parallel, serial-identical results); `--executor process` made reachable from the CLI | merged |
| #46 | E07 closed-loop calibration on an F0 fixture plant and the unvalidated mapping; 29/30 converged, median abs offset 1.24 mV; post-hoc deviations documented in METHODOLOGY.md | merged |
| #48 | CI workaround for a spurious DEVSIM FPE on AVX-512 runners | merged |
| #49, #53 | HZO Ec+, Ec−, Ps evidence, then wired into configs as `assumed`; 57 of 64 values wired, 7 unresolved | merged |
| params/wire-tau-pitch-wf | Lead-approved 2026-12-07: `sheet_pitch` x5, B2 work function and two tau scenario sets wired; 69 of 70 values wired at the time, 1 unresolved (stand-alone tau) | merged as #63 |
| #51 | Pre-registered follow-ups (a)–(d) to #39: 11/15 pass, 4 fail, reported | merged |
| #52 | Route P (fixed-polarization HZO film in the z–y MOSFET): A11 single-film FAIL (6.7 mV residual vs 2.6 mV limit); all other route-P checks pass (ROUTE_P.md); **G3 not met** | merged |
| #54 | Status refresh (2026-12-07) and production-readiness report | merged |
| #55 | Research: sheet pitch and B2 trim work function evidence | merged |
| #56 | G3 single-film: DEVSIM large-signal constant-psi_eff map (M1) matches transport within 0.061 mV, z-y gate-stack films only; K-map stays unvalidated | merged |
| #57 | E08 paired Monte Carlo (F0 fixture) | merged |
| #58 | Preliminary results E06 and E07 (preliminary, not final) | merged |
| #59 | `--set`/`--sweep` inputs; E01 and E03 run targets (Tier 1) | merged |
| #60 | M1 lookup table (95 points) and the E07/E08 `mapping` option | merged |
| #61 | E09 reliability scenarios (F0 fixture) | merged |
| #62, #64 | 3D wall pilot plan and Poisson feasibility probe; W0 fix (Kuhn mesh); W0 and W0b benchmarks pass | merged |
| #63 | HZO switching-kinetics scenario sets, `sheet_pitch` and B2 work function wired (69 of 70 values wired at the time) | merged |
| #65 | E10 baseline comparison and overhead (F0 fixture, no verdict) | merged |
| #66 | E09 time-dependent read disturb under both HZO kinetics sets | merged |
| #67 | CF-ISPP probes both polarities before declaring saturation | merged |
| #68 | 3D wall pilot, Tier P: V1 NOT MET, B2 NOT MET, B1 MET (informational) | merged |
| #69 | Q-CIR-03: ASAP7 cards on BSIM-CMG OSDI (evidence) | merged |
| #70 | 3D diagnostics | merged to the wrong base, ported to main in #79 |
| #79 | Port of the #70 3D wall diagnostics to main (exploratory; V1 verdict unchanged) | merged |
| #71 | E02 ferroelectric model run target (F0 fixture) | merged |
| #72 | `vtrim reproduce` (Tier 1) | merged |
| #73 | `run_purpose` and `profile` manifest fields, RunManifest 0.3.0 (approved by project lead 2026-12-09, INTERFACES.md migration log) | merged |
| #74 | 3D wall stage 2: two-tier geometry and Tier P machinery (no verdicts) | merged |
| #75 | A run with self-flagged partial jobs rolls up to PARTIAL; E02 flags vacuous checks | merged |
| #76 | F1 two-layer gate stack from config, EOT 0.66 nm; V1 and B2 dVth/dP changes from -7.37 to -9.80 mV per uC/cm^2 (before to after, GATE_STACK_AUDIT.md); the 3D models stay single-layer (A-064, GATE_STACK_AUDIT.md) | merged |
| #77 | ASAP7 trim via `DELVTRAND`; E04 and E05 upgrade; E10 delay, energy and leakage (A-065, A-066) | merged |
| Tier T | 3D drift-diffusion constant-current Vth check for V1 | open, not merged, no result |
| 3D wall map | Wall-film map from 3D transport | pending Tier T |

### Experiments
All artifacts so far are **synthetic fixtures or assumed-input scenarios**; no experiment has produced a validated result. Every experiment E01 to E10 has a `vtrim run` target.

| Exp | State | Fidelity |
|---|---|---|
| E01 electrostatics | F1 solver and adapter; fixtures pass; sourced geometry and mesh study pending | F1 |
| E02 FE model | relay model behind the `FerroelectricBackend` contract; `vtrim run E02` (F0 fixture, assumed HZO values, explicit inputs): major and minor loops (remanent P, coercive points, loop area), property checks (zero field, bounded, history, wiping-out, congruency, monotone, serialization; finite switching time and relay/law agreement under set A), switched fraction vs pulse width per kinetics set (A and B never mixed, extrapolation flagged). NLS accumulation, stochastic mode, depolarization and electrostatics-coupled field deferred | F0 |
| E03 coupling | validated-K assembly with mesh-convergence evidence. Observed on the V1 fixture: not converged at subdivisions (1,2,4) or (2,4,8); converged at (4,8,16) with matrix-scale GCI ≈ 3e-3 (fixture only). An F1-informed K→ΔVth mapping exists (#42), `unvalidated_mapping`; route P (#52) passed for both films together and failed for a single film (A11 single-film FAIL, 6.7 mV vs 2.6 mV limit; about 13 % of the mapped value at +1 µC/cm², derived from the gated numbers -59.29 vs -52.62 mV; the nonlinearity cause is a hypothesis from a post-hoc diagnostic, ROUTE_P.md). After #52, the DEVSIM large-signal map M1 matched transport within 0.061 mV for single gate-stack films in the z-y cut (#56; shares the solver; no wall coverage). The 3D wall Tier P pilot for V1 is NOT MET (#68: 3D dVth -77.60 mV vs E07 map -7.37 mV (pre-#76 gate stack) at +1 uC/cm^2, with the mesh check W2 failing at 14.7 mV; the reference is not like-for-like, WALL3D_PILOT.md). Tier T is not merged and has no result | F1 |
| E04 transistor | `vtrim run E04 --purpose development --profile NAME`: ASAP7 card, trim via `DELVTRAND` (A-065), Vth/Ion/Ioff vs signed shift with per-metric status; level-1 option kept | F1 predictive-PDK card, relative only (level-1: F0) |
| E05 inverter | `CircuitBackend` adapter (level-1, F0) plus `vtrim run E05 --purpose development --profile NAME`: ASAP7 inverter, per-device Vth offsets, switching point and delay (capmod caveat) | F1 predictive-PDK card, relative only (adapter: F0) |
| E06 sense amp | `vtrim run E06` produces a run directory with reference waveforms and an offset-search validation (injected input-pair ΔVth recovered with correct sign, monotone in ΔVth, within a pre-registered 30% magnitude tolerance; validates the search plumbing, not precision; CI run 47580318267). Synthetic level-1 cards, assumed topology and sizing (A-059); a fixture, not device evidence | F0 |
| E07 calibration | `vtrim run E07` (#46): CF-ISPP controller on an F0 fixture plant with the unvalidated mapping. 30 samples, seed 42: 29/30 converged, median abs offset 1.24 mV, p95 3.56 mV; sample 6 `verify_failed`, listed as a failed case. Sensitivity sweep, not a device prediction. Re-run after any mapping change | F0 |
| E08 paired Monte Carlo | `vtrim run E08` (#57): six variants on one shared mismatch draw; F0 fixture, unvalidated_mapping, development runs only (production not authorized). Caveat: V1/V2 inherit the small-signal F1 K-map error. Route P (#52) found it about 13% off at +1 uC/cm2 for single-sided films, and the DEVSIM large-signal M1 lookup (#56, #60) covers z-y gate-stack films only, so `mapping=auto` keeps the K-map for every wall variant (`m1_table` is a labelled what-if on walls). Reach and tolerance are built from k_n, so the error rescales the pass/fail threshold itself. | F0 |
| E09 reliability | `vtrim run E09` (#61): explicit retention loss, imprint shift, quasi-static read disturb and additive drift applied to E08's V1 post-trim state (paired draws), then a re-trim; F0 fixture, unvalidated_mapping, every scenario value assumed, no lifetime claim. Time-dependent read disturb under both HZO kinetics sets as scenarios (A-062; unavailable without its inputs); temperature, endurance and kinetic write pulses (follow-up) not implemented | F0 |
| E10 baselines | `vtrim run E10`: E08's paired draws; per-variant post-trim distribution, paired BCa differences vs B0 and UB, iso-offset area factor (assumed Pelgrom form, A-061; ratio of the assumed mismatch sigma to the assumed trim stop tolerance, squared; not a physical area saving; do not quote; suppressed below n = 30), programming pulses/time (explicit `pulse_width_s`). F0 fixture, unvalidated_mapping, no pass/fail verdict (H-06 open). E09 per variant not wired. Development runs only | F0 fixture; F1 predictive-PDK card for the circuit table. Delay, energy and leakage from the A-066 ASAP7 inverter table when `inv_load_F` is given (F1 predictive-PDK card, relative only, capmod caveat; 12-sample smoke in [ASAP7_TRIM_INJECTION.md](software/ASAP7_TRIM_INJECTION.md)); else unavailable. |

### Blockers and risks
- **G2 (Dec 20):** the E06 software is built (Dec 5). G2 now waits on **H-08**: the team or mentor must confirm the StrongARM topology (and n/p order, trim segmentation). If they choose a different topology, the netlist and its tests change; the offset search and runner stay.
- **G3 (Jan 3):** the K→ΔVth mapping is built (#42) but unvalidated. Route P (#52) did not meet G3: the single-film case is nonlinear in dP and fails its frozen tolerance. M1 (#56) fits the single-film case in the z-y cut but not walls. The 3D wall Tier P pilot ran (#68): V1 NOT MET, B2 NOT MET, B1 MET (informational). Open: the Tier T 3D drift-diffusion check (not merged, no result) and the 3D wall map that depends on it. A passing wall check or a documented failure is still needed.
- **DEVSIM reference:** #39 and #51 leave failed checks (conservation residual, Id–Vd, max-gm) that are reported, not closed.
- **Jan 24:** of the 75 config values (counted at 322963b), 74 are wired (62 assumed, 10 derived, 2 literature; #41, #49, #53, #63; five of the assumed values are the A-064 interlayer thickness, #76) and 1 remains `unresolved` (the stand-alone HZO switching time constant, superseded by two scenario sets) (H-10). Mentor review of these values is still pending; E08 reports assumed scenarios.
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
| G3 | Jan 3 | Coupling sensitivity results; compact mapping (calibrated vs surrogate labels); pulse controller integrated | ◐ **not met**: F1 K-map built but unvalidated; route P single-film check fails (#52); the M1 large-signal map passes single-film in the z-y cut only (#56); 3D wall Tier P pilot NOT MET for V1 (#68); Tier T not merged, no 3D wall map; controller integrated as E07 on an F0 plant (#46, #67). Wall post-hoc diagnostics (#70, ported in #79): exploratory; pipeline consistent (D1a), gap dominated by observable and cross-section, observable pending Tier T, V1 verdict unchanged. |
| G4 | Jan 13 | Paired Monte Carlo, failure accounting, retention scenarios, B0/B1/B2 comparison | ☐ **not met**: E08 (#57), E09 (#61, #66) and E10 (#65, #77) are built as F0 fixtures on an unvalidated mapping, development runs only, no verdict (H-06 open); not final evidence |
| G5 | Jan 18 | Demo consumes verified artifacts; claims and figures mapped to evidence; mentor review | ☐ |
| G6 | Jan 21–24 | Freeze release, clean-checkout rerun, record pitch, PDF slides, submit, verify receipt | ☐ |

Early E01 progress: the F1 parallel-plate and two-layer dielectric fixtures pass. Region-tagged
B0, B1 and V1 meshes and a zero-polarization V1 field fixture are runnable. The full E01 gate
still needs sourced dimensions and permittivities, followed by a mesh and dimension study.
See [setup and workflow](SETUP.md) for the fixture command and environment setup.

The former "Suggested first issues (G1 → G2)" table was superseded by the status board above; it is in git history at f6d0e98.

## Forward plan (planning targets, not commitments)

> Dates are targets from the 5 Dec 2026 audit. Windows overlap on purpose. Slippage is expected, and any slip is resolved with the deferral order and never-cut list below, not by skipping evidence. Items that need people (H-01 to H-10) can move any window.

| Window | Focus | Content | Exit evidence | Gate |
|---|---|---|---|---|
| Dec 6–10 | Knowledge base and figures | KNOWLEDGE_BASE, SOFTWARE_STACK, SCIENTIFIC_RISKS, CLAIMS_AND_EVIDENCE; schematic figures and registry; ADRs 0005 and 0006 | Docs merged; figures labeled as illustrations | G0 (Dec 8) needs H-01..H-03 |
| Dec 8–17 | DEVSIM reference MOSFET | Install DEVSIM (check Q-CIR-06 wheels first), reference nanosheet-style MOSFET, Gmsh meshes if usable, mesh and convergence checks | A converged DEVSIM I-V on a stated geometry, or a recorded "unavailable" with the reason | G1 (Dec 12) |
| Dec 10–20 | Screening and read-condition studies, plus G2 | Screening bounds (insulating vs conductor vs carrier sheet), grounded, biased and floating trim read cases (Q-DEV-03), H-08 resolution, StrongARM confirmation | Study results with fidelity labels; G2 evidence set | G2 (Dec 20) |
| Dec 18–Jan 2 | Nanosheet/CFET and K to ΔVth mapping vs DEVSIM | CFET geometry from sourced dimensions (Q-DEV-02), K to ΔVth mapping, agreement or disagreement with DEVSIM, retained as reported | Mapping with a stated tolerance, or a documented failure | G3 (Jan 3) |
| Dec 20–Jan 6 | BSIM-CMG, OpenVAF, OSDI and HZO fitting | Confirm OSDI route and licenses (Q-CIR-01..04); fit the Preisach model to one coherent HZO source (Q-FE-05) | Fit with uncertainty and conditions, or a scenario-only label | G3 |
| Jan 3–12 | E07–E10 plus SALib sensitivity | Calibration controller, paired Monte Carlo with failures retained, reliability scenarios, baselines B0/B1/B2/V1/V2/UB, global sensitivity | Manifests with run id, config hash, fidelity, sample count | G4 (Jan 13) |
| Jan 12–17 | Dashboard and figures | Dashboard reading saved artifacts only; result figures with full captions; claims mapped to evidence | Every figure and number resolves to a manifest | G5 (Jan 18) |
| Jan 18–22 | Freeze | Freeze code and configs, clean-checkout rerun, reviewer claims check, slides, pitch recording | Release tag, rerun receipt, signed claims ledger | G6 start |
| Jan 22–24 | Submit buffer | Submit, verify receipt; no new features | Receipt | G6 (Jan 24) |

### Deferral order

If time runs short, defer in this order (first item first):

1. Blender renders
2. Advanced dashboard features
3. ParaView automation
4. FEniCSx
5. FerroX beyond the feasibility check
6. Detailed reliability modeling
7. Quantum effects beyond a sensitivity study
8. BSIM-CMG
9. Full 3D

### Never cut

Cutting any of these removes the claim that depends on it. Do not skip silently.

1. Parameter provenance
2. The DEVSIM reference transistor
3. Numerical convergence
4. Screening investigations
5. A defensible coupling-to-threshold mapping
6. Honest circuit-model limitations
7. The baseline comparisons needed for the central claim
8. Reproducibility and scientific transparency

A credible negative or conditional result beats an unsupported positive one.

## Critical fallbacks
- **Transport/TCAD not working by the ADR 0006 go/no-go (2026-12-27):** take the labelled F0 reduced-order fallback in [ADR 0006](decisions/0006-transport-dimensionality.md); ship validated electrostatics plus a separately labelled compact sensitivity sweep.
- **Independent trimming ill-conditioned:** investigate shared-wall or single-branch compensation rather than forcing perfect correction.
- **Circuit runs slow:** smaller paired samples, with confidence intervals and runtime reported.
- Under no circumstances are fabricated fill-in results acceptable.
