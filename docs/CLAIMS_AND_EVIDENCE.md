# Claims and evidence matrix

> **Status: v0.1, 5 Dec 2026.** For every claim the project might make: whether the evidence exists, on which rung of the ladder, and where. Part of the [knowledge base](KNOWLEDGE_BASE.md). Submission-level sign-off is tracked separately in `submission/claims.md`. **No VTrim scientific result exists today; every artifact is a synthetic fixture.**

**Status vocabulary:** *supportable now* (the artifact exists and the claim is limited to what it shows) · *target by Jan 24* (planned; not supportable yet) · *not supportable* (cannot be supported in this project, or is a rejected hypothesis).

**Evidence ladder** ([KNOWLEDGE_BASE.md §5](KNOWLEDGE_BASE.md)): 1 unit-tested, 2 synthetic fixture, 3 numerical verification, 4 cross-simulator agreement, 5 literature validation, 6 experimental validation. Never conflate rungs.

## Supportable now

| # | Claim (as it may be worded) | Status | Rung | Artifact or test | Fidelity | Limits |
|---|---|---|---|---|---|---|
| C1 | The F1 finite-volume solver reproduces analytic 1D parallel-plate and layered-dielectric solutions within 2%. | supportable now | 3 | `tests/physics/test_parallel_plates.py::test_parallel_plate_capacitor_within_2pct`, `::test_dielectric_interface_normal_D_continuity` | F1 | 1D-exact cases only; says nothing about CFET geometry or accuracy of physics |
| C2 | The solver handles polarization (bound charge) correctly for a closed-form metal-ferroelectric-insulator-metal stack. | supportable now | 3 | `tests/physics/test_polarization.py::test_mfim_stack_matches_closed_form`, `::test_bound_charge_is_counted_once` | F1 | Fixed bound charge, no self-consistency (R-06) |
| C3 | K extraction is mesh-convergent on the synthetic V1 fixture. | supportable now, fixture only | 3 | `tests/physics/test_coupling.py::test_K_mesh_refinement_and_two_refinement_gate`; observed: not converged at subdivisions (1,2,4) or (2,4,8), converged at (4,8,16) with matrix-scale GCI about 3e-3, fixture only ([ROADMAP.md](ROADMAP.md)) | F1 | Dimensions and permittivities are unresolved (H-10); K is not ΔVth |
| C4 | The E06 offset search recovers an injected input-pair ΔVth with correct sign, monotonically, within a pre-registered 30% magnitude tolerance on level-1 cards. | supportable now | 1–2 | `tests/unit/test_strongarm.py::test_bisection_recovers_offset`, `::test_real_injected_offset_sign_magnitude_monotone`; `tests/unit/test_e06_run.py::test_real_e06_run_directory` | F0 | Validates search plumbing, not precision; synthetic cards; assumed topology (A-059, H-08) |
| C5 | Runs are reproducible and failures are retained: per-sample seeds, atomic manifests, failed manifests on crash, byte-identical regression snapshots. | supportable now | 1 | `tests/unit/test_execution_run.py::test_sample_seed_is_stable_and_order_independent`, `::test_crash_writes_failed_manifest_and_keeps_partial_outputs`, `::test_writes_are_atomic`; `tests/regression/test_snapshots.py::test_exact_artifact_is_byte_identical` | n/a | Infrastructure claim, not a science claim |
| C6 | Missing or failed simulations are reported as statuses, never as zeros. | supportable now | 1 | `tests/unit/test_execution_run.py::test_serial_failure_is_failed_with_error_never_zeros`, `tests/unit/test_e06_run.py::test_non_ok_cases_give_none_metrics_and_failed_job` | n/a | Infrastructure claim |

## Target by Jan 24 (not supportable yet)

| # | Claim | Rung needed | Needs | Artifact | Fidelity target |
|---|---|---|---|---|---|
| T1 | Retained polarization changes the channel potential by an amount K quantifies, after screening bounds. | 3, 4 | DEVSIM reference, screening study, sourced geometry | none yet | F1, F2 |
| T2 | A defensible K to ΔVth mapping exists and agrees with DEVSIM within a stated tolerance. | 4 | mapping built; DEVSIM installed | none yet | F2 |
| T3 | Closed-loop calibration reduces simulated offset in a scenario, under a pulse budget. | 2 (scenario) | E07; mapping; A_VT scenario sweep | none yet | F0–F2, labeled |
| T4 | Paired comparison of B0/B1/B2/V1/V2/UB with confidence intervals and failures retained. | 2 | E08, E10 | none yet | lowest stage fidelity |
| T5 | Offset reduction survives read bias and modeled drift in scenarios. | 2 | E09 scenarios | none yet | F0 scenario |
| T6 | Results are sensitivity-ranked over uncertain parameters. | 2–3 | SALib or equivalent | none yet | as inputs |
| T7 | Parameters used are literature-sourced with conditions recorded. | 5 (parameters only) | H-10, research plan | none yet | F3 only if fit to external data |

## Not supportable

| # | Claim | Why |
|---|---|---|
| N1 | Experimental validation of any kind | No fabrication or measurement exists; F4 is not planned. Simulation is not validation. |
| N2 | Calibrated CFET performance (speed, power, offset in a real node) | No open CFET compact cards; level-1 cards are synthetic (R-08, R-09) |
| N3 | Retention or endurance lifetimes | Scenarios only, no fitted models (A-018, R-13) |
| N4 | Absolute Vth or leakage | F1 has no mobile carriers (A-002); F0 cards are synthetic |
| N5 | Trim as a pure Vth shift is physically correct | A-058 is a modeling limitation, not an established property |
| N6 | The exploratory figures 6.1% trim leverage, 7.3% gate-control loss, 10–50 mV target | Unreproduced hypotheses, never inputs or evidence (A-042) |
| N7 | Yield or fab-readiness claims | Out of scope per [PROJECT_SPEC.md](PROJECT_SPEC.md) |
| N8 | "First", "novel", "breakthrough", "patentable", "proves" | Banned wording; prior-art positioning is in [PRIOR_ART.md](PRIOR_ART.md) |

## Rules

1. A claim moves to *supportable now* only when its artifact exists on main, the test passes in CI, and a reviewer has read it.
2. Every reported number resolves to a run manifest with run id, config hash, fidelity and sample count ([VALIDATION.md §10](VALIDATION.md)).
3. Use the lowest fidelity of any contributing stage.
4. When evidence weakens, downgrade the claim here in the same PR.
