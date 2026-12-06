# DEVSIM

| Item | Value |
|---|---|
| Package | `devsim` (PyPI), extra `tcad` (`uv sync --locked --extra tcad`) |
| Version | 2.12.0 (pinned in `uv.lock`) |
| License | Apache-2.0 (DEVSIM LLC) |
| Layer (ADR 0004) | L2-like: lazy import inside functions, no env or config reads, paths injected |
| Code | `tcad/devsim/` |

## Install and OS notes
`uv sync --locked --extra tcad --extra mesh` (venv only; nothing system-wide).
- **Windows 11 (this workstation, Python 3.12.13): `import devsim` raises `RuntimeError: Issues initializing DEVSIM`** because the wheel looks for `libopenblas.dll`/`liblapack.dll`/`libblas.dll` or Intel MKL and none is present. The scipy/numpy OpenBLAS DLLs use prefixed symbols and do not work as `DEVSIM_MATH_LIBS`. Fixing this needs a system BLAS/MKL install, which is out of scope; DEVSIM numerics are therefore verified in CI on Linux.
- `vtrim doctor` checks `importlib.util.find_spec("devsim")` only, so it reports `[ok] devsim` on Windows even though the import fails. Making doctor attempt the import is a small follow-up in `src/vtrim/cli.py` (outside this PR's file scope).
- **Linux (CI) also needs system BLAS/LAPACK:** the devsim wheel dlopens `libopenblas.so`, `liblapack.so` and `libblas.so`. The first CI run failed without them; the `tcad` job now installs `libopenblas-dev liblapack-dev libblas-dev`.
- The test and conftest logic treat any import exception as `unavailable` (skip), or a failure when `VTRIM_REQUIRE_TCAD=1` (set in the `tcad` CI job).

## What was reproduced
`tcad/devsim/examples/cap1d_reference.py` reproduces the official `examples/capacitance/cap1d.py` (commit 438ccb280aec7308522cc0e4b01de3c3033bd78b), wrapped as `capacitance_1d()`. The analytic check is the parallel-plate capacitance C = eps*A/d (eps = 3.9 * 8.85e-14 F/cm, d = 1 cm, A = 1 cm^2). Tolerance, fixed before the first run: relative error < 1e-6 (the solver converges to 1e-10 and the 1D linear problem is exact).

Result (CI run 47602296570, Linux ubuntu-26.04, devsim 2.12.0): simulated C = 3.4515e-13 F/cm^2 (3.451499999999999e-13) vs analytic 3.4515e-13 F/cm^2, relative error 2.9e-16 (tolerance 1e-6). Contact charges +3.4515e-13 and -3.4515e-13 C/cm^2, as expected for a closed capacitor. Not run on Windows (see install notes).

This 1D case is a code, plumbing, units and contact-charge-sign check, not a discriminating benchmark. Linear elements reproduce a linear potential exactly, so 2.9e-16 is expected. Treat it as a plumbing check, not a benchmark.

## Lint and type scope
`scripts/check.py` runs ruff (check and format) on `tcad/` as well as `src`, `tests`, `apps` and `scripts`. mypy stays scoped to the `vtrim` package and does not cover `tcad/`.

## What DEVSIM provides vs what VTrim must write
| DEVSIM provides | VTrim must write |
|---|---|
| Mesh handling (1D/2D/3D, gmsh import), finite-volume assembly framework, symbolic model derivatives, Newton solver with sparse direct/iterative linear solvers, contact and interface equations, charge integration | Drift-diffusion equation set choice and verification (Scharfetter-Gummel currents, recombination), mobility models, boundary and contact physics for the CFET geometry |
| Generic helpers in `devsim.python_packages` (`simple_physics`, `ramp`) | Id-Vg sweep driver and Vth extraction (signed Vth, Vth_p < 0) with explicit statuses for non-convergence |
| | Ferroelectric bound-charge interface condition (Preisach state coupling at the gate-stack interface) |
| | Density-gradient quantum correction |
| | Calibration against any measured or licensed data (none is used here), and fidelity labelling (these runs are F0 numerics checks) |

## Dimensionality warning
A transverse CFET cross-section is a 2D slice with no source-to-drain direction. Current flows normal to that plane, so a 2D cross-section solve cannot produce Id-Vg by itself: it gives electrostatics (potential, charge, capacitance, threshold-relevant band bending) only. Getting Id-Vg needs a longitudinal slice, a 3D solve, or a quasi-3D coupling with a compact model. ADR 0006 is being drafted separately; this note does not decide it.
