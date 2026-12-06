# Software stack

> **Status: v0.1, 5 Dec 2026.** Which tools VTrim uses, why, and how far each one is real today. Part of the [knowledge base](KNOWLEDGE_BASE.md). Facts come from `pyproject.toml`, `uv.lock` and the audit of 2026-12-05. Anything not verified is marked **UNVERIFIED**.

## Rule for the critical path

A tool enters the critical path **only for a scientific capability the existing stack lacks.** Convenience, polish and familiarity are not reasons. A tool that is absent today and needed for a never-cut item (see [KNOWLEDGE_BASE.md §8](KNOWLEDGE_BASE.md)) is a blocker to resolve, not something to hide.

**Priority vocabulary:** core (everything depends on it) · critical (a never-cut capability depends on it) · high · conditional (only if a named condition holds) · optional · experimental.
**Status vocabulary:** installed and operational · declared extra (in `pyproject.toml` optional dependencies, not installed by default) · adapter (VTrim code exists, tool absent) · docs-only · absent.

## Dependency classes (from `pyproject.toml`)

| Class | Packages |
|---|---|
| Required (`dependencies`) | numpy, scipy, pydantic, pyyaml, jsonschema, matplotlib |
| Dev group | pytest, ruff, mypy, types-PyYAML, types-jsonschema |
| Optional extras | `demo`: streamlit · `tcad`: devsim · `mesh`: gmsh |
| External executables | ngspice (not a Python package; real runs happen in CI, WSL2, Linux or the container) |
| Not declared anywhere | SALib, meshio, FEniCSx, SymPy, Plotly, PyVista, FerroX, OpenVAF, BSIM-CMG |
| Experimental | FerroX, density-gradient, FEniCSx, Blender |

`pandas` appears in `uv.lock` but is not declared in `pyproject.toml`; presumably it is a transitive dependency of streamlit (UNVERIFIED). Do not import it from VTrim code without declaring it.

## Layer A: scientific engines

| Tool | Purpose | Priority | Status | License and OS notes | Critical path |
|---|---|---|---|---|---|
| NumPy | Arrays, linear algebra | core | installed and operational | BSD-style, cross-platform (UNVERIFIED text) | yes |
| SciPy | Sparse solvers used by the F1 solver | core | installed and operational | BSD-style (UNVERIFIED text) | yes |
| F1 finite-volume solver (`electrostatics/backends/f1_fv.py`, `poisson.py`) | 2D electrostatics, bound charge, coupling matrix K | core | installed and operational; verified on 1D-exact cases | project code, license undecided (H-04) | yes |
| DEVSIM | Drift-diffusion reference transistor; the check on the K to ΔVth mapping | critical (never-cut) | declared extra (`tcad`), **not installed**; `devsim_solver.py` is a stub. Wheel availability for Python 3.12 on Windows and Linux is open (Q-CIR-06) | Apache-2.0 (source: SPDX header of upstream `examples/capacitance/cap1d.py` at commit 438ccb28, cited by `tcad/devsim/cap1d_reference.py` on branch `feat/tcad-devsim-gmsh`; covers upstream examples, the package licence itself is not separately checked) | yes, once installed |
| Gmsh | Meshes for DEVSIM and refinement studies | high | declared extra (`mesh`), **not installed** | GPLv2+ (UNVERIFIED: not installed, no metadata or LICENSE file checked); use as a separate optional tool, never link or vendor it | conditional on DEVSIM |
| Preisach relay model (`ferroelectric/preisach.py`) | Pulse history to polarization | core | installed and operational, F0, unfitted | project code | yes |
| FerroX | Ferroelectric phase-field comparison | experimental | absent; feasibility pending (separate workstream) | UNVERIFIED | no |
| ngspice | Circuit simulation | core | installed and operational in CI (45.2); not installed on the lead's Windows machine (as of 2026-12-05) | BSD-style (UNVERIFIED); Linux and Windows builds exist; OSDI support by build is open (Q-CIR-02) | yes |
| BSIM-CMG | Realistic multi-gate compact model | conditional (only if the card and OSDI route is confirmed) | docs-only | Use agreement applies (Q-CIR-04); do not commit cards | no |
| OpenVAF-Reloaded | Compile Verilog-A to OSDI for ngspice | conditional (needed only with BSIM-CMG) | docs-only | GPL-3.0 (UNVERIFIED: no LICENSE file checked); maintenance status open (Q-CIR-04); keep as a separate tool, do not vendor | no |
| Density-gradient quantum correction | Quantum confinement sensitivity | optional | absent | method, not a package; DEVSIM support UNVERIFIED | no |

## Layer B: analysis and reproducibility

| Tool | Purpose | Priority | Status | License and OS notes | Critical path |
|---|---|---|---|---|---|
| SciPy optimize | Fitting, root finding | core | installed and operational | as SciPy | yes |
| SALib | Morris and Sobol sensitivity for E08 | high | absent, not declared | UNVERIFIED | no; add when E08 sensitivity starts, because global sensitivity is a capability SciPy lacks |
| NumPy RNG | Seeded, spawn-keyed streams (`execution/seeds.py`) | core | installed and operational | as NumPy | yes |
| pandas | Tabular results | optional | not declared (see above) | UNVERIFIED | no |
| pytest | Test runner | core | installed (dev group) | MIT (UNVERIFIED) | yes |
| Pydantic | Contracts and config validation | core | installed and operational | MIT (UNVERIFIED) | yes |
| meshio | Mesh format conversion | optional | absent | UNVERIFIED | no |
| FEniCSx | Alternative 2D/3D FEM backend | optional, deferred | absent | LGPL (UNVERIFIED); Windows support is poor, UNVERIFIED | no |
| SymPy | Symbolic checks of analytic solutions | optional | absent | UNVERIFIED | no |

## Layer C: visualization and presentation

| Tool | Purpose | Priority | Status | License and OS notes | Critical path |
|---|---|---|---|---|---|
| Matplotlib | Static figures | high | declared required, **currently unused** | BSD-style (UNVERIFIED) | no |
| Plotly | Interactive plots | optional | absent | UNVERIFIED | no |
| PyVista | 3D field views | optional | absent | UNVERIFIED | no |
| ParaView | Field inspection | optional | absent | UNVERIFIED | no |
| Streamlit | Research dashboard | high (schedule) | declared extra (`demo`); `apps/demo` is a placeholder | Apache-2.0 (UNVERIFIED) | no |
| Blender | Rendered device views | experimental, first to defer | absent | UNVERIFIED | no |
| FFmpeg | Video assembly for the pitch | optional | absent | UNVERIFIED | no |
| Mermaid / SVG | Diagrams in docs | high | in use inline in markdown; SVG figures planned ([KNOWLEDGE_BASE.md §9](KNOWLEDGE_BASE.md)) | n/a | no |

## Gaps that affect science

1. **DEVSIM is not installed.** The never-cut DEVSIM reference transistor and cross-simulator agreement (evidence rung 4) are impossible until it is. Check wheel availability first (Q-CIR-06).
2. **No mobile-carrier model anywhere in the F1 path** (A-002, A-048). Screening investigations need DEVSIM or an explicit screening model.
3. **No open CFET compact cards.** Level-1 cards stay synthetic ([SCIENTIFIC_RISKS.md](SCIENTIFIC_RISKS.md)).
4. **Matplotlib declared, unused; Streamlit placeholder.** Visualization is not evidence.

Deferral order when time runs short is in [ROADMAP.md](ROADMAP.md).
