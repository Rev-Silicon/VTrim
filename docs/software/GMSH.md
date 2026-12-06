# Gmsh

| Item | Value |
|---|---|
| Package | `gmsh` (PyPI official Python API), extra `mesh` (`uv sync --locked --extra mesh`) |
| Version | 4.15.2 (Windows 11, Python 3.12.13, in `uv.lock`) |
| License | GPL-2.0-or-later. Used only as a separate, optional pip tool that VTrim imports lazily; VTrim does not vendor or redistribute it. **Open question for the mentor:** whether importing it from VTrim code raises any licensing concern for the submission or later release. |
| Code | `tcad/gmsh/oxide_on_silicon.py` (mesh), `tcad/devsim/gmsh_stack_capacitance.py` (DEVSIM solve) |

## Install and OS notes
`uv sync --locked --extra tcad --extra mesh`. On Windows the wheel imports and meshes without extra setup. On Linux the wheel needs `libglu1-mesa` and `libxcursor1` (installed with `apt-get` in the CI `tcad` job only).
Meshes are written as MSH 2.2 ASCII (`Mesh.MshFileVersion = 2.2`), which DEVSIM's reader accepts. Lengths are in cm (DEVSIM convention).

## What was verified
A 2D stack (width 1e-5 cm, silicon 1e-6 cm, oxide 2e-7 cm) with physical groups `silicon`, `oxide`, `body_contact`, `gate_contact`, `si_ox_interface` is imported via `create_gmsh_mesh`, `add_gmsh_region`, `add_gmsh_contact` and `add_gmsh_interface` (API as in the official `examples/mobility/gmsh_mos2d_create.py`). Both layers are undoped dielectrics (eps_r 11.7 and 3.9), so the analytic value is the series capacitor C = W / (t_ox/eps_ox + t_si/eps_si) per cm depth. Tolerance: relative error < 1e-3, set before the runs; it is not derived from an error estimate.

Result (CI run 47602296570, Linux, gmsh as locked in uv.lock, devsim 2.12.0): simulated C = 6.471771e-12 F/cm vs analytic 6.4715625e-12 F/cm, relative error 3.2e-5 (tolerance 1e-3). Gate and body charges are equal and opposite (6.4718e-12 C/cm). With natural Neumann side walls and a flat interface the field is exactly 1D, so fringing does not explain the residual. It is attributed to unstructured-mesh finite-volume discretisation; this is not demonstrated. A mesh-refinement study is planned (Phase 2, WSL).

This is a numerics check of the import path and the interface condition, not a CFET model, and carries no physics-fidelity claim beyond F0.
