# ADR 0005: Contract v0.2 proposal: transport, I-V, threshold extraction, compact v0.2, backend registry

- **Status:** accepted as the direction for contract v0.2 (project lead, 2026-12-05). Each implementing PR that changes `src/vtrim/core/interfaces.py`, `schemas/` or RunManifest still needs project-lead approval of its interface diff and a migration note in `docs/INTERFACES.md`.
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
| `terminal_current_A` or `terminal_current_A_per_m` | `Mapping[str, float]`, A or A/m | signed current **into** the device through each named contact. Exactly one of the two is present: `terminal_current_A_per_m` for 2D data (per unit depth, A10 suffix rule: the suffix states the unit), `terminal_current_A` for 3D or lumped data. No separate boolean flag |
| `convergence` | `ConvergenceRecord` | below |
| `status`, `model_level` | enums | as elsewhere |
| `backend` | `BackendInfo` | section 5; **injected by L3** and passed to the backend as data, because L1/L2 read no environment (ADR 0004) |

`ConvergenceRecord`: `converged: bool`, `iterations: int >= 0`, `residual_norm: float | None`, `update_norm_V: float | None`, `continuation: tuple[float, ...]` (bias steps used), `condition_estimate: float | None`.

### Invariants (strict)

- **T1 Status precedence.** `TransportResult.status` is OK exactly when `field.status` is OK and `convergence.converged` is True. If `field.status` is not OK, the result status equals it; otherwise a non-converged solve is `NONCONVERGED`, a missing tool `UNAVAILABLE`, a time limit `TIMEOUT`, any other `FAILED`.
- **T2 Null on failure.** `n_per_m3`, `p_per_m3`, `phi_n_V`, `phi_p_V` and the terminal-current mapping (either spelling) are `None` exactly when `status` is not OK; their arrays are then absent, never zeros. `convergence` is always present, so failure evidence survives.
- **T3 Positivity and finiteness.** When OK, `n_per_m3 >= 0`, `p_per_m3 >= 0`, all arrays finite and of shape `(n_nodes,)`; the contact name set of the terminal-current mapping equals the geometry's contact tags.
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
| `currents_A` or `currents_A_per_m`: `Mapping[str, FloatArray]` | A or A/m, shape `(n,)` | named series (`id_A`, `ig_A`, `is_A`, or `id_A_per_m` ... for 2D data); signed per T5. Exactly one of the two mappings is present; the suffix, not a flag, states the unit (A10) |
| `temperature_K: float` | K | required, `> 0` |
| `status: SimStatus` | | |
| `point_status: tuple[SimStatus, ...]` | | per bias point; **always full length `n`** (see I1) |
| `model_level: ModelLevel`, `backend: BackendInfo` | | |

Invariants:
- **I1 Gaps are explicit, never dropped.** `sweep_V` always keeps the full requested grid and `point_status` has one entry per point. Series are `None` (the whole mapping) only when no point converged. For a partially converged sweep the curve `status` is `NONCONVERGED` and every series is stored as a **masked array** (mask True at gap points, `valid_mask` is its complement, length `n`). The data under a mask is never a value: it is not 0, NaN or an interpolation, and the contract forbids reading it. Where a backend cannot supply a masked array, the documented fallback is a sentinel (a fixed out-of-domain bit pattern) that the constructor and every accessor **reject on read** with an error rather than returning it. **Required test:** build a curve with gaps, then assert that every consumer path (extraction, plotting, export, manifest roll-up, summary statistics) either skips masked points or raises, and that no gap value ever reaches an output; a gap value appearing in any output fails the test. This replaces the earlier "exclude failed points" wording, which hid gaps from bracketing logic.
- **I2** At least two points when OK; `sweep_V` finite and monotone in `direction`; `valid_mask` all True when `status` is OK.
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
| `n_gap_points: int` | | gaps in the source curve (X1a) |
| `config_hash: str` | | hash of the tolerance and normalization config in force (section 7, P1) |
| `status: SimStatus` | | `NO_BRACKET` when the criterion is never crossed on valid points, `BRACKET_BLOCKED_BY_GAP` when the only crossing is across a gap, `AMBIGUOUS` when it is crossed more than once or a gap could hide a second crossing |
| `model_level` | | min over inputs |

Invariants:
- **X1** `Vth_V` is None exactly when `status` is not OK; no zero default (matches `COMPACT_MODEL.md` section 5).
- **X1a No bracketing across a gap.** The two samples of a constant-current bracket (and every point of a fit window) must be adjacent grid points with `valid_mask` True. If the criterion is crossed only across a gap, extraction returns `Vth_V = None` with status `BRACKET_BLOCKED_BY_GAP`, a reason **distinct from** `NO_BRACKET` (the criterion is never crossed on a fully valid curve). Extraction over the **whole sweep** checks gap adjacency: an OK result requires that no gap lies where it could hide a second crossing, that is, the valid points on either side of every gap must lie on the same side of the criterion; otherwise the status is `AMBIGUOUS` (or `BRACKET_BLOCKED_BY_GAP` if the only candidate crossing is gap-adjacent). A gap far from the crossing and between same-side points does not block extraction, but a gap between points on opposite sides is exactly a possible hidden crossing and does. If an implementation cannot apply the whole-sweep check, this is listed as a limitation of the extraction and the record is capped at status `AMBIGUOUS`. The curve's gap count is copied into the record (`n_gap_points`).
- **X2** For `constant_current`, `criterion_current_A` and `normalization` are present; for the other methods they are None and `fit_window_V` and `residual` are required.
- **X3** Signed convention: p-type extraction uses `|Id|` with signed `Vgs < 0`, and reports signed `Vth_V < 0`.
- **X4** `source_curve_id` resolves in the same run (L3 check). A curve with status OK is extracted normally. A `NONCONVERGED` curve (gaps) is extracted under X1a: a clean bracket may yield OK, otherwise `BRACKET_BLOCKED_BY_GAP` or `AMBIGUOUS`. A curve with no usable points, or one that does not resolve, gives `FAILED`. I1 and X4 together imply the null-on-failure rule is applied per extraction, not per curve.
- **X5** BSIM-CMG operating-point `VTH` is never stored here (different criterion; `COMPACT_MODEL.md` section 5).
- **X6 Frozen normalization.** The I0 and `W_eff` normalization is frozen in config before any extraction is run; the `config_hash` in the record is the hash of that frozen config. A change after runs exist is a recorded deviation (section 7, P2), not a silent edit.

## 4. CompactParams v0.2

### Decision (proposed)

Introduce `CompactParamsV2` (new class) and keep `CompactParams` v0.1.1 unchanged. A converter `CompactParamsV2.to_v1()` exists for consumers that only need Vth, and it is **not silently lossy**: it returns a non-OK status (or raises `LossyConversion`) and no `CompactParams` if any of the following holds: any `trim_effects` quantity is nonzero or non-None; any route in `routing` has `verified: false` (e.g. `DELVTRAND`); `model_level` is F3 (v0.1.1 has nowhere to carry `calibration`); `geometry` or `model` carry information a v1 consumer would silently ignore and a flag requires it. When the conversion is allowed, the result records what was dropped (`dropped_fields: tuple[str, ...]`, possibly empty) in the consumer's manifest warnings; `CompactBackend.extract` keeps returning v0.1.1 until a consumer migrates (open question 3). This preserves A7 invariants exactly.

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
- **R2 Probe purity.** Probes read the environment only in L3 (ADR 0004 section 1). L3 injects `BackendInfo` into jobs and backends; L1/L2 read no environment and receive it as data.
- **R3 Version capture.** `version` comes from the tool (e.g. its `--version` or package metadata), never from a hardcoded string; `None` is allowed and recorded.
- **R4 Manifest.** `RunManifest` gains `backends: list[BackendInfo] | None` (None = not captured). It bumps `schema_version` and needs a schema update, a migration note and a **golden manifest test** (a committed 0.3.0 manifest round-tripped byte-for-byte, plus a 0.2.0 file read leniently) in the implementation PR (RunManifest 0.3.0).
- **R5 Jobs.** A job whose required capability is unavailable raises `JobUnavailable(reason)` (ADR 0004 section 3); the run status rolls up as defined there, never upgraded.
- **R6 Commercial tools.** Commercial TCAD or licensed model cards are future optional adapters: registered by id with `optional_dependency` and probed; no decks, cards, or outputs are committed (AGENTS.md).
- **R7 Fidelity cap by backend.** A backend declares the highest `model_level` it can produce; the registry refuses to label above it.

## 6. Unify ModelLevel and Fidelity

### Problem

`ModelLevel` (`interfaces.py`, F0 to F3) and `Fidelity` (`results.py`, F0 to F4, the last unused) carry the same values with the same strings, and `RunManifest.model_fidelity` uses the second while results use the first.

### Decision (proposed)

One enum `ModelLevel` in `core/interfaces.py` (L0), with `Fidelity` kept as a **deprecated alias** (`Fidelity = ModelLevel`) for one minor version. **Contract-change note:** `ModelLevel` today has F0 to F3 only and `Fidelity` has F4. Making them one enum with F4 adds a member to an L0 enum, which is **not purely additive** (exhaustive matches, schemas and snapshots over `ModelLevel` are affected). This ADR therefore proposes **dropping F4 from the unified enum** (no current backend can produce it, L5), so unification is an alias with identical members F0 to F3. **Dropping `F4_EXPERIMENTAL` from `Fidelity` in `core/results.py` is itself a removal** (a member of an existing public enum), and is called out as such for the owner, not hidden inside the alias. Mitigation checked in the repository on 2026-12-05: `schemas/run_manifest.schema.json` line 16 lists `F4_experimental` among the allowed `model_fidelity` values and **keeps it as a permissive superset** (old manifests still validate; nothing is written with it), and nothing under `src` references F4 other than the enum member itself in `results.py`. If the owner wants F4 retained, it is listed as an explicit contract change needing approval (open question 2) with its own migration row and a check that no `ModelLevel` consumer matches exhaustively. Members:

| Level | Meaning | Not allowed to claim |
|---|---|---|
| F0 surrogate | analytical or assumed-parameter | device performance, I-V |
| F1 electrostatic | fixed-charge field, coupling | I-V, SS, DIBL |
| F2 transport | self-consistent carriers and current within simulated assumptions (any simulator or dimensionality) | agreement with silicon |
| F3 calibrated | fitted to external evidence with uncertainty (`CalibrationProvenance`, C4) | |

### Rules

- **L1 F2 means "transport"**: it requires a `TransportResult` or an IVCurve from a transport backend (T6). It does not mean "more detailed geometry".
- **L2 More complex simulator does not raise the validation class.** A phase-field FE model, 3D TCAD or a BSIM-CMG card is still F2 unless fitted to external data (F3). Complexity is recorded in `BackendInfo` and a new, **non-ordinal** `ModelDetail` tag (e.g. `dimensionality: 2d_transverse | 2d_longitudinal | 3d`, `physics: classical | quantum_corrected`, `fe_model: preisach | phase_field`), not in the level.
- **L3 No new levels** for TCAD or phase field. If the owner prefers sub-levels, a suffix field on `ModelDetail` is used; the ordinal comparison stays F0 < F1 < F2 < F3.
- **L4 Propagation.** A result's level is the minimum over inputs (`COMPACT_MODEL.md` PE-C6): enforced where results are combined (compact extraction, circuit simulation, manifest roll-up); the runner refuses to label above the minimum.
- **L5 F4** is not in the proposed enum (above). If the owner adds it, no current backend may produce it and the registry (R7) refuses it.

## 7. K to delta-Vth mapping record

Codex research note, local branch `docs/kpsi-threshold-mapping`, unmerged (`research/KPSI_THRESHOLD.md`). Used here as unreviewed input, not as evidence. The ADR restates only what it needs.

### Relations (derived; signs explicit)

Define `psi` as the **electrostatic potential** of the channel metric of tier i (M1, M2 or M3, `ELECTROSTATICS.md` section 9), in volts, the same quantity for n and p (not a barrier-equivalent or energy). `alpha_g,i = d psi_i / d V_g` (A14), dimensionless. The gate-equivalent threshold shift is

    dVth,i = -dpsi_i / alpha_g,i,        Vg_eff = Vg - dVth

(`dVg,eq` is retired as a name; there is one symbol, `dVth`.) Reading: a rigid `+dpsi` at fixed gate bias is reproduced by raising the gate voltage by `dpsi/alpha_g`, so the threshold moves by `-dpsi/alpha_g`.

**Sign for n and p (answers open question 5).** With `psi` the electrostatic potential and Vth signed, the same form holds for both polarities: a rigid `+dpsi` lowers the electron barrier (Vth_n decreases) and raises the hole barrier (Vth_p becomes **more negative**, so `|Vth_p|` increases). Both are `dVth = -dpsi/alpha_g < 0` for `dpsi/alpha_g > 0`. The Codex note reaches the same signed result for a thermionic weak-inversion argument. Therefore the contract **requires `sign_applied = +1`** for every row (meaning "the form above, unmodified"). `sign_applied` is therefore a **guard** and is always +1 in a valid record; it exists so that a changed definition cannot pass unnoticed. A row with `sign_applied = -1`, or any row whose `psi` is not the electrostatic potential (for example a barrier-equivalent `psi` for p, as in M3's opposite exponent), is a **metric change**: it must be flagged `metric_changed: true`, named in `K_metric`, and cannot be consumed as an n/p-uniform record. Conversion to `|Vth_p|` or to `V_SG` reverses the reported sign at the user-facing boundary only, never inside the record.

With `K_psi` (K_quantity channel_potential, A1), `dpsi = K_psi dP` and the multivariable form is

    dVth = -diag(alpha_g)^-1 * K_psi * dP

with rows ("n", "p") in the order of `K_rows`, columns electrodes in `K_columns`; `dP` in C/m^2 along n_tc (A1); `K_psi` in V m^2 / C; `alpha_g` dimensionless, shape `(len(K_rows),)`.

**Scope of the diagonal form.** `diag(alpha_g)^-1` treats each row as responding to its own gate sweep and ignores multi-gate Jacobian coupling. Where several gates or tiers constrain the same currents, the exact relation uses the full current-to-gate Jacobian, `dVg = -J_g^-1 J_P dP` (Codex note). A shared trim (V2) gives one voltage control and can set at most one first-order combination of thresholds; two V1 columns may be near-collinear. The record therefore carries the **singular values** of the mapped matrix `K_Vth` (`K_Vth_singular_values`) and compares them with the numerical uncertainty and reachable pulse steps; a singular value below its uncertainty is reported as a null direction with status, not as controllable.

### Record: `KVthMapping`

| Field | Semantics |
|---|---|
| `K_rows`, `K_columns` | labels copied from the source `FieldResult` |
| `K_Vth_V_m2_per_C` | the mapped matrix `-diag(alpha_g)^-1 K_psi`, shape as K |
| `K_Vth_singular_values` | singular values of the mapped matrix (V m^2/C), with their uncertainty |
| `sign_applied: int` per row | must be +1 (see above); -1 only with `metric_changed: true` |
| `K_metric: PsiMetric`, `alpha_g_source: str` | `K_metric` **names the psi metric**: `area_mean` (M1/M2 area-mean psi) or `flux_weighted_psi_eff` (thermionic-flux-weighted, `psi_eff = s U_T ln sum_k w_k exp(s psi_k/U_T)`, s = +1 electrons, -1 holes, weights and path stated). `alpha_g_source`: finite difference in V_g, with step. `flux_weighted_psi_eff` is still a potential (a log-sum-exp of electrostatic potentials), so using it is **not** a `metric_changed` event. `area_mean` is **invalid for non-uniform paths**; the record then must use `flux_weighted_psi_eff` or carry status `FAILED`. Measurable test: the relative spread of psi over the carrier-carrying path, `(max - min) / |mean|` (or the absolute spread in units of `U_T` where the mean is near zero), compared with a **threshold fixed in the tolerance config before runs**; spread above it makes `area_mean` invalid. The threshold is not set here; if the owner does not fix one, the choice of metric is a labelled judgement call |
| `validity: MappingValidity` | `linear_range_dP_C_per_m2: tuple[float, float]` per column, `bias_point_V: Mapping[str, float]` (gate and drain bias at which K and `alpha_g` were taken), `temperature_K`, and **`trim_read_condition`**: enum `grounded`, `clamped`, `floating` (with the absolute trim voltage and source reference for `clamped`, and the isolation history and conserved free charge for `floating`). A finite clamp or a floating trim changes screening and the state read; a record is valid only for the read condition it names |
| `agreement: MappingAgreement or None` | against a direct extraction: `reference: str` (e.g. DEVSIM threshold extraction `source_curve_id`), `dVth_direct_V`, `dVth_mapped_V`, `residual_V`, `tolerance_V` (from config), `passed: bool`, plus `coupling_route` (`P` or `O`, ADR 0006) and `gate_set` (the gates the direct extraction and the transverse `alpha_g` and K both used, for example top and bottom only, so the comparison is like with like), plus the **pre-registration fields below** |
| `status`, `model_level` | `model_level` F1 unless the F2 upgrade conditions M6 to M8 all hold |

**Pre-registration fields (in `agreement`):**
- `tolerance_config_hash: str`: hash of the tolerance configuration (absolute plus relative mapping tolerance, linear range, I0 and `W_eff` normalization) that was in force when the direct extraction ran;
- `config_commit_sha: str` and `run_start_time: str` (ISO 8601, UTC): the commit that holds the tolerance config and the start time of the direct-extraction run;
- `preregistered: bool`: set **by L3, not by the experiment**, and True only if L3 verifies that the commit named by `config_commit_sha` exists, contains a config whose hash equals `tolerance_config_hash`, and has a commit time earlier than `run_start_time`. Self-attestation is not accepted; if L3 cannot verify, the value is False;
- `deviation: Deviation or None`: required whenever a threshold or the normalization was changed after runs exist. It records old and new values, the reason, who approved, and the date; the record is marked `preregistered: false`.

### Invariants

- **M1** The record exists only if the source `FieldResult.coupling_status` is OK and `alpha_g` is present and finite and non-zero; otherwise status `FAILED`/`NONCONVERGED` and every numeric field None. If `alpha_g` is comparable to its uncertainty, the shift is a null with status (Codex note), not a large number.
- **M2** `agreement is None` means "not validated": the record is F1 and consumers must label results `F1-informed F0` (as `COMPACT_MODEL.md` section 3), never F2.
- **M3** `passed` is True exactly when `abs(residual_V) <= tolerance_V`; a failed agreement does not delete the record, it sets `validated: false` and blocks upgrade to F2. Negative results are preserved.
- **M4** Validity range is mandatory: a mapped shift outside `linear_range_dP_C_per_m2`, off the recorded bias point, or under a different `trim_read_condition` is flagged `extrapolated` by the consumer, never silently applied.
- **M5** The direct extraction must come from a `ThresholdExtraction` (section 3), with the same normalization for all variants. That normalization (I0, `W_eff`) is **frozen before any run** (X6); a change is a deviation, not an edit.
- **M6 No upgrade on `passed` alone.** An F1 record becomes F2 only if all hold: `agreement.passed` is True; `agreement.coupling_route` is `P`; `agreement.preregistered` is True (L3 verified the config commit predates the run); the direct extraction is itself F2 with OK status; and the `ADR 0006` precondition for an independent comparison is met (the trim charge was imposed in the transport geometry, not injected as a gate offset). If any condition fails, the record stays F1 and `passed` is informational. A passed but not pre-registered agreement is reported with its `deviation`, and the record is capped at F1.
- **M7 Separate n and p.** Agreement is established and recorded separately for n and p rows; a pass on n does not validate p.
- **M8 Quantum-confinement limit flag.** Every F2 result carries these two fields, not only mapping records: they are fields of `TransportResult` and of `IVCurve` (in `ModelDetail`, `physics: classical | quantum_corrected`), copied into `KVthMapping`, so ADR 0006 criterion 8 holds by construction. The default is `quantum_confinement: classical_only`, and `quantum_limit_flag: true` where any sheet thickness is below 4 nm (the Codex note cites strong threshold dependence below 4 nm in published RibbonFET data; the 4 nm value is a flag threshold taken from that note and is **not** a validated limit for VTrim, config-settable). The flag means the classical shift is not to be read as a quantitative threshold. Reference and trimmed states must use the same correction.
- **M9** The mapping is potential-based; DIBL, SS and current claims are not derived from it (ADR 0006).

## Migration plan

1. **Contract PR (types only).** Add the new classes and enums (`TransportBackend`, `TransportResult`, `ConvergenceRecord`, `DopingProfile`, `IVCurve`, `ThresholdExtraction`, `CompactParamsV2`, `BackendInfo`, `Capability`, `KVthMapping`); `CONTRACT_VERSION = "0.2.0"`; `docs/INTERFACES.md` migration row; no module changes, no behavior change.
2. **Fidelity unification PR.** `Fidelity` becomes an alias of `ModelLevel` (F0 to F3; F4 only if approved); manifests serialize unchanged (same strings). Snapshots must be byte-identical.
3. **Registry PR (L3).** `BackendRegistry`, probes (ngspice, DEVSIM, Gmsh), `RunManifest.backends` and `schema_version` 0.3.0 with schema and migration note; `vtrim doctor` uses the registry.
4. **Existing adapters.** `F1FiniteVolumeBackend` and `NgspiceInverterBackend` register with `electrostatics` and `circuit` capabilities and fill `BackendInfo`; goldens identical.
5. **Transport PR.** The first `TransportBackend` (per ADR 0006), optional, `unavailable` when DEVSIM is missing.
6. **Compact PR.** `CompactParamsV2` and `ThresholdExtraction`; `to_v1()` keeps E06 working.
7. **Mapping PR.** `KVthMapping` assembled in L3 from K, `alpha_g` and a direct extraction.

Each PR is single-scope, snapshot-checked, independently reviewed. **v0.1.1 consumers keep working:** all v0.1.1 types, fields and protocols remain; the only changed on-disk format is `RunManifest` (new nullable field, schema bump, `read_manifest` reads older files leniently as already done for 0.1.0).

## Versioning

`CONTRACT_VERSION` 0.1.1 to **0.2.0** (minor bump: additive types and one alias; no removal except the F4 member of `Fidelity` described in section 6, which is a removal and needs owner approval; the manifest schema keeps F4 as a permissive superset). `RunManifest.schema_version` 0.2.0 to 0.3.0 for `backends`. Any later removal of `CompactParams` v0.1.1 or the `Fidelity` alias is a separate, announced bump (1.0). `docs/INTERFACES.md` gets a migration row per PR, with the approver.

## Test plan (contract tests, one per invariant)

- T1 to T8: construct `TransportResult` with each status combination; assert arrays None iff not OK, status precedence, positivity, current-sum check (resistor benchmark), sign (resistor), fidelity floor, shape and finiteness; reject NaN.
- I1 to I5: IVCurve monotonicity, missing fixed bias, dropped-point handling (no zeros, no interpolation), suffix check, fixture label.
- X1 to X5: ThresholdExtraction per method, no-bracket, bracket-blocked-by-gap and ambiguous statuses give `Vth_V None`; a gap between opposite-side points is never bracketed; the masked-data read test (I1); normalization product equals criterion current; signed p-type; unresolved `source_curve_id`; analytic check on a synthetic exponential I-V where the constant-current Vth is known in closed form.
- C1 to C7: A7 invariants unchanged; routing completeness; unverified route warning reaches the manifest; F3 requires calibration; `to_v1()` refuses (non-OK or raises) for each of: nonzero trim effect, unverified route, F3; records `dropped_fields` otherwise; round trip on the lossless case; import-rule test that controllers never import `CompactParamsV2`.
- R1 to R7: registering imports no optional module (checked by `sys.modules`); a missing dependency gives `available False`; version captured not hardcoded; manifest round trip; fidelity cap.
- L1 to L5: enum equality and string identity between `ModelLevel` and `Fidelity`; minimum-rule propagation; F4 absent (or refused if approved).
- M1 to M9: a synthetic 1D capacitor-divider device (`ELECTROSTATICS.md` B4) where `K_1D` and `alpha_g` are known analytically, so `dVth = -dpsi/alpha_g` is checked for n and p **separately**, each with `sign_applied = +1` (a rigid +dpsi makes Vth_n lower and Vth_p more negative); a `sign_applied = -1` row without `metric_changed` is rejected; out-of-range or wrong-`trim_read_condition` use flagged; failed agreement keeps the record with `validated: false`; `passed` without `preregistered` stays F1; a post-run threshold change without a `deviation` is rejected; `area_mean` on a non-uniform path rejected; singular values reported; quantum flag set for a sub-4 nm sheet.
- Snapshot tests: existing goldens unchanged after each PR.
- All fixtures are labeled `is_fixture: true`.

## Open questions for the owner

1. **Approve the shape of free charge:** a new `TransportBackend` Protocol (this ADR) rather than extending `ElectrostaticsBackend.solve`. This closes A4. A rejection forces a different shape for sections 1 to 3.
2. **Fidelity vocabulary:** one `ModelLevel` with `Fidelity` as an alias, F2 meaning "transport", no new levels for TCAD or phase field, complexity recorded in a non-ordinal `ModelDetail`. F4 dropped (proposed) or kept as an explicit, approved L0 change? Or add sub-levels?
3. **CompactParams migration:** new `CompactParamsV2` with `to_v1()` (this ADR), versus changing `CompactParams` in place with a breaking bump. When should `CompactBackend.extract` switch to V2?
4. **Manifest bump:** accept `RunManifest` 0.3.0 with `backends`, and the registry living in L3?
5. **Sign convention for p (proposed answer):** with `psi` the electrostatic potential, `dVth = -dpsi/alpha_g` for both polarities with signed Vth, `sign_applied = +1` required, any other row flagged as a metric change; separate n and p tests. Owner to confirm.
6. **Who sets the tolerances** (current-continuity, mapping agreement, linear range)? They come from the experiment configs; the owner decides whether any have contract-level defaults (proposal: none).
7. **Criterion current I0 and W_eff normalization** (unresolved, `COMPACT_MODEL.md` section 5) must be frozen in config, and hashed, before any run whose `ThresholdExtraction` or `KVthMapping` agreement is reported (X6, M5, M6); the owner sets the freeze date.
8. **Quantum corrections:** `TransportOptions.quantum_correction` default `none`; confirm classical F2 is acceptable for the first release, with the M8 `quantum_limit_flag` (default threshold 4 nm, config) rather than prose only.
9. **Approver of record** while H-05 is open: project lead, as now.

## Consequences

- Transport, I-V and threshold evidence get typed, status-bearing homes; free charge is no longer deferred.
- Every result states its backend id and version, and fidelity cannot be upgraded by simulator complexity.
- Cost: about seven small PRs, a registry, and a manifest bump. Existing consumers are untouched until they opt in.
- Nothing here is a scientific result.

## Review changes (2026-12-05)

Reviewed before acceptance (the project lead accepted on 2026-12-05). Changes after independent review:

- Section 7: `dVg,eq` renamed `dVth`; `dVth = -dpsi/alpha_g`, `Vg_eff = Vg - dVth`; `psi` defined as electrostatic potential. Open question 5 answered: same form for n and p, `sign_applied = +1` required, otherwise `metric_changed`; separate n and p tests (M7).
- Sections 3 and 7: no F1 to F2 upgrade on `agreement.passed` alone (M6). Records carry `tolerance_config_hash`, `preregistered` and a `deviation` for post-run changes; I0 and `W_eff` normalization frozen before runs (X6, M5).
- Section 2 (I1) and section 3 (X1a, X4): failed points are kept as explicit gaps (`valid_mask`, full-length `point_status`); extraction refuses to bracket across a gap and returns null with `NO_BRACKET`. I1 and X4 now agree.
- Section 4: `to_v1()` refuses or returns non-OK for nonzero trim effects, unverified routes or F3, and records `dropped_fields`.
- Section 6: unifying `ModelLevel` and `Fidelity` is stated as not purely additive if F4 is added; F4 dropped from the proposal, kept only as an explicit approved change.
- Sections 1, 2, 5: 2D current uses `_A_per_m` names (A10); L3 injects `BackendInfo`; RunManifest 0.3.0 needs a golden test.
- Section 7, aligned with the Codex research notes: `trim_read_condition` (grounded, clamped, floating); `K_metric` names area-mean versus flux-weighted `psi_eff`; scalar diagonal form scope and singular values; `quantum_limit_flag`.

Second re-review fixes (2026-12-05, same day):

- Agreement record: added `coupling_route`, `gate_set`, `config_commit_sha`, `run_start_time`; `preregistered` is set by L3 after checking that the config commit predates the run, not by self-attestation (M6 also requires route P).
- Gaps: masked-array storage (or a sentinel rejected on read) with a required nothing-reads-it test; new status `BRACKET_BLOCKED_BY_GAP` distinct from `NO_BRACKET`; whole-sweep gap-adjacency check so a gap cannot hide a second crossing, else listed as a limitation.
- Section 6: dropping `F4_EXPERIMENTAL` from `Fidelity` is stated as a removal; the manifest schema keeps F4 as a permissive superset and `src` has no other F4 reference; leftover F4 table row and F0-to-F4 ordering removed.
- M8: `quantum_confinement` and `quantum_limit_flag` are on `TransportResult` and `IVCurve`, so every F2 result carries them.
- Section 7: `sign_applied` is a guard, always +1; flux-weighted `psi_eff` is still a potential and not a metric change; "area-mean invalid" has a measurable spread test with a pre-fixed threshold, else a labelled judgement call.
