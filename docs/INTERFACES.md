# Interfaces and data contracts

**Status: draft v0.1, not frozen.** The integration owner freezes v0.1 at gate G1 (Dec 12), before parallel implementation. After the freeze, any change needs owner approval and a migration note below.

Source of truth: [`src/vtrim/core/interfaces.py`](../src/vtrim/core/interfaces.py) (runtime types) and [`schemas/`](../schemas/) (on-disk formats).

## Conventions
- **SI everywhere internally:** m, V, C/m², V/m, F, s, K. Convert nm / mV / µC·cm⁻² / MV·cm⁻¹ only in config loading and display (`vtrim.core.units`).
- **Signed Vth:** Vth_n > 0, Vth_p < 0. Never mix with magnitudes.
- **Missing = `None`** with a `SimStatus`, never `0`.
- **Stable identifiers:** terminals `logic_gate`, `trim_n`, `trim_p`, `trim_shared`, … and transistor ids from the netlist map.
- **Array shapes are explicit:** `coords_m (n_nodes, 2)` in `(x, y)` order; `E_V_per_m (n_cells, 2)`; `K (2, 2)` ordered `[n, p]`.

## Backend protocols
| Protocol | Signature | Owner |
|---|---|---|
| `ElectrostaticsBackend` | `solve(geometry, bias, polarization) -> FieldResult` | A |
| `FerroelectricBackend` | `program(state, pulse, field, temperature_K) -> PolarizationState` | B |
| `CompactBackend` | `extract(device, field, state) -> CompactParams` | A + C |
| `CircuitBackend` | `simulate(circuit, devices, stimulus) -> CircuitResult` | C |
| `Controller` | `choose(history, budget) -> ProgrammingAction` | D |

## Payloads
| Contract | Required payload |
|---|---|
| `Geometry` | mesh coords (m), cells, region ids, material map, terminal tags, coordinate frame |
| `FieldResult` | `phi_V`, `E_V_per_m`, terminal charge (C/m), `K_V_m2_per_C`, residuals, model level, status |
| `PolarizationState` | domain states and weights, `P_C_per_m2`, last update (s), pulse count, model id |
| `CompactParams` | signed `Vth_V`, model card ref, fitted params, capacitance (F), validity range, model level |
| `CircuitResult` | `time_s`, node voltages, supply currents, decision (+1/−1/None), status, logs |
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

Parameter classifications: `literature · measured · derived · fitted · assumed · design_target · unresolved`. `Parameter.si()` refuses `unresolved`. It refuses `assumed` unless `allow_assumed=True`, in which case the run must be labeled an assumed scenario.

Run statuses: `not_run · running · passed · partial · failed · unavailable`.

## Migration log
| Date | Version | Change | Approved by |
|---|---|---|---|
| 2026-12-03 | 0.1.0-draft | Initial contracts from spec §12–13 | pending |
