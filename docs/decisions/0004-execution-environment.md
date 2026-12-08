# ADR 0004: Portable execution environment and layered architecture

- **Status:** proposed, rev. 2 after independent review (the project lead approved the direction on 2026-12-04). Update 2026-12-07: `ProcessExecutor` implemented; the executor kind and worker count are recorded in `config.json` (resolved config), not in the environment block
- **Date:** 2026-12-04
- **Decision owner:** Workstream E (interim approver: project lead; H-05)
- **Related:** [ADR 0001](0001-monorepo-scaffold.md), [ADR 0003](0003-interface-v0.1-signoff.md)

## Context

The permanent compute platform is not decided. Candidates are a Windows laptop with WSL2, a native Ubuntu install, the Cybertron server, or a dedicated research workstation (H-09). Today:
- simulations run in-process on one Windows laptop, and real ngspice runs only in CI on GitHub's `ubuntu-latest`, which is `ubuntu-26.04` with ngspice 45.2 as of December 2026;
- the ngspice version is not pinned, and manifests do not record the environment;
- the results location, the simulator path and the timeouts are fixed in code;
- execution is serial, with no notion of where a job runs.

VTrim must produce traceable, reproducible evidence by 24 Jan 2027 without depending on any particular machine.

## Decision

### 1. Layers with enforced boundaries

| Layer | Modules | May | Must not |
|---|---|---|---|
| **L0 Contracts** | `core` (interfaces, units, provenance, validation) | Define types and validate them | Import any domain module (existing rule) |
| **L1 Scientific models** | `device`, `electrostatics` (except `backends/`), `ferroelectric`, `compact`, `calibration` (controller algorithm), `reliability`, `analysis` (statistics) | Pure computation on contract types; convert state to and from in-memory documents (dicts, strings) | Do file or network I/O, start subprocesses, read environment variables or the clock, use randomness not seeded by the caller, know about paths or hosts |
| **L2 Simulation adapters** | `circuit` (netlists, ngspice runner, measurements), `electrostatics/backends` (DEVSIM, TCAD; lazy-loaded) | Call external simulators through an injected `SimulatorRuntime` (absolute executable path, timeout, working directory); read and write inside that working directory | Read environment variables or config files, resolve `PATH`, choose hosts, import `vtrim.execution` |
| **L3 Execution infrastructure** (Workstream E) | new `vtrim.execution` (config, executors, run directories, logs, manifests), `core/results.py` (moves here), `experiments`, `cli`; `apps` consumes L3 artifacts only | Resolve configuration, draw inputs through the seeded samplers that the experiment config defines, schedule jobs, write artifacts | Contain or modify scientific models |

**Known violations**, each with the PR that removes it:

| Where | Violation | Fixed in |
|---|---|---|
| `ferroelectric/preisach.py` `save_fe_state`, `load_fe_state` | File I/O in L1 | FE migration PR: pure document conversion stays in L1, file read/write moves to L3. The A15 file format is unchanged |
| `circuit/ngspice.py` | Hardcoded executable name and 60 s timeout; `shutil.which` reads `PATH` | Fixed in Phase 3 PR 2: L3 resolves the absolute path and timeout from config and injects `SimulatorRuntime` |
| `core/results.py` | Wall clock and `os.urandom` for run ids | Phase 3 config PR: run ids and file I/O moved to `vtrim.execution.artifacts`. The `created_utc` default factory (`datetime.now`) is fixed in Phase 3 PR 2: the field is required and L3 sets it |
| `core/config.py` (found by the AST check) | Path I/O: reads schemas, YAML configs and file hashes | Fixed in Phase 3 PR 2: loading moved to `vtrim.execution.loading`; core keeps pure validation |

**Enforcement:**
- Import-rule tests in `tests/unit/test_import_rules.py` cover the import column of the table.
- An AST check per layer rejects direct forbidden calls:
  - in L1: `open`, `Path.read_*`/`write_*`, `np.save*`/`np.load`, `os.environ`/`os.getenv`, `subprocess`, `shutil.which`, `time.time`/`datetime.now`, `os.urandom`;
  - in L2: environment, `PATH` and host access.

  Its allowlist of known violations is empty since Phase 3 PR 2. The check is static: it catches direct calls, not every indirect route, so review remains the backstop.
- Only L3 reads `VTRIM_*` variables.

### 2. Configuration resolution (no hostnames anywhere)

Order of precedence: **CLI flag › environment variable › machine config file › built-in default.**

| Setting | Environment variable | Default |
|---|---|---|
| Results directory | `VTRIM_RESULTS_DIR` | `<repo>/results` |
| ngspice executable | `VTRIM_NGSPICE` | `ngspice` on `PATH`, resolved to an absolute path by L3 |
| ngspice timeout (s) | `VTRIM_NGSPICE_TIMEOUT_S` | 60 |
| Executor | `VTRIM_EXECUTOR` | `serial` |
| Worker count (process executor) | `VTRIM_MAX_WORKERS` | 1 |
| Machine config file | `VTRIM_CONFIG` | `~/.config/vtrim/machine.toml` (POSIX), `%APPDATA%\vtrim\machine.toml` (Windows) |
| Optional machine label | `VTRIM_MACHINE_LABEL` | unset |

The machine file is TOML, read with the standard-library `tomllib`, so no new dependency is needed. Each resolved value is recorded in the manifest together with its source (flag / env / file / default). Paths are recorded relative to the repository or with `~`, so usernames do not leak into artifacts. Hostnames are never recorded automatically; the optional label is user-chosen.

### 3. Executor interface

`Executor.submit(JobSpec) -> JobHandle` and `Executor.result(JobHandle) -> JobResult`. A `JobSpec` is fully serializable. It contains:
- the experiment id and sample id;
- the target as an import path (`"module:function"`);
- JSON-serializable inputs or file references;
- a derived seed;
- a timeout.

| Executor | Scope |
|---|---|
| `SerialExecutor` | v0.1, the default |
| `ProcessExecutor` (local multiprocessing, `spawn` start method for Windows) | Implemented (Tier 1, 2026-12-07): one spawned process per job (at most `max_workers` live), per-job timeout enforced by killing the process tree (TIMEOUT status), results identical to serial |
| SSH, Slurm | Optional future plugins: same `JobSpec`, identical manifests, never a core dependency |

A job target reports a missing tool by raising `JobUnavailable(reason)`, which becomes a `JobResult` with status UNAVAILABLE and no outputs; any other exception is FAILED. The run status is rolled up and never upgraded: all jobs OK gives `passed`; all UNAVAILABLE gives `unavailable`; at least one OK mixed with failed or unavailable jobs gives `partial`; otherwise `failed`. Targets receive the `SimulatorRuntime` as a `runtime=` keyword, never through the persisted `JobSpec.inputs`.

No distributed-computing infrastructure is introduced now.

### 4. Determinism

- Per-sample seeds are `numpy.random.SeedSequence(master_seed, spawn_key=(sample_index,))`. These depend only on the index. `SeedSequence.spawn()` is avoided because its children depend on the order of the calls.
- The FE population seeding in `ferroelectric/state.py` (`SeedSequence([seed, key])`) is unchanged. E08 passes it a per-sample seed drawn from the sequence above.
- Worker processes set `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1`, so results do not depend on the executor or the worker count. A test compares the serial and process executors once the process executor exists.
- ngspice noise seeds are explicit (ADR 0003 A8).

### 5. Run artifacts and manifests

Each run directory holds:
- the resolved config and `manifest.json`;
- `events.jsonl`, a structured log with timestamp, level, event, job id and status;
- the inputs (decks, meshes);
- simulator stdout and stderr;
- numeric data, figures, and SHA-256 checksums.

Each manifest gains an `environment` block:
- OS and architecture, plus CPU model and ISA flags;
- the full Python version;
- versions of numpy, scipy, pydantic and vtrim;
- `CONTRACT_VERSION` and the `uv.lock` SHA-256;
- the BLAS/LAPACK implementation (from `numpy.show_config`) with its thread count and core type;
- the ngspice version, when used;
- the optional machine label.

Alongside it, the manifest records:
- the Git commit plus a dirty flag;
- the experiment config and its hash;
- the seed, the fidelity and `is_fixture`;
- the status and the warnings.

`RunManifest` is `extra="forbid"` and has a schema file, so adding the block is a **contract change**: a schema version bump plus a migration note in `docs/INTERFACES.md` (Phase 3 PR 1).

`vtrim doctor` reports the same environment plus compatibility checks:
- the Python version;
- the required packages;
- the ngspice version versus the reference (a warning on mismatch, §6; no minimum is defined);
- whether `schemas/` and `netlists/` are present.

### 6. Reference platform and comparison policy

- **Reference platform:** GitHub Actions pinned to **`ubuntu-26.04`**, the image `ubuntu-latest` maps to as of December 2026. Every ngspice run so far (ngspice 45.2) used it, whereas 24.04 ships an older ngspice.
  - **Pinning:** the pin lands in the Phase 2 snapshot PR, because snapshots must come from the pinned platform.
  - **Software:** Python 3.12 via `.python-version`, with the patch version recorded; dependencies from `uv.lock`; ngspice from the image's apt package. The version recorded on the first pinned run becomes the reference, and `doctor` warns on a mismatch.
  - **CPU determinism:** hosted runners have mixed CPUs, and OpenBLAS and numpy dispatch kernels per CPU. The capture and CI jobs therefore set `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1` and `OPENBLAS_CORETYPE=Haswell`. That setting does not control numpy's own SIMD dispatch (AVX-512 versus AVX2 can move `np.exp` by 1 ULP, changing hashes over floats), so the comparison tolerates hash-only differences within `rtol 1e-13`, and the manifest records `numpy_simd` for information.
- **Container:** an optional `Dockerfile`/devcontainer on `ubuntu:26.04` (pinned by digest) with the same apt ngspice and `uv sync --locked`. Docker stays optional; native Ubuntu, WSL2 and Windows remain supported.

| Artifact | Reference environment | Other environments |
|---|---|---|
| Text and integers: generated decks, FE domain-state arrays, seeds, config hashes; structure, keys and strings of `fe_state` JSON | **Exact** | **Exact** |
| Floats from VTrim's own solvers: φ, terminal charges, K_psi, α_g, P traces, float arrays inside `fe_state` | `rtol = 1e-13`. Bitwise equality is expected; a mismatch is reported as a warning | `rtol = max(1e-10, 100·κ̂·ε)`, where κ̂ is a 1-norm condition estimate recorded per fixture at capture. Hashes over floats (e.g. `population_sha256`) are compared only on the reference environment, where a hash-only difference with floats within `rtol 1e-13` is a warning (numpy SIMD path) |
| ngspice waveforms and extracted metrics | `rtol = 1e-6`, absolute tolerance by unit suffix (`_V` 1e-9, `_s` 1e-15, `_A` 1e-12, otherwise 1e-9). Transient waveforms are interpolated onto the reference time grid. **A version mismatch is a failure** | Same tolerances, **only with the same ngspice version**; otherwise reported as "not comparable", never as a failure of the physics |

**Why these tolerances:**
- **Solver floats:** a sparse LU solve is backward stable, with backward error of order ε. The forward error is bounded by about κ·ε, so the cross-platform tolerance scales with a recorded condition estimate instead of a fixed guess. With BLAS threads and the kernel pinned, the reference runs should be bitwise identical. Hosted runners do not guarantee identical CPUs, though, so `1e-13` is the gate and a bitwise mismatch is only a warning.
- **ngspice:** it uses adaptive timesteps and version-dependent convergence heuristics, so bitwise equality is not meaningful. A single absolute tolerance would hide errors in delays of order 1e-11 s, hence the per-unit values.
- **Tie zones:** FE domain states are integers decided by float comparisons. One flipped domain changes P, φ and all later history.
  - The **capture fails** if any domain at any pulse step has |E_eff ∓ h|/h ≤ 1e-9; the fixture field must then be moved.
  - On other environments, a margin breach marks that FE fixture's downstream artifacts **inconclusive**, never passed.

**Enforcement on pull requests:** a CI job `ngspice` installs ngspice on the reference image and runs the `needs_ngspice` tests with `VTRIM_REQUIRE_NGSPICE=1`, which turns a missing simulator into a failure. This makes the snapshot comparison enforceable for the circuit migration PR, which no local machine can currently check. The committed snapshots are capped at 1 MB.

All tolerances are *proposed*. Tighten them after observing the CI-vs-Windows deltas, and record any change in this ADR.

### 7. Packaging (v0.1)

v0.1 runs **from a source checkout only**. `schemas/`, `configs/` and `netlists/` are located relative to the repository, and `doctor` fails clearly if they are missing. Packaging them as package data (`importlib.resources`) is deferred until a non-checkout install is needed.

## Implementation

- **Phase 2 snapshot PR:**
  - the `ubuntu-26.04` pin;
  - BLAS pinning;
  - a minimal environment capture in the snapshot manifest;
  - the `ngspice` CI job.
- **Phase 3, about three PRs:**
  1. **Config + environment:** config resolution, the `environment` block (a contract change, see §5), `doctor` compatibility checks, the import rules and the AST checks.
  2. **Execution:** the `Executor` protocol, `SerialExecutor`, per-sample seeds, run directories, `events.jsonl`, explicit simulator failure handling, and `SimulatorRuntime` injection into the ngspice runner.
  3. **Portability:** the Dockerfile/devcontainer, and extending `docs/SETUP.md` to cover Windows, WSL2, native Ubuntu and remote Linux.

Installing software on Cybertron or any external machine requires explicit authorization.

## Unresolved decisions

| ID | Question | Needed by |
|---|---|---|
| U1 | The permanent compute host: OS, admin rights, scheduler (H-09) | Before E08 at scale (late Dec) |
| U2 | Whether Slurm or SSH execution is needed at all | After E08 runtime measurement |
| U3 | The support level for native-Windows ngspice (currently best-effort) | Phase 3 |
| U4 | Whether CI runs inside the container image | After the container exists |
| U5 | Storage for large result bundles: GitHub Releases or a group server | Before E08 final runs |
| U6 | Dashboard hosting and access control on a remote workstation | Phase 6 |

## Consequences

- The same code and manifests run on every machine. Moving to a server is a configuration and executor choice, not a code change.
- Results are attributable to an exact environment, and cross-machine differences become visible rather than silent.
- Slight overhead: `SimulatorRuntime` injection, environment capture on every run, and one extra CI job.
