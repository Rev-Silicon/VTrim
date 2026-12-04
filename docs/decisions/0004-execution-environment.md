# ADR 0004: Portable execution environment and layered architecture

- **Status:** proposed, pending independent review (the project lead approved the direction on 2026-12-04)
- **Date:** 2026-12-04
- **Decision owner:** Workstream E (interim approver: project lead; H-05)
- **Related:** [ADR 0001](0001-monorepo-scaffold.md), [ADR 0003](0003-interface-v0.1-signoff.md)

## Context

The permanent compute platform is not decided. Candidates are a Windows laptop with WSL2, a native Ubuntu install, the Cybertron server, or a dedicated research workstation. Today:
- simulations run in-process on one Windows laptop, and real ngspice runs only on GitHub's `ubuntu-latest`;
- the ngspice version is not pinned, and manifests do not record the environment;
- the results location, the simulator path and the timeouts are fixed in code;
- execution is serial, with no notion of where a job runs.

VTrim must produce traceable, reproducible evidence by 24 Jan 2027 without depending on any particular machine.

## Decision

### 1. Three layers with enforced boundaries

| Layer | Packages | May | Must not |
|---|---|---|---|
| **L1 Scientific models** | `device`, `electrostatics`, `ferroelectric`, `compact` (numerics) | Pure computation on contract types | Do I/O, start subprocesses, read environment variables or the clock, know about paths or hosts |
| **L2 Simulation adapters** | Protocol implementations; `circuit` (netlists, ngspice runner, measurements) | Call external simulators through an injected `SimulatorRuntime` (executable path, timeout, working directory) | Read environment variables or config files, choose hosts, import `vtrim.execution` |
| **L3 Execution infrastructure** (Workstream E) | new `vtrim.execution` (config, executors, run directories, logs, manifests), `experiments`, `cli` | Resolve configuration, schedule jobs, write artifacts | Contain scientific models or alter their inputs |

Import-rule tests in `tests/unit/test_import_rules.py` enforce the table. Only L3 reads `VTRIM_*` variables.

### 2. Configuration resolution (no hostnames anywhere)

Order of precedence: **CLI flag › environment variable › machine config file › built-in default.**

| Setting | Environment variable | Default |
|---|---|---|
| Results directory | `VTRIM_RESULTS_DIR` | `<repo>/results` |
| ngspice executable | `VTRIM_NGSPICE` | `ngspice` on `PATH` |
| ngspice timeout (s) | `VTRIM_NGSPICE_TIMEOUT_S` | 60 |
| Executor | `VTRIM_EXECUTOR` | `serial` |
| Worker count (process executor) | `VTRIM_MAX_WORKERS` | 1 |
| Machine config file | `VTRIM_CONFIG` | `~/.config/vtrim/machine.toml` (POSIX), `%APPDATA%\vtrim\machine.toml` (Windows) |
| Optional machine label | `VTRIM_MACHINE_LABEL` | unset |

The machine file is TOML, read with the standard-library `tomllib`, so no new dependency. Each resolved value is recorded in the manifest together with its source (flag / env / file / default). Hostnames are never recorded automatically; the optional label is user-chosen.

### 3. Executor interface

`Executor.submit(JobSpec) -> JobHandle` and `Executor.result(JobHandle) -> JobResult`. A `JobSpec` is fully serializable: experiment id, sample id, the target as an import path (`"module:function"`), JSON-serializable inputs or file references, a derived seed and a timeout.

| Executor | Scope |
|---|---|
| `SerialExecutor` | v0.1, the default |
| `ProcessExecutor` (local multiprocessing, `spawn` start method for Windows) | interface-ready in v0.1, implemented when E08 needs it |
| SSH, Slurm | optional future plugins: same `JobSpec`, identical manifests, never a core dependency |

No distributed-computing infrastructure is introduced now.

### 4. Determinism

Per-sample seeds come from `numpy.random.SeedSequence(master_seed).spawn(...)`, indexed by sample id. Results must not depend on the executor or on the worker count; a test compares the serial and process executors once the process executor exists. ngspice noise seeds are explicit (ADR 0003 A8).

### 5. Run artifacts and manifests

Each run directory holds:
- the resolved config and `manifest.json`;
- `events.jsonl` (structured log: timestamp, level, event, job id, status);
- the inputs (decks, meshes);
- simulator stdout and stderr;
- numeric data, figures, and SHA-256 checksums.

Each manifest gains an `environment` block:
- OS and architecture;
- Python version;
- versions of numpy, scipy, pydantic and vtrim;
- the BLAS/LAPACK implementation (from `numpy.show_config`);
- the ngspice version (when used);
- the optional machine label.

Alongside it: the Git commit plus a dirty flag, the experiment config and its hash, the seed, the fidelity, `is_fixture`, the status and the warnings. `vtrim doctor` reports the same environment plus compatibility checks: Python version, required packages, the ngspice minimum version, and whether `schemas/` and `netlists/` are present.

### 6. Reference platform and comparison policy

- **Reference platform:** GitHub Actions pinned to `ubuntu-24.04` (not `ubuntu-latest`), Python from `uv.lock`, and ngspice from that image's apt package. The version recorded on the first pinned run becomes the reference, and `doctor` warns on a mismatch.
- **Container:** an optional `Dockerfile`/devcontainer on `ubuntu:24.04` (pinned by digest) with the same apt ngspice and `uv sync --locked`. Docker stays optional; native Ubuntu, WSL2 and Windows remain supported.

| Artifact | Same platform as the reference | Other platforms |
|---|---|---|
| Text and integer artifacts: generated decks, `fe_state` JSON, domain-state arrays, seeds, config hashes | **Exact (byte-identical)** | **Exact.** They are deterministic, with no floating-point formatting differences |
| Floats from VTrim's own solvers: φ, terminal charges, K_psi, α_g, P traces | **Exact (bitwise)**: same binaries and BLAS | **Tolerance:** `rtol = 1e-10`, `atol = 1e-12 · max\|ref\|` |
| ngspice waveforms and extracted metrics | Tolerance: `rtol = 1e-6`, `atol = 1e-9` in SI units | Tolerance as on the reference, **only with the same ngspice version**; otherwise reported as "not comparable", never as a failure of the physics |

**Why these tolerances:**
- **Solver floats:** a sparse direct solve has backward error of order κ·ε_machine. The fixture systems are small and well-conditioned, so 1e-10 relative leaves margin for BLAS differences across platforms without hiding real changes, which show up at ≥ 1e-6.
- **ngspice:** it uses adaptive timesteps and version-dependent convergence heuristics, so bitwise equality is not meaningful even on one machine across versions.
- **Tie zones:** FE domain states are integers, but they are decided by float comparisons. Fixtures must keep the applied fields away from the thresholds (relative margin > 1e-9) so that platform rounding cannot flip a domain. A domain inside that margin is reported as a tie-zone warning, not as a mismatch.

All tolerances are *proposed*; tighten them after observing the CI-vs-Windows deltas, and record any change in this ADR.

### 7. Packaging (v0.1)

v0.1 runs **from a source checkout only**. `schemas/`, `configs/` and `netlists/` are located relative to the repository, and `doctor` fails clearly if they are missing. Packaging them as package data (`importlib.resources`) is deferred until a non-checkout install is needed.

## Implementation (Phase 3, about three PRs)

1. **Config + environment:** config resolution, the `environment` block, `doctor` compatibility checks, and the L1/L2/L3 import rules.
2. **Execution:** the `Executor` protocol, `SerialExecutor`, the seed registry, run directories, `events.jsonl`, explicit simulator failure handling, and `SimulatorRuntime` injection into the ngspice runner.
3. **Portability:** CI pinned to `ubuntu-24.04`, the Dockerfile/devcontainer, and `docs/SETUP.md` covering Windows, WSL2, native Ubuntu and remote Linux.

Installing software on Cybertron or any external machine requires explicit authorization.

## Unresolved decisions

| ID | Question | Needed by |
|---|---|---|
| U1 | The permanent compute host: OS, admin rights, scheduler (H-09) | before E08 at scale (late Dec) |
| U2 | Whether Slurm or SSH execution is needed at all | after E08 runtime measurement |
| U3 | The support level for native-Windows ngspice (currently best-effort) | Phase 3 |
| U4 | Whether CI runs inside the container image | after the container exists |
| U5 | Storage for large result bundles: GitHub Releases or a group server | before E08 final runs |
| U6 | Dashboard hosting and access control on a remote workstation | Phase 6 |

## Consequences

- The same code and manifests on every machine. Moving to a server is a configuration and executor choice, not a code change.
- Results are attributable to an exact environment, and cross-machine differences become visible rather than silent.
- Slight overhead: `SimulatorRuntime` injection and the environment capture on every run.
