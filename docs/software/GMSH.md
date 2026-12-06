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

Result (CI run 47602296570, Linux, gmsh as locked in uv.lock, devsim 2.12.0): simulated C = 6.471771e-12 F/cm vs analytic 6.4715625e-12 F/cm, relative error 3.2e-5 (tolerance 1e-3). Gate and body charges are equal and opposite (6.4718e-12 C/cm). With natural Neumann side walls and a flat interface the field is exactly 1D, so fringing does not explain the residual. The attribution to "unstructured-mesh finite-volume discretisation" was tested in the refinement study below and **not confirmed**.

## Mesh-refinement study (Phase 2, WSL2, devsim 2.12.0, gmsh 4.15.2)
Code: `tcad/devsim/stack_refinement.py`; test `test_stack_refinement_study` (marked `slow`, `needs_gmsh`). Same geometry as above; `h_eff = sqrt(area/n_nodes)`; error is `|C_sim - C_analytic| / C_analytic`. Tolerances: 1e-3 for unstructured levels (set before any run); 1e-10 for the structured control (set after an exploratory run showed ~1e-15, a round-off bound, not fitted).

| Mesh | gmsh size h (cm) | nodes | h_eff (cm) | max angle (deg) | obtuse triangles | rel. error |
|---|---|---|---|---|---|---|
| unstructured | 2e-7 | 461 | 1.61e-7 | 90.0 | 0 | 4.7e-14 |
| unstructured | 1e-7 | 1518 | 8.89e-8 | 90.4 | 2 | 3.2e-5 |
| unstructured | 5e-8 | 5888 | 4.51e-8 | 94.4 | 46 | 2.9e-4 |
| unstructured | 2.5e-8 | 23067 | 2.28e-8 | 99.1 | 29 | 2.2e-5 |
| structured (right triangles) | 2e-7 | 357 | 1.83e-7 | 90.0 | 0 | 3.1e-15 |
| structured | 1e-7 | 1313 | 9.56e-8 | 90.0 | 0 | 4.9e-15 |
| structured | 5e-8 | 5025 | 4.89e-8 | 90.0 | 0 | 1.5e-15 |
| structured | 2.5e-8 | 19649 | 2.47e-8 | 90.0 | 0 | 3.2e-15 |

Findings:
- The error does not shrink with h. On the unstructured mesh it is non-monotone (observed pairwise orders -34, -3.2, +3.8), so **no observed order or GCI is reported** (a GCI needs a monotone sequence). The structured control sits at round-off (1e-15) at every size, so there is no order to measure either.
- The discretisation is therefore exact for this problem (piecewise-linear potential, continuous D across a flat interface) whenever all triangles are non-obtuse, and the residual is not a discretisation-order effect. The residual appears only on meshes with obtuse triangles (max angle > 90 deg) and tracks their presence and count, not h. The unstructured level with zero obtuse triangles is also exact (4.7e-14). Likely mechanism: obtuse triangles put the dual-cell circumcentre outside the element, which changes the edge coupling; this mechanism is consistent with the data but is not isolated per triangle.
- The eps0 constant (8.85e-14) is not a cause: it appears identically in the simulated and analytic values and cancels in the ratio.
- Consequence: the stack check is a mesh-quality-sensitive consistency check at the 1e-4 level on gmsh default meshes, not evidence of convergence. Use the 1e-3 tolerance as a bound on obtuse-mesh error, and prefer meshes without obtuse triangles where 1D-exact fields matter.

This is a numerics check of the import path and the interface condition, not a CFET model, and carries no physics-fidelity claim beyond F0.
