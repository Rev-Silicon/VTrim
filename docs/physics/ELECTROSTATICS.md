# Electrostatics, coupling and K-matrix extraction (workstream A)

> **Status:** design document v0.1 (3 Dec 2026). A first F1 solver and mesh exist; §0 shows what is implemented and what is not. They run only on **synthetic fixture inputs**. VTrim has **no simulation results**, and every geometry and material value in `configs/` is still `unresolved`.
> Equations marked **[derived]** were derived for this document from the cited governing equations. They are working hypotheses until the benchmarks in §7 confirm them in code.
> Owner: workstream A (device, mesh, electrostatics, extraction). The K → compact mapping is shared with workstream C ([COMPACT_MODEL.md](COMPACT_MODEL.md)).
> Index: [../PHYSICS.md](../PHYSICS.md) · Ferroelectric state: [FERROELECTRIC.md](FERROELECTRIC.md) · Compact model: [COMPACT_MODEL.md](COMPACT_MODEL.md) · Contracts: [../INTERFACES.md](../INTERFACES.md), [`src/vtrim/core/interfaces.py`](../../src/vtrim/core/interfaces.py) · Contract proposal: [ADR 0002](../decisions/0002-interface-v0.1-freeze.md)

---

## 0. Implementation status (reconciled with the code on 3 Dec 2026)

**What runs today:** an F1 fixed-voltage solve, with optional cell-wise polarization **P** and fixed free charge $\rho_f$, on synthetic inputs marked `is_fixture: true`. No experiment manifest exists and no material value from `configs/` is used. Commands are in [../SETUP.md](../SETUP.md).

### 0.1 Formulation vs code

| Element (section here) | Code today | Status |
|---|---|---|
| Region-tagged cross-section (§2) | `vtrim.device.geometry.cross_section_regions` builds B0, B1 and V1 from `CrossSectionDimensions` and `TrimWall`. One sheet per tier; `upper_tier` sets n/p order. Each `RegionRectangle` has a material and optional terminal. | Partial: B2, V2 and multi-sheet stacks raise `unsupported`. |
| Interface-aligned mesh (§5, §6) | `vtrim.device.mesh.build_cfet_mesh(..., subdivisions)`: a tensor grid with a line at every rectangle edge plus a `padding_m` margin. Every interval is split into `subdivisions` equal cells. Returns `Geometry` (CCW quads, region IDs, terminals = all nodes of terminal cells) and `RectilinearMesh` edges. | Implemented. |
| Discretization (§5.2) | `vtrim.electrostatics.poisson.solve_dirichlet_grid`: node unknowns. Each edge gets half-cell dual-face contributions from its adjoining cells, i.e. length-weighted arithmetic coefficients, plus the $\ell_c\,\mathbf P_c\cdot\hat{\mathbf t}$ flux of each piece. Derivation, units and signs are in the module docstring. | Implemented; **matches the §5.2 recommendation.** |
| Harmonic mean (§5.1) | No explicit harmonic mean. It is implicit in the interface nodes, as §5.2 explains. The independent 1D cell-centered reference solver does not exist yet. | As recommended; reference solver planned. |
| Permittivity input (§3) | Caller passes a per-cell absolute permittivity array `(ny, nx)`; every cell, metal included, must be > 0. No material→ε mapping yet. | Partial. |
| Polarization **P** (§3, §5.3) | `polarization_C_per_m2`, a per-cell `(ny, nx, 2)` array of $(P_x, P_y)$ in C/m²; `region_polarization` expands per-region values. P enters only inside the edge D-flux, so bound charge is counted once (§5.3 item 1, option a). `None` is the Laplace solve, and P = 0 reproduces it bit for bit. No P ↔ `PolarizationState` mapping yet (needs $\hat{\mathbf n}_{tc}$ per electrode). | Implemented (F1, fixed P). |
| Fixed charge / carriers (§3.4, S1–S3) | `free_charge_C_per_m3`: per-cell $\rho_f$, a quarter of each cell's charge lumped to each corner node (S1-ready). No carriers: S0/S1 only, with whatever ε the caller assigns to Si. | Partial. |
| Dirichlet terminals (§4) | Node sets from `Geometry.terminals`. The applied voltage is used directly as the potential (no work-function offset). | Partial. |
| Outer boundaries (§4) | Zero normal flux on all four domain edges, `padding_m` from the device. | Implemented (far-field truncation option). Domain-size study not done. |
| Floating terminal (§4) | Not supported. | Planned (needs gap G3). |
| Terminal charge (§5.4) | Net outward D-flux of the terminal's nodes (P included, §5.3 item 4) minus the enclosed $\rho_f$, in C/m. Positive on the higher-potential electrode at P = 0. | Implemented. |
| Capacitance matrix (§5.4) | Not implemented. One column per `solve_dirichlet_grid` call is possible today. | Planned. |
| Field recovery (§5.5) | Cell-center mean of the two edge differences (equal to the bilinear gradient). Array `(ny, nx, 2)` indexed `[y, x]`. | Implemented; reshape needed for the contract. |
| Linear algebra (§5.6) | `splu` on the interior block, after removing the common-mode voltage. `factor_dirichlet_grid` factors once and `DirichletGrid.solve` reuses it for any voltage, P or $\rho_f$ right-hand side; `solve_dirichlet_grid` is the one-shot form. | Implemented (R5). |
| `FieldResult`, residuals, `ElectrostaticsBackend` (§8, §12) | Functions return `DirichletSolution` / `PlateSolution`, not `FieldResult`. No residuals are reported. | Planned. |
| Channel metrics, K, SVD, selectivity (§9–§10) | `vtrim.electrostatics.coupling.extract_coupling`: metric M1 only (area-weighted mean of the bilinear φ over `channel_<tier>`). Returns `CouplingResult` with **K_psi = Δψ_i/P_j = L_ij (V·m²/C), not ΔVth**, rows (n, p), columns per control; α_g = ∂ψ/∂V_g per tier; zero-padded singular values, rank (round-off floor), κ. P is along n̂_tc (film → channel), so the diagonal is > 0. Read point: all terminals grounded, S0, P⁽⁰⁾ = 0; one factorization, one solve per control plus one for V_g. V2 is a proxy (`SHARED_CONTROL`: one state on both V1 films). Not done: M2/M3, −L/α_g mapping, uncertainty-aware rank, selectivity (§10.8), `FieldResult`. | Partial (F1, fixture). |
| Mesh convergence / GCI (§6) | `coupling.grid_convergence`: observed order, Richardson value, GCI_fine (F_s = 1.25), monotone/asymptotic flags. Applied to K_psi on the fixture (`tests/physics/test_coupling.py`). | Partial: K_psi only; other QoIs planned. |

### 0.2 Benchmarks that exist

| Benchmark (§7) | Test | What it checks |
|---|---|---|
| B1 parallel plate | `tests/physics/test_parallel_plates.py::test_parallel_plate_capacitor_within_2pct` | Subdivisions 1, 2 and 4 of a small grid. Potential matches the analytic line to 1e-12 V absolute. $E_y$ and C' within 2%. Plate charges sum to zero. Zero bias gives zero charge. |
| B2 two-layer, no P | `test_dielectric_interface_normal_D_continuity` | $\varepsilon E_y$ within 2% of the series-capacitor D on a non-uniform grid. Plate charges within 2%. |
| Stencil check (extra) | `test_lateral_flux_balances_with_nonuniform_permittivity` | Hand-solved nodal balances for a 2×2 grid with one high-ε cell, to 1e-12. Confirms the box-method coefficients. |
| V1 field fixture | `tests/physics/test_cfet_fields.py`; `scripts/e01_fixture.py` | **Uniform synthetic ε everywhere.** Equal terminal voltages give exactly zero field and charge. Driving `trim_n` vs `trim_p` gives vertically mirrored potentials (1e-12). Charges sum to ≈ 0. `trim_n` charge > 0 when it is the driven electrode. The script prints a JSON summary marked `is_fixture: true`, `classification: assumed`. |
| B3 multilayer with P | `tests/physics/test_polarization.py::test_mfim_stack_matches_closed_form` | Grounded two-layer stack with ±P in the film on a non-uniform grid. φ, $\varepsilon E_y+P_y$ (normal-D continuity), depolarization field and plate charges match the closed form to 1e-9 relative. |
| B5 bound charge once | `test_bound_charge_is_counted_once` | P in the flux matches the ±P sheets supplied as thin-row $\rho_f$ to $O(\delta/t)$. Supplying both doubles the interface potential (negative control). |
| B6 zero P, symmetry | `test_zero_polarization_and_free_charge_reproduce_laplace_exactly`; `test_v1_trim_polarization_is_bounded_and_mirrored` | P = 0 and $\rho_f$ = 0 are bit-identical to `None`. V1 with synthetic per-material ε: P in `hzo_n` mirrors P in `hzo_p` (1e-12 of $Pt_f/\varepsilon_f$), for both $P_x$ and $P_y$, at subdivisions 1, 2, 4. |
| B8 superposition | `test_applied_voltage_superposes_with_polarization` | $\phi(V,P)=\phi(V,0)+\phi(0,P)$ and charges, 1e-9; the P = 0 case is B2 at 1e-9. |
| B9 charge balance | `test_free_charge_matches_parabola_and_balances_terminals`; `test_uniform_polarization_creates_no_bulk_source`; V1 test | Uniform $\rho_f$: parabola and plate charges $-\rho_f d W/2$ to 1e-9. Uniform P across two dielectrics in a grounded box gives φ ≡ 0. V1 charges sum to < 1e-10 of max. |
| P sign (§2) | `test_polarization_toward_channel_raises_channel_potential` | P pointing from the trim toward the channel raises the potential beyond the film (1D) and the mean `channel_n` potential (V1, $P_x<0$). V1 shift is > 0 and below $Pt_f/\varepsilon_f$. |
| K_psi (§10) | `tests/physics/test_coupling.py` | Fixture V1: K independent of probe P (1e-9); diagonal > 0; cross-talk < 1 (value printed, no target); K permutes under the n/p mirror (1e-12); 2% two-refinement gate over subdivisions 4/8/16; shared control is rank 1 and equals the V1 row sum; K_np vs padding and isolation printed (R9/R11). |
| B4, B7 | — | Not implemented. Only the P-sign direction of B4 is tested (row above); the closed-form $K_{1D}$ is not. |

### 0.3 Review notes: where the code differs from this document

No code was changed; these are notes for review.

* **R1 Tolerances.** *Partly addressed:* the new P benchmarks, and B2 via the P = 0 case of B8, use 1e-9. B1/B2 in `test_parallel_plates.py` still assert E, D and C' to 2%. On an interface-aligned grid the box method should reproduce these 1D solutions to round-off (§7) **[derived]**. A ~1e-9 relative tolerance would catch regressions that the 2% gate cannot. Potential is already checked at 1e-12.
* **R2 Uniform permittivity in the V1 fixture.** It verifies symmetry and that the two trims can be driven independently. It does not test dielectric contrast (Si/HfO2/SiO2/HZO) in the CFET geometry. That needs sourced ε values, or an explicitly labelled assumed scenario.
* **R3 Polarization path.** *Resolved:* implemented as recommended, with B3 and B5 (§0.2). Original note: when added, put P inside the edge flux as a per-half-cell $\mathbf P_c\cdot\hat{\mathbf t}$ term (§5.2), not as a separate bound-charge source. Add B3 and B5 (with the double-count negative control) at the same time.
* **R4 Metal-cell permittivity.** The solver requires ε > 0 in metal cells. This is harmless today: every node of a terminal cell is Dirichlet, so metal-cell coefficients only connect fixed nodes at equal potential **[derived from the code]**. It should be asserted, so that a future floating-conductor or partial-terminal change cannot silently use a dummy metal ε.
* **R5 Factorization reuse.** *Resolved* by `factor_dirichlet_grid` / `DirichletGrid.solve`. Original note: the K and capacitance-matrix extractions solve many right-hand sides against one matrix, but the current function refactors on every call. Split assembly/factorization from solve (§12).
* **R6 Output shapes.** `phi_V` is `(ny+1, nx+1)` and `E_V_per_m` is `(ny, nx, 2)`, whereas the contract uses `(n_nodes,)` and `(n_cells, 2)`. `mesh.py` and `poisson.py` both use row-major-in-y ordering for nodes and cells, so the adapter is a plain reshape **[derived from the code]**. Pin it with a test.
* **R7 Work-function offsets.** Voltages are applied directly as potentials. This is acceptable for F1 K, which does not depend on work function in a linear model (§3.3). It is not acceptable for absolute potentials or F2.
* **R8 Geometry vs config naming.**
  * In the code, V1's channel-facing `trim_separation` (SiO2, `TrimWall.separation_m`) is the HZO–channel **interlayer** of this document.
  * The spec's trim–logic separation is not a code parameter. It falls out of the layout: at the gate-metal corner the gap is `separation_m + film_m` horizontally and `gate_dielectric_m` vertically **[derived from the code]**.
  * `configs/devices/V1.yaml` has `trim_logic_separation_dielectric` but no interlayer parameter, which is the reverse of the code. A mapping decision is needed.
* **R9 Cross-tier path.** HZO and trim metal span only the sheet thickness in y. Above and below the wall, for x beyond the sheet edge, there is SiO2 fill; elsewhere the logic-gate metal screens. That fill is therefore the main electrostatic path between the n and p trim walls, so off-diagonal K will depend on `padding_m` and `tier_isolation_m`. Include both in the domain/convergence study (R11).
* **R10 Common gate.** Both tiers' gate metals carry the `logic_gate` terminal. That matches a CFET inverter. A split-gate CFET (separate n/p gates over a middle dielectric, as discussed for MDI flows) would need separate tags.
* **R11 Outer boundaries.** All four edges are insulating at a distance of `padding_m`. The spec asks for explicit justification, so run a padding sweep before trusting off-diagonal K or capacitances.
* **R12 Mesh grading.** `subdivisions` splits every interval equally, so thin films and wide padding receive the same cell count. The §6 thin-film rule (≥ 4 cells per film) corresponds to `subdivisions ≥ 4`. A refinement ratio r = 2 corresponds to 4 → 8 → 16.

---

## 1. Scope and claim boundary

This document covers fidelity level **F1 (electrostatic)**: potential, field, terminal charge, capacitance, channel-potential leverage, and an *electrostatic gate-equivalent shift* derived from them. The spec draws the line clearly: a fixed-charge 2D model **cannot** establish subthreshold swing, DIBL, drain current or a transistor Vth. Those need self-consistent carriers and transport (F2, DEVSIM) or imported TCAD (spec §04). Every F1 output is labelled `model_level = F1_electrostatic`. F1 quantities are never reported as "Vth".

The model is a 2D cross-section transverse to transport. All extensive outputs are **per unit channel length** (out of plane), for example C/m and F/m. The 2D picture assumes a long channel, so it includes no source/drain, no short-channel effects and no length dependence.

## 2. Computational domain: region-tagged cross-section

**Coordinate frame** (from `Geometry.coordinate_frame`): x is the sheet width, y is the stack height (tier direction), and transport runs along z (out of plane).

**Regions.** Each mesh cell carries exactly one region ID, and each region maps to one material ID:

| Region class | Material | Notes |
|---|---|---|
| Channel, n tier / p tier (one region per sheet) | Si | Sheet count, width and thickness are swept, not fixed (spec §03). |
| Logic dielectric | SiO2 / HfO2 (IL + high-k), or one EOT-equivalent layer | Whichever representation is used, document it in the run manifest. |
| Logic gate | metal (Dirichlet) | Sides covered: 4 in B0, 3 in B1/B2/V1/V2. |
| Trim stack, per segment | HZO, then trim metal (Dirichlet or floating) | V1 has `trim_n` and `trim_p`. V2 has `trim_shared`. B2 has a non-polar dielectric in place of HZO. Code region names: `hzo_n`/`hzo_p`, `trim_n`/`trim_p`. |
| HZO–channel interlayer | SiO2 or other | In code: `trim_separation_n/p` (SiO2, `TrimWall.separation_m`). Not a config parameter (§0.3 R8, §12.3). |
| Trim–logic separation dielectric | dielectric | Required by spec §03. |
| Inter-tier isolation (MDI) | dielectric | |
| Fill / spacer | dielectric | Its outer boundary condition is set in §4. |

**Polarized-region tagging.** Every HZO region is tagged with the electrode that programs it, for example `trim_n`. Every trim electrode declares a unit normal $\hat{\mathbf n}_{tc}$ that points **from the trim metal toward the channel face it trims**. The scalar `PolarizationState.P_C_per_m2` is defined as $P_n = \mathbf P\cdot\hat{\mathbf n}_{tc}$. This agrees with the convention in [FERROELECTRIC.md §2](FERROELECTRIC.md#2-conventions): n̂ points from the trim metal through the HZO toward the channel, and P is the switchable part only. In today's mesh the trim wall sits on the +x face of each sheet, so $\hat{\mathbf n}_{tc}=-\hat{\mathbf x}$ for both tiers **[derived from `geometry.py`]**.

Schematic of one V1 tier as built by `cross_section_regions` (not to scale; proposed geometry, not fabrication-ready):

```
    logic gate (left, top, bottom; Dirichlet "logic_gate")
   +---------------------------+
   | HfO2 gate dielectric      |
   |  +---------------------+  +-------+-------+-----------+
   |  |                     |  | SiO2  |  HZO  | trim metal|
   |  |    Si nanosheet     |  | sep.  |       | "trim_n"  |
   |  |                     |  |       |       |           |
   |  +---------------------+  +-------+-------+-----------+
   | HfO2                      |    <---- n_tc (trim -> channel)
   +---------------------------+
   (SiO2 fill above/below the wall; SiO2 tier isolation between the two tiers' gate envelopes)
```

## 3. Governing equations

### 3.1 Bulk

$$\mathbf E=-\nabla\phi,\qquad \mathbf D=\varepsilon_0\varepsilon_r\mathbf E+\mathbf P_s,\qquad \nabla\cdot\mathbf D=\rho_f$$

Combining these gives the solved form, which matches spec §04 ($\nabla\cdot(\varepsilon\nabla\phi)=\nabla\cdot\mathbf P-\rho_{free}$):

$$-\nabla\cdot\left(\varepsilon_0\varepsilon_r\nabla\phi\right)=\rho_f-\nabla\cdot\mathbf P_s$$

Here $\varepsilon_r$ is the **background** (non-switching) relative permittivity and $\mathbf P_s$ is the **retained/switchable** polarization supplied by the ferroelectric backend. Bound charges are $\rho_b=-\nabla\cdot\mathbf P$ and $\sigma_b=\hat{\mathbf n}_{out}\cdot\mathbf P$, and $\nabla\cdot\mathbf D=\rho_f$ holds with $\mathbf D=\varepsilon_0\mathbf E+\mathbf P$ [Wikipedia 2026, "Polarization density", https://en.wikipedia.org/wiki/Polarization_density].

### 3.2 Interfaces

At an interface with unit normal $\hat{\mathbf n}$ pointing from medium 1 to medium 2, $\phi$ is continuous and $\hat{\mathbf n}\cdot(\mathbf D_2-\mathbf D_1)=\sigma_f$. In terms of $\phi$ this reads **[derived]**:

$$\hat{\mathbf n}\cdot\left(\varepsilon_1\nabla\phi_1-\varepsilon_2\nabla\phi_2\right)=\sigma_f+\sigma_b,\qquad \sigma_b=\hat{\mathbf n}\cdot(\mathbf P_1-\mathbf P_2)$$

So wherever $\mathbf P$ jumps (an HZO/dielectric or HZO/Si face), $\varepsilon\,\partial\phi/\partial n$ is **discontinuous** even with no free charge, while $\mathbf D\cdot\hat{\mathbf n}$ stays continuous. That is why the discretization in §5 is written in terms of $\mathbf D$.

### 3.3 Conductors

Each metal terminal is an equipotential. For a terminal at applied voltage $V_k$ with work function $\Phi_{M,k}$, the boundary value is $\phi=V_k-(\Phi_{M,k}-\Phi_{ref})/q$, where $\Phi_{ref}$ is a single documented reference. In a linear F1 problem the work-function offsets shift $\phi$ but **do not change K** (superposition), **[derived]**. They do matter for F2, where they set the operating point. The free surface charge on the metal is $\sigma_f=\hat{\mathbf n}\cdot\mathbf D$, with $\hat{\mathbf n}$ pointing from the metal into the dielectric.

### 3.4 Semiconductor charge models (documented model choice, spec §04)

| ID | Channel charge | Equation type | What it can support |
|---|---|---|---|
| S0 | Si treated as a linear dielectric, $\rho_f=0$ | linear | Coupling geometry in a fully depleted, carrier-free channel. **MVP default for K.** |
| S1 | S0 plus fixed ionized doping $\rho_f=q(N_D^+-N_A^-)$ | linear | Same K as S0 (superposition) **[derived]**; shifts $\phi$ only. |
| S2 | Equilibrium carriers (Boltzmann/Fermi–Dirac, flat quasi-Fermi level) | nonlinear (Newton) | Screening by inversion/accumulation charge. K becomes bias-dependent. Still not I–V. |
| S3 | Drift–diffusion (DEVSIM or TCAD import) | nonlinear, F2 | Id–Vg, Vth, SS, DIBL within simulated assumptions. |

All of S0–S3 are classical. Quantum confinement in sheets a few nm thick shifts both charge centroid and threshold; BSIM-CMG, for example, includes QM effects in its surface-potential solution [UC Berkeley BSIM Group 2026, BSIM-CMG model page, https://bsim.berkeley.edu/models/bsimcmg/]. VTrim treats confinement as an explicit limitation (§13).

## 4. Boundary conditions and their justification

| Boundary | Condition | Justification | When it fails |
|---|---|---|---|
| Logic gate, biased trim metal (B2, V1, V2 at read or program) | Dirichlet: $\phi=V_k-\Delta_{WF,k}$ | Metals are equipotentials and the terminal voltage is imposed by the circuit. | Never, as long as the terminal is low-impedance-driven. |
| Trim metal left **floating** during read | Floating conductor: unknown uniform $\phi_k$ plus one constraint $\oint\mathbf D\cdot\hat{\mathbf n}\,dl=Q'_k$ (the stored net charge, C/m) | Equipotential with fixed total charge. The spec requires the read boundary to be defined (spec §08). | Must be modelled whenever the read condition is floating. **Bias cannot currently express this** (§12.3, gap G3). |
| Lateral symmetry plane at half cell pitch | Zero normal D: $(-\varepsilon\nabla\phi+\mathbf P)\cdot\hat{\mathbf n}=0$ | Exact only if the neighbour is the mirror image with identical bias and P. | Neighbours with different P or bias break it; widen the domain instead. |
| Far-field truncation in fill dielectric | Zero normal D | No flux leaves an insulating far region. Validate with a domain-size study (§6). | Fails if the result changes when the boundary moves outward. |
| Substrate / backside contact (if modelled) | Dirichlet | Grounded body or backside metal. | Only if that conductor exists in the chosen integration scheme. |

Notes:
* With polarization, the natural (Neumann) condition is **zero normal D**, not $\partial\phi/\partial n=0$. If an HZO region touches an outer Neumann boundary, $\mathbf P\cdot\hat{\mathbf n}\ne0$ enters there. The flux form in §5 handles this automatically when the boundary-face flux is set to zero.
* **Gauge:** at least one Dirichlet terminal must exist, or the problem is singular.
* Every run manifest records which BC is used on every outer edge.

## 5. Finite-volume discretization

Both schemes below are conservative: each control volume balances the outward flux of **D** against the enclosed free charge. Both assume an **interface-aligned mesh**, meaning every material interface lies on mesh lines and no cell mixes materials.

### 5.1 Cell-centered FV with harmonic-mean permittivity (reference form)

Take two cells L and R sharing a face. Their centers lie at distances $d_L, d_R$ from the face. Their absolute permittivities are $\varepsilon_{L,R}=\varepsilon_0\varepsilon_{r,L,R}$, and their polarization components along the face normal (L→R) are $P_L, P_R$. Requiring continuity of normal D at the face (no free surface charge),

$$D_f=-\varepsilon_L\frac{\phi_f-\phi_L}{d_L}+P_L=-\varepsilon_R\frac{\phi_R-\phi_f}{d_R}+P_R ,$$

and eliminating the face potential $\phi_f$ gives **[derived]**

$$D_f=-\bar\varepsilon_f\,\frac{\phi_R-\phi_L}{d_L+d_R}+\bar P_f,\qquad \bar\varepsilon_f=\frac{d_L+d_R}{d_L/\varepsilon_L+d_R/\varepsilon_R},\qquad \bar P_f=\frac{P_L\,d_L/\varepsilon_L+P_R\,d_R/\varepsilon_R}{d_L/\varepsilon_L+d_R/\varepsilon_R}.$$

* $\bar\varepsilon_f$ is the distance-weighted **harmonic mean**. $\bar P_f$ is the **inverse-permittivity-weighted** mean of P. Both come from the same flux-continuity condition and must be used **together**.
* Cell balance: $\sum_f s_f\,D_f\,\ell_f=\rho_{f,c}A_c$, where $\ell_f$ is the face length, $s_f=\pm1$ the orientation, and $A_c$ the cell area.
* Dirichlet metal face at distance $d_C$ from the cell center: $D_f=-\varepsilon_C(\phi_M-\phi_C)/d_C+P_C$, with the normal pointing from the cell into the metal.
* **Pitfall [derived]:** combining the harmonic $\bar\varepsilon_f$ with an arithmetic face polarization $(P_L+P_R)/2$ at an HZO/dielectric face (with $d_L=d_R$, $P_R=0$) creates a flux error of $P_L(\varepsilon_R-\varepsilon_L)/[2(\varepsilon_L+\varepsilon_R)]$. That error does not depend on the mesh size, so it is a spurious interface charge that **does not vanish under refinement**.
* The standard harmonic-average method does not converge when the solution or the flux has finite discontinuities [Pan, Xu & Li 2025, "Analysis of harmonic average method for interface problems with discontinuous solutions and fluxes", arXiv:2502.09413]. At a P jump, $\varepsilon\nabla\phi$ is discontinuous but D is not. Writing the face flux in D, as above, keeps the unknown flux continuous.
* For a 1D layered stack the exact solution is piecewise linear, so this scheme reproduces it to round-off **[derived]**.

### 5.2 Vertex-centered box method (recommended for the 2D MVP)

Unknowns $\phi_i$ sit at mesh **nodes**. That matches `FieldResult.phi_V` with shape `(n_nodes,)` and `Geometry.terminals` defined as node indices. The control volume $\Omega_i$ is the dual cell bounded by the mid-lines of the cells around node *i*. For a mesh edge $i\to j$ of length $h_{ij}$, the dual face crossing it is split among the cells $c$ that share the edge, with piece length $\ell^c_{ij}$ inside cell $c$:

$$F_{ij}=\sum_{c\ni(ij)}\ell^{c}_{ij}\left[-\varepsilon_c\,\frac{\phi_j-\phi_i}{h_{ij}}+\mathbf P_c\cdot\hat{\mathbf t}_{ij}\right],\qquad \sum_{j}F_{ij}=Q'_{f,i}\ \ \text{(non-Dirichlet nodes)}$$

* On an interface-aligned grid, any edge that runs *along* an interface is shared by cells of two materials. Its coefficient is then the length-weighted **arithmetic** mean, which is correct because tangential conductances add in parallel. Edges *normal* to an interface each lie in one material.
* Normal-D continuity is enforced by the balance of interface nodes, whose control volumes straddle both materials. The bound interface charge appears automatically through the $\mathbf P_c\cdot\hat{\mathbf t}$ terms of the adjacent cells.
* Condensing out an interface node in 1D reproduces §5.1 exactly, harmonic mean included **[derived]**. The two schemes therefore pass the same layered benchmarks. The harmonic mean is not lost; it is implicit in the interface node.
* DEVSIM also uses a finite-volume method with models defined on nodes, edges and elements [Sanchez 2022, "DEVSIM: A TCAD Semiconductor Device Simulator", JOSS, DOI 10.21105/joss.03898; DEVSIM manual v2.12.0, https://devsim.net/]. A node-based F1 solver can therefore hand the **same mesh** to an F2 DEVSIM run for one-to-one comparison.

### 5.3 How polarization enters without double counting

There are four distinct ways to count polarization twice. Each has a guard:

1. **Bound charge counted twice.** The flux form (§5.1/§5.2) already contains $-\nabla\cdot\mathbf P$ and every $\hat{\mathbf n}\cdot\mathbf P$ sheet. **Exactly one** representation may be active: (a) P inside the D-flux (default), or (b) explicit bound charges with P removed from the flux. Benchmark B5 includes a deliberate double count as a negative control.
2. **Linear response counted twice.** $\varepsilon_r$(HZO) must be the background permittivity, and $\mathbf P_s$ must exclude the linear part $\varepsilon_0(\varepsilon_r-1)\mathbf E$. If the FE backend returns *total* P, including the linear part, then $\varepsilon_r=1$ inside HZO. The convention must agree with [FERROELECTRIC.md](FERROELECTRIC.md).
3. **Depolarization counted twice.** The electrostatic solution already contains the depolarization field, and it is passed to the FE model as `LocalField`. When the two are coupled, the FE backend must not add its own analytic depolarization term. A stand-alone analytic depolarization model counts as an F0 path and is labelled as such.
4. **Trim-metal screening counted twice.** The $-P_n$ bound sheet at the trim-metal/HZO face is absorbed into that terminal's free charge, $\sigma_f=\hat{\mathbf n}\cdot\mathbf D$ with P included. It must not also be subtracted separately.

### 5.4 Terminal charge and capacitance matrix

* **Terminal charge** $Q'_k$ (C/m): the sum, over the Dirichlet nodes of terminal *k*, of the nodal residual (net outward D-flux of the node's partial control volume minus enclosed fixed charge). This is the free charge on the electrode per unit length.
* **Maxwell capacitance matrix** $C'_{kl}=\partial Q'_k/\partial V_l$ (F/m): one solve per terminal, with $V_l$ set to 1 V, all other terminals at 0, P = 0 and $\rho_f=0$.
* **Checks:** symmetry $C'_{kl}=C'_{lk}$ (reciprocity; [Fowler 2022, "Green's Reciprocation Theorem", https://galileoandeinstein.phys.virginia.edu/Elec_Mag/2022_Lectures/EM_09_Reciprocation_Theorem.html]; [Wikipedia 2026, "Capacitance", capacitance-matrix section, https://en.wikipedia.org/wiki/Capacitance]). In a domain closed by zero-normal-D boundaries, every row sums to zero ($\sum_l C'_{kl}=0$), because raising all terminals by a constant leaves all fluxes unchanged **[derived]**. Diagonal entries should be positive and off-diagonal entries non-positive (expected; checked numerically).

### 5.5 Field recovery

For each rectangular cell, take $\mathbf E_c$ from the gradient of the bilinear interpolant at the cell center:

$E_x=-\big[(\phi_{i+1,j}+\phi_{i+1,j+1})-(\phi_{i,j}+\phi_{i,j+1})\big]/(2h_x)$, and likewise for $E_y$. Then $\mathbf D_c=\varepsilon_c\mathbf E_c+\mathbf P_c$.

`LocalField` for electrode *e* is the area-weighted mean of $\mathbf E\cdot\hat{\mathbf n}_{tc}$ over the HZO region of *e*. Record the minimum and maximum as well, because the field is non-uniform near corners and may produce partial switching.

### 5.6 Linear algebra and residuals

* Under S0/S1 the matrix depends only on mesh and permittivity, not on V or P. Factor it **once** with `scipy.sparse.linalg.splu` (SuperLU; it returns an object with a `solve` method [SciPy v1.18.0 docs, `splu`, https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.linalg.splu.html]). Reuse the factorization for every right-hand side: capacitance columns, K perturbations, pulse fields. After Dirichlet elimination the matrix is symmetric with positive edge weights **[derived]**, so CG with algebraic multigrid is an option later.
* S2 uses Newton iteration on the same sparsity pattern.
* **Residuals reported:** maximum nodal flux imbalance, normalized by the largest nodal flux, and the global charge balance $\sum_k Q'_k+Q'_{fixed}=0$. Total bound charge of a closed polarized region integrates to zero by the divergence theorem **[derived]**.

## 6. Mesh and refinement plan

The values below are *starting choices* to be justified by the study itself, not facts.

1. Use a non-uniform tensor-product grid with a grid line at **every** material interface. `build_cfet_mesh` already does this.
2. Level 0: at least 4 cells across each thin film (HZO, any interlayer, logic dielectric, separation dielectric). At least 8 cells across sheet thickness and 8 across sheet width. Geometric growth ratio of at most 1.3 away from films. The current mesh has no grading: `subdivisions` splits every interval equally, so level 0 means `subdivisions ≥ 4` (more where the 8-cell sheet rule binds). Grading inside thick padding is an optional efficiency change.
3. Levels 1 and 2: uniform bisection ($r=2$) of every cell, which preserves interface alignment. With the current API this is `subdivisions` = s, 2s, 4s. Separately, vary the cells per thin film alone (4 → 8 → 16) with everything else fixed; this needs a per-interval subdivision option that does not exist yet.
4. Quantities of interest (QoIs): $C'_{gg}$, $C'_{g,trim}$, $\alpha_g$, $\partial\psi/\partial P_j$, $K_{ij}$, mean $E_{HZO}$, read-state depolarization field.
5. Acceptance (spec §04): the QoI changes by less than 2% over two refinements. Also compute the observed order $p=\ln[(f_3-f_2)/(f_2-f_1)]/\ln r$, the Richardson estimate $f_{h\to0}\approx f_1+(f_1-f_2)/(r^p-1)$, and $\mathrm{GCI}_{12}=F_s\,|(f_1-f_2)/f_1|/(r^p-1)$ with $F_s=1.25$ for three grids and 3.0 for two. Check the asymptotic range with $\mathrm{GCI}_{23}/(r^p\,\mathrm{GCI}_{12})\approx1$ [NASA Glenn NPARC Alliance, "Examining Spatial (Grid) Convergence" (method credited to P. J. Roache), https://www.grc.nasa.gov/WWW/wind/valid/tutorial/spatconv.html].
6. **QoIs near zero** (off-diagonal K, the shift at P = 0): report the absolute change normalized by $\max|K|$, as spec §04 requires.
7. **Corner singularities:** at re-entrant metal/dielectric corners the local field does not converge pointwise. Report integrated or averaged QoIs only. Corner rounding is an optional extension (§11).
8. **Domain truncation:** move zero-normal-D outer boundaries outward until the QoIs stop changing within the tolerance, or justify a symmetry plane.

## 7. Analytic benchmarks (exact formulas)

Notation: layer *k* has thickness $t_k$, relative permittivity $\varepsilon_k$ and area capacitance $C_k=\varepsilon_0\varepsilon_k/t_k$ (F/m²). Electrode A sits at $y=0$ and electrode B at the top; +y points from A to B. Neumann (zero normal D) side walls make the 2D solution exactly 1D. Use `scipy.constants` (CODATA) for $\varepsilon_0$; never hard-code it.

On an interface-aligned rectilinear grid, B1–B4 are reproduced to round-off by both schemes **[derived]**. Their acceptance tolerance is therefore far tighter than the spec's 2% (relative error ≤ 1e-9 is suggested). The spec's 2%-after-refinement gate applies to B7, where the mesh is not aligned with the boundary.

**B1. Parallel plate.** $\phi(y)=V_A+(V_B-V_A)\,y/d$, $E_y=(V_A-V_B)/d$, $C'=\varepsilon_0\varepsilon_r W/d$ (F/m, plate width W), and $Q'_A=C'(V_A-V_B)$ [Wikipedia 2026, "Capacitance", https://en.wikipedia.org/wiki/Capacitance].

**B2. Multilayer stack without P.** $D=(V_A-V_B)/\sum_k C_k^{-1}$ and $E_k=D/(\varepsilon_0\varepsilon_k)$. Check that $\varepsilon_kE_k$ is equal in every layer (normal-D continuity, spec §04 gate).

**B3. Multilayer stack with uniform normal polarization $P_k$ (along +y) in some layers [derived]:**

$$D=\frac{V_A-V_B+\sum_k P_k/C_k}{\sum_k 1/C_k},\qquad E_k=\frac{D-P_k}{\varepsilon_0\varepsilon_k},\qquad \phi_m=V_A-\sum_{k\le m}\frac{D-P_k}{C_k},\qquad \sigma_A=D,\ \ \sigma_B=-D$$

Special case: two layers, FE layer 1, $V_A=V_B=0$. Then $\phi_{int}=P/(C_1+C_2)$, $E_2=P/[t_2(C_1+C_2)]$, and the depolarization field in the FE is

$$E_1=-\frac{P}{\varepsilon_0\varepsilon_1\,(1+C_2/C_1)}.$$

The depolarization field is one of the two causes of short retention named for FeFETs, the other being gate leakage [Ma & Han 2002, "Why is nonvolatile ferroelectric memory field-effect transistor still elusive?", IEEE EDL, DOI 10.1109/LED.2002.1015207 (abstract only)].

**B4. 1D trim stack (the VTrim layered limit) [derived].** Electrode A is the trim metal ($V_t$). The layers are HZO (*f*, polarization *P*), then an optional interlayer, then Si as a dielectric (S0), then the logic dielectric. Electrode B is the logic gate ($V_g$). Pick a channel reference plane *m* (for example the gate-side Si surface or the sheet mid-plane). Let $S_m=\sum_{k\le m}C_k^{-1}$ (trim side up to *m*) and $S=\sum_{\text{all }k}C_k^{-1}$. Then:

$$\frac{\partial\phi_m}{\partial V_g}=\frac{S_m}{S},\qquad \frac{\partial\phi_m}{\partial V_t}=\frac{S-S_m}{S},\qquad \frac{\partial\phi_m}{\partial P}=\frac{1}{C_f}\,\frac{S-S_m}{S},\qquad K_{1D}=-\frac{\partial\phi_m/\partial P}{\partial\phi_m/\partial V_g}=-\frac{1}{C_f}\,\frac{S-S_m}{S_m}$$

Consequences of B4 (all **[derived]**, to be confirmed in 2D):
* $K_{1D}<0$. With the per-electrode $\hat{\mathbf n}_{tc}$ convention, a positive $P_n$ moves the *signed* threshold of **both** n and p tiers negative.
* $K_{1D}=C_f^{-1}\,\partial V_{th}/\partial V_t$. In 1D, a polarization *P* acts exactly like an extra trim-terminal voltage of $P/C_f=P\,t_f/(\varepsilon_0\varepsilon_f)$. This is the bridge for comparing B2 (biased non-polar trim) with V1.
* **Single-node limit** (Si thickness → 0, *m* just past an interlayer *i*, gate-side capacitance $C_{ox}$): $K=-\dfrac{C_i}{(C_f+C_i)\,C_{ox}}$. This is the spec's form $\Delta V_{th}\approx-\eta Q_{eff}/C_{eff}$ with $\eta=C_i/(C_f+C_i)$ (the fraction of bound charge not screened by the trim metal) and $C_{eff}=C_{ox}$. It is the analogue of the centroid-weighted oxide-charge shift $\Delta V_{th}=-\gamma Q/C_{ox}$ [Klimeck (notes adopted from Alam) 2012, ECE606 Lecture 24, Purdue, https://engineering.purdue.edu/~ee606/downloads/ECE606_f12_Lecture24.pdf].
* **Ideal floating trim** (net free charge 0): $D=0$ everywhere, so $\partial\phi_m/\partial P=0$ (no trim effect at all) and $E_f=-P/(\varepsilon_0\varepsilon_f)$ (maximum depolarization). The read boundary condition is therefore a first-order design variable.

**B5. Bound-charge equivalence (no double counting).** Solve B3/B4 three ways: (a) P in the D-flux; (b) P = 0 with explicit sheet charges $-P$ on the metal side of HZO and $+P$ on its far face; (c) both at once. (a) and (b) must agree to round-off. (c) must fail; it is the negative control.

**B6. Zero polarization and symmetry.** With P = 0 the polarization contribution is exactly zero (spec: "no invented shift"). A mirror-symmetric geometry and bias give a mirrored $\phi$ on a mirrored mesh. Swapping the n/p segments of a symmetric design permutes K.

**B7. Coaxial cylinders (curved, non-aligned boundary).** $\phi(r)=V_b+(V_a-V_b)\ln(b/r)/\ln(b/a)$ and $C'=2\pi\varepsilon_0\varepsilon_r/\ln(b/a)$ [Wikipedia 2026, "Capacitance", concentric cylinders, https://en.wikipedia.org/wiki/Capacitance]. On a rectilinear grid the circle is staircased, so this quantifies the geometry-approximation error and the observed order. Accept: within 2% after refinement (spec). The optional scikit-fem/Gmsh cross-check uses a conforming mesh.

**B8. Reciprocity and linearity.** $C'$ is symmetric. Under S0/S1, superposition holds: $\phi(V,P)=\phi(V,0)+\phi(0,P)$. A finite-difference K does not depend on step size (§10.4).

**B9. Charge neutrality.** In a closed zero-normal-D domain, $\sum_kQ'_k+Q'_{fixed}=0$.

## 8. Extracted quantities and units

| Quantity | Symbol | SI unit | Contract field / note |
|---|---|---|---|
| Potential | $\phi$ | V | `FieldResult.phi_V` (n_nodes,) |
| Field (per cell) | $\mathbf E$ | V/m | `FieldResult.E_V_per_m` (n_cells, 2) |
| Displacement (per cell) | $\mathbf D$ | C/m² | not in contract; diagnostics |
| Terminal charge | $Q'_k$ | C/m | `FieldResult.terminal_charge_C_per_m` |
| Maxwell capacitance matrix | $C'_{kl}$ | F/m | not in contract (gap G6) |
| Gate coupling | $\alpha_{g,i}=\partial\psi_i/\partial V_g$ | 1 | |
| Trim-bias coupling (B2/V1) | $\alpha_{t,i}=\partial\psi_i/\partial V_t$ | 1 | |
| Polarization leverage | $L_{ij}=\partial\psi_i/\partial P_j$ | V·m²/C | |
| Gate-equivalent shift matrix | $K_{ij}=-L_{ij}/\alpha_{g,i}$ | V·m²/C | `FieldResult.K_V_m2_per_C` (2,2) |
| Local HZO field | $\bar E_{HZO,e}$ | V/m | `LocalField.E_V_per_m` (mean); min/max as diagnostics |
| Programming selectivity | $G_{ej}=\partial\bar E_{HZO,e}/\partial V_j$ | 1/m | §10.8 |
| Read-state depolarization field | $E_{dep,e}$ | V/m | input to retention scenarios (FERROELECTRIC.md) |
| Residuals | — | C/m, 1 | `FieldResult.residuals` |

Display conversions happen only at user-facing boundaries: 1 µC/cm² = 1e-2 C/m², so **1 V·m²/C = 10 mV per µC/cm²** **[derived]**.

## 9. Channel-potential metrics and the gate-referred shift

F1 has no current, so it needs a scalar channel potential $\psi_i$ for tier *i*. Three metrics are computed and their spread is reported as model-form uncertainty:

* **M1 `psi_avg`:** area average of $\phi$ over the Si of tier *i*.
* **M2 `psi_extr`:** maximum $\phi$ (nFET) or minimum $\phi$ (pFET) over the Si, i.e. the barrier-controlling point.
* **M3 `psi_eff` (recommended) [derived]:** the Boltzmann-weighted potential,

$$\psi_{\mathrm{eff},n}=\frac{kT}{q}\ln\!\left(\frac{1}{A_{Si}}\int_{Si}e^{q\phi/kT}\,dA\right),\qquad \psi_{\mathrm{eff},p}=-\frac{kT}{q}\ln\!\left(\frac{1}{A_{Si}}\int_{Si}e^{-q\phi/kT}\,dA\right).$$

  Rationale: with Boltzmann statistics and negligible mobile charge, the per-length electron density in subthreshold is proportional to $\int e^{q\phi/kT}dA$. A constant-current criterion in a long-channel device therefore corresponds approximately to constant $\psi_{\mathrm{eff}}$. This must be validated against F2 transport (E04). *T* comes from `Bias.temperature_K`.

The **electrostatic gate-equivalent shift** is $\Delta V_{g,eq,i}=-\Delta\psi_i/\alpha_{g,i}$. It is a proxy for $\Delta V_{th}$ in subthreshold only. It is reported under this name until F2 confirms it. $\alpha_g$ is also an ideal long-channel electrostatic proxy for gate control, but **no subthreshold-swing claim is made from F1** (spec §04).

## 10. Coupling matrix K: extraction, conditioning and uncertainty

### 10.1 Definition

$$K_{ij}=-\frac{\partial\psi_i/\partial P_j}{\partial\psi_i/\partial V_{g,i}},\qquad \begin{bmatrix}\Delta V_{th,n}\\ \Delta V_{th,p}\end{bmatrix}=K\begin{bmatrix}\Delta P_n\\ \Delta P_p\end{bmatrix}\quad(\text{spec §06; V·m}^2/\text{C})$$

Here *i* ∈ {n, p} indexes channels and *j* indexes FE segments: {n, p} in V1, {shared} in V2, where K is 2×1. Both ΔVth values are **signed** (Vth,p < 0).

### 10.2 Operating point

Record all of the following:
* read bias: logic gate at the reference potential, and trim terminals at the declared read boundary (grounded, biased or floating);
* reference state $P^{(0)}$: at least $P=0$ and the saturated ± states from the FE model;
* temperature;
* channel model (S0–S3) and metric (M1–M3).

K is defined *at* that operating point.

### 10.3 Procedure (central differences)

1. Solve the baseline at $(V_{read}, P^{(0)})$.
2. For each segment *j*, solve at $P_j^{(0)}\pm h_j$ with the other segments fixed. Then $L_{ij}=[\psi_i(+h_j)-\psi_i(-h_j)]/(2h_j)$.
3. For each tier, solve at $V_g\pm\delta V$ and take $\alpha_{g,i}$ the same way.
4. Form $K_{ij}=-L_{ij}/\alpha_{g,i}$.
5. Repeat on mesh levels L0–L2 (§6) and for metrics M1–M3.
6. Apply the large-signal check (§10.5), the uncertainty budget (§10.6) and the SVD report (§10.7).

Under S0/S1 the system matrix is fixed, so steps 2–3 are back-substitutions with the stored factorization (§5.6).

### 10.4 Step size

* **S0/S1 (linear):** finite differences are exact up to round-off for any $h$. Choose $h_j$ near the material's polarization scale (from `configs/materials/hzo.yaml` once resolved) so that differences are well above round-off. Confirm linearity: $K(h)$ and $K(2h)$ must agree to round-off. This is benchmark B8.
* **S2/S3 (nonlinear):** central-difference truncation error is $O(h^2)$ [Wikipedia 2026, "Numerical differentiation", https://en.wikipedia.org/wiki/Numerical_differentiation], while solver-noise error grows like $\epsilon_{solve}/h$. Sweep $h$ over several decades and take the **plateau** value. Use the plateau spread as the finite-difference uncertainty. Set the nonlinear solver tolerance well below the smallest $\Delta\psi$ used. Report the forward/backward-difference asymmetry as a nonlinearity indicator.

### 10.5 Large-signal check and nonlinear fallback

Sweep each $P_j$ over $[-P_{max},+P_{max}]$, with $P_{max}$ from the FE model, and compare $\Delta\psi(P)$ with the linear prediction. Report the linear range, i.e. where the error stays below the tolerance. If that range is inadequate, store a table $\Delta V(P_n,P_p)$ on a grid and interpolate it, as spec §06 prefers.

### 10.6 Uncertainty budget

Report each component separately:
* $u_{mesh}$: GCI (§6);
* $u_{FD}$: plateau spread;
* $u_{solve}$: residual-based;
* $u_{model}$: spread across M1–M3 and S0 vs S2;
* $u_{param}$: Monte Carlo over the `uncertainty` fields of the device and material configs.

Combine in quadrature **only** if independence is argued; otherwise report the envelope. Off-diagonal entries near zero get absolute uncertainties.

### 10.7 SVD, rank and conditioning

* Decompose $K=U\Sigma V^{\mathsf T}$ with singular values $\sigma_1\ge\sigma_2\ge0$. Columns of *V* are programming directions in $(P_n,P_p)$; columns of *U* are the corresponding threshold directions.
* **Numerical rank:** the number of $\sigma_k>\tau$, where $\tau$ is the larger of the propagated uncertainty $\lVert\delta K\rVert_2$ and a round-off floor. An "independent" second singular value that sits below the uncertainty does not count.
* **Condition number:** $\kappa=\sigma_1/\sigma_2$. The relative error of the solution of $Kx=b$ can be up to $\kappa$ times the relative error in *b*, and about $\log_{10}\kappa$ digits of accuracy may be lost [Wikipedia 2026, "Condition number", https://en.wikipedia.org/wiki/Condition_number]. For VTrim, *b* is the measured or target threshold correction and *x* the required ΔP. Since $\kappa$ is a nonlinear function of K, report its **distribution** over the Monte Carlo samples of K (median and a percentile interval), not just a point value.
* **Cross-talk:** $c_{ij}=|K_{ij}|/|K_{jj}|$ for *i* ≠ *j*, plus diagonal dominance.
* **Reachable set:** with $|P_j|\le P_{max,j}$, the reachable $\Delta V_{th}$ set is the parallelogram $K\cdot[-P_{max},P_{max}]^2$. Whether a sampled mismatch falls inside it is evaluated with the controller in E07/E08, not here.
* **V2 (shared electrode):** K is a single column *k*, so its rank is at most 1. The best achievable correction of a mismatch $\delta$ leaves the residual $r=(I-kk^{\mathsf T}/k^{\mathsf T}k)\,\delta$. Report the distribution of $\lVert r\rVert$. The spec's fallback for ill-conditioning (shared-wall or single-branch compensation, spec §16) uses exactly this quantity.

### 10.8 Programming selectivity

During a programming pulse on electrode *j*, with the other electrodes at their program-time bias, compute $G_{ej}=\partial\bar E_{HZO,e}/\partial V_j$ (1/m) and the disturb ratio $d_{ej}=G_{ej}/G_{jj}$. These feed `LocalField` for every segment. The FE model decides whether a disturb field switches domains. Electrostatics only reports fields.

## 11. Solver choice for the MVP

| Option | Facts verified this session | Fit for VTrim |
|---|---|---|
| **Custom FV + SciPy sparse** | `splu` uses SuperLU; `spsolve` can use UMFPACK when `scikits.umfpack` is installed; COLAMD ordering by default [SciPy v1.18.0 docs, `spsolve`/`splu`]. SciPy is already a dependency. | **MVP (F1), now implemented** as `solve_dirichlet_grid` (§0). Fits the node-based contract and is exact on layered benchmarks. Needs only one factorization per geometry once R5 is done. Transparent enough for students to review line by line. |
| **DEVSIM** | Finite volume; 1D/2D/3D; Gmsh import; user-defined equations from Python; Apache-2.0; Python ≥ 3.9; supported platforms include Windows 10 x64; manual v2.12.0 [Sanchez 2022, JOSS, DOI 10.21105/joss.03898; https://github.com/devsim/devsim; https://devsim.org/introduction.html]. | **Enhanced (F2)**: carriers and drift–diffusion. P enters as a user-defined edge term in the D flux. Python 3.12 wheel availability to be checked by `vtrim doctor`. |
| **scikit-fem** | Pure Python 3.11+, no compiled code; minimal dependencies NumPy/SciPy; BSD-3; meshes loaded through meshio [Gustafsson & McBain 2020, "scikit-fem: A Python package for finite element assembly", JOSS 5(52):2369, DOI 10.21105/joss.02369]. | Optional conforming-mesh **cross-check** (B7, rounded corners). |
| **Gmsh** | GPL with a linking exception (closed-source distribution needs a commercial licence); `pip install --upgrade gmsh` installs the SDK with a Python API [Geuzaine & Remacle 2009, "Gmsh: a three-dimensional finite element mesh generator with built-in pre- and post-processing facilities", IJNME 79(11):1309–1331; https://gmsh.info/]. | Optional mesher for curved or rounded geometry. Its licence needs team/IP review before it is bundled (spec §10). |
| **FEniCSx / DOLFINx** | LGPL. Windows conda route exists, but "PETSc and petsc4py are not available on Windows"; WSL2 suggested; JIT needs Visual Studio [DOLFINx README, https://github.com/FEniCS/dolfinx]. | Not recommended for the MVP: heavy toolchain on Windows for a 2D linear problem. |

**Recommendation:** for the MVP, use a **vertex-centered box-method FV on an interface-aligned rectilinear grid, solved with SciPy sparse LU**. This is the scheme the team has implemented (§0). The `mesh` and `tcad` extras in `pyproject.toml` already declare Gmsh and DEVSIM as optional. Rationale:
1. It matches the frozen-draft contract (node potentials, node-set terminals, per-cell fields).
2. It adds no new dependencies and runs CPU-only and offline (spec §02).
3. It reproduces layered analytic benchmarks to round-off, which makes the harmonic-mean and polarization logic testable.
4. One factorization serves every capacitance column, every K perturbation and every pulse field.
5. Node-based unknowns align with DEVSIM, so the F2 upgrade can use the same mesh.

Keep a small 1D cell-centered reference solver (§5.1) in `tests/` as an independent implementation for B2–B5.

## 12. Pseudo-API mapped to `src/vtrim/core/interfaces.py`

Items marked **(exists)** are in the code today (§0). Everything else is a proposal that extends them without renaming. Under [ADR 0002](../decisions/0002-interface-v0.1-freeze.md), if adopted, polarization would arrive as `tuple[PolarizationState, ...]` keyed by `electrode_id`, and K would carry row/column labels.

```python
# src/vtrim/device/geometry.py   (exists)
cross_section_regions(device_id, dimensions: CrossSectionDimensions, *, upper_tier, wall: TrimWall | None)
    -> tuple[RegionRectangle, ...]          # B0, B1, V1 today; B2/V2 to add

# src/vtrim/device/mesh.py       (exists)
build_cfet_mesh(device_id, dimensions, *, upper_tier, wall, subdivisions=1) -> RectilinearMesh
    # .geometry: Geometry (row-major nodes, CCW quads, region_ids, terminals -> node indices)
    # .x_edges_m, .y_edges_m, .region_names
# proposed additions: per-interval subdivisions (thin-film refinement, §6); polar-region map
#   {electrode_id: (region_ids, n_tc)} for gap G2

# src/vtrim/electrostatics/poisson.py
solve_dirichlet_grid(x_edges_m, y_edges_m, permittivity_F_per_m, terminals, terminal_voltage_V)
    -> DirichletSolution                     # (exists) phi (ny+1,nx+1), E (ny,nx,2), Q' per terminal
solve_parallel_plates(...) -> PlateSolution  # (exists) B1/B2 wrapper

@dataclass(frozen=True)
class PoissonSystem:            # proposed (R5): assembled + factorized once per (mesh, eps)
    lu: "scipy.sparse.linalg.SuperLU"
    edge_conductance_F: FloatArray          # per edge, half-cell sums as in the existing code
    edge_polar_m: FloatArray                # per edge and half-cell: dual-face length for P.t
    terminals: dict[str, IntArray]

def assemble(mesh: RectilinearMesh, eps_F_per_m: Mapping[str, float]) -> PoissonSystem: ...
def solve(system: PoissonSystem, terminal_voltage_V: Mapping[str, float],
          P_cell_C_per_m2: FloatArray | None = None) -> DirichletSolution: ...   # (ny, nx, 2) P field

# src/vtrim/electrostatics/backends/scipy_solver.py
class ScipyFVBackend:            # satisfies ElectrostaticsBackend (structural Protocol)
    model_level = ModelLevel.F1
    def solve(self, geometry: Geometry, bias: Bias,
              polarization: PolarizationState) -> FieldResult: ...  # today's contract; ADR 0002 -> tuple
    # adapter: reshape phi to (n_nodes,), E to (n_cells, 2) (R6); residuals filled; status set

# src/vtrim/electrostatics/capacitance.py
def capacitance_matrix(backend: ScipyFVBackend, geometry: Geometry,
                       terminals: Sequence[str]) -> tuple[FloatArray, list[str]]: ...  # F/m

# src/vtrim/electrostatics/coupling.py
@dataclass(frozen=True)
class KResult:
    K_V_m2_per_C: FloatArray              # (n_channels, n_segments)
    K_u_V_m2_per_C: FloatArray            # same shape; absolute uncertainty
    singular_values_V_m2_per_C: FloatArray
    condition_number: float | None        # None if rank-deficient
    numerical_rank: int
    alpha_gate: dict[str, float]          # dimensionless
    leverage_V_m2_per_C: FloatArray       # L_ij
    metric: str                           # "psi_eff" | "psi_avg" | "psi_extr"
    channel_model: str                    # "S0".."S3"
    step_C_per_m2: dict[str, float]
    mesh_levels: tuple[int, ...]
    model_level: ModelLevel
    status: SimStatus

def extract_K(backend: ElectrostaticsBackend, geometry: Geometry, read_bias: Bias,
              states: tuple[PolarizationState, ...], *, metric: str = "psi_eff") -> KResult: ...
def local_field(result: FieldResult, geometry: Geometry, electrode_id: str) -> LocalField: ...
def programming_selectivity(backend: ElectrostaticsBackend, geometry: Geometry,
                            program_bias: Mapping[str, Bias]) -> FloatArray: ...   # G, 1/m
```

`FieldResult.K_V_m2_per_C` is filled only by `extract_K` (by returning a copy of the baseline `FieldResult`). A single `solve` leaves it `None`. Failed or unconverged extractions return `status != OK` with `None` values, never zeros.

### 12.3 Contract and config gaps to raise with the integration owner

This document does not edit `interfaces.py` or `configs/`. These gaps are proposals for workstream E. Proposed [ADR 0002](../decisions/0002-interface-v0.1-freeze.md) already covers G1 and part of G4.

* **G1** `ElectrostaticsBackend.solve` and `CompactBackend.extract` each take **one** `PolarizationState`. V1 has two segments, and cross-coupling makes $\Delta V_{th,n}$ depend on both. *ADR 0002 proposes* `tuple[PolarizationState, ...]` keyed by `electrode_id`, a 2×2 K for V1 and 2×1 for V2.
* **G2** `P_C_per_m2` is a scalar with no stated direction. Both this document and FERROELECTRIC.md define it as the component along $\hat{\mathbf n}_{tc}$. Nothing in `Geometry` links an electrode to its HZO region IDs and unit normal yet. Proposal: add that association, or derive it from region names (`hzo_n` ↔ `trim_n`) in one tested helper.
* **G3** `Bias` has only Dirichlet voltages. It cannot express a floating trim terminal (fixed net charge) or per-terminal work-function offsets.
* **G4** *ADR 0002 proposes* K row/column labels and a separate coupling status. Fields for K uncertainty, singular values, rank and κ (all required by spec §06) are still missing. Proposal: a domain-level `KResult` (above), or extend `FieldResult`.
* **G5** `phi_V` with shape `(n_nodes,)` presumes node-based unknowns. That is consistent with the implemented scheme; only a reshape is needed (R6).
* **G6** There is no field for the Maxwell capacitance matrix.
* **G7** Configs lack: logic-gate work function; HZO–channel interlayer thickness (`TrimWall.separation_m` in code, R8); Si doping; corner radius; cell pitch and outer-boundary distance (`padding_m` in code). Conversely, `trim_logic_separation_dielectric` in configs has no geometry counterpart.
* **G8** Naming mismatch: `ModelLevel.F0 = "F0_surrogate"`, while spec §13 calls F0 "analytical".
* **G9** `LocalField` carries one scalar. FERROELECTRIC.md §7.1 proposes optional `dE_dP_m_per_F` and per-domain fields. Electrostatics can supply both: $dE/dP$ from two solves (exact in S0/S1), and per-domain fields from the min/max/area-resolved HZO field (§5.5) or the adjoint map (PE-2).

## 13. Limitations of F1 (stated in every E01/E03 report)

* 2D, long-channel: no source/drain, DIBL or length dependence.
* Classical: no quantum confinement.
* HZO background permittivity is field-independent.
* Interfaces are sharp and ideal: no traps and no fixed charge unless added explicitly.
* Static: no leakage-driven compensation of P over time, which is a known FeFET retention mechanism [Ma & Han 2002, DOI 10.1109/LED.2002.1015207].
* Not a Vth, I–V or SS model.

## 14. Proposed extensions (not yet adopted)

These are **proposals only**. None is in the plan until the team adopts it through an ADR in `docs/decisions/`.

* **PE-1. Reduced-order capacitor-divider model as an independent cross-check.** Generalize B4 into a lumped network whose capacitances come from the FV Maxwell matrix, using virtual probe nodes in the Si. Predict K from the network and compare it with full FV. The difference measures 2D fringing. The network costs microseconds, so it can pre-screen thousands of geometries before FV runs. In 1D it gives the closed form $K_{1D}=-(1/C_f)(S-S_m)/S_m$ (§7, B4).
* **PE-2. Reciprocity (adjoint) extraction of K and sensitivity maps.** By symmetry of the Dirichlet Green's function [Fowler 2022], one adjoint solve per channel metric (source = $\partial\psi_i/\partial\phi$, all terminals grounded) gives $\partial\psi_i/\partial\mathbf P(\mathbf x)$ **everywhere in the HZO** at once. Benefits:
  * K for any polarization pattern, including spatially non-uniform, partially switched domain states from the Preisach model, is a single dot product;
  * a sensitivity map shows which HZO areas (corners, center) dominate the trim;
  * the adjoint system reuses the same factorization, because the matrix is symmetric.
* **PE-3. Global sensitivity ranking of geometry.** Run Morris screening, then Sobol indices, over HZO thickness and permittivity, interlayer thickness, logic EOT, sheet W/T, MDI and separation thickness, for $K_{nn}$, $K_{pp}$, κ, $\alpha_g$ and $E_{dep}$. SALib implements both methods (MIT licence) [Herman & Usher 2017, "SALib: An open-source Python library for Sensitivity Analysis", JOSS, DOI 10.21105/joss.00097]. The ranking would tell the team which parameters to source first in `research/parameter_registry.csv`.
* **PE-4. Discrete-adjoint shape sensitivities $dK/d\theta$.** On the rectilinear grid, differentiate assembly with respect to the positions of the grid lines that define layer thicknesses: $d\psi/d\theta=\lambda^{\mathsf T}(db/d\theta-(dA/d\theta)\phi)$. This gives all thickness sensitivities from one adjoint solve. Verify against finite differences.
* **PE-5. Depolarization-limited trim-range bound (1D, crude) [derived].** In B4 with both electrodes grounded, the depolarization field is $E_f=-(P/\varepsilon_0\varepsilon_f)\,S_o/S$, where $S_o$ is the sum of non-FE inverse capacitances. Requiring $|E_f|<E_c$ gives

  $$|\Delta V_{th}|\lesssim\min\!\left(|K_{1D}|\,P_r,\;\;E_c\,t_f\,\frac{S_g}{S_t}\,\frac{S}{S_o}\right),$$

  where $S_t$ and $S_g$ are the inverse-capacitance sums on the trim and gate sides of the channel plane. The scale $E_c t_f$ mirrors the FeFET result that the memory window tends to $2\times$ coercive field × thickness when $P_r\gg\varepsilon E_c$ [Toprasertpong, Takenaka & Takagi 2022, "Memory Window in Ferroelectric Field-Effect Transistors: Analytical Approach", IEEE TED, DOI 10.1109/TED.2022.3215667]. If this holds, the usable trim range may be set by $E_c$, $t_f$ and capacitance ratios rather than by $P_r/C$. It is a crude static criterion; the retention model belongs to [FERROELECTRIC.md](FERROELECTRIC.md).
* **PE-6. Equivalent-trim-voltage metric.** Report $V_{eq}=(\partial\psi/\partial P)/(\partial\psi/\partial V_t)$ in V·m²/C. 1D theory predicts $t_f/(\varepsilon_0\varepsilon_f)$. The 2D deviation quantifies fringing and gives an apples-to-apples B2 vs V1 comparison: what bias would a non-polar trim need to match a retained state?
* **PE-7. Read-boundary study.** Compare grounded, biased and floating trim terminals at read, with the floating case including parasitic capacitance to the logic gate. 1D theory predicts zero leverage for an ideal floating electrode. The 2D answer decides how the trim terminal must be wired.

---

## Sources

* VTrim Stage 2 Engineering Specification v0.1 (3 Dec 2026). [../spec/VTrim_Stage2_Engineering_Specification.pdf](../spec/VTrim_Stage2_Engineering_Specification.pdf) (internal).
* VTrim repository code as read on 3 Dec 2026 (internal): `src/vtrim/device/geometry.py`, `src/vtrim/device/mesh.py`, `src/vtrim/electrostatics/poisson.py`, `tests/physics/test_parallel_plates.py`, `tests/physics/test_cfet_fields.py`, `tests/physics/test_placeholder_benchmarks.py`, `scripts/e01_fixture.py`; [ADR 0002](../decisions/0002-interface-v0.1-freeze.md) (proposed); [FERROELECTRIC.md](FERROELECTRIC.md) §2 conventions.
* Wikipedia (accessed 3 Dec 2026). "Polarization density". https://en.wikipedia.org/wiki/Polarization_density
* Wikipedia (accessed 3 Dec 2026). "Capacitance" (parallel plate, concentric cylinders, capacitance matrix). https://en.wikipedia.org/wiki/Capacitance
* Wikipedia (accessed 3 Dec 2026). "Condition number". https://en.wikipedia.org/wiki/Condition_number
* Wikipedia (accessed 3 Dec 2026). "Numerical differentiation". https://en.wikipedia.org/wiki/Numerical_differentiation
* M. Fowler (2022). "Green's Reciprocation Theorem", University of Virginia EM lecture 9. https://galileoandeinstein.phys.virginia.edu/Elec_Mag/2022_Lectures/EM_09_Reciprocation_Theorem.html
* K. Pan, H. Xu, Z. Li (2025). "Analysis of harmonic average method for interface problems with discontinuous solutions and fluxes". arXiv:2502.09413. https://arxiv.org/abs/2502.09413
* NASA Glenn Research Center, NPARC Alliance. "Examining Spatial (Grid) Convergence" (GCI method of P. J. Roache). https://www.grc.nasa.gov/WWW/wind/valid/tutorial/spatconv.html
* G. Klimeck (notes adopted from M. A. Alam) (2012). ECE606 Solid State Devices, Lecture 24 (flat-band voltage, trapped-charge threshold shift, charge centroid). Purdue University. https://engineering.purdue.edu/~ee606/downloads/ECE606_f12_Lecture24.pdf
* T. P. Ma, J.-P. Han (2002). "Why is nonvolatile ferroelectric memory field-effect transistor still elusive?" IEEE Electron Device Letters, pp. 386–388. DOI 10.1109/LED.2002.1015207 (abstract only consulted).
* K. Toprasertpong, M. Takenaka, S. Takagi (2022). "Memory Window in Ferroelectric Field-Effect Transistors: Analytical Approach". IEEE Transactions on Electron Devices. DOI 10.1109/TED.2022.3215667; arXiv:2211.01584 (abstract consulted).
* J. E. Sanchez (2022). "DEVSIM: A TCAD Semiconductor Device Simulator". Journal of Open Source Software. DOI 10.21105/joss.03898. Manual v2.12.0: https://devsim.net/ ; https://devsim.org/introduction.html ; https://github.com/devsim/devsim
* T. Gustafsson, G. D. McBain (2020). "scikit-fem: A Python package for finite element assembly". Journal of Open Source Software 5(52):2369. DOI 10.21105/joss.02369. https://github.com/kinnala/scikit-fem
* C. Geuzaine, J.-F. Remacle (2009). "Gmsh: a three-dimensional finite element mesh generator with built-in pre- and post-processing facilities". International Journal for Numerical Methods in Engineering 79(11):1309–1331. https://gmsh.info/
* FEniCS Project. DOLFINx README (installation, licence). https://github.com/FEniCS/dolfinx
* SciPy v1.18.0 documentation: `scipy.sparse.linalg.spsolve` and `scipy.sparse.linalg.splu`. https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.linalg.spsolve.html ; https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.linalg.splu.html
* J. Herman, W. Usher (2017). "SALib: An open-source Python library for Sensitivity Analysis". Journal of Open Source Software 2(9). DOI 10.21105/joss.00097. https://github.com/SALib/SALib
* UC Berkeley BSIM Group. BSIM-CMG model page (QM effects in surface-potential solution). https://bsim.berkeley.edu/models/bsimcmg/
