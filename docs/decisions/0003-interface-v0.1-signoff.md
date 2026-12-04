# ADR 0003: Sign-off of interfaces v0.1: accept ADR 0002 with amendments

- **Status:** proposed, awaiting human approval
- **Date:** 2026-12-04
- **Decision owner:** interim integration owner (to be named; see `research/OPEN_QUESTIONS.md` H-05)
- **Supersedes:** nothing. This ADR amends [ADR 0002](0002-interface-v0.1-freeze.md).

## Context

ADR 0002 proposed seven pre-freeze corrections to `src/vtrim/core/interfaces.py`. Since then, four implementations have merged against the *draft* contract:
- polarization in the F1 solver (PR #2),
- F1 coupling extraction (PR #3),
- the Preisach FE model (PR #4),
- the ngspice runner (PR #5).

Each one reported gaps the draft cannot express. Recording a decision on every gap now avoids private conventions spreading further before the E06 sense-amp and E07 calibration work starts.

## Decision

**1. Accept ADR 0002 items 1–7 as written.** These are: polarization as a tuple of states keyed by `electrode_id`, a labeled K shape with a coupling status, a self-contained `PolarizationState` (population hash and serialized model state), `FerroelectricResult` and `CompactParams.status`, the `TransistorPolarity` and `StopReason` enums, `CircuitResult.return_code`, and an explicit `Bias.temperature_K`.

**2. Amendments: additional fields reported by the implementations.**

| # | Change | Source | Recommendation | Rationale |
|---|---|---|---|---|
| A1 | `FieldResult.K_quantity: CouplingQuantity` enum `{channel_potential, threshold_voltage}`; doc K as "[Δψ or ΔVth] = K·ΔP" | PR #3 | **Accept** | F1 extracts potential leverage (K_psi), not ΔVth. Today the contract mislabels it, and that would let a later stage misread an F1 result as a Vth claim. |
| A2 | `FieldResult.K_singular_values: FloatArray \| None`, `K_condition_number: float \| None` | PR #3 | **Accept** | Conditioning decides whether independent n/p trim is feasible (spec §06). It belongs with K, not in logs. |
| A3 | `Geometry.electrode_regions: Mapping[str, tuple[int, ...]]`, electrode id → polarized region ids | PR #2 | **Accept** | Maps each `PolarizationState` to cells. The trim→channel normal stays a derived device-module function, not stored data. |
| A4 | Free charge / doping input to `ElectrostaticsBackend.solve` | PR #2 | **Defer to F2** | F1 runs with ρ_free = 0. The solver already accepts it as an optional argument outside the Protocol. Add it to the contract with transport. |
| A5 | `LocalField.E_domain_V_per_m: FloatArray \| None` (per-domain field) | PR #4, FERROELECTRIC §13 | **Accept, optional** | Lets a nonuniform film field drive domains without changing the scalar default. |
| A6 | `LocalField.dE_dP` (depolarization feedback) | PR #4 | **Defer** | Only needed for self-consistent depolarization, which is deferred in E02. Revisit with E09. |
| A7 | `CompactParams`: replace free-form `fitted` keys for Vth terms with `Vth_nominal_V`, `dVth_mismatch_V`, `dVth_trim_V`; keep `Vth_V` = their sum | METHODOLOGY §0, PR #5 | **Accept** | Mismatch and trim must stay separable in netlists and analysis. PR #5 already composes `vto = nominal + mismatch + trim`. |
| A8 | `Stimulus.noise_seed: int \| None` | METHODOLOGY §0, PR #5 | **Accept** | Transient-noise offset runs must be reproducible and paired. |
| A9 | `CircuitConfig.simulator_options: Mapping[str, str]` | METHODOLOGY §0, PR #5 | **Accept** | Convergence options change results, so they must be recorded with the run. |
| A10 | `CircuitResult.metrics: Mapping[str, float \| None]` | PR #5 | **Accept** | Extracted sweep metrics (switching threshold, gain, delay) are `None` with a status when extraction fails. |
| A11 | `Observation.detail: str \| None` (diagnostic text; the machine-readable cause stays in `status`) | METHODOLOGY §0 | **Accept** | Explains invalid measurements without inventing new status values. |
| A12 | `StopReason` values: `success, pulse_limit, exposure_limit, saturation, no_improvement, measurement_invalid, verify_failed, sim_failure` | METHODOLOGY §0 | **Accept** | Extends ADR 0002 item 5 with the stop conditions the controller design needs. |

**3. Amend ADR 0002's acceptance criteria.** Implementations now exist, so the freeze PR may adapt existing modules to the new types **mechanically**. It must change no physics or circuit behavior, and every existing physics, unit and smoke test must pass unchanged, apart from constructor updates. New behavior, such as consuming the per-domain field, goes in later PRs.

**4. Version.** The result is frozen as **v0.1.0**. After the freeze, every contract change needs a version bump, owner approval and a migration-log row in `docs/INTERFACES.md`.

## Not decided here (needs people)

- Naming the integration owner (H-05). Until then the user acts as interim approver.
- On-disk schema for serialized FE state: per ADR 0002, it needs its own issue if state files cross module or release boundaries.

## Acceptance criteria for the freeze PR

- All ADR 0002 criteria, as amended by decision 3.
- Unit tests for A1 (K_quantity is required whenever K is set), A2 (singular values match K), A3 (unknown region ids rejected), A7 (Vth_V equals the sum of its terms within 1e-15), A10 and A12.
- `docs/INTERFACES.md` lists every field above with the approver and date. `scripts/check.py` passes, and the smoke workflow passes on the PR branch.

## Consequences

- E06/E07 build on contracts that express separable mismatch/trim, reproducible noise and explicit stop reasons.
- An F1 coupling result can no longer be mistaken for a Vth shift at the contract level.
- The freeze PR touches the four merged modules, mechanically only.
