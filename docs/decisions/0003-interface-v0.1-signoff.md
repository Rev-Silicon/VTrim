# ADR 0003: Sign-off of interfaces v0.1: accept ADR 0002 with amendments

- **Status:** accepted (project lead, 2026-12-04): rev. 3 adapter architecture approved; rev. 4 amends §3 (snapshots and reproducibility) per [ADR 0004](0004-execution-environment.md)
- **Date:** 2026-12-04 (rev. 4; rev. 3 passed two independent reviews)
- **Decision owner:** interim integration owner (to be named; see `research/OPEN_QUESTIONS.md` H-05)
- **Amends:** [ADR 0002](0002-interface-v0.1-freeze.md)

## Context

ADR 0002 proposed pre-freeze corrections to `src/vtrim/core/interfaces.py`. Four implementations have since merged against the draft contract:
- polarization in the F1 solver (PR #2),
- F1 coupling extraction (PR #3),
- the Preisach FE model (PR #4),
- the ngspice runner (PR #5).

Their gaps, plus an independent review of the rev. 1 draft, are dispositioned below. Every gap in FERROELECTRIC §13.3 and METHODOLOGY §0 is now accepted, deferred or rejected in ADR 0002 or here.

## 1. ADR 0002, accepted with concrete names

| ADR 0002 item | Frozen names |
|---|---|
| 1 Polarization collection | `polarization: tuple[PolarizationState, ...]`, unique `electrode_id` |
| 2 Labeled coupling | `K_rows: tuple[str, ...]` (`"n"`, `"p"`), `K_columns: tuple[str, ...]` (electrode ids), `coupling_status: SimStatus \| None` |
| 3 Self-contained FE state | `PolarizationState.population_sha256: str`, `model_state: Mapping[str, NDArray]`. `model_id` names the model only and no longer carries a hash. Sign: `P_C_per_m2` > 0 means polarization along n̂_tc (film → channel) |
| 4 Result wrappers | `FerroelectricResult(state, status, diagnostics)`, `CompactParams.status` |
| 5 Enums | `TransistorPolarity`, `StopReason` (values in A12) |
| 6 Return code | `CircuitResult.return_code: int \| None` |
| 7 Temperature | `Bias.temperature_K` required (no default) |

## 2. Amendments

| # | Change | Decision | Notes |
|---|---|---|---|
| A1 | `FieldResult.K_quantity: CouplingQuantity {channel_potential, threshold_voltage}` | **Accept** | F1 produces potential leverage K_psi, not ΔVth. Column sign: P·n̂_tc, with n̂_tc pointing from film to channel. Replace the "ΔVth = K·ΔP" docstring with "Δy = K·ΔP, y per K_quantity". |
| A2 | `K_singular_values`, `K_rank: int \| None`, `K_condition_number: float \| None` | **Accept** | `None` means K was not produced. `inf` means K is rank-deficient (e.g. V2 with 2×1 effective control). |
| A3 | `Geometry.electrode_regions: Mapping[str, tuple[int, ...]]` | **Accept** | The trim→channel normal stays a derived device-module function. |
| A4 | Free charge in `ElectrostaticsBackend.solve` | **Defer to v0.2** | v0.1 is S0 (ρ_free = 0) only. Fixed ρ is F1 work, not transport. The solver already supports it outside the Protocol. |
| A5 | `LocalField.E_domain_V_per_m` | **Defer** (rev. 1 said accept) | Domains carry no spatial position, so electrostatics cannot produce a per-domain field, and combining it with η would double-count. Revisit if domains gain positions. |
| A6 | `LocalField.dE_dP_m_per_F` | **Defer** | Only needed for self-consistent depolarization (deferred in E02; revisit with E09). |
| A7 | `CompactParams`: `Vth_nominal_V`, `dVth_mismatch_V`, `dVth_trim_V`; `Vth_V` is a **derived property** (their sum). All terms are `None` together on failure | **Accept** | Treating trim as a pure Vth shift is an F0/F1 assumption (add to ASSUMPTIONS). Mismatch becomes a named field, so an import-rule test must show that controllers never receive `CompactParams`. |
| A8 | `Stimulus.noise_seed: int \| None` | **Accept** | Reproducible, paired noise. |
| A9 | `CircuitConfig.simulator_options: Mapping[str, str]` | **Accept** | Options change results; record them. |
| A10 | `CircuitResult.metrics: Mapping[str, MetricValue]`, `MetricValue(value: float \| None, status: SimStatus)`. Keys carry SI unit suffixes (`vm_V`, `tp_s`, `gain_1`) | **Accept** | A per-metric status means a missing delay can never sit beside a run-level OK. |
| A11 | `Observation.detail: str \| None` | **Accept** | Human-only diagnostic, never parsed. Controllers branch only on `Observation.status`. |
| A12 | `StopReason {success, pulse_limit, exposure_limit, saturation, no_improvement, measurement_invalid, verify_failed, sim_failure}` | **Accept** | |
| A13 | `CircuitResult`: replace `time_s` with `x_values: NDArray` and `x_quantity: {time_s, sweep_V}`. Exactly one analysis per result; log keys are flat names (`stdout`, `stderr`, `deck`, `log`, `command`) | **Accept** | DC sweeps don't fit a time axis. A composite such as the inverter metrics combines several `CircuitResult`s outside the contract. |
| A14 | `FieldResult.K_metric: str` (e.g. `"M1_area_mean_phi"`) and `alpha_g: NDArray \| None` (per-row ∂ψ/∂V_g) | **Accept** | K_psi cannot be interpreted without its channel metric and gate leverage. |
| A15 | FE state file `vtrim.fe_state` v1 (JSON): `schema_version`, `population_sha256`, `model_id`, `model_state`, plus `schemas/fe_state.schema.json` | **Accept** | PR #4 already writes this file. Freeze it now, before `model_id` changes format. |
| A16 | Contract hygiene: `CONTRACT_VERSION = "0.1.0"`. Dataclasses that hold arrays use `eq=False`, their arrays are made read-only on construction, and mappings such as `model_state` are wrapped in `MappingProxyType` | **Accept** | Frozen dataclasses with ndarrays currently raise on `==` and stay mutable (verified in review). |
| A17 | `model_level: ModelLevel` on `CircuitResult` and `FerroelectricResult` | **Accept** | Every result carries its fidelity, not only `FieldResult` and `CompactParams`. |
| A18 | `MeshConvergence(quantity, levels >= 3, refinement_ratio, monotone, asymptotic, gci_fine_max, limit)` with `passed`; `FieldResult.K_convergence`. `coupling_status` OK iff K present and `K_convergence.passed`; otherwise `NONCONVERGED`/`FAILED`/`UNAVAILABLE` with K `None` | accepted by project lead 2026-12-04 | The limit comes from the experiment config. An unconverged K is never placed in a `FieldResult`; L3 may keep it as a diagnostic artifact (`validated: false`) that compact, circuit and calibration cannot read. |

## 3. Migration plan (replaces ADR 0002's "no implementation in the freeze PR")

The merged modules need real adapter code, not just constructor edits. The work is split so that each PR is reviewable and provably behavior-preserving:

1. **Reference snapshots first**, taken after `fix/review-pr2-5` merged (PR #6, which changed NLS and inverter behavior), and before any scientific code changes:
   - generated decks;
   - φ and terminal charges for the fixtures;
   - K_psi and α_g;
   - FE pulse traces and domain states;
   - `fe_state` JSON;
   - inverter waveforms and metrics (real ngspice).

   `scripts/capture_snapshots.py` generates them **on the reference platform** of [ADR 0004](0004-execution-environment.md) §6 (CI `ubuntu-26.04`, `workflow_dispatch`), uploads them as a workflow artifact, and commits them under `tests/snapshots/`. They carry a manifest recording the Git commit, the configuration, the dependency and ngspice versions, the seeds, `fidelity` and **`is_fixture: true`**. They are synthetic test fixtures, not experiment results.

   **Comparison policy** (ADR 0004 §6):
   - Text and integer artifacts must match exactly on every platform.
   - Solver floats must match within `rtol 1e-13` on the reference environment, and elsewhere within a tolerance scaled by each fixture's recorded condition estimate.
   - ngspice outputs must match within `rtol 1e-6`, with per-unit absolute tolerances, and only with the same ngspice version.

   Snapshot tests mark which tier each artifact uses. **Enforcement:** the CI `ngspice` job runs the ngspice-tier comparison on every PR with `VTRIM_REQUIRE_NGSPICE=1`, so a missing simulator fails instead of skipping.
2. **Contract PR.** Types, validation, `CONTRACT_VERSION`, schema for A15, unit tests for every row above, and `docs/INTERFACES.md`. No module changes.
3. **FE PR.** `program` returns `FerroelectricResult`; call sites updated. The pulse-trace and domain-state goldens stay identical. The `fe_state` golden is regenerated, because item 3 and A15 change `model_id` and the file layout; a migration note records that.
4. **Electrostatics PR.** An `ElectrostaticsBackend` adapter that wraps `poisson`/`coupling`, with the R6 reshape and K labels; goldens identical. Per A18, `solve` on one geometry never returns K: the validated K (fine level plus `MeshConvergence`) is assembled in L3 from a mesh study.
5. **Circuit PR.** A `CircuitBackend` adapter (A13), metrics with per-metric status (A10); deck and metric goldens identical.

Each PR leaves existing tests unchanged, except for new files and call-site updates that its own description lists. In addition, every migration PR:
- has a single stated scope;
- passes the snapshot comparison;
- is independently reviewed (reviewer role) before merge;
- does not change any physical assumption, equation, parameter or sign convention.

Any intentional behavior change, such as the `fe_state` layout in PR 3, is listed in a separate "Intentional changes" section of the PR. The affected snapshot is regenerated on the reference platform, with a migration note.

## 4. Version

These changes freeze as **v0.1.0** when PR 2 merges. Afterwards, any contract change needs a version bump, owner approval and a migration-log row.

## Not decided here (needs people)

- The integration owner (H-05). Until then the project lead is the interim approver.

## Consequences

- The contract covers B0/B1/V1/V2, DC and transient analyses, separable mismatch and trim, and labeled F1 coupling.
- About five small PRs instead of one. Behavior preservation is proven by goldens rather than asserted.
