# ADR 0005: Contract v0.2 proposal: transport, I-V, threshold extraction, compact v0.2, backend registry

- **Status:** proposed: requires project-lead approval
- **Date:** 2026-12-05
- **Decision owner:** project lead (contract owner; interim, H-05)
- **Amends (if accepted):** [ADR 0003](0003-interface-v0.1-signoff.md) A4 (free charge, deferred to v0.2), A7 (CompactParams)
- **Related:** [ADR 0004](0004-execution-environment.md) (layers, `unavailable` for optional backends), [ADR 0006](0006-transport-dimensionality.md), `docs/physics/ELECTROSTATICS.md`, `docs/physics/COMPACT_MODEL.md`, `docs/METHODOLOGY.md`

This is a design document. It changes no code, no `src/vtrim/core/interfaces.py`, no `schemas/` and no `docs/INTERFACES.md`. Shared contracts change only with owner approval and a migration note (AGENTS.md); this ADR is the proposal that approval would act on. It contains no results; all numeric limits are config values to be set, not defaults.

## Context

v0.1.1 supports S0 electrostatics (rho_free = 0), F1 coupling, a Preisach FE model, and a level-1 surrogate circuit path (E06). It cannot represent:

- free charge, quasi-Fermi potentials or terminal current (ADR 0003 A4 deferred these to v0.2);
- a transistor I-V curve or a threshold extraction with a stated criterion (`COMPACT_MODEL.md` section 5 specifies the criterion but the contract has nowhere to store it);
- compact parameters beyond one signed Vth: `CompactParams.fitted` is an untyped map, there is no model family, parameter routing, geometry, or calibration provenance;
- which simulator produced a result: `RunManifest` records no backend id or version, and optional backends are discovered ad hoc;
- one fidelity vocabulary: `ModelLevel` (`interfaces.py`) and `Fidelity` (`core/results.py`) duplicate F0 to F3, and `Fidelity` adds F4;
- the mapping from K to threshold with its validity: `FieldResult` carries K_psi and alpha_g (A14), but the relation to a measured Vth is only prose.

Design rules for v0.2 (apply to every item below):

- **Additive:** v0.1.1 consumers keep working; new fields have defaults meaning "not produced" (`None`), and new types are new classes.
- **Null on failure:** a failed or unproduced result is `None` with a `SimStatus`, never 0, NaN or a plausible default. NaN is rejected.
- **SI internally,** with suffix conventions as in A10 (`_V`, `_A`, `_m`, `_K`, `_F`, `_per_m3`).
- **Frozen, read-only arrays** (`eq=False`, copied on construction, `MappingProxyType`), as A16.
- **Fixtures** stay labeled `is_fixture` at the run level; no new result type may omit `model_level`.

Throughout, "OK" means `SimStatus.OK`.

## 1. TransportBackend (resolves ADR 0003 A4)

### Decision (proposed)

Add a **new Protocol** rather than overloading `ElectrostaticsBackend.solve`, so `FieldResult` consumers are unchanged:

```
class TransportBackend(Protocol):
    def solve(self, geometry: Geometry, bias: Bias, doping: DopingProfile,
              polarization: tuple[PolarizationState, ...],
              options: TransportOptions) -> TransportResult: ...
```

`TransportResult` composes a `FieldResult` (potential, field, terminal charges, with `model_level` F2) with transport quantities. Free charge in `ElectrostaticsBackend.solve` stays out of scope: S2 (equilibrium carriers) is reachable through `TransportBackend` with zero applied drain bias.

### Types

`DopingProfile`: net ionized doping at nodes.
- `net_doping_per_m3: FloatArray | None`, shape `(n_nodes,)`; signed, `N_D+ - N_A-`; finite.
- `classification: str` (`assumed` or `literature` ... as `parameter.schema.json`), `source: str | None`. An `assumed` profile marks the run as an assumed scenario (existing rule for `Parameter.si`).

`TransportOptions`: `statistics` (`boltzmann` or `fermi_dirac`), `mobility_model` id, `recombination` (`none` or named model), `quantum_correction` (`none` or named; default `none`, classical), `tolerances` (mapping, SI), `max_iterations: int`.

`TransportResult`:

| Field | Unit and shape | Semantics |
|---|---|---|
| `field` | `FieldResult` | phi_V, E, charges; its own `status` |
| `n_per_m3`, `p_per_m3` | `(n_nodes,)`, m^-3 | electron and hole densities, `>= 0`, finite |
| `phi_n_V`, `phi_p_V` | `(n_nodes,)`, V | electron and hole quasi-Fermi potentials, same reference as `phi_V` |
| `net_doping_per_m3` | `(n_nodes,)`, m^-3 | the doping actually used |
| `terminal_current_A` | `Mapping[str, float]`, A | signed current **into** the device through each named contact; for a 2D mesh the value is per unit depth (A/m) and `current_per_unit_depth: bool` is True |
| `convergence` | `ConvergenceRecord` | below |
| `status`, `model_level` | enums | as elsewhere |
| `backend` | `BackendInfo` | section 5 |

`ConvergenceRecord`: `converged: bool`, `iterations: int >= 0`, `residual_norm: float | None`, `update_norm_V: float | None`, `continuation: tuple[float, ...]` (bias steps used), `condition_estimate: float | None`.

### Invariants (strict)

- **T1 Status precedence.** `TransportResult.status` is OK exactly when `field.status` is OK and `convergence.converged` is True. If `field.status` is not OK, the result status equals it; otherwise a non-converged solve is `NONCONVERGED`, a missing tool `UNAVAILABLE`, a time limit `TIMEOUT`, any other `FAILED`.
- **T2 Null on failure.** `n_per_m3`, `p_per_m3`, `phi_n_V`, `phi_p_V`, `terminal_current_A` are `None` exactly when `status` is not OK; their arrays are then absent, never zeros. `convergence` is always present, so failure evidence survives.
- **T3 Positivity and finiteness.** When OK, `n_per_m3 >= 0`, `p_per_m3 >= 0`, all arrays finite and of shape `(n_nodes,)`; the contact name set of `terminal_current_A` equals the geometry's contact tags.
- **T4 Current continuity.** When OK, the sum of `terminal_current_A` over all contacts, normalized by the largest magnitude, is below a config tolerance; a violation downgrades status to `NONCONVERGED`, not OK. (Steady state, no displacement current; transient is out of scope for v0.2.)
- **T5 Sign.** Current into the device is positive; the sign is documented, tested with a resistor benchmark and never inferred.
- **T6 Fidelity.** `model_level` is F2 or higher; a `TransportResult` cannot carry F0 or F1. A backend that cannot produce current returns `UNAVAILABLE`, not a zero current.
- **T7 Doping consistency.** Charge neutrality far from the junctions is checked by the backend and reported in `convergence`; it is not silently corrected.
- **T8 One bias point per result.** Sweeps are IVCurve (section 2), assembled by L3.

## 2. IVCurve

An L3-assembled (or backend-produced) record of one swept characteristic.

| Field | Unit | Semantics |
|---|---|---|
| `curve_id: str` | | unique within a run; referenced by ThresholdExtraction |
| `swept_terminal: str` | | contact tag |
| `sweep_V: FloatArray` | V, shape `(n,)`, strictly monotone | |
| `direction: SweepDirection` | enum `up`, `down`, `up_down` | for hysteresis; `up_down` requires the array to be turn-around consistent |
| `fixed_bias_V: Mapping[str, float]` | V | every other contact (e.g. `Vds`, `Vbs`); all contacts accounted for |
| `currents_A: Mapping[str, FloatArray]` | A, shape `(n,)` | named series (`id_A`, `ig_A`, `is_A`); signed per T5 |
| `current_per_unit_depth: bool` | | for 2D data |
| `temperature_K: float` | K | required, `> 0` |
| `status: SimStatus` | | |
| `point_status: tuple[SimStatus, ...]` | | per bias point |
| `model_level: ModelLevel`, `backend: BackendInfo` | | |

Invariants:
- **I1** `currents_A` arrays are `None` (the whole mapping) exactly when `status` is not OK; a partially converged sweep has `status` PARTIAL-like semantics expressed as `NONCONVERGED` at curve level with `point_status` naming the failed points, and the bad points' values are NaN-free by being **excluded**: `sweep_V` and every series then contain only the converged points, and `point_status` records the dropped ones with their `V`. Never interpolated, never zero.
- **I2** At least two points when OK; `sweep_V` finite and monotone in `direction`.
- **I3** Temperature and all fixed biases recorded; a missing fixed bias is a construction error.
- **I4** Series keys carry SI suffixes (as A10).
- **I5** A curve built from a fixture backend carries `model_level` F0 and cannot be passed off as F2.

## 3. ThresholdExtraction

| Field | Unit | Semantics |
|---|---|---|
| `method: ThresholdMethod` | enum `constant_current`, `max_gm_linear_extrapolation`, `second_derivative` | |
| `source_curve_id: str` | | the IVCurve used; must exist in the same run |
| `Vth_V: float or None` | V, **signed** (Vth_p < 0) | None unless `status` is OK |
| `criterion_current_A: float or None` | A | `constant_current` only: the I0 actually applied |
| `normalization: ThresholdNormalization or None` | | `constant_current`: `I0_per_W_over_L_A` and `W_eff_m`, `L_g_m`, with `W_eff` source tag (the B0 gated perimeter for all variants, `COMPACT_MODEL.md` section 5); the product must equal `criterion_current_A` |
| `fit_window_V: tuple[float, float] or None` | V | gate-voltage window of the fit (extrapolation methods) or bracketing samples (constant current) |
| `residual: float or None` | dimensionless RMS relative, defined per method | |
| `bracket_V: tuple[float, float] or None` | V | constant-current: the two samples between which the log-interpolation was done |
| `fixed_bias_V`, `temperature_K` | | copied from the source curve |
| `status: SimStatus` | | `NO_BRACKET` when the criterion is never crossed, `AMBIGUOUS` when it is crossed more than once |
| `model_level` | | min over inputs |

Invariants:
- **X1** `Vth_V` is None exactly when `status` is not OK; no zero default (matches `COMPACT_MODEL.md` section 5).
- **X2** For `constant_current`, `criterion_current_A` and `normalization` are present; for the other methods they are None and `fit_window_V` and `residual` are required.
- **X3** Signed convention: p-type extraction uses `|Id|` with signed `Vgs < 0`, and reports signed `Vth_V < 0`.
- **X4** `source_curve_id` resolves in the same run (L3 check); an extraction whose curve is not OK is status `FAILED`.
- **X5** BSIM-CMG operating-point `VTH` is never stored here (different criterion; `COMPACT_MODEL.md` section 5).

## 4. CompactParams v0.2

### Decision (proposed)

Introduce `CompactParamsV2` (new class) and keep `CompactParams` v0.1.1 unchanged. A converter `CompactParamsV2.to_v1()` exists for consumers that only need Vth; `CompactBackend.extract` keeps returning v0.1.1 until a consumer migrates (open question 3). This preserves A7 invariants exactly.

| Field | Unit | Semantics |
|---|---|---|
| `transistor_id`, `polarity` | | as v0.1.1 |
| `Vth_nominal_V`, `dVth_mismatch_V`, `dVth_trim_V` | V, signed | as A7; `Vth_V` derived property; all `None` together exactly when `status` is not OK |
| `model`: `ModelSpec` | | `family` (enum `level1`, `bsimcmg_osdi`, `external`), `format` (`spice_card`, `osdi`, `table`, `external_ref`), `card_ref`, `card_sha256` (the card contents are never committed if commercial; only the hash and a reference) |
| `routing: tuple[ParamRoute, ...]` | | each route says where a quantity enters: `target` (`instance` or `model`), `name` (e.g. `DELVTRAND`, `DVTSHIFT`, `vto`), `quantity` (`dVth_trim`, `dVth_mismatch`, `mu_factor`, ...), `verified: bool` and `verified_by` (the check that confirmed it is an instance parameter; METHODOLOGY section 8.2 flags `DELVTRAND` as unverified) |
| `geometry`: `DeviceGeometry` | m | `W_m`, `L_m`, one of `nfin: int` or `sheets: SheetGeometry(n_sheets, sheet_width_m, sheet_thickness_m)`; each `> 0` and finite |
| `trim_effects`: `TrimEffects` | | typed, see below |
| `calibration`: `CalibrationProvenance or None` | | `dataset_id`, `dataset_sha256`, `residual` (RMS, with unit named), `uncertainty` (mapping parameter -> 1 sigma, same unit as parameter), `fit_window` (bias ranges); None means **uncalibrated**, never an implied fit |
| `capacitance_F`, `validity_range` | as v0.1.1 | |
| `status`, `model_level` | | as v0.1.1 |

`TrimEffects` (typed replacement for the untyped `fitted` map, each `None` = not produced):
- `dmu_factor: float | None` : multiplicative factor on mobility or transconductance gain, dimensionless, `> 0`, 1 means no change;
- `dSS_V_per_decade: float | None` : change in subthreshold swing;
- `dCgg_F: float | None` : change in gate capacitance;
- each with `source_curve_id`s or `None` if derived from a surrogate assumption (then `classification` must be `assumed`).

### Invariants

- **C1** All A7 invariants hold unchanged (Vth terms present together exactly when `status` is OK; signed Vth; `Vth_p < 0` for enhancement p).
- **C2 Routing completeness.** Every nonzero typed quantity has exactly one route, and a route marked `verified: false` forces `status` to remain OK but sets a warning flag (`unverified_routes`), and L3 adds it to the manifest warnings. No route means the circuit backend cannot apply the quantity; it returns `FAILED`, never ignores it.
- **C3 Mismatch and trim stay separate** in generated decks (METHODOLOGY section 8.1); controllers never receive `CompactParamsV2` (import-rule test, A7).
- **C4 Calibration provenance.** `model_level` F3 requires non-None `calibration` with finite `residual` and `uncertainty`; F2 or lower must not claim F3; `calibration` present with F0 is an error.
- **C5 Trim effects** require `model_level` of their source: a typed effect derived from a fixture is F0 and labeled; none may be 0 by default.
- **C6 Geometry** is required for `bsimcmg_osdi` family (not for `level1` surrogates, where it is None with `classification: assumed` recorded elsewhere).
- **C7** `fitted` untyped map is **not** present in v2; unmapped data goes to `extras: Mapping[str, float]` with documented keys, empty by default, never read by circuit code.

## 5. Backend registry and capability discovery

### Types

`BackendInfo` (recorded in every result type above and in `RunManifest`):
- `backend_id: str` : stable, e.g. `f1_fv`, `devsim`, `ngspice_level1`;
- `version: str | None` : captured from the tool at run time, None means not capturable (then status of the probe records why);
- `capabilities: frozenset[Capability]`;
- `optional_dependency: str | None`;
- `available: bool`, `unavailable_reason: str | None`.

`Capability` enum: `electrostatics`, `transport`, `fe_phase_field`, `compact`, `circuit`.

`BackendRegistry` (L3): `register(spec)`, `probe(backend_id) -> BackendInfo`, `require(capability) -> BackendInfo`. A `BackendSpec` carries `backend_id`, `capabilities`, `required_dependency` (import name or executable), `probe` (a callable returning availability and version), and `entry_point` (import path, lazy-loaded).

### Invariants

- **R1 Lazy.** Registering imports nothing optional; only `probe` and `require` do, and a failed import yields `available = False` plus a reason, never an exception to the caller (AGENTS.md: optional backends report `unavailable`).
- **R2 Probe purity.** Probes read the environment only in L3 (ADR 0004 section 1); L1/L2 receive `BackendInfo` as data.
- **R3 Version capture.** `version` comes from the tool (e.g. its `--version` or package metadata), never from a hardcoded string; `None` is allowed and recorded.
- **R4 Manifest.** `RunManifest` gains `backends: list[BackendInfo] | None` (None = not captured). It bumps `schema_version` and needs a schema update and a migration note (RunManifest 0.3.0).
- **R5 Jobs.** A job whose required capability is unavailable raises `JobUnavailable(reason)` (ADR 0004 section 3); the run status rolls up as defined there, never upgraded.
- **R6 Commercial tools.** Commercial TCAD or licensed model cards are future optional adapters: registered by id with `optional_dependency` and probed; no decks, cards, or outputs are committed (AGENTS.md).
- **R7 Fidelity cap by backend.** A backend declares the highest `model_level` it can produce; the registry refuses to label above it.

## 6. Unify ModelLevel and Fidelity

### Problem

`ModelLevel` (`interfaces.py`, F0 to F3) and `Fidelity` (`results.py`, F0 to F4) carry the same values with the same strings, and `RunManifest.model_fidelity` uses the second while results use the first.

### Decision (proposed)

One enum `ModelLevel` in `core/interfaces.py` (L0), with `Fidelity` kept as a **deprecated alias** (`Fidelity = ModelLevel` plus F4) for one minor version. Members:

| Level | Meaning | Not allowed to claim |
|---|---|---|
| F0 surrogate | analytical or assumed-parameter | device performance, I-V |
| F1 electrostatic | fixed-charge field, coupling | I-V, SS, DIBL |
| F2 transport | self-consistent carriers and current within simulated assumptions (any simulator or dimensionality) | agreement with silicon |
| F3 calibrated | fitted to external evidence with uncertainty (`CalibrationProvenance`, C4) | |
| F4 experimental | measured device | not planned |

### Rules

- **L1 F2 means "transport"**: it requires a `TransportResult` or an IVCurve from a transport backend (T6). It does not mean "more detailed geometry".
- **L2 More complex simulator does not raise the validation class.** A phase-field FE model, 3D TCAD or a BSIM-CMG card is still F2 unless fitted to external data (F3). Complexity is recorded in `BackendInfo` and a new, **non-ordinal** `ModelDetail` tag (e.g. `dimensionality: 2d_transverse | 2d_longitudinal | 3d`, `physics: classical | quantum_corrected`, `fe_model: preisach | phase_field`), not in the level.
- **L3 No new levels** for TCAD or phase field. If the owner prefers sub-levels, a suffix field on `ModelDetail` is used; the ordinal comparison stays F0 < F1 < F2 < F3 < F4.
- **L4 Propagation.** A result's level is the minimum over inputs (`COMPACT_MODEL.md` PE-C6): enforced where results are combined (compact extraction, circuit simulation, manifest roll-up); the runner refuses to label above the minimum.
- **L5 F4** stays in the enum for completeness but is not producible by any current backend; the registry (R7) refuses it.

## 7. K to delta-Vth mapping record

### Relations (derived; signs explicit)

With `psi_i` the channel-potential metric of tier i (M1, M2 or M3, `ELECTROSTATICS.md` section 9) and `alpha_g,i = d psi_i / d V_g` (A14), the gate-equivalent shift (voltage added to the gate that reproduces the same channel potential change) is

    dVg,eq,i = -dpsi_i / alpha_g,i,        dVth,i ~= dVg,eq,i = -dpsi_i / alpha_g,i

**Sign statement.** `dVg,eq,i = -dpsi_i/alpha_g,i` is defined so that a channel-potential change dpsi at fixed gate bias is equivalent to a gate-voltage change of the opposite amount divided by `alpha_g`; `dVth` has the same sign as `dVg,eq` and is a signed quantity for both polarities (Vth_p < 0 stays signed). Whether the proxy sign holds for the p tier depends on how `psi_p` is defined (M3 uses the opposite exponent for p), so the record stores the sign actually applied per row, determined by an analytic test, and never an assumed one (open question 5).

With `K_psi` (K_quantity channel_potential, A1), `dpsi = K_psi dP` and the multivariable form is

    dVth = -diag(alpha_g)^-1 * K_psi * dP

with rows ("n", "p") in the order of `K_rows`, columns electrodes in `K_columns`; `dP` in C/m^2 along n_tc (A1); `K_psi` in V m^2 / C; `alpha_g` dimensionless, shape `(len(K_rows),)`.

### Record: `KVthMapping`

| Field | Semantics |
|---|---|
| `K_rows`, `K_columns` | labels copied from the source `FieldResult` |
| `K_Vth_V_m2_per_C` | the mapped matrix `-diag(alpha_g)^-1 K_psi`, shape as K |
| `sign_applied: int` per row | +1 or -1 stating the sign relation used, from a test (not assumed) |
| `K_metric: str`, `alpha_g_source: str` | which metric (M1/M2/M3), how `alpha_g` was obtained (finite difference in V_g, with step) |
| `validity: MappingValidity` | `linear_range_dP_C_per_m2: tuple[float, float]` per column (where the linear map was checked), `bias_point_V: Mapping[str, float]` (gate and drain bias at which K and `alpha_g` were taken), `temperature_K` |
| `agreement: MappingAgreement or None` | against a direct extraction: `reference: str` (e.g. DEVSIM threshold extraction `source_curve_id`), `dVth_direct_V`, `dVth_mapped_V`, `residual_V`, `tolerance_V` (from config), `passed: bool` |
| `status`, `model_level` | `model_level` F1 unless `agreement.passed` and the direct extraction is F2, then F2 |

### Invariants

- **M1** The record exists only if the source `FieldResult.coupling_status` is OK and `alpha_g` is present and finite and non-zero; otherwise status `FAILED`/`NONCONVERGED` and every numeric field None.
- **M2** `agreement is None` means "not validated": the record is F1 and consumers must label results `F1-informed F0` (as `COMPACT_MODEL.md` section 3), never F2.
- **M3** `passed` is True exactly when `abs(residual_V) <= tolerance_V`; a failed agreement does not delete the record, it sets `validated: false` and blocks upgrade to F2. Negative results are preserved.
- **M4** Validity range is mandatory: a mapped shift outside `linear_range_dP_C_per_m2` or off the recorded bias point is flagged `extrapolated` by the consumer, never silently applied.
- **M5** The direct extraction must come from a `ThresholdExtraction` (section 3), with the same normalization for all variants.
- **M6** The mapping is potential-based; DIBL, SS and current claims are not derived from it (ADR 0006).

## Migration plan

1. **Contract PR (types only).** Add the new classes and enums (`TransportBackend`, `TransportResult`, `ConvergenceRecord`, `DopingProfile`, `IVCurve`, `ThresholdExtraction`, `CompactParamsV2`, `BackendInfo`, `Capability`, `KVthMapping`); `CONTRACT_VERSION = "0.2.0"`; `docs/INTERFACES.md` migration row; no module changes, no behavior change.
2. **Fidelity unification PR.** `Fidelity` becomes an alias of `ModelLevel` (plus F4); manifests serialize unchanged (same strings). Snapshots must be byte-identical.
3. **Registry PR (L3).** `BackendRegistry`, probes (ngspice, DEVSIM, Gmsh), `RunManifest.backends` and `schema_version` 0.3.0 with schema and migration note; `vtrim doctor` uses the registry.
4. **Existing adapters.** `F1FiniteVolumeBackend` and `NgspiceInverterBackend` register with `electrostatics` and `circuit` capabilities and fill `BackendInfo`; goldens identical.
5. **Transport PR.** The first `TransportBackend` (per ADR 0006), optional, `unavailable` when DEVSIM is missing.
6. **Compact PR.** `CompactParamsV2` and `ThresholdExtraction`; `to_v1()` keeps E06 working.
7. **Mapping PR.** `KVthMapping` assembled in L3 from K, `alpha_g` and a direct extraction.

Each PR is single-scope, snapshot-checked, independently reviewed. **v0.1.1 consumers keep working:** all v0.1.1 types, fields and protocols remain; the only changed on-disk format is `RunManifest` (new nullable field, schema bump, `read_manifest` reads older files leniently as already done for 0.1.0).

## Versioning

`CONTRACT_VERSION` 0.1.1 to **0.2.0** (minor bump: additive types, one alias, no removal). `RunManifest.schema_version` 0.2.0 to 0.3.0 for `backends`. Any later removal of `CompactParams` v0.1.1 or the `Fidelity` alias is a separate, announced bump (1.0). `docs/INTERFACES.md` gets a migration row per PR, with the approver.

## Test plan (contract tests, one per invariant)

- T1 to T8: construct `TransportResult` with each status combination; assert arrays None iff not OK, status precedence, positivity, current-sum check (resistor benchmark), sign (resistor), fidelity floor, shape and finiteness; reject NaN.
- I1 to I5: IVCurve monotonicity, missing fixed bias, dropped-point handling (no zeros, no interpolation), suffix check, fixture label.
- X1 to X5: ThresholdExtraction per method, no-bracket and ambiguous statuses give `Vth_V None`; normalization product equals criterion current; signed p-type; unresolved `source_curve_id`; analytic check on a synthetic exponential I-V where the constant-current Vth is known in closed form.
- C1 to C7: A7 invariants unchanged; routing completeness; unverified route warning reaches the manifest; F3 requires calibration; `to_v1()` round trip; import-rule test that controllers never import `CompactParamsV2`.
- R1 to R7: registering imports no optional module (checked by `sys.modules`); a missing dependency gives `available False`; version captured not hardcoded; manifest round trip; fidelity cap.
- L1 to L5: enum equality and string identity between `ModelLevel` and `Fidelity`; minimum-rule propagation; F4 refusal.
- M1 to M6: a synthetic 1D capacitor-divider device (`ELECTROSTATICS.md` B4) where `K_1D` and `alpha_g` are known analytically, so `dVth = -dpsi/alpha_g` is checked for n and p separately for sign; out-of-range extrapolation flagged; failed agreement keeps the record with `validated: false`.
- Snapshot tests: existing goldens unchanged after each PR.
- All fixtures are labeled `is_fixture: true`.

## Open questions for the owner

1. **Approve the shape of free charge:** a new `TransportBackend` Protocol (this ADR) rather than extending `ElectrostaticsBackend.solve`. This closes A4. A rejection forces a different shape for sections 1 to 3.
2. **Fidelity vocabulary:** one `ModelLevel` with `Fidelity` as an alias, F2 meaning "transport", no new levels for TCAD or phase field, complexity recorded in a non-ordinal `ModelDetail`. Or add sub-levels?
3. **CompactParams migration:** new `CompactParamsV2` with `to_v1()` (this ADR), versus changing `CompactParams` in place with a breaking bump. When should `CompactBackend.extract` switch to V2?
4. **Manifest bump:** accept `RunManifest` 0.3.0 with `backends`, and the registry living in L3?
5. **Sign convention for p:** confirm `dVth = -dpsi/alpha_g` for both polarities with signed Vth, to be checked by the analytic test, or require per-polarity sign storage as proposed.
6. **Who sets the tolerances** (current-continuity, mapping agreement, linear range)? They come from the experiment configs; the owner decides whether any have contract-level defaults (proposal: none).
7. **Criterion current I0 and W_eff normalization** (unresolved, `COMPACT_MODEL.md` section 5) must be frozen in config before any `ThresholdExtraction` is reported.
8. **Quantum corrections:** `TransportOptions.quantum_correction` default `none`; confirm classical F2 is acceptable for the first release and that confinement is labeled a limitation.
9. **Approver of record** while H-05 is open: project lead, as now.

## Consequences

- Transport, I-V and threshold evidence get typed, status-bearing homes; free charge is no longer deferred.
- Every result states its backend id and version, and fidelity cannot be upgraded by simulator complexity.
- Cost: about seven small PRs, a registry, and a manifest bump. Existing consumers are untouched until they opt in.
- Nothing here is a scientific result.
