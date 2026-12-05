# Interfaces and data contracts

**Status: v0.1.0 contract implemented** (`CONTRACT_VERSION = "0.1.0"`) per [ADR 0003](decisions/0003-interface-v0.1-signoff.md); it freezes when the Contract PR merges. Afterwards any change needs a version bump, owner approval and a migration note below.

Source of truth: [`src/vtrim/core/interfaces.py`](../src/vtrim/core/interfaces.py) (runtime types) and [`schemas/`](../schemas/) (on-disk formats).

## Conventions
- **SI everywhere internally:** m, V, C/m², V/m, F, s, K. Convert nm / mV / µC·cm⁻² / MV·cm⁻¹ only in config loading and display (`vtrim.core.units`).
- **Signed Vth:** Vth_n > 0, Vth_p < 0. Never mix with magnitudes.
- **Missing = `None`** with a `SimStatus`, never `0`.
- **Stable identifiers:** terminals `logic_gate`, `trim_n`, `trim_p`, `trim_shared`, … and transistor ids from the netlist map.
- **Array shapes are explicit:** `coords_m (n_nodes, 2)` in `(x, y)` order; `E_V_per_m (n_cells, 2)`; `K (len(K_rows), len(K_columns))`, rows `("n", "p")`, columns electrode ids.

## v0.1.0 contract (ADR 0003)
- **Polarization:** `polarization: tuple[PolarizationState, ...]` with unique `electrode_id` (`()` for B0/B1, one for V2, two for V1); `require_unique_electrodes` checks it. `PolarizationState` adds `population_sha256` and `model_state` (read-only mapping). `P_C_per_m2 > 0` points along n_tc (film to channel).
- **Coupling:** `FieldResult.K_V_m2_per_C` shape `(len(K_rows), len(K_columns))`; plus `K_quantity: CouplingQuantity`, `K_metric`, `alpha_g`, `K_singular_values`, `K_rank`, `K_condition_number`, `coupling_status` (`None` = not requested). Delta y = K delta P, y per `K_quantity`. **K is present if and only if `coupling_status` is OK**, and then the field `status` is OK too. The SVD diagnostics are in **channel space** (as `coupling.py`): `K_singular_values` has one entry per row, zero-padded and descending; `0 <= K_rank <= min(K.shape)`; `K_condition_number >= 1` or `inf`, and `inf` exactly when `K_rank < len(K_rows)` (V2, 2 x 1: sigma_2 = 0, rank 1, cond `inf`). `K_rows` is a unique subset of `("n", "p")`; K and `alpha_g` are finite. **Mesh convergence is part of the contract (A18):** `K_convergence: MeshConvergence` (`quantity`, `levels >= 3`, `refinement_ratio > 1`, `monotone`, `asymptotic`, `gci_fine_max`, `limit`; `passed` = asymptotic and `gci_fine_max <= limit`, names as `coupling.GridConvergence`). `coupling_status` is OK exactly when K is present and `K_convergence.passed`; a K that failed or was never checked is `NONCONVERGED` (or `FAILED`/`UNAVAILABLE`) with K `None`, and `K_convergence` may carry the failure evidence. The `limit` comes from the experiment config. **An unconverged K is never placed in a `FieldResult`.** L3 may retain it as a diagnostic artifact in the run directory, labeled `validated: false`; compact, circuit and calibration consume only `FieldResult` and cannot read run-directory files (ADR 0004 section 1), so they cannot consume it (text-search test).
- **Mesh study (A18):** a backend `solve` on one geometry never returns K. L3 runs the study (at least three refinement levels from the device mesh builder; the finest is the production mesh) and assembles the validated `FieldResult`: fine-level K plus `MeshConvergence`. `gci_fine_max` is the largest absolute fine-grid GCI over the quantities named in `quantity` (joined by '+', e.g. K and `alpha_g`), each divided by its own largest fine-mesh magnitude, so small off-diagonal terms cannot dominate; `limit` comes from the experiment config. Passing evidence exists only with K present and `coupling_status` OK; an unconverged K is kept only as an L3 diagnostic artifact (`validated: false`).
- **Geometry:** `electrode_regions` (filled by `build_cfet_mesh` for V1: `trim_n`, `trim_p`; empty for B0/B1).
- **Compact:** `CompactParams.Vth_V` is derived = `Vth_nominal_V + dVth_mismatch_V + dVth_trim_V`; the three terms are `None` together and only when `status != OK`. Trim as a pure Vth shift is an F0/F1 assumption. Controllers never receive `CompactParams` (import-rule test).
- **Wrappers and enums:** `FerroelectricResult(state, status, model_level, diagnostics)` (state present iff OK), `TransistorPolarity`, `StopReason` (`success, pulse_limit, exposure_limit, saturation, no_improvement, measurement_invalid, verify_failed, sim_failure`), `CouplingQuantity`. `ProgrammingAction` has exactly one of pulse or stop reason.
- **Circuit:** `CircuitResult(x_values, x_quantity in {time_s, sweep_V}, node_V, supply_A, decision, status, return_code, logs, model_level, metrics)`; log keys `stdout|stderr|deck|log|command` (A13's list is clarified to include `command`, which `ngspice.py` records); `MetricValue(value, status)`, metric keys carry SI suffixes (`vm_V`, `tp_s`, `gain_1`). `CircuitConfig.simulator_options`, `Stimulus.noise_seed`, `Observation.detail` (human-only), `Bias.temperature_K` required.
- **Hygiene (A16):** array-holding dataclasses use `eq=False`; arrays are copied and made read-only on construction; mappings are `MappingProxyType`.
- **Non-finite numbers in manifests:** `RunManifest` writes +-inf as the strings `"Infinity"`/`"-Infinity"` (never null) and reads them back; NaN is rejected in `metrics` (a missing value is `None` with a status). `run_manifest.schema.json` allows number, null or those strings. `schema_version` stays 0.1.0 because the contract is not frozen yet.
- **Schema:** `schemas/fe_state.schema.json` validates the `vtrim.fe_state` v0.1.0 file `save_fe_state` writes today (A15).

## Backend protocols
| Protocol | Signature | Owner |
|---|---|---|
| `ElectrostaticsBackend` | `solve(geometry, bias, polarization: tuple[PolarizationState, ...]) -> FieldResult` | A |
| `FerroelectricBackend` | `program(state, pulse, field, temperature_K) -> PolarizationState` (becomes `FerroelectricResult` in the FE PR) | B |
| `CompactBackend` | `extract(device, field, polarization: tuple[PolarizationState, ...]) -> CompactParams` | A + C |
| `CircuitBackend` | `simulate(circuit, devices, stimulus) -> CircuitResult` | C |
| `Controller` | `choose(history, budget) -> ProgrammingAction` | D |

## Payloads
| Contract | Required payload |
|---|---|
| `Geometry` | mesh coords (m), cells, region ids, material map, terminal tags, coordinate frame |
| `FieldResult` | `phi_V`, `E_V_per_m`, terminal charge (C/m), labeled `K_V_m2_per_C` and diagnostics, residuals, model level, status |
| `PolarizationState` | domain states and weights, `P_C_per_m2`, last update (s), pulse count, model id, population hash, model state |
| `CompactParams` | signed `Vth_nominal_V`/`dVth_mismatch_V`/`dVth_trim_V` (`Vth_V` derived), status, model card ref, fitted params, capacitance (F), validity range, model level |
| `CircuitResult` | `x_values` + `x_quantity`, node voltages, supply currents, decision (+1/−1/None), status, return code, logs, metrics, model level |
| `MeasurementHistory` | observations (offset, uncertainty, status), pulses. **No hidden mismatch.** |
| `ProgrammingAction` | pulse (electrode, signed V, duration) or `None` with a stop reason |

`SimStatus`: `ok · nonconverged · timeout · ambiguous · no_bracket · unavailable · failed`.

## On-disk formats
| Schema | Validates |
|---|---|
| `parameter.schema.json` | one provenanced parameter. `literature`/`measured`/`fitted` require a value **and** a source |
| `device.schema.json` | `configs/devices/*.yaml` (B0 B1 B2 V1 V2 UB) |
| `material.schema.json` | `configs/materials/*.yaml` |
| `experiment.schema.json` | `configs/experiments/E01–E10.yaml` |
| `run_manifest.schema.json` | `results/<run>/manifest.json` (mirrors `RunManifest`) |
| `fe_state.schema.json` | `vtrim.fe_state` layout v1 (`schema_version` 1.0.0), written by `vtrim.experiments.fe_state_io.save_fe_state` |

Parameter classifications: `literature · measured · derived · fitted · assumed · design_target · unresolved`. `Parameter.si()` refuses `unresolved`. It refuses `assumed` unless `allow_assumed=True`, in which case the run must be labeled an assumed scenario.

Run statuses: `not_run · running · passed · partial · failed · unavailable`.

## Migration log
| Date | Version | Change | Approved by |
|---|---|---|---|
| 2026-12-03 | 0.1.0-draft | Initial contracts from spec §12–13 | pending |
| 2026-12-04 | 0.1.0 | Contract PR (ADR 0003 section 3 step 2): ADR 0002 items 1-7 and A1-A3, A7-A17 in `interfaces.py`; `fe_state.schema.json`; no change to scientific-module behavior. `RunManifest` JSON now writes +-inf metrics as the strings "Infinity"/"-Infinity" (previously a non-standard bare `Infinity` token on disk, and null via `model_dump_json`) and is strict JSON on disk. **Deferred:** A4 (free charge, v0.2), A5 (`E_domain_V_per_m`), A6 (`dE_dP_m_per_F`). `RunManifest` non-finite serialization and `MeshConvergence` (A18) are also part of this row. The A15 v1 file layout (`population_sha256` and `model_state` in the file) arrives as a `schema_version` bump of `fe_state.schema.json` in the FE PR; the schema added here describes today's layout. **Adopted later:** FE PR (`program` returns `FerroelectricResult`, `model_id` without hash, `fe_state` layout with `population_sha256`/`model_state`, schema bump), electrostatics PR (`ElectrostaticsBackend` adapter, K labels, `electrode_regions`), circuit PR (`CircuitBackend` adapter, A10/A13 results). | project lead (interim, H-05) on merge of PR #10 (ADR 0003) |
| 2026-12-04 | 0.1.0 | FE PR (ADR 0003 section 3 step 3). `PreisachRelayBackend.program` returns `FerroelectricResult(state, status, diagnostics)` with `model_level` F0 (invalid inputs and the NLS imprint guard still raise `ValueError`); `FerroelectricBackend.program` return annotation updated to match. **Intentional changes:** `model_id` is `preisach_relay/<mode>` with no hash (population identity is `PolarizationState.population_sha256`, checked against the backend population on every `program`); `fe_state` file layout v1, `schema_version` 0.1.0 -> 1.0.0, adds top-level `population_sha256` (verified on load, mismatch raises) and `model_state` (empty for this model); `fe_state.schema.json` updated strictly. `save_fe_state`/`load_fe_state` moved from `ferroelectric.preisach` (L1) to `vtrim.experiments.fe_state_io` (L3, strict JSON, atomic); L1 keeps pure `fe_state_to_doc`/`fe_state_from_doc` (ADR 0004 section 1). **Physics unchanged:** P traces, domain states and tie margins are identical to the snapshots; only the two `fe/*_fe_state.json` snapshots differ (recaptured on ubuntu-26.04, smoke run 47468553811). **Provenance note:** besides the layout, `population.eta` differs by 1 ULP in 5 of 200 entries, so `population.sha256` changes. Cause: the numpy `np.exp` SIMD path, AVX-512 Xeon 8370C (old capture) vs AVX2 EPYC 7763 (new); see ADR 0004 section 6. | pending human review |
| 2026-12-04 | 0.1.1 | Electrostatics PR (ADR 0003 section 3 step 4): `electrostatics/backends/f1_fv.py` `F1FiniteVolumeBackend` implements `ElectrostaticsBackend` over `poisson` (R6 reshape, terminal charges, `model_level` F1, never K; solver failure or grid-layout mismatch gives status FAILED with `phi_V`/`E` None and no charges); `electrostatics/coupling_study.py` `assemble_validated_coupling` builds the A18 `FieldResult` K (labels, channel-space SVD, `MeshConvergence`); `build_cfet_mesh` fills `Geometry.electrode_regions` (`trim_<t>` -> `hzo_<t>` region ids, A3). **Physics unchanged**; regression snapshots identical. The mesh study gates on K and `alpha_g` jointly (`quantity` `K_psi_V_m2_per_C+alpha_g`, `gci_fine_max` the larger scaled GCI); levels' `subdivisions` must grow by `refinement_ratio`. | pending human review |
| 2026-12-04 | 0.1.1 | Contract patch: `FieldResult.phi_V` and `E_V_per_m` are `None` exactly when `status` is not OK (and then terminal charges are empty); when OK they are present, correctly shaped and finite. `CONTRACT_VERSION = "0.1.1"`. FieldResult fields None on failure (AGENTS.md: failed result is null with a status); approved by project lead 2026-12-04. | project lead 2026-12-04 |
| 2026-12-04 | 0.1.1 | Contract clarification: `MeshConvergence.gci_fine_max` covers every quantity named in `quantity` (joined by '+'), each scaled by its own largest fine-mesh magnitude, so one record gates K and `alpha_g` together. Wording only; no layout change. | project lead, 2026-12-04 |
| 2026-12-04 | 0.1.1 | Circuit PR (ADR 0003 section 3 step 5): `NgspiceInverterBackend` in `vtrim/circuit/backend.py` implements `CircuitBackend` (A13: one analysis per `CircuitResult`, `x_values`/`x_quantity`, flat `LOG_KEYS`, `return_code`; A9: `simulator_options` applied as `.options`, empty by default so decks are unchanged; A10: per-metric status, keys `vm_V`, `gain_max_1`, `monotone_1`, `tp_hl_s`, `tp_lh_s`; A17: `model_level`). Behavior unchanged: `InverterMetrics`/`run_inverter`, decks and snapshot goldens are identical; `ngspice.py` is untouched (Phase 3). `is_fixture` stays on the backend/`InverterMetrics`, not `CircuitResult`. | pending human review |
| 2026-12-04 | RunManifest 0.2.0 | Phase 3 PR 1 (ADR 0004 sections 2 and 5). `RunManifest` gains `environment: EnvironmentInfo | None` (OS, machine, CPU model and ISA flags, full Python version, numpy/scipy/pydantic/vtrim versions, `contract_version`, `uv_lock_sha256`, `blas_lapack`, thread and coretype env, `numpy_simd`, `ngspice` from the resolved executable, `machine_label`) and `config: dict[str, ConfigSetting] | None` (resolved settings, each `{value, source}` with source cli/env/file/default; paths repo-relative or `~`-prefixed). Both default to `None` (not captured); the schema lists them as required-nullable. `schema_version` 0.1.0 -> 0.2.0 and `run_manifest.schema.json` updated strictly (`additionalProperties: false`, new `$defs`). `inf` stays "Infinity". `write_manifest`, `read_manifest`, `write_json_atomic`, `new_run_id` and `sha256_file` moved from `vtrim.core.results` to `vtrim.execution.artifacts` (L3; core keeps the contract types). No scientific behavior change. | pending project-lead approval |
