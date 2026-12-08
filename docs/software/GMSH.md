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

`mesh_quality(Path("stack.msh"))` reports the node count, first-order triangle count, largest angle and count of triangles whose largest angle exceeds 90° by more than `1e-6` degrees. It reads XY-planar MSH 2.2 ASCII with linear triangles and first-order point and line boundaries without importing Gmsh. Malformed, degenerate, or unsupported geometry raises `ValueError`. The preflight is an obtuse-angle check only. It is not a Delaunay check: obtuse is not the same as non-Delaunay, and a Delaunay test would need to inspect whether each triangle's circumcircle contains other mesh nodes, which is not done. Triangle angles use exact integer arithmetic on the parsed coordinates, so mixed-scale triangles (for example edges of 1e300 and 1e-300) are not misreported as zero-area. Quadrilateral elements (type 3) and other unsupported types raise `ValueError`. Mesh convergence requires a solution-based check. [Gmsh MSH 2 format](https://gmsh.info/doc/texinfo/#MSH-file-format-version-2)

## What was verified
A 2D stack (width 1e-5 cm, silicon 1e-6 cm, oxide 2e-7 cm) with physical groups `silicon`, `oxide`, `body_contact`, `gate_contact`, `si_ox_interface` is imported via `create_gmsh_mesh`, `add_gmsh_region`, `add_gmsh_contact` and `add_gmsh_interface` (API as in the official `examples/mobility/gmsh_mos2d_create.py`). Both layers are undoped dielectrics (eps_r 11.7 and 3.9), so the analytic value is the series capacitor C = W / (t_ox/eps_ox + t_si/eps_si) per cm depth. Tolerance: relative error < 1e-3, set before the runs; it is not derived from an error estimate.

In CI run 47602296570 with the locked Gmsh version and DEVSIM 2.12.0, simulated C = 6.471771e-12 F/cm and analytic C = 6.4715625e-12 F/cm, for a relative error of 3.2e-5. The 1e-3 tolerance is a regression gate for the fixture. Gate and body charges are equal and opposite (6.4718e-12 C/cm). The natural Neumann side walls and flat interface give a one-dimensional analytic field.

## Mesh-refinement study (Phase 2, WSL2, devsim 2.12.0, gmsh 4.15.2)
`tcad/devsim/stack_refinement.py` tests the same geometry at four mesh sizes. Each solve releases its DEVSIM device and mesh. Effective mesh size is `h_eff = sqrt(area/n_nodes)`. The reported error is `|C_sim - C_analytic| / C_analytic`. The unstructured tolerance of 1e-3 was set before any run. The structured control uses 1e-10, set after an exploratory run showed round-off errors near 1e-15.

In WSL, run `uv sync --locked --extra tcad --extra mesh` followed by `VTRIM_REQUIRE_TCAD=1 uv run --locked --extra tcad --extra mesh pytest -q tests/unit/test_devsim_reference.py -k stack`.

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

The tested unstructured meshes show non-monotone error as `h` decreases. All four structured controls and the tested unstructured mesh with zero obtuse triangles agree with the analytic value to round-off. The three tested unstructured meshes containing obtuse triangles show larger errors. The mesh with 29 obtuse triangles has a smaller error than the mesh with two, so the count alone is insufficient to predict error.

An obtuse triangle can occur in a Delaunay triangulation. DEVSIM's 2D edge coupling uses the unsigned distance from the edge midpoint to the circumcenter, which lies outside an obtuse triangle. The upstream report demonstrates the effect of using unsigned distances in DEVSIM. For this stack the mechanism is consistent with the tested results and has not been isolated per element. [Pinned DEVSIM source](https://github.com/devsim/devsim/blob/438ccb280aec7308522cc0e4b01de3c3033bd78b/src/GeomModels/TriangleEdgeCouple.cc#L63-L76) · [DEVSIM issue #182](https://github.com/devsim/devsim/issues/182)

The study reports direct error against the known analytic solution. Its observed errors and 1e-3 regression gate apply to this fixture. The mesh sequence does not establish a convergence order or a bound for other meshes.

This is a numerics check of the import path and the interface condition, not a CFET model, and carries no physics-fidelity claim beyond F0.
