# VTrim setup and workflow

## Start from a checkout

Install Git if you need to clone the repository. On Windows with WinGet, run
`winget install --id=astral-sh.uv -e` and open a fresh PowerShell window. On Linux,
follow the [official uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).
Check installation with `uv --version`. uv uses Python 3.12 from [`.python-version`](../.python-version)
and installs the locked dependencies into a local `.venv`. A first setup generally needs
network access for downloads. See the [uv project guide](https://docs.astral.sh/uv/guides/projects/).

From the repository root on Linux or macOS:

```bash
bash scripts/bootstrap.sh
```

From the repository root in Windows PowerShell:

```powershell
.\scripts\bootstrap.ps1
```

Both scripts run the following commands. You can also run them directly in either shell:

```text
uv sync --locked
uv run --locked vtrim doctor
uv run --locked python scripts/check.py
```

When you move to Linux, check out the branch containing the work in a Linux directory and
run the bootstrap there. Recreate `.venv` on that OS. The lockfile travels with the source
code and the operating system supplies its own native binaries.

## Add circuit tools when you reach E05 and E06

On Debian or Ubuntu, install ngspice with the system package manager. Use your distribution's
package manager on other Linux distributions. The ngspice project provides Windows builds.
See the [ngspice installation notes](https://ngspice.sourceforge.io/download.html).

```bash
sudo apt update
sudo apt install ngspice
ngspice --version
uv run --locked vtrim doctor --require-ngspice
```

The last command checks that the executable is on `PATH`. A circuit smoke run will verify
that it can run the VTrim netlist once that netlist exists. Install GNU Make if you want
the short Makefile commands. The Python checks run directly in either shell.

## Platforms

v0.1 runs **from a source checkout only**: `schemas/`, `configs/` and `netlists/` are located
relative to the repository and the package is not installable on its own (ADR 0004 section 7).
Always run from a clone, not from a wheel or a copied `src/` tree.

**What is tested.** CI runs only on GitHub-hosted `ubuntu-26.04` (Python 3.12 from
`.python-version`, apt ngspice, `uv sync --locked`). Everything else below is documented but
**untested by CI**: native Windows, WSL2, other Linux distributions, remote servers, and the
container (verified by the manual `container` job in the smoke workflow, run 47489721788 on
2026-12-05: `doctor --require-ngspice` OK, 387 passed; unverified on other hosts, for example
arm64 / Apple Silicon).

### Reference platform and what "comparable" means

The reference platform is **`ubuntu-26.04` with ngspice 45.2** (ADR 0004 section 6), with
`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1` and `OPENBLAS_CORETYPE=Haswell`. Reference
snapshots are captured there. On another machine:

- text, integers and seeds (decks, FE domain states, config hashes) must match exactly;
- floats from VTrim's own solvers match to a tolerance that is tight on the reference platform
  (`rtol 1e-13`) and looser elsewhere (`max(1e-10, 100*kappa*eps)`); hashes over floats are
  compared only on the reference platform;
- ngspice waveforms and metrics are compared only against the **same ngspice version**.
  A different version is "not comparable", not a physics failure.

The tolerances are proposed in ADR 0004 and may be tightened. A result from another machine is
useful evidence but is not a reference result.

### Windows native

uv, Python and the pure-Python checks run natively in PowerShell (see above). ngspice on native
Windows is **best-effort** (ADR 0004 U3, support level undecided): install a Windows build from
the ngspice project, put `ngspice.exe` on `PATH` or point `VTRIM_NGSPICE` at it, and run
`uv run --locked vtrim doctor --require-ngspice`. Windows ngspice builds are not exercised in
CI and a version other than 45.2 makes circuit results "not comparable" with the reference.
For circuit work that must match the reference, use WSL2 or Ubuntu.

### WSL2 on Windows

These are the steps that were run to build the development environment on Ubuntu 22.04
(WSL2). They are verified by hand on one machine and are not tested by CI. See
`docs/setup/WSL2_ENVIRONMENT_REPORT.md` for versions and results. This is a development and
verification environment, not a production one.

1. Install a distribution (`wsl --install -d Ubuntu-22.04`, or 26.04 if available) and create
   the Linux user.
2. System packages (needs root; `libopenblas-dev` and `liblapack-dev` are required by the devsim
   wheel, the Gmsh libraries by the gmsh wheel):

   ```bash
   sudo apt update
   sudo apt install -y build-essential pkg-config bison flex autoconf automake libtool \
     libreadline-dev curl ca-certificates git libopenblas-dev liblapack-dev \
     libglu1-mesa libxcursor1 libxft2 libxinerama1 libxrender1 libgl1
   ```

3. ngspice 45.2: Ubuntu 26.04 has it in apt (`sudo apt install ngspice`). On 22.04 build it from
   source with OSDI, see [`software/NGSPICE.md`](software/NGSPICE.md).
4. uv, pinned. Download the installer, read it, then run it:

   ```bash
   curl -LsSf https://astral.sh/uv/0.11.28/install.sh -o /tmp/uv-install.sh && less /tmp/uv-install.sh
   sh /tmp/uv-install.sh && export PATH=$HOME/.local/bin:$PATH
   ```

5. Clone **into the Linux filesystem**, not under `/mnt/c` (a clone from a local Windows
   checkout keeps its unpushed branches: `git clone /mnt/c/<path>/VTrim ~/vtrim`, then
   `git remote rename origin win`):

   ```bash
   cd ~/vtrim
   uv python install 3.12
   uv sync --locked --extra tcad --extra mesh
   ```

6. Machine configuration and BLAS threads:

   ```bash
   mkdir -p ~/.config/vtrim ~/vtrim-results
   printf 'ngspice = "%s"\nresults_dir = "%s"\n' \
     "$HOME/.local/opt/ngspice-45.2/bin/ngspice" "$HOME/vtrim-results" > ~/.config/vtrim/machine.toml
   echo 'export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell' >> ~/.bashrc
   ```

7. Verify:

   ```bash
   uv run vtrim doctor --functional --require-ngspice
   uv run python scripts/check.py
   VTRIM_REQUIRE_NGSPICE=1 uv run pytest -q -m needs_ngspice
   uv run pytest -q tests/regression
   ```

Performance: file access across `/mnt/c` is much slower than the Linux filesystem, and a `.venv`
created on Windows cannot be used from Linux. Keep the checkout, `.venv` and results inside
WSL.

### Native Ubuntu

```bash
sudo apt update && sudo apt install -y git ngspice
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone <repository-url> && cd VTrim
bash scripts/bootstrap.sh
```

Ubuntu 26.04 matches the CI reference. Ubuntu 24.04 may ship an older ngspice, so circuit results
there are "not comparable" with the reference.

### Remote Linux, workstation or server

> **Do not install anything on a shared or external machine (for example Cybertron) without
> explicit authorization from its administrators.** Everything below is for machines you are
> permitted to use, and it needs no root.

- uv installs to `~/.local/bin` without root (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
  and manages its own Python 3.12, so no system Python change is needed.
- If ngspice is absent and you cannot install it, run only the non-circuit work and say so:
  circuit steps report `unavailable`. With permission, a user-prefix build of ngspice can be
  pointed to with `VTRIM_NGSPICE=/abs/path/to/ngspice`.
- Keep large outputs off the repository and off small home quotas:
  `export VTRIM_RESULTS_DIR=/data/you/vtrim-results`.
- Long runs survive logout under `tmux` (`tmux new -s vtrim`, detach with `Ctrl-b d`) or
  `nohup uv run --locked vtrim run <experiment-id> --purpose development --profile NAME > run.log 2>&1 &`. `vtrim run`
  writes a full run directory, but no experiment E01–E10 has a pipeline yet, so each run ends
  `unavailable` (exit code 3) until its pipeline lands.
- Pin BLAS threads as in the next section so results do not depend on the machine's core count.
- Do not record hostnames in artifacts; use the optional `VTRIM_MACHINE_LABEL` instead.

### Docker or devcontainer (optional)

Docker is never required. The [`Dockerfile`](../Dockerfile) builds `ubuntu:26.04` (pinned by
digest) with apt ngspice, uv `0.11.28` and `uv sync --locked`, as a non-root user, with the BLAS
variables below and `VTRIM_RESULTS_DIR=/results`. It copies the checkout in, so the image is a
source-checkout layout and not an installed package. CI's `setup-uv@v6` uses the latest uv, so
the uv patch version can differ from CI.

```bash
docker build -t vtrim .
docker run --rm vtrim vtrim doctor --require-ngspice
docker run --rm -v vtrim-results:/results vtrim vtrim list
```

The `.devcontainer/devcontainer.json` uses the same Dockerfile and opens your checkout at
`/workspace/vtrim`; the virtualenv is in `/opt/venv`, outside the checkout. The image is
verified by the manual `container` job in `.github/workflows/smoke.yml` (run 47489721788,
2026-12-05: `doctor --require-ngspice` OK, 387 passed); it is unverified on other hosts such as
arm64 / Apple Silicon. `OPENBLAS_CORETYPE=Haswell` is x86-only and has no effect on arm64.

**Git commit in manifests.** `.git` is excluded from the image, so the baked image alone records
`git_commit` and `git_dirty` as null. The devcontainer, and a checkout bind-mounted at
`/workspace/vtrim` (`docker run --rm -v "$PWD":/workspace/vtrim vtrim vtrim doctor`), record
them. Mount at exactly that path: the venv's editable install points at `/workspace/vtrim/src`.
git is installed in the image and `safe.directory` is set for `/workspace/vtrim`, so git accepts
a checkout owned by a different uid. Whether CI should run
inside the container is undecided (ADR 0004 U4).

## Configuration: `VTRIM_*`, `machine.toml` and BLAS

No hostnames are used anywhere (ADR 0004 section 2).

| Setting | Environment variable | Default |
|---|---|---|
| Results directory | `VTRIM_RESULTS_DIR` | `<repo>/results` |
| ngspice executable | `VTRIM_NGSPICE` | `ngspice` on `PATH`, resolved to an absolute path by L3 |
| ngspice timeout (s) | `VTRIM_NGSPICE_TIMEOUT_S` | 60 |
| Executor | `VTRIM_EXECUTOR` | `serial` |
| Worker count (process executor) | `VTRIM_MAX_WORKERS` | 1 |
| Machine config file | `VTRIM_CONFIG` | `~/.config/vtrim/machine.toml` (POSIX), `%APPDATA%\vtrim\machine.toml` (Windows) |
| Optional machine label | `VTRIM_MACHINE_LABEL` | unset |

Parallel jobs: `vtrim --executor process --max-workers 4 run E06` (or `VTRIM_EXECUTOR=process`,
`VTRIM_MAX_WORKERS=4`, or the same keys in `machine.toml`). Unset means `serial`, one worker. The process
executor uses the `spawn` start method on every OS, so results match serial runs bit for bit and
are recorded in sample order. Each job runs in its own process; the executor enforces the job timeout (`timeout` status) by
killing that process and its children (for example ngspice), so nothing outlives the job.
ngspice also keeps its own subprocess timeout, which fires first. Job targets must be importable and picklable.

Precedence is **command-line flag › environment variable › machine file › built-in default**. The flags
are global and go before the subcommand: `vtrim --results-dir ~/vtrim-results doctor`
(flags: `--results-dir`, `--ngspice`, `--ngspice-timeout-s`, `--executor`, `--max-workers`,
`--machine-config`, `--machine-label`). Every run manifest and `vtrim doctor` record each
resolved value with its source. Paths are recorded relative to the repository or with `~`, so
usernames do not appear.

> **Status.** `vtrim run` writes to the resolved results directory. The ngspice runner uses the
> resolved executable and timeout (no `PATH` lookup inside the runner, no hidden default); an
> unresolved executable gives status `unavailable`.

Relative paths inside `machine.toml` resolve against the file's directory; paths from
environment variables and CLI flags resolve against the current working directory.

The machine file is TOML. Its keys are the setting names in lower case; unknown keys are an
error:

```toml
# ~/.config/vtrim/machine.toml (POSIX) or %APPDATA%\vtrim\machine.toml (Windows)
results_dir = "/data/you/vtrim-results"
ngspice = "/usr/bin/ngspice"
ngspice_timeout_s = 60
executor = "serial"
max_workers = 1
machine_label = "my-workstation"   # user-chosen; never filled in automatically
```

**BLAS threads.** For reproducible floats, set these before running anything that you intend to
compare with reference results (CI, the capture workflow and the container already do):

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell
```

```powershell
$env:OPENBLAS_NUM_THREADS = "1"; $env:OMP_NUM_THREADS = "1"; $env:OPENBLAS_CORETYPE = "Haswell"
```

`OPENBLAS_CORETYPE=Haswell` fixes OpenBLAS kernel selection but not numpy's own SIMD dispatch, so
a hash-only difference in float data is a warning, not a failure.

## `vtrim doctor`

`uv run --locked vtrim doctor` prints the environment block (OS and architecture, CPU and ISA
flags, Python, package versions, contract version, `uv.lock` hash, BLAS threads, numpy SIMD
features, ngspice version) and the resolved configuration with sources. It then checks:
- Python ≥ 3.12;
- the required packages import;
- `schemas/` and `netlists/` are present (v0.1 runs from a source checkout only);
- ngspice is found through the resolved path.

An ngspice version that differs from the reference recorded in `tests/snapshots/manifest.json`
is a warning: ngspice results are then "not comparable" with the reference snapshots. It is not
a failure. `--require-ngspice` turns a missing ngspice into an error; CI and the container job
use it. Any failed check gives a non-zero exit code.

`vtrim doctor --functional` goes one step further: it runs a tiny real job for each optional
backend, in a subprocess with a 60 s timeout, and reports each as
- `ok`: the job ran and matched its check (devsim: 1D parallel-plate capacitance against
  eps/d; gmsh: initialize, mesh a unit square, finalize; ngspice: a one-resistor `.op`, plus
  whether OSDI is compiled in);
- `unavailable`: not installed or not configured;
- `broken`: installed but failing, with the reason (for example the `RuntimeError` that the
  devsim wheel raises at import on Windows when it finds no BLAS/LAPACK).

A `broken` backend makes `doctor --functional` exit non-zero; `unavailable` does not. Without
`--functional`, `doctor` is unchanged and spawns nothing.

## `vtrim reproduce`

`uv run --locked vtrim reproduce <run_dir>` re-runs a finished run from what it recorded
(`manifest.json` and `config.json`: experiment, seed, sample count, `--set` overrides, the
executor, worker and timeout settings, config file hash) into a new run directory under the
current results directory, then compares the two runs: status, sample count, metrics, warnings
and every file under `outputs/`. Comparison is exact by default; `--rtol` and `--atol` accept
small float differences (for example across BLAS builds), and `--max-diffs N` limits the listing.

| Exit | Meaning |
|---|---|
| 0 | identical |
| 1 | differs (differing keys and the first differences are listed), or the original's files fail the checksums in its own manifest |
| 2 | cannot reproduce, with the reason: missing manifest, config or recorded artifact; unknown experiment; seed or sample count inconsistent; config hash mismatch; recorded settings no longer resolve |

It never substitutes a default for something missing; it refuses. It also prints environment
drift: git commit and dirty flag, the environment block (Python, numpy, scipy, pydantic, vtrim,
`uv.lock` hash, BLAS, ngspice), and the schema version. Drift is information, not a failure; a
changed experiment config file is a refusal, because its hash no longer matches.

Purpose and profile (RunManifest 0.3.0): a 0.3.0 original is replayed with its recorded
`run_purpose` and profile name (`--purpose` and `--profile` are refused for it); a profile hash
that differs is reported as drift. A legacy 0.2.0 original records neither, so it exits 2
("purpose not recorded") unless `--purpose` and `--profile` are given; there is no default. A
`production` original is refused unless a fresh `--production-approval REF` (not the recorded
one) is given, and nothing is written when it is refused.

Limits (recorded fields only, no contract change): the config file is found by name in
`configs/experiments/` (its path is not recorded, so a custom `--config` elsewhere cannot be
reproduced); the new run does not record which run it reproduces; a sweep point is replayed as a
single run from its recorded overrides; the commit is reported, not checked out. A differing
ngspice version can change circuit results, so check the drift list first.

## Tool map

| Tool | What VTrim uses it for | When to set it up |
|---|---|---|
| Git and GitHub | Branches, reviews and a commit identifier for each result | Repo work |
| uv, Python 3.12, `uv.lock` | Recreate the Python environment and run scripts | Bootstrap |
| NumPy and SciPy | Arrays, sparse electrostatic solves, and numerical analysis | Bootstrap |
| PyYAML, JSON Schema and Pydantic | Read configurations, validate file structure and represent provenanced parameters and manifests | Bootstrap |
| Hatchling | Build and install the local Python package and its `vtrim` command | Installed by uv as needed |
| Ruff, mypy and pytest | Check style, static types, and behavior against unit tests and analytic references | Bootstrap |
| GitHub Actions | Run PR checks and the Ubuntu smoke workflow | GitHub runs it |
| GNU Make | Shortcuts such as `make check` and `make smoke` | Optional |
| ngspice | Simulate inverter and sense-amplifier circuits from SPICE netlists | Circuit phase |
| Matplotlib | Plot fields, waveforms and statistics from saved data | Included in bootstrap |
| Streamlit | Read saved manifests and plots in the demo app | Demo phase |
| Gmsh | Generate meshes for geometry beyond the structured-grid baseline | Optional meshing |
| DEVSIM | Model carrier charge and transport for higher-fidelity device checks | Optional device simulation |
| Commercial TCAD and BSIM-CMG | Import higher-fidelity device data or use a compact transistor model with compatible model cards | Optional, subject to access, compatibility and provenance |

For an optional Python tool, select the corresponding extra for the command, for example
`uv run --locked --extra demo vtrim doctor`. The other extras are `mesh` and `tcad`. See the
[dependency declarations](../pyproject.toml) for the exact grouping.

## Build and verify in this order

1. **E01 geometry and electrostatics.** Solve an analytic parallel-plate case and a two-layer
   dielectric case first. Compare potential, field, and charge per metre with the known
   solutions. The fixture commands below also generate region-tagged B0, B1 and V1 meshes
   and check a fixed-voltage field solve on V1.
2. **E02 ferroelectric state and E03 coupling.** Check pulse history, bounded polarization,
   and save/reload behavior. Measure how retained polarization changes the simulated channel
   potential under explicit screening and boundary assumptions.
3. **E04–E06 device and circuit baselines.** Establish the compact transistor mapping for the
   available fidelity. Simulate an inverter, then a sense amplifier, and verify the offset
   measurement against a known injected offset.
4. **E07 program and verify.** Connect the measured circuit offset to a bounded controller.
   Apply a pulse and then remeasure at read bias. Record each decision and failure.
5. **E08–E10 comparison and reporting.** Reuse the same mismatch samples across variants,
   account for failed runs, and report uncertainty, drift and overhead. Use saved manifests
   to trace figures and demo outputs back to the code and inputs.

```text
uv run --locked pytest -q tests/physics/test_parallel_plates.py
uv run --locked python scripts/e01_fixture.py --variant V1 --subdivisions 2
uv run --locked vtrim list
```

The E01 script prints JSON marked `is_fixture: true` and `classification: assumed`.
It reports mesh areas and electrode node counts for each variant. V1 also reports F1
conductor charges from a fixed-voltage solve with uniform permittivity. Use `--variant B0`
or `--variant B1` for geometry alone, or `--upper-tier p` to swap the tier order.

The preview and pytest checks produce no experiment manifest. The current `vtrim run E01`
entry point reports `unavailable` for a full experiment. The [roadmap](ROADMAP.md) tracks
phase gates and [brief 00](../briefs/00_project_overview.md) records the latest milestone.
