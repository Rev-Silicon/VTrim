# DEVSIM fixed-polarization stack fixture

**F0 numerical verification.** A pair of fixed-potential plates bounds a one-dimensional dielectric/film/dielectric stack. The fixture splits the 3 nm dielectric of the [F1 polarization benchmark](../../tests/physics/test_polarization.py) into two equal layers around its 2 nm film. The outer permittivity is `5e-11 F/m`, the film permittivity is `3e-10 F/m`, and the tested polarization magnitude is `0.2 C/m²`. All inputs are assumed (`is_fixture: true`, `classification: assumed`).

Positive polarization points from the left plate to the right. There is no free volume charge or interface free charge. The DEVSIM edge flux is `D = εE + P`, with an edge-direction factor on the fixed film polarization. The interface equations enforce continuous potential and conserve the displacement flux. The model represents polarization solely through `D`.

For an independent analytic comparison, let `tᵢ` and `εᵢ` denote layer thickness and permittivity, and let `Pᵢ` be zero in both outer layers. The conserved displacement is `D = (V_left − V_right + P·t_film/ε_film) / Σ(tᵢ/εᵢ)`. Each layer has `Eᵢ = (D − Pᵢ)/εᵢ` and a linear potential with slope `−Eᵢ`. Traversing the interfaces from left to right gives jumps in `εE` of `−P` and `+P`. The left and right electrodes carry free charge densities `+D` and `−D`. For grounded plates and `P = +0.2 C/m²`, the analytic displacement is `+0.02 C/m²` and the interface potentials are `−0.6 V` and `+0.6 V`.

The absolute tolerances are `1e-9` times the characteristic scales `|P|·t_film/ε_film` for voltage, that scale divided by the thinner dielectric thickness for electric field, and `|P|` for displacement, jump and electrode charge. Those tolerances allow native-solver and round-off error for the piecewise-linear, interface-aligned solution. They are also applied to exact-zero quantities. Tests cover grounded plates, prescribed unequal plate voltage, both polarization signs, the zero-polarization limit, and a bias that cancels electrode charge.

Commit `4a0eb46` recorded the tests and tolerances before the first DEVSIM run. That run failed all six electrostatic cases with a singular matrix. Registering the missing `ElectricField` derivatives in `35be35f` resolved the singular matrix. In that revision the cancellation case still failed the relative Newton convergence check at a zero-potential plateau despite absolute updates near `1e-16 V`.

Commit `17358fe` added the same positive voltage reference to both contacts inside DEVSIM and removed it from returned potentials. The pure dielectric equations depend only on potential differences, so this gauge choice preserves fields, displacement, and terminal charge. Both numerical corrections followed the observed failures. Geometry, test cases, solver settings, and comparison tolerances remained fixed through `380d644`.

Run in WSL with the locked `tcad` extra and DEVSIM's native BLAS/LAPACK libraries installed. [Tool setup](DEVSIM.md)

```bash
uv sync --locked --extra tcad
VTRIM_REQUIRE_TCAD=1 uv run --locked --extra tcad pytest -q tests/physics/test_devsim_polarized_stack.py
```

At `380d6443bd442b1c22afa03d74064466104c18a1`, the required fixture suite reported `11 passed in 0.14s` in Ubuntu 22.04.5 LTS under WSL2 with Python 3.12.13 and locked DEVSIM 2.12.0. The suite includes six analytic comparisons, three input checks, and two failure-cleanup checks.

This is F0 electrostatic groundwork for Route P. Validation of the polarization-to-threshold mapping requires independent threshold extraction with bound charge in the transport geometry. The fixture uses prescribed polarization and fixed-potential electrodes. [ADR 0006](../decisions/0006-transport-dimensionality.md)
