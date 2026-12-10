# VTrim knowledge base

> **Status: v0.1, updated 10 Dec 2026 (main at 322963b, PRs #1 to #77). Index and source of truth for agents and contributors.** It points to the detailed docs and does not replace them. When this page and a linked doc disagree, the linked doc wins; fix this page in the same PR.

**Honest summary (2026-12-10).** No validated VTrim scientific result exists. Every artifact is a fixture or an assumed-input scenario, and the results in [results/PRELIMINARY_RESULTS.md](results/PRELIMINARY_RESULTS.md) are preliminary. E01 to E10 each have a `vtrim run` target (F0 or F1 fixtures, F1 predictive-PDK card for E04, E05 and the E10 circuit table); none has a pass/fail verdict on the central claim. Production runs are not authorized ([PRODUCTION_READINESS.md](PRODUCTION_READINESS.md)). Of the 75 values in `configs/**` (counted at 322963b), 74 carry proposal inputs (62 assumed, 10 derived, 2 literature; none is measured or calibrated; the 5 extra assumed values are the SiO2 interlayer thickness of A-064, #76) and 1 remains `unresolved` (the stand-alone HZO switching time constant). The single-film DEVSIM large-signal map (M1) matches transport in the z-y cut (#56), but the lateral-wall 3D Tier P pilot for V1 is NOT MET (#68). Nothing here is experimental validation.

## 1. Motivation and hypotheses

A CFET stacks an nFET on a pFET. Nominally identical devices differ in threshold voltage (Vth), which shows up as input-referred offset in a clocked sense amplifier. VTrim asks whether a retained HZO polarization on a separate trim electrode can shift Vth after fabrication and reduce that offset. A null or negative answer is a valid outcome. Plain-language version: [briefs/00](../briefs/00_project_overview.md). Spec summary: [PROJECT_SPEC.md](PROJECT_SPEC.md).

| ID | Hypothesis (from [PROJECT_SPEC.md](PROJECT_SPEC.md)) | Experiments |
|---|---|---|
| H1 | Retained polarization gives a useful, controllable channel potential and Vth shift after screening and reduced logic-gate coverage | E01–E03 |
| H2 | The shift reduces sense-amp input-referred offset under a bounded pulse budget | E05–E08 |
| H3 | The reduction survives read bias and modeled drift with acceptable delay, leakage and routing overhead | E09–E10 |

Out of scope: fabricated CFET, production PDK, full-chip AI tuning, quantitative yield claims, patent-novelty proof.

## 2. Device concept, variants and baselines

A thin HZO layer and a separate trim electrode sit on one face of each nanosheet, next to the logic gate. A programming pulse sets the polarization. The retained polarization changes the channel potential and so the threshold. The logic gate covers three sides instead of four.

| ID | Device | Role | Config |
|---|---|---|---|
| B0 | Conventional four-sided gate, no trim | Reference | `configs/devices/B0.yaml` |
| B1 | Three-sided gate with passive wall | Isolates the cost of losing one gate face | `B1.yaml` |
| B2 | Three-sided gate with biased, non-ferroelectric trim | Volatile alternative, needs constant bias | `B2.yaml` |
| V1 | Ferroelectric wall, separate n and p trim electrodes | The VTrim proposal | `V1.yaml` |
| V2 | Ferroelectric wall, one shared electrode | Simpler wiring, less control | `V2.yaml` |
| UB | Ideal correction | Upper bound only, not physical | `UB.yaml` |

B0 vs B1 separates the geometry penalty. V1 vs B1 isolates the retained-polarization benefit. All variants are compared on identical mismatch samples. The n/p tier order and trim segmentation are unresolved (H-08).

## 3. Operating principle

1. **Program.** A pulse on the trim electrode sets HZO polarization P (F0 Preisach relay model: [physics/FERROELECTRIC.md](physics/FERROELECTRIC.md)).
2. **Couple.** Electrostatics gives a coupling matrix K from each trim electrode to the n and p channel potentials (F1 solver: [physics/ELECTROSTATICS.md](physics/ELECTROSTATICS.md)). K is a channel-potential leverage, not a threshold shift.
3. **Map.** A compact model turns the potential change into a signed ΔVth (Vth_p < 0). Today this is a labeled pure-Vth-shift surrogate (A-058). An F1-informed K to ΔVth mapping is built (#42, `unvalidated_mapping`). It is not validated: route P (#52) fails for a single film ([software/ROUTE_P.md](software/ROUTE_P.md)); a DEVSIM large-signal map (M1, #56, #60) fits single gate-stack films in the z-y cut but covers no wall variant, and the 3D wall Tier P pilot for V1 is NOT MET (#68) ([physics/COMPACT_MODEL.md](physics/COMPACT_MODEL.md)).
4. **Measure.** ngspice simulates the sense amplifier and measures offset.
5. **Verify and repeat.** A controller that sees observations only chooses the next pulse; the dashed feedback edge in [ARCHITECTURE.md](ARCHITECTURE.md).

## 4. Implementation status per module

All outputs are synthetic fixtures unless stated otherwise. Fidelity labels are defined in section 5.

| Module | State | Fidelity | Evidence in repo |
|---|---|---|---|
| `core` (contracts, provenance, manifests) | Built. Contract v0.2.0; RunManifest 0.3.0 (legacy 0.2.0 still readable) | n/a | `tests/unit/test_contract_v01.py`, `test_core.py` |
| `device` (geometry, mesh) | Region-tagged B0/B1/V1 meshes; no sourced dimensions; `materials.py` is a stub | n/a | `tests/unit/test_device_mesh.py` |
| `electrostatics` F1 finite-volume solver (`backends/f1_fv.py`, `poisson.py`) | Built. Solves Poisson with prescribed bound (polarization) and free charge sources, not self-consistent with the ferroelectric; no mobile carriers (A-002, A-048) | F1 | `tests/physics/test_parallel_plates.py`, `test_polarization.py` |
| `electrostatics/coupling*.py` (K, mesh study) | K extraction built. Mesh convergence observed on the synthetic V1 fixture only. Not mapped to ΔVth (`coupling.py:3-9`) | F1 | `tests/physics/test_coupling.py` |
| `electrostatics/kvth_mapping` (K to ΔVth, #42) | Built. dVth = -diag(alpha_g)^-1 K_psi dP for n and p; `unvalidated_mapping`; area-mean psi only; linear F1, no screening | F1-informed | `tests/physics/test_kvth_mapping.py` |
| `electrostatics/m1_table` + `tcad/devsim/m1_table.py` (M1 lookup) | Built. Pinned-hash table `data/mappings/m1_dvth_table.json` (95 points, +-2 uC/cm2 single film n/p top/bottom, +-1 both films), PCHIP reader, `out_of_range` is null. E07/E08 option `mapping=auto|k_map|m1_table`; every wall variant keeps the K-map under `auto`; `m1_table` is a labelled what-if on walls. Unvalidated for walls | F1-informed F0, DEVSIM-derived | `tests/unit/test_m1_table.py`, `docs/software/G3_SINGLE_FILM.md` |
| `electrostatics/backends/{devsim_solver,tcad_import,scipy_solver}.py` | Stubs for the adapters. DEVSIM and Gmsh stay optional extras. DEVSIM studies run as scripts in `tcad/devsim/` on fixture parameters: z–y MOSFET 13/17 (#39), follow-ups 11/15 (#51), route P: A11 single-film FAIL (6.7 mV residual vs 2.6 mV limit); all other route-P checks pass (ROUTE_P.md); G3 not met (#52). A single-film large-signal map (M1) then matched transport within 0.061 mV in the z-y cut, pre-registered, z-y gate-stack films only (#56, [G3_SINGLE_FILM.md](software/G3_SINGLE_FILM.md)). The 3D wall Poisson benchmarks W0 and W0b pass on the Kuhn mesh (#62, #64); the Tier P pilot (#68): V1 NOT MET, B2 NOT MET, B1 MET (informational) ([WALL3D_PILOT.md](../tcad/devsim/WALL3D_PILOT.md), `docs/software/wall3d_pilot_*_report.json`). Failed checks are reported. The tcad CI job uses a glibc AVX-512 workaround (#48); the Gmsh preflight rejects invalid meshes and flags obtuse triangles (#44) | F0 (fixture, classical) | `tests/unit/test_devsim_mosfet_zy_deviations.py`, `docs/software/` |
| `ferroelectric` (Preisach relay) | Built, unfitted, no real HZO parameters. Finite-switching-time code: `nls_deterministic` below (not used by E09); E09's time-dependent disturb uses `reliability/kinetics.py` on voltage-domain relays (A-062). `nls_deterministic` is implemented but non-accumulating (each pulse evaluated from age zero; `preisach.py` docstring). Accumulation, `nls_stochastic` and depolarization deferred. `landau.py` stub | F0 | `tests/physics/test_ferroelectric.py` |
| `compact` | Stubs (`extraction.py`, `threshold.py`, `transistor.py`, 5 lines each). The E04 transistor path lives in `circuit/asap7.py` | n/a | none |
| `circuit` (ngspice runner, inverter, StrongARM, `asap7.py`) | Built. Real ngspice 45.2 in CI; level-1 cards are synthetic and topology and sizing are assumed (A-059, H-08). `asap7.py` (#69, #77) runs the ASAP7 RVT FinFET cards on BSIM-CMG OSDI, with trim injected as `DELVTRAND` (A-065), a Vout seed and a non-physical-solution guard (A-067), corner TT/FF/SS for E04 and E05; FinFET not CFET, relative only, capmod caveat ([ASAP7_BSIMCMG.md](software/ASAP7_BSIMCMG.md), [ASAP7_TRIM_INJECTION.md](software/ASAP7_TRIM_INJECTION.md)). Skips without ngspice, OSDI or cards | F0 (level-1); F1 predictive-PDK card (ASAP7) | `tests/unit/test_strongarm.py`, `test_ngspice_circuit.py`, `test_circuit_trim_asap7.py` |
| `calibration` | CF-ISPP controller (single electrode); with an unknown sensitivity sign it probes positive, then negative if positive stalls, and reports saturation only when both stall (V-E07-11, #67); E07 and E08 run on an F0 fixture plant (#46) | F0 | `tests/unit/test_e07.py` |
| `reliability` (retention, scenarios, endurance, variability) | `retention.py` (explicit fractional polarization loss; elapsed time and loss are required, no defaults) and `scenarios.py` (imprint threshold shift, quasi-static read disturb) built as E09 sensitivity scenarios (A-018); `kinetics.py` holds the two HZO switching-kinetics scenario laws (Merz/KAI set A, inferred-form NLS set B, never mixed; A-062) for time-dependent read disturb. `endurance.py`, `variability.py` stay stubs | F0 | `tests/unit/test_e09.py`, `tests/unit/test_e09_kinetics.py` |
| `analysis` | `statistics.py` built (118 lines); `metrics.py` and `plotting.py` are stubs. Matplotlib is declared but unused | n/a | none |
| `experiments` | Registry and run targets `e01.py` to `e10.py` built (`baselines.py` and `overhead.py` hold E10 helpers, `sweep.py` the `--set`/`--sweep` overrides, #59); `runner.py`, `monte_carlo.py`, `sensitivity.py` are stubs | F0 / F1 per experiment | `tests/unit/test_e06_run.py`, `test_e07.py`, `test_e09.py` |
| `execution` (L3: config, executor, run directory, seeds) | Built; serial and `ProcessExecutor` (spawn, serial-identical results), reachable via `--executor process --max-workers N` (#45, #50) | n/a | `tests/unit/test_execution_run.py` |
| `apps/demo` | Streamlit placeholder (33 lines) | n/a | none |

Per-experiment state (E01–E10) is on the status board in [ROADMAP.md](ROADMAP.md). `vtrim run E06` is an F0 fixture. `vtrim run E07` is an F0 fixture on the unvalidated F1-informed K to dVth mapping: 29/30 samples converged, median abs offset 1.24 mV (#46). The route-P check (#52) has run and G3 is not met. `vtrim run E08` (#57) is an F0 fixture of the same kind (six variants, one shared mismatch draw per sample, assumed A_VT scenario; development runs only). Caveat: V1/V2 inherit the small-signal F1 K-map error, found about 13% off at +1 uC/cm2 for single-sided gate-stack films (#52). The DEVSIM large-signal M1 lookup (#56 map, #60 table) covers z-y gate-stack films only and **covers no variant geometry**: E07's trim and V1, V2, B2 are all walls, so `mapping=auto` keeps the K-map. `mapping=m1_table` is a sensitivity what-if on a wall; its leverage is about 5.5 times the K-map wall reach at the same P, so it is a magnitude what-if, not a correction (millivolt metrics are not comparable across mappings; use the offset/R metrics). Wall validation depends on the 3D wall pilot: its Tier P stage has run and V1 is NOT MET (#68); the 3D frozen-QF psi_eff gives |dVth| about 4 to 11 times the F1 K-map at the core levels, but that reference is not like-for-like and the 3D mesh check failed (W2, 14.7 mV vs 1 mV limit), so the gap is not attributed (WALL3D_PILOT.md section 5). Tier T (3D drift-diffusion) has not run and no 3D wall map exists. Reach and tolerance are built from the trim range R, so the mapping rescales the pass/fail threshold itself. `vtrim run E09` (#61) applies explicit retention, imprint, quasi-static read-disturb and drift scenarios to E08's V1 post-trim state (same paired draws), then re-trims; F0 fixture, unvalidated_mapping, scenario inputs all assumed, no defaults, no lifetime claim; time-dependent disturb is reported unavailable (H-10); temperature and endurance scenarios are not implemented. `vtrim run E10` reuses E08's paired draws and reports, per variant, the post-trim offset distribution (median, p95, fraction within E08's assumed tolerance with Wilson CIs), paired BCa differences vs B0 and vs UB, an iso-offset area factor named `iso_offset_area_factor_assumed_inputs` (ratio of the assumed mismatch sigma to the assumed trim stop tolerance, squared; not a physical area saving; do not quote; it is about (1.96 sigma_mm / tol)^2, so it is reported next to that assumption-only expectation, suppressed below 30 complete pairs, CIs sampling noise only), and programming pulses and time (pulses x an explicit `pulse_width_s` input). It gives no pass/fail verdict (H-06 thresholds open). Delay, energy and leakage come from the A-066 ASAP7 inverter table only when `inv_load_F` is supplied (#77; F1 predictive-PDK card, relative only, the E08 offset applied to the NMOS only as an assumed map), otherwise they are unavailable; programming energy and area proxy are `None` with status unavailable; E09 robustness per variant is not wired. F0 fixture, unvalidated_mapping, every input assumed. `vtrim run E02` (this section's FE rows) is an F0 fixture: every input is explicit and assumed (no defaults), loops are quasi-static static-relay sweeps, a failing property check fails the job with its metrics kept, and a run with any vacuous (not exercised) check rolls up to PARTIAL with the reason in the manifest warnings, not PASSED (a job may flag itself with `data.run_status_hint = "partial"` and `partial_reason`; `cli._run_jobs`). `vtrim run E01` (gate capacitance and field, 3-level mesh study) and `vtrim run E03` (K matrix with GCI gate) are F1 fixtures with assumed permittivities. Every `vtrim run` needs `--purpose {development|preliminary|production|validation|demo}` and `--profile NAME` (RunManifest 0.3.0, merged in #73, approved by project lead 2026-12-09 per [INTERFACES.md](INTERFACES.md)); `--purpose production` is refused without `--production-approval REF` (an unverified reference string, recorded as given). `vtrim run <E> --set key=value` / `--sweep key=start:stop:n` override the assumed inputs each experiment declares in `ExperimentSpec.sweepable` (one run per grid point; overrides recorded in `config.json`). `vtrim reproduce <run_dir>` re-runs a recorded run and compares it (exit 0 identical, 1 differs, 2 cannot reproduce; SETUP.md). Sweep points reuse the same per-sample seeds (paired across grid points by design), so differences between points come from the swept parameter.

3D wall stage 2 machinery (two-tier geometry, Tier P cross-coupling observables) exists; F0 fixture; no verdict; V2/V1-C need a pre-registered config extension. See `tcad/devsim/wall3d_two_tier.py`, A-063 in [ASSUMPTIONS.md](ASSUMPTIONS.md), PR #74.

F1 gate stack (A-064): the F1 cross-section behind E01, E03 and E07 to E10 now uses the config two-layer stack (SiO2 IL 0.35 nm assumed + HfO2, EOT 0.66 nm) instead of 2.337 nm of HfO2 (EOT 0.365 nm). K_psi[n,trim_n] rises 32% (0.721 to 0.952 V m^2/C) and alpha_g falls 0.7%; dimensionless E07/E08 results are unchanged, absolute volts scale by about 1.33. The z-y (M1, route P) and 3D wall models keep their own stacks. See [GATE_STACK_AUDIT.md](software/GATE_STACK_AUDIT.md).

**Status (wall diagnostics).** 3D wall post-hoc diagnostics (#70): exploratory; the pipeline is consistent (D1a); the gap is dominated by the observable choice and the cross-section; the observable question is pending the Tier T check; the V1 verdict is unchanged (`tcad/devsim/WALL3D_DIAGNOSTICS.md`; the 1 mV floor in the dVth(+1) agreement is the `max(1 mV, 5 %)` rule defined in `tcad/devsim/WALL3D_PILOT.md`).

## 5. Fidelity classes and the evidence ladder

**Fidelity** (enum `Fidelity` in `src/vtrim/core/results.py`). A pipeline result carries the lowest fidelity of any stage that produced it.

| Class | Meaning | Reached by VTrim? |
|---|---|---|
| F0 surrogate | Analytical or surrogate; scenario and sensitivity only | yes (relay model, level-1 circuits) |
| F1 electrostatic | Field and coupling, not transistor I-V | yes (fixture geometry) |
| F2 transport | Device characteristics within simulated assumptions (DEVSIM) | no |
| F3 calibrated | Fit to external evidence, with uncertainty | no |
| F4 experimental | Measurements of a real device | not planned |

**Evidence ladder.** These are different things. Never conflate a lower rung with a higher one. A rung does not imply the ones above it.

| # | Rung | What it shows | VTrim today |
|---|---|---|---|
| 1 | Unit-tested | Code does what its author intended | many modules |
| 2 | Synthetic fixture | Pipeline runs end to end on invented inputs | all artifacts |
| 3 | Numerical verification | Solver is correct vs analytic or manufactured solutions; grid convergence | F1 solver on 1D-exact cases; K mesh convergence on the V1 fixture only |
| 4 | Cross-simulator agreement | Independent tools agree on the same problem | none established (DEVSIM studies are fixtures; M1 shares its solver with the transport run it is compared to, #56) |
| 5 | Literature validation | Model reproduces published data within stated uncertainty | none |
| 6 | Experimental validation | Agreement with measurements of a real device | none, and out of scope |

What each claim can and cannot rest on: [CLAIMS_AND_EVIDENCE.md](CLAIMS_AND_EVIDENCE.md).

## 6. Assumptions, risks and open questions

- **Assumptions:** [ASSUMPTIONS.md](ASSUMPTIONS.md) (IDs are permanent). Highest-severity ones:
  - channel treated as a dielectric with no screening (A-003, A-048);
  - all terminals grounded at read; no floating-trim case (Q-DEV-03);
  - trim acts as a pure Vth shift (A-058);
  - level-1 synthetic ngspice cards (A-059 and the circuit rows);
  - A_VT for CFET nanosheets unknown (A-036);
  - n/p stacking order and topology unresolved (H-08).
- **Ranked risks:** [SCIENTIFIC_RISKS.md](SCIENTIFIC_RISKS.md).
- **Limitations and claim boundaries:** [LIMITATIONS.md](LIMITATIONS.md).
- **Open questions** (Q-, and H- for items that need a person): [research/OPEN_QUESTIONS.md](../research/OPEN_QUESTIONS.md).
- **Parameters:** [research/parameter_registry.csv](../research/parameter_registry.csv) has 79 data rows. The H-10 proposal inputs are wired into `configs/`: 74 of 75 config values at 322963b (62 assumed, 10 derived, 2 literature; the count was 69 of 70 before the five A-064 interlayer values, #76), including the five `sheet_pitch` values, the B2 work function and two joint HZO switching-kinetics scenario sets (6 new entries); 1 stays unresolved, the stand-alone `hzo.switching_time_constant`, which is superseded by the two sets (H-10). Task breakdown: PARAMETER_RESEARCH_PLAN (added in the roadmap PR).

### Experiment dependencies

| Exp | Needs | Blocked by |
|---|---|---|
| E01 electrostatics | sourced geometry and permittivities | H-10, Q-DEV-02, Q-FE-02 |
| E02 FE model | sourced HZO parameters | H-10, Q-FE-05 |
| E03 coupling | E01, E02, K to ΔVth mapping | mapping unvalidated; single-film route P fails (#52); wall 3D Tier P pilot NOT MET for V1 (#68) |
| E04–E05 transistor, inverter | model cards | Q-CIR-02; Q-CIR-03 answered (#69): ASAP7 v107 cards run on BSIM-CMG 111 OSDI with caveats, FinFET not CFET ([ASAP7_BSIMCMG](software/ASAP7_BSIMCMG.md)); wired into E04, E05 and E10 in #77 (relative only); level-1 synthetic cards remain the F0 option |
| E06 sense amp | topology | H-08 |
| E07 calibration | E03 mapping, E06 | built on an F0 plant (#46, #67); H-08, H-10 for anything beyond a fixture |
| E08 paired Monte Carlo | E07, A_VT scenario | A-036, Q-DEV-01 |
| E09 reliability | retention scenarios | Q-FE-07; built (#61, #66) as F0 scenarios |
| E10 baselines | E08, E09 | H-06 (thresholds); built (#65, #77), no verdict |

## 7. Software architecture and stack

- Packages, data flow, import rules: [ARCHITECTURE.md](ARCHITECTURE.md). Contracts: [INTERFACES.md](INTERFACES.md).
- **ADR 0004 layers:** L0 contracts (`core`); L1 scientific models (pure computation); L2 simulation adapters (ngspice, DEVSIM, TCAD, via an injected `SimulatorRuntime`); L3 execution infrastructure (config, executors, run directories, manifests, CLI).
- Tools and their priority and status: [SOFTWARE_STACK.md](SOFTWARE_STACK.md).

### Three-layer software stack (master plan)

| Layer | Purpose |
|---|---|
| A Scientific engines | Solve physics and circuits: electrostatics, ferroelectric state, transport, compact models, ngspice |
| B Analysis and reproducibility | Optimization, sensitivity, statistics, validation, configuration, provenance |
| C Visualization and presentation | Figures, interactive dashboard, diagrams, animation |

### Integration pipeline

*Not all connections exist.* Dashed edges are not built today.

```mermaid
flowchart TD
  CFG["configs, registry<br/>(74 wired config inputs, 1 unresolved)"] --> MESH["mesh<br/>(built; Gmsh optional)"]
  MESH --> F1["F1 finite-volume solver<br/>(built)"]
  MESH --> DS["DEVSIM reference MOSFET, M1 table<br/>(built, optional extra, fixture)"]
  F1 --> K["coupling matrix K<br/>(built, fixture)"]
  DS --> MAP["K to dVth mapping<br/>(built, unvalidated; walls unvalidated)"]
  K --> MAP
  FE["Preisach FE state<br/>(F0, unfitted)"] --> K
  MAP -.-> CM["BSIM-CMG (ASAP7 cards, DELVTRAND)<br/>(E04, E05, E10 only; relative)"]
  CM -.-> NG["ngspice sense amp<br/>(built, level-1 synthetic)"]
  NG --> E06["E06 offset search<br/>(F0 fixture)"]
  E06 --> CAL["E07 calibration to E10 baselines<br/>(built, F0 fixtures)"]
  CAL -.-> SA["SALib sensitivity<br/>(absent; E07-E10 take --set/--sweep)"]
  CAL -.-> VIZ["figures, dashboard<br/>(placeholder)"]
```

## 8. Development priorities and principles

Priorities, in order: **physical accuracy, scientific validity, numerical verification, reproducibility, circuit demo, visualization.** When they conflict, the earlier one wins.

- **No dependency on commercial tools or on faculty.** The default path is open-source and CPU-only. Mentor input is welcome and tracked as H- items, but no result may be recorded as mentor-approved without an actual approval.
- **A tool enters the critical path only for a scientific capability the existing stack lacks** ([SOFTWARE_STACK.md](SOFTWARE_STACK.md)).
- **A credible negative or conditional result beats an unsupported positive one.**
- Missing or failed results are `null` with a status. Fixtures are labeled. Exploratory numbers (6.1% trim leverage, 7.3% gate-control loss, 10–50 mV target) are unreproduced hypotheses (A-042).

### Experiment goals

| Exp | Goal | State |
|---|---|---|
| E01 | Electrostatic field and capacitance on CFET cross-sections, with mesh study | F1 solver and fixtures; sourced geometry pending |
| E02 | Ferroelectric state from pulse history | built (`vtrim run E02`; F0 fixture on the assumed HZO Ec+, Ec-, Ps, thickness; explicit-input major and minor loops with remanent P, coercive points and loop area; property checks as pass/fail metrics, each PASS only if its nontrivial condition holds (partial states, interior reversals, at least 20 relays), otherwise `vacuous`; switched fraction vs pulse width under each kinetics set, reported separately (A Merz/KAI; B inferred form, no distribution width), extrapolation flagged; uniform field V / t_FE, no depolarization; not experiment evidence) |
| E03 | Coupling matrix K and its mapping to ΔVth | K on fixture; mapping built, unvalidated (#42); G3 not met (#52) |
| E04 | Transistor characteristics with trim shift | `vtrim run E04 --purpose development --profile NAME`: ASAP7 RVT card on BSIM-CMG OSDI, trim via `DELVTRAND` (A-065, Q-CIR-01 answered), Vth/Ion/Ioff vs signed shift with per-metric status, input `corner` TT/FF/SS (default TT); level-1 path kept as option `card=level1` (F0). F1 predictive-PDK card, relative only (manifest `model_fidelity` stays at the lowest rung: the ladder has no compact-card level); skips without ngspice/OSDI/cards |
| E05 | Inverter reference circuit | `vtrim run E05 --purpose development --profile NAME`: ASAP7 inverter with per-device signed Vth offsets (n, p, both), switching point and delay at an assumed load, per-metric status, input `corner` TT/FF/SS (default TT); the former n-only -50 mV non-convergence was a numerical artefact and is fixed (A-067); delays carry the capmod caveat. F1 predictive-PDK card, relative only. The `CircuitBackend` adapter with level-1 cards is unchanged (F0) |
| E06 | StrongARM offset measurement | F0 fixture |
| E07 | Closed-loop calibration under a pulse budget | built, F0 fixture plant (#46) |
| E08 | Paired Monte Carlo across variants | built (#57; F0 fixture, unvalidated_mapping, development runs only) |
| E09 | Retention, drift and read-disturb scenarios | built (F0 fixture, unvalidated_mapping, scenario inputs assumed; development runs only; time-dependent read disturb under both HZO kinetics sets as scenarios (A-062, requires `read_pulse_s`, `n_reads`, `kinetics_set`, else unavailable); temperature and endurance not available; write path stays quasi-static, kinetic write pulses are a follow-up) |
| E10 | Baseline comparison (B0/B1/B2/V1/V2/UB) and overhead | built (F0 fixture, unvalidated_mapping, no verdict; delay/energy/leakage from the A-066 ASAP7 inverter table only when `inv_load_F` is supplied, F1 predictive-PDK card, relative only, else unavailable; development runs only) |

Definitions of each experiment's acceptance gates: [VALIDATION.md §5](VALIDATION.md), design: [METHODOLOGY.md](METHODOLOGY.md).

### Validation framework

Code verification (analytic and manufactured solutions), solution verification (Grid Convergence Index), tiered tests with markers, regression snapshots, paired statistics with bootstrapped confidence intervals, and the claim to evidence to manifest rule. Details: [VALIDATION.md](VALIDATION.md) (§3 MMS, §4 GCI, §5 gate catalogue, §9 statistics, §10 traceability).

### Scope-reduction policy

Under schedule pressure, cut in the order given in [ROADMAP.md](ROADMAP.md) (deferral order). **Never cut:**

1. parameter provenance;
2. the DEVSIM reference transistor;
3. numerical convergence;
4. screening investigations;
5. a defensible coupling-to-threshold mapping;
6. honest circuit-model limitations;
7. the baseline comparisons needed for the central claim;
8. reproducibility and scientific transparency.

If an item on this list cannot be done, the corresponding claim is dropped or downgraded in [CLAIMS_AND_EVIDENCE.md](CLAIMS_AND_EVIDENCE.md). The item is not silently skipped.

## 9. Setup, references, diagrams and figures

- Production readiness report (Phase 4): [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md). Production runs are not authorized.
- Setup (Windows, WSL2, Linux, container): [SETUP.md](SETUP.md). Check command: `uv run --locked python scripts/check.py`.
- References: [REFERENCES.md](REFERENCES.md), [research/references.bib](../research/references.bib). Prior art: [PRIOR_ART.md](PRIOR_ART.md). Industry: [INDUSTRY_RELEVANCE.md](INDUSTRY_RELEVANCE.md). Process: [PROCESS_INTEGRATION.md](PROCESS_INTEGRATION.md).
- Mermaid diagrams live inline in [ARCHITECTURE.md](ARCHITECTURE.md), [ROADMAP.md](ROADMAP.md) and this page.
- **Figures** are owned by another workstream. The registry is `docs/figures/FIGURES.md`. Paths below are **planned** until the files exist; check the registry before linking to them from other docs.

| Figure | Planned path | State |
|---|---|---|
| Device hero | `docs/figures/device/vtrim_cfet_hero.svg` | planned |
| Conventional CFET cross-section | `docs/figures/device/conventional_cfet_xsec.svg` | planned |
| VTrim CFET cross-section | `docs/figures/device/vtrim_cfet_xsec.svg` | planned |
| CFET comparison | `docs/figures/device/cfet_comparison.svg` | planned |
| Exploded view | `docs/figures/device/vtrim_exploded.svg` | planned |
| Polarization to channel coupling | `docs/figures/methodology/polarization_channel_coupling.svg` | planned |
| Vth correction mechanism | `docs/figures/methodology/vth_correction_mechanism.svg` | planned |
| StrongARM baseline vs VTrim | `docs/figures/methodology/strongarm_baseline_vs_vtrim.svg` | planned |
| Software integration | `docs/figures/architecture/software_integration.svg` | planned |
| Registry | `docs/figures/FIGURES.md` | planned |

Any figure that shows a result must carry the run id, config hash, fidelity level and sample count. Schematics must be labeled as illustrations.

## 10. Decision records

| ADR | Topic | Status (as written in the file) |
|---|---|---|
| [0001](decisions/0001-monorepo-scaffold.md) | Python monorepo, typed contracts, open-source default path | proposed (adopt at G1) |
| [0002](decisions/0002-interface-v0.1-freeze.md) | Pre-freeze corrections to interfaces v0.1 | proposed; amended by 0003 |
| [0003](decisions/0003-interface-v0.1-signoff.md) | Sign-off of interfaces v0.1 (adapter architecture) | accepted by project lead, 2026-12-04 |
| [0004](decisions/0004-execution-environment.md) | Execution environment and layers L0–L3 | proposed, rev. 2; direction approved by project lead 2026-12-04 |
| [0005](decisions/0005-contract-v0.2-proposal.md) | Contract v0.2 proposal | see file for status |
| [0006](decisions/0006-transport-dimensionality.md) | Transport dimensionality (transverse vs longitudinal); follow-ups (a)–(d) added in #51 | see file for status |

## 11. Human approval gates

- **Contract changes** (`src/vtrim/core/interfaces.py`, `schemas/`) need project-lead approval and a migration note in [INTERFACES.md](INTERFACES.md). Other PRs merge after independent review and green CI.
- **Mentor items** need a person: H-01 to H-10 in [OPEN_QUESTIONS.md](../research/OPEN_QUESTIONS.md). Mentor approval of a parameter, threshold or topology is recorded only after it is actually given. Draft questions: `docs/competition/MENTOR_QUESTIONS.md` (roadmap PR).
- Human reviewers verify equations, provenance and reproducibility. No agent-only approval ([AGENTS.md](../AGENTS.md)).

## 12. Competition milestones

| Gate | Date | Exit criteria (abridged) | Status |
|---|---|---|---|
| G0 | Dec 8 | Participation, abstract, team, mentor and AI/IP policy clarified | open (H-01, H-02, H-03) |
| G1 | Dec 12 | Scaffold, interfaces, schemas, fixtures, registry, tool check | contract frozen; owners pending (H-05) |
| G2 | Dec 20 | Solver benchmark, FE unit tests, reference inverter and sense amp | built; waits on H-08 |
| G3 | Jan 3 | Coupling sensitivity, compact mapping, pulse controller | **not met**: the F1 K-map is unvalidated and fails single-film route P (#52); the DEVSIM M1 single-film map passes in the z-y cut only (#56, #60); the 3D wall Tier P pilot is NOT MET for V1 (#68); Tier T not run, no 3D wall map; controller integrated as E07 (#46, #67) |
| G4 | Jan 13 | Paired Monte Carlo, failure accounting, retention scenarios, baselines | **not met**: E08, E09 and E10 are built (#57, #61, #66, #65, #77) as F0 fixtures on an unvalidated mapping, development runs only, no verdict (H-06 open); not final evidence |
| G5 | Jan 18 | Demo on verified artifacts, claims mapped to evidence, mentor review | not started |
| G6 | Jan 21–24 | Freeze, clean-checkout rerun, pitch, slides, submit | not started |

Full criteria: [ROADMAP.md](ROADMAP.md). Submission is due 24 Jan 2027. The Stage 1 deadline discrepancy is open (H-03).

## 13. Current blockers

| Blocker | Effect | Id |
|---|---|---|
| Stage-1 abstract not recovered | May override spec terminology and scope | H-01 |
| Submission channel and AI policy unknown | Disclosure text cannot be final | H-02 |
| Deadline discrepancy | Planning date uncertain | H-03 |
| Workstream owners unnamed | CODEOWNERS empty | H-05 |
| Topology, tier order, trim segmentation | G2 and E06 final form | H-08 |
| Compute platform | Where long runs happen | H-09 |
| 1 of 75 config values unresolved (74 wired: 62 assumed, 10 derived, 2 literature; the open one is the stand-alone HZO switching tau) | E01–E03, E08 stay scenario-only | H-10 |
| DEVSIM reference is a fixture with failed checks; route P fails for a single film; the 3D wall Tier P pilot for V1 is NOT MET; Tier T (3D drift-diffusion) check not merged, no result; 3D wall map pending Tier T | K to ΔVth mapping stays unvalidated on walls; G3 not met | #39, #51, #52, #56, #68 |
| HZO switching time constant: stand-alone value unresolved; two joint kinetics scenario sets are wired (#63, A-062); `sheet_pitch` values wired as assumed (#63) | E08, E09 stay scenario-only | H-10 |
| E08–E10 are fixture-only and give no verdict (H-06 thresholds open) | Monte Carlo, reliability and baseline outputs are scenario results, not evidence for the central claim | [ROADMAP.md](ROADMAP.md) |

## 14. Rule for contributors

Before implementing, read this page, the relevant ADRs, [ASSUMPTIONS.md](ASSUMPTIONS.md) and [VALIDATION.md](VALIDATION.md). Any significant implementation change updates the matching docs in the same PR, including section 4 here when module status changes ([AGENTS.md](../AGENTS.md)).
