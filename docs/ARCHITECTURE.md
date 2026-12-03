# Architecture

One monorepo and one import graph. Modules are replaceable behind the typed contracts in [`src/vtrim/core/interfaces.py`](../src/vtrim/core/interfaces.py) (see [INTERFACES.md](INTERFACES.md)).

## Data flow

```mermaid
flowchart TD
  CFG["configs/ + schemas/<br/>geometry, materials (SI, provenance, fidelity)"] --> ES
  ES["electrostatics<br/>ElectrostaticsBackend.solve → FieldResult (φ, E, Q, K)"] --> FE
  FE["ferroelectric<br/>FerroelectricBackend.program → PolarizationState"] --> CM
  ES --> CM["compact<br/>CompactBackend.extract → CompactParams (signed Vth)"]
  CM --> CIR["circuit<br/>CircuitBackend.simulate → CircuitResult"]
  CIR --> CAL["calibration<br/>Controller.choose(history, budget) → ProgrammingAction"]
  CAL -. "program retained state" .-> FE
  CAL --> RUN["experiments runner<br/>paired MC, baselines, manifests"]
  RUN --> AN["analysis<br/>statistics, metrics, figures"]
  AN --> DEMO["apps/demo<br/>reads artifacts only"]
```

The dashed edge is the only feedback path: reprogramming the retained material state. The **runner** owns orchestration and state transitions. Backends are stateless functions of their inputs.

## Packages

| Package | Responsibility | Workstream | Depends on |
|---|---|---|---|
| `core` | contracts, units, provenance, manifests, config validation | E | nothing in VTrim |
| `device` | geometry, materials, mesh | A | core |
| `electrostatics` | Poisson, capacitance, coupling K; backends `scipy_solver`, `devsim_solver`, `tcad_import` | A | core, device |
| `ferroelectric` | Preisach state, pulses, optional Landau–Khalatnikov | B | core (+ LocalField from electrostatics output) |
| `reliability` | retention, endurance, variability scenarios | B | core, ferroelectric |
| `compact` | transistor model, threshold extraction | A + C | core (consumes FieldResult) |
| `circuit` | netlist generation, ngspice runner, measurements, inverter, sense amp | C | core, compact |
| `calibration` | controller, pulse search, verification | D | core (observations only) |
| `experiments` | runner, Monte Carlo, sensitivity, baselines, registry | E | all domains |
| `analysis` | statistics, metrics, plotting | E | core |
| `apps/demo` | Streamlit viewer | E | analysis, core (artifacts only) |

### Import rules (enforced by `tests/unit/test_import_rules.py`)
1. `core` imports no domain module.
2. Physics packages (`device`, `electrostatics`, `ferroelectric`, `compact`) never import UI libraries.
3. `calibration` never imports `reliability.variability` or `experiments`, so the controller cannot see latent mismatch.
4. Compact consumes solver outputs, circuit consumes compact parameters, and the controller sees measurements. Only the runner wires them together.

## Execution modes
| Mode | Electrostatics | FE | Compact | Circuit |
|---|---|---|---|---|
| **MVP** (default, open-source, CPU) | SciPy sparse FV | Preisach relay | surrogate MOS + VTO shift | ngspice |
| **Enhanced** | DEVSIM drift-diffusion or TCAD import | Preisach (+ LK) | transport-extracted / BSIM-CMG | ngspice |
| **Demo** | saved artifacts or bounded live run | ← | ← | ← |

Optional backends are lazy-loaded and return `SimStatus.UNAVAILABLE` when missing.

## Toolchain
Python 3.12 · uv (locked) · NumPy/SciPy · Pydantic + JSON Schema + YAML · pytest, Ruff, mypy (strict) · Matplotlib, Streamlit · ngspice · optional Gmsh, DEVSIM, BSIM-CMG · GitHub Actions on Ubuntu.

## CI gates
| Gate | Runs | Workflow |
|---|---|---|
| Every PR | ruff, mypy, pytest unit + schema validation | `ci.yml` |
| Simulation smoke | small mesh, pulse cycle, ngspice inverter/latch, calibration fixture | `smoke.yml` (manual + nightly) |
| Nightly / manual | mesh refinement, paired MC, baseline regressions | `smoke.yml` (`full` input) |
| Release | clean-checkout reproduction, artifact hashes | manual, at G6 |

## Run artifacts
`results/<run_id>/` contains: `manifest.json` (written atomically), the resolved config, environment info, input netlists/meshes, stdout/stderr, numeric data (NPZ/HDF5/CSV), figures and checksums. Large bundles go to GitHub Releases with hashes, not into git.
