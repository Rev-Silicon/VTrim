# ADR 0002: Resolve multi-electrode and failure semantics before freezing interfaces v0.1

- **Status:** proposed
- **Date:** 2026-12-03
- **Decision owner:** workstream E owner (unassigned)

## Context

Gate G1 requires the runtime contracts in `src/vtrim/core/interfaces.py` to be frozen before
the Poisson, ferroelectric and circuit implementations proceed independently. The draft types
pass the scaffold tests, but several required configurations cannot be represented without
implicit conventions:

- B0 and B1 have no ferroelectric state, V2 has one shared state, and V1 has two independently
  programmable states. `ElectrostaticsBackend.solve` and `CompactBackend.extract` currently
  require exactly one `PolarizationState`.
- `FieldResult.K_V_m2_per_C` is documented as a fixed 2 x 2 matrix. V2 has one independent
  trim control and therefore requires a 2 x 1 matrix; B0 and B1 have no trim-control axis.
- Architecture requires stateless backends and exact state serialization, but
  `PolarizationState` cannot carry a population identity or model-specific cumulative state.
- `FerroelectricBackend.program` cannot return a failure status without either raising or
  returning a plausible state. `CompactParams` has the same problem when extraction fails.
- `CircuitResult.logs` is typed as strings while its documented payload includes an integer
  process return code.
- `CompactParams.polarity` and `ProgrammingAction.stop_reason` accept arbitrary strings, so
  invalid values are not rejected by the shared contract.

Freezing the existing shape would force incompatible workarounds into separate modules and
create a migration immediately after parallel work starts.

## Proposed decision

Make one pre-freeze contract correction, with no physics implementation in the same change:

1. Represent device polarization as `tuple[PolarizationState, ...]`, keyed by each state's
   unique `electrode_id`. Use an empty tuple for devices without a ferroelectric region, one
   state for V2, and two states for V1. Both electrostatics and compact protocols consume the
   collection.
2. Add row and column identifiers beside `K_V_m2_per_C`. Require matrix shape
   `(len(K_rows), len(K_columns))`; use rows `("n", "p")` and electrode-id columns. Keep the
   matrix `None` only when coupling was not requested or could not be produced. Add a separate
   coupling status: `None` means not requested; a `SimStatus` records the requested extraction
   outcome without overwriting the status of an otherwise valid field solve.
3. Make `PolarizationState` self-contained by adding a population hash and an explicitly
   serialized model-state mapping. Do not permit a backend-only cache to be the authoritative
   state.
4. Add a `FerroelectricResult` wrapper containing `state: PolarizationState | None`,
   `status: SimStatus`, and diagnostics. Add `status: SimStatus` to `CompactParams`.
5. Add typed `TransistorPolarity` and `StopReason` enums. A programming action must contain
   exactly one of a pulse or a stop reason.
6. Move the simulator return code to `CircuitResult.return_code: int | None`; keep `logs` for
   named text streams and the generated deck.
7. Require callers to provide `Bias.temperature_K` explicitly. Temperature is a scientific
   input, not a silent default.

The implementation must enforce collection uniqueness, array shapes, valid domain states,
normalized nonnegative weights, pulse-budget bounds, and action exclusivity at construction.
Failures remain explicit statuses with `None` payloads where applicable.

## Compatibility and migration

These changes occur before the first freeze, so the resulting contracts become v0.1.0 rather
than a post-release migration. Update the pending v0.1.0 row in `docs/INTERFACES.md` with the
human approver and the final field names. If the team instead freezes the current draft, this
ADR is rejected and every later change requires a version bump and migration note.

No device, material, experiment or manifest schema changes are implied by this ADR. A future
on-disk polarization-state schema requires its own reviewed issue if state files cross module
or release boundaries.

## Acceptance criteria for the freeze PR

- A named workstream E owner approves the final field names and protocol signatures.
- Unit tests construct valid zero-, one- and two-electrode inputs and reject duplicate
  electrode ids.
- Unit tests cover V1's 2 x 2 and V2's 2 x 1 coupling matrices and reject mislabeled shapes.
- Unit tests reject invalid polarities, stop reasons, domain states, weights, budgets and
  pulse/stop combinations.
- Protocol-conformance fixtures cover successful, unavailable and failed backend results.
- `docs/INTERFACES.md` records v0.1.0 as frozen with the approver and date.
- `make check` passes. No solver, FE law, compact model or ngspice behavior is implemented in
  the freeze PR.

## Alternatives considered

- **Freeze the existing draft:** rejected as the recommendation because it cannot represent
  the committed device variants without undocumented sentinel states or fake matrix columns.
- **Use dictionaries for all state and coupling payloads:** flexible, but it weakens stable
  ordering and shape checks. Ordered tuples plus explicit axis labels keep numeric operations
  reproducible.
- **Keep cumulative FE state inside backend instances:** conflicts with stateless backend
  architecture and makes exact save/reload behavior depend on hidden process memory.
- **Raise exceptions for all model failures:** exceptions remain appropriate for programmer
  errors and invalid inputs; expected nonconvergence, unavailability and breakdown scenarios
  must be data statuses.

## Consequences

- Parallel implementations start from contracts that cover B0/B1/V1/V2 without private
  conventions.
- The freeze PR is larger than changing only the documentation, but it prevents immediate
  cross-workstream migrations.
- The team must assign the integration owner before G1 can be declared complete.
