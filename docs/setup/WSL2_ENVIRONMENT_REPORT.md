# WSL2 environment report

**Status: development and verification environment. Not production.** No production or large
simulation was run. Everything below is F0 (surrogate / fixture) or a numerics check; none of it
is experimental validation.

Date of setup: 2026-12-05 (the WSL clock reads 2026-12-06 UTC). Repository `main` at `f6d0e98`
for the "on main" results; branch `feat/doctor-functional` for the doctor work.

## Versions

| Item | Version |
|---|---|
| OS | Ubuntu 22.04.5 LTS (WSL2, systemd on) |
| Kernel | 6.6.87.2-microsoft-standard-WSL2 |
| Hardware seen by WSL | 8 CPUs, 15 GB RAM |
| Python | 3.12.13 (uv-managed, from `.python-version`) |
| uv | 0.11.28 (installer script sha256 `b7b3fe80cad1142a2a5794050b7db7b3291d1bac1423b0732571dd9366e8ca8b`, read before running; it is the standard cargo-dist installer that downloads the release from `releases.astral.sh` / GitHub and verifies a checksum) |
| numpy / scipy | 2.5.5 / 1.18.1 (from `uv.lock`, scipy-openblas 0.3.34.237.2) |
| devsim | 2.12.0 (wheel loads apt `libopenblas.so`) |
| gmsh | 4.15.2 |
| ngspice | 45.2, source build, OSDI compiled in |
| gcc | 11.4.0 |
| `uv.lock` sha256 | `bb7a55ae53d8074d82d4ce71709851e6a7b92d56ece00a7ffa781cd88c2af416` |

apt packages (installed as root; `apt-get install -y`):

```
autoconf=2.71-2
automake=1:1.16.5-1.3
bison=2:3.8.2+dfsg-1ubuntu0.22.04.1
build-essential=12.9ubuntu3
ca-certificates=20261130ubuntu0.22.04.1
curl=7.81.0-1ubuntu1.30
flex=2.6.4-8build2
git=1:2.34.1-1ubuntu1.20
libgl1=1.4.0-1
libglu1-mesa=9.0.2-1
liblapack-dev=3.10.0-2ubuntu1
libopenblas-dev=0.3.20+ds-1
libreadline-dev=8.1.2-1
libtool=2.4.6-15build2
libxcursor1=1:1.2.0-2build4
libxft2=2.3.4-1
libxinerama1=2:1.1.4-3
libxrender1=1:0.9.10-1ubuntu0.22.04.1
pkg-config=0.29.2-1ubuntu3
```

ngspice build (details in [`../software/NGSPICE.md`](../software/NGSPICE.md)):
- tarball `https://sourceforge.net/projects/ngspice/files/ng-spice-rework/old-releases/45.2/ngspice-45.2.tar.gz`
  (the path `ng-spice-rework/45.2/` returns HTTP 404; 45.2 moved to `old-releases/`),
  sha256 `ba8345f4c3774714c10f33d7da850d361cec7d14b3a295d0dc9fd96f7423812d`;
- flags: `--prefix=$HOME/.local/opt/ngspice-45.2 --with-x=no --enable-osdi --enable-openmp --with-readline=yes --disable-debug`
  (all accepted; `--with-readline=yes` and `--disable-debug` were added to the requested set);
- configure summary: `OSDI features included`; `make -j8` and `make install` returned 0;
- banner: `ngspice-45.2 : Circuit level simulation program`, `Compiled with KLU Direct Linear Solver`.

The CI reference is Ubuntu 26.04 apt ngspice 45.2. Ours is a source build of the same version
with different configure flags, so last-bit differences are possible. The regression snapshot
comparison passed (below).

## Configuration

`~/.config/vtrim/machine.toml`:

```toml
ngspice = "/home/pranav/.local/opt/ngspice-45.2/bin/ngspice"
results_dir = "/home/pranav/vtrim-results"
```

`~/.bashrc`: `export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell`.
`~/.local/bin/ngspice` is a symlink to the built binary: the `needs_ngspice` fixtures look
ngspice up on `PATH`, not in `machine.toml` (first attempt without it: 9 errors, "VTRIM_REQUIRE_NGSPICE=1 but ngspice is not on PATH").

## Commands

```bash
git clone /mnt/c/RevSilicon/VTrim ~/vtrim && cd ~/vtrim
git remote rename origin win && git remote add origin https://github.com/Rev-Silicon/VTrim.git
uv python install 3.12
uv sync --locked --extra tcad --extra mesh        # dev group is in the default sync
# ngspice: see docs/software/NGSPICE.md
uv run vtrim doctor --require-ngspice
uv run python scripts/check.py
VTRIM_REQUIRE_NGSPICE=1 uv run pytest -q -rP -m needs_ngspice
uv run pytest -q tests/regression
uv run vtrim run E06
git worktree add ~/vtrim-tcad win/feat/tcad-devsim-gmsh
(cd ~/vtrim-tcad && uv sync --locked --extra tcad --extra mesh && uv run pytest -q -rP -m "needs_devsim or needs_gmsh")
```

## Results on `main` (`f6d0e98`)

**`vtrim doctor --require-ngspice`**: exit 0. Checks `[ok]` for python 3.12.13, numpy, scipy,
pydantic, yaml, jsonschema, matplotlib, devsim, gmsh, schemas/, netlists/, ngspice
(`/home/pranav/.local/opt/ngspice-45.2/bin/ngspice`); `[unavailable] streamlit (optional)`;
`[ok] ngspice version matches reference 45.2`.

**`scripts/check.py`**: ruff check, ruff format and mypy passed (69 files). **pytest FAILED, exit 1**:

```
FAILED tests/unit/test_interfaces_and_cli.py::test_doctor_requires_ngspice_only_when_requested
1 failed, 448 passed, 9 skipped, 1 xfailed in 27.72s
E   assert '[unavailable] ngspice' in 'vtrim 0.1.0 | python 3.12.13 | Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.35\nenvironment:\n  os: Linu...ce (circuit backend) /home/pranav/.local/opt/ngspice-45.2/bin/ngspice\n  [ok] ngspice version matches reference 45.2\n'
```

Cause: the test monkeypatches `shutil.which` to return `None` but not the machine file, so a
developer `machine.toml` that sets `ngspice` leaks in. This is a test hermeticity bug in `main`,
not an environment fault. It is fixed on `feat/doctor-functional` (the test now points
`VTRIM_CONFIG` at an empty file and unsets `VTRIM_NGSPICE`).

**`VTRIM_REQUIRE_NGSPICE=1 pytest -m needs_ngspice`**: `9 passed, 450 deselected` (after adding the
`PATH` symlink). Quoted outputs:

```
SA_SYMMETRIC offset_V=9.765625e-05 uncertainty_V=9.765625e-05 status=ok
SA_RECOVERY dVth=0.01 MN1 -> (0.010058593750000002, 9.765624999999965e-05, <SimStatus.OK: 'ok'>)  MN2 -> (-0.010058593750000002, 9.765624999999965e-05, <SimStatus.OK: 'ok'>)
SA_RECOVERY dVth=0.02 MN1 -> (0.020019531250000007, 9.765624999999965e-05, <SimStatus.OK: 'ok'>)  MN2 -> (-0.020019531250000007, 9.765624999999965e-05, <SimStatus.OK: 'ok'>)
```

**`pytest -q tests/regression`**: `33 passed in 0.84s`. No warnings and no failures were printed.

**`vtrim run E06`**: exit 0, `E06: status=passed manifest=/home/pranav/vtrim-results/E06-20261206T032817Z-206acf/manifest.json`.
Manifest `status: passed`, `is_fixture: true` (F0 fixture). Metrics:

```
reference_split_V_at_dvin_p10mV 0.9999999927277943
offset_V.sym                    9.765625e-05      uncertainty_V.sym        9.765625e-05
offset_V.MN1_p10mV              0.010058593750000002   offset_V.MN1_p20mV  0.020019531250000007
offset_V.MN2_p10mV             -0.010058593750000002   offset_V.MN2_p20mV -0.020019531250000007
uncertainty_V.* (all four)      9.765624999999965e-05
```

Injected 10 mV and 20 mV Vth shifts are recovered to within one search step (about 0.1 mV), with
the expected sign flip between MN1 and MN2. The search resolution (97.7 uV) is the stated
uncertainty. This verifies the readout on a fixture netlist; it is not evidence about any device.

## TCAD branch `win/feat/tcad-devsim-gmsh` (`77c3076`), separate worktree

`pytest -q -rP -m "needs_devsim or needs_gmsh"`: `2 passed, 460 deselected in 1.37s`.

| Check | Simulated | Analytic | Relative error |
|---|---|---|---|
| DEVSIM 1D parallel-plate capacitor (eps_r 3.9, 1 cm, per cm^2) | 3.451499999999999e-13 F/cm^2 | 3.4515e-13 F/cm^2 | 2.93e-16 |
| Gmsh + DEVSIM Si/SiO2 series stack (per cm depth) | 6.471771497907674e-12 F/cm | 6.471562500000002e-12 F/cm | 3.23e-05 (tolerance 1e-3) |

Gate and body charge are equal and opposite (6.4718e-12 C/cm). devsim 2.12.0. The Linux CI value
quoted in `docs/software/GMSH.md` (3.2e-5) is reproduced.

## `vtrim doctor --functional` (branch `feat/doctor-functional`)

Probes live in `src/vtrim/execution/probes.py` (L3); `cli.py` only prints them. Unit tests with
fake subprocess results are in `tests/unit/test_doctor_probes.py` and need none of the tools.
On this machine:

```
functional probes (tiny real jobs in subprocesses):
  [ok] devsim functional: devsim 2.12.0, 1D capacitor C rel. error vs analytic 0.00e+00
  [ok] gmsh functional: gmsh 4.15.2, 2D mesh with 98 nodes
  [ok] ngspice functional: .op solved; OSDI available (pre_osdi command present)
```

**OSDI**: compiled in (configure: `OSDI features included`; `pre_osdi` exists and fails only on
the missing file). No `.osdi` model library (for example BSIM-CMG) was built or loaded, so
OSDI model simulation itself is untested here.

`scripts/check.py` on the branch: ruff, ruff format, mypy (70 files) pass; `470 passed, 1 xfailed`;
agent-config check passes. (The 9 skips on `main` disappear because ngspice is on `PATH`.)

## Windows check of the same branch

`uv run --locked python scripts/check.py` from a Windows worktree (`C:/RevSilicon/VTrim-doctor`,
created from `win/feat/doctor-functional` at `0901e26`, Windows 11, Python 3.12.13, no ngspice
configured): ruff and format clean, mypy `no issues found in 70 source files`,
`461 passed, 9 skipped, 1 xfailed`, agent-config check passes, exit 0. The 9 skips are the
`needs_ngspice` tests (no ngspice on that machine), as expected. The probe unit tests run there
with fake subprocess results.

## Failures and caveats

- `main` `scripts/check.py` fails on a machine with `ngspice` in `machine.toml` (hermeticity bug in
  `test_doctor_requires_ngspice_only_when_requested`, verbatim above); fixed on this branch.
- The `needs_ngspice` fixtures need ngspice on `PATH`; `machine.toml` alone is not enough.
- The ngspice 45.2 URL given in the original plan (`.../ng-spice-rework/45.2/...`) returns 404.
- Not tested: OSDI model loading (no `.osdi` file), the devsim wheel's import failure on Windows
  (the probe's `broken` path is covered only by a fake `RuntimeError` in unit tests), arm64.
