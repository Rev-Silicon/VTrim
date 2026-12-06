# Third-party notice (tcad/devsim)

The following files are adapted from DEVSIM examples (Copyright 2013 DEVSIM LLC, Apache-2.0; full text in `LICENSE-APACHE-2.0.txt`):

| File | Adapted from |
|---|---|
| `examples/cap1d_reference.py` | `examples/capacitance/cap1d.py` |
| `gmsh_stack_capacitance.py` | `examples/mobility/gmsh_mos2d_create.py` (gmsh import API) |

Upstream: https://github.com/devsim/devsim, commit 438ccb280aec7308522cc0e4b01de3c3033bd78b (438ccb28).
Changes: wrapped in functions returning numbers, parameters passed as arguments, lazy devsim import, analytic checks added.
