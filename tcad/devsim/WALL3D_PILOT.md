# 3D wall pilot: plan and Poisson feasibility probe (ADR 0006 gate G3, lateral wall)

Status: **the Tier P pilot has run (2026-12-08, results in section 5): V1 NOT MET, B2 NOT MET, B1 MET (informational).** The document also holds the plan and pre-registration of criteria, the feasibility probe and the gate-benchmark results W0 and W0b (section 3, both PASS on the Kuhn path). V2, V1-C and Tier T are not run. Tier 2 (science plan and criteria; lead approval needed). Written 2026-12-07 on branch `feat/wall3d-pilot`. Every number is a fixture or an `assumed` input unless stated otherwise (`is_fixture: true`). Nothing here is experimental validation.

The probe (`tcad/devsim/wall3d_probe.py`) is a feasibility check. It computes no dVth and makes no G3 claim. The pilot runner (`wall3d_pilot.py`) computes the Tier P dVth against the frozen config; its results are labelled `F0 numerics, frozen-QF proxy, not transport`.

**Stage 2 machinery, no verdict:** `tcad/devsim/wall3d_two_tier.py` builds the two-tier (n over p) Kuhn geometry and the Tier P cross-coupling observables needed by V2 and V1-C (F0 fixture, assumptions in A-063, reports in `docs/software/wall3d_two_tier_*.json`). It computes no verdict; V2 and V1-C need a pre-registered config extension frozen separately.

## 1. G3 context: walls are the critical path

- Every trim variant in `configs/devices/` puts the trim film on a **lateral wall**: V1 (FE wall, segmented electrodes `trim_n`, `trim_p`), V2 (FE wall, shared `trim_shared`), B1 (passive SiO2 wall, no film), B2 (same wall footprint, nonpolar layer, volatile bias). `src/vtrim/device/geometry.py` builds exactly this footprint: the wall sits on the +x face of each sheet, replacing the right gate side (`logic_gate_sides: 3`).
- The z-y DEVSIM work (route P, then M1 in G3 single-film) draws the film as a **top or bottom gate-stack film inside the z-y cut**. M1 matches transport within 0.061 mV there, and the F1 small-signal K-map fails it (6.7 mV vs 2.6 mV, ROUTE_P.md). That geometry is **not any variant's geometry**: no config places a trim film on the top or bottom. The M1 result therefore covers no actual variant. ADR 0006 says this directly: a route P pass "does not validate the B1, V1 or V2 lateral-wall design".
- The E07 pipeline mesh is a wall (`V1`, `WALL = TrimWall(2 nm, 10 nm)` in `src/vtrim/experiments/_electrostatics.py`).
- Consequence: for the wall variants the K-to-Vth mapping stays "offset propagation only" until a 3D pilot passes. The pilot is on G3's critical path, not a side case.

### Existing wall coupling source (to be validated or replaced)

The mapping E07 (and E08 for V1, V2, B2) uses is the F1 small-signal map:

- mesh: `vtrim.experiments._electrostatics.build_mesh` (V1 cross-section, `DIMS = CrossSectionDimensions(16 nm, 5 nm, 2.337 nm, 3 nm, 10 nm, 10 nm)`, `WALL`, `EPS_R`), refinement levels `LEVELS = (4, 8, 16)`;
- coupling: `vtrim.electrostatics.coupling.extract_coupling` (K_psi and alpha_g, area-mean channel potential, `V1_CONTROLS` segmented or `SHARED_CONTROL` for V2), mesh-gated by `coupling_study.assemble_validated_coupling` (GCI);
- map: `vtrim.electrostatics.kvth_mapping.map_polarization_to_vth`, `dVth = -diag(alpha_g)^-1 K_psi dP`, built in `vtrim.experiments.e07.build_mapping()`; labelled `unvalidated_mapping`;
- B2 in E08 reuses the V1 n-tier K with an assumed `P = P_MAX clip(v/V_HI)` (volatile proxy); B1 has no trim and its gate-control loss is not modelled (E08 docstring).

The pilot's job is to **validate or replace** this map for walls (section 6).

## 2. Minimal 3D geometry

Minimal means: one tier (n), the sheet with its source and drain, the three-sided gate dielectric, and the wall film column on the +x face. It contains the lateral wall, which the z-y cut cannot. Dimensions in nm at the user-facing boundary, SI internally (the probe converts to cm for DEVSIM). Directions: x sheet width, y stack height, z transport.

| Quantity | Value | Class | Source / reason |
|---|---|---|---|
| Sheet width W | 16 nm | assumed | `v1.channel_width` (registry scenario) |
| Sheet thickness T | 5 nm | assumed | `v1.channel_thickness` |
| Gate length L_g | 16 nm | assumed | `v1.channel_length` |
| Gate dielectric (HfO2 + IL) | 2.337 nm | derived | `v1.logic_dielectric_physical_thickness` |
| Wall separation (SiO2) | 2 nm | assumed | `v1.trim_logic_separation_dielectric` |
| HZO film thickness | 10 nm | assumed | `v1.hzo_thickness` |
| Wall z-extent | L_g | assumed | no config entry; matches route P (film extent = gate length). A variant (2 L_g) is a sensitivity, not nominal |
| S/D extension L_sd per side | 20 nm | assumed | no config entry; short on purpose to bound the mesh (the z-y fixture used 60 nm at L_g = 300 nm) |
| Gate and trim metals | Dirichlet contact surfaces on outer dielectric faces | assumed | metal thickness has no config role then; (config metal 3 nm is used only by the F1 grid) |
| eps_r Si / HfO2 / SiO2 / HZO | 11.7 / 25 / 3.9 / 30 | assumed | `_electrostatics.EPS_R` (configs/materials) |
| Doping body (p) / S/D (n), n_i | 1e21 / 1e26 / 1e16 m^-3 | assumed | z-y fixture `mosfet_zy_config.json`; no V1 doping config exists |
| Junction width | 1 nm tanh | assumed | z-y fixture |
| Work functions gate / trim, phi_i | 4.6 / 4.15 / 4.61 V (trim 4.15 = V1/V2 `*.trim_electrode_work_function`; **B2 nominal is 4.5 V**, `b2.trim_electrode_work_function`, named case 1, with 4.15 V as its matched-comparison case 2) | assumed | z-y fixture and `v1.trim_electrode_work_function`; reference model not resolved |
| Polarization levels dP | {-1, -0.5, +0.5, +1} uC/cm^2 (extended +-2) | assumed | same levels as G3 single-film, route P bound-charge rule |

Not in the minimal geometry (stated limits): the second tier (so the `K[n, trim_p]` cross-column and V2's shared control need a **stage-2 two-tier geometry**, about 2x the elements), fill dielectric and padding (free faces are zero-flux), the tier isolation, sheet pitch (`*.sheet_pitch` = 1.5e-8 m, assumed in `configs/devices/V1.yaml`, B1, B2 and V2; one sheet per tier here, and the configs interpret it as the channel-to-film dielectric in the current cross-section, so it is not a separate wall dimension in this probe), gate wrap in z, and corner rounding. Pilot results transfer only to what is drawn.

## 3. Mesh approach and cost (Kuhn tensor-product mesh, measured by the probe)

Approach (primary, 2026-12-08): a tensor-product grid with planes at every material interface (x: gate oxide, silicon, separation, HZO; y: oxide, silicon, oxide; z: source extension, gate, drain extension), cells outside the five region boxes are void, and every box cell is split into the 6 Kuhn tets (`tcad/devsim/kuhn_mesh.py`, `build_wall_mesh_kuhn`). Physical volumes (`silicon`, `gate_ox`, `wall_sep`, `hzo`), interfaces and contacts (source, drain, gate, trim) are written as gmsh 2.2 ASCII in cm and read by DEVSIM with stock couplings. No Gmsh is needed. The Gmsh path (`build_wall_mesh`: OCC boxes, `fragment`, unstructured tets, minSICN reported) is kept only as contrast and as the P1-FEM cross-check, because stock DEVSIM couplings are inconsistent on it (below).

**Measured cost, Kuhn path** (Intel Core Ultra 9 288V, 8 CPUs, WSL2 Ubuntu-22.04, DEVSIM 2.12.0, single-thread BLAS, equilibrium Poisson with Boltzmann carriers; `docs/software/wall3d_probe_report.json`, commit `7b163df`, config sha256 `e8899f548db1`; one process per h, so peak RSS is per solve including the plate check):

| h (nm) | nodes | tets | mesh s | DEVSIM import s | solve s | status | peak RSS MB |
|---|---|---|---|---|---|---|---|
| 2.0 | 1,728 | 7,104 | 0.09 | 0.24 | 0.22 | converged | 84 |
| 1.0 | 9,384 | 45,024 | 0.29 | 0.95 | 0.82 | converged | 236 |
| 0.7 | 27,840 | 143,520 | 0.53 | 2.27 | 9.47 | converged | 665 |
| 0.5 | 64,086 | 341,760 | 3.48 | 16.40 | 44.82 | converged | 1807 |

Empirical scaling from these rows: between 9.4k and 64k nodes the solve time grows about as nodes^2 (27.8k to 64.1k: 9.5 s to 44.8 s, exponent 1.9), and peak memory about nodes^1.2 (0.66 GB to 1.81 GB over the same step). **Extrapolations (not measured)**, replacing the earlier Gmsh-based ones: a three-level study with the h ratio 1.5 needs roughly 9k, 30k and 100k Kuhn nodes (tensor planes make the node count grow faster than with local refinement); Poisson at 100k nodes would cost about 100 s and about 3 GB. A three-unknown drift-diffusion system (psi, n, p) has about 3x the unknowns per node; with the observed direct-solver scaling I expect roughly 6 min per dc solve at 64k nodes with several GB (about 6 to 7 GB), and about 15 min with about 10 GB at 100k nodes, so the 100k-node level is probably out of reach on this laptop unless local refinement or a coarser tensor grid is used. These remain order-of-magnitude guesses to be replaced by a measured one-bias drift-diffusion probe (W2 below).

**Historical cost table (Gmsh + stock couplings, discretisation known to be inconsistent; cost only, superseded):** h = 2.0: 4,611 nodes, 0.18 s solve, 88 MB; h = 1.0: 23,415 nodes, 1.64 s, 213 MB; h = 0.7: 61,482 nodes, 5.59 s, 516 MB; from `docs/software/wall3d_probe_report_gmsh_stock_historical.json` (unmodified file from the first probe run, renamed). At about 62k to 64k nodes the Kuhn solve (44.8 s) is about 8 times the historical Gmsh solve (5.59 s); I did not isolate why (the two runs differ in mesh connectivity, Newton iteration count and solver fill), so the Kuhn numbers above replace the old ones for planning.

### Probe benchmark finding (blocking, reported as found)

Benchmark first: a 3D two-slab parallel plate (20 nm square, 4 nm Si-like plus 6 nm oxide-like), same DEVSIM flux model, closed form `C = A / (t1/eps1 + t2/eps2)`, limit 2 % (fixed before the run).

**With DEVSIM's stock 3D edge couplings it does not meet the limit** (reported as found, kept as the contrast rows below): 12.7 % to 30 % on unstructured Gmsh tets, 32 % on the structured transfinite mesh, and up to about 100 mV departure from linear in a uniform charge-free slab at 1 V.

**Root cause (found 2026-12-07, branch `fix/wall3d-w0`): not a setup bug. DEVSIM's 3D Voronoi `EdgeCouple` / `NodeVolume` are inconsistent on tetrahedra that are not Delaunay-compatible, and every Gmsh tet mesh of this geometry has such tets.** Evidence, each reproducible with `python tcad/devsim/wall3d_probe.py --w0`:

1. Units (hypothesis a) and the flux/field models are right: the same models as DEVSIM's own `examples/capacitance/cap2d.py` (`ElectricField = dPsi*EdgeInverseLength`, `DField = Permittivity*ElectricField`). The upstream repository ships only `cap1d.py` and `cap2d.py` under `examples/capacitance`; there is no official 3D capacitance example to diff against (checked via the GitHub contents API, 2026-12-07), and the PyPI wheel (2.12.0) ships no examples.
2. Contacts, interfaces and import are right (hypotheses b, c): the interface potentials agree node by node (max coordinate-wise difference 0), the nodal mean per z-plane is on the exact line, and region volumes are exact in Gmsh.
3. The edge couplings are inconsistent (hypothesis d): on the structured mesh `sum(EdgeCouple*EdgeLength)/3` equals 4/3 of the true region volume (2.133e-18 vs 1.6e-18 cm^3), and the interior `NodeVolume` is 4/3 of the cell volume; `min ElementEdgeCouple = 0` exactly (negative per-element contributions are not carried). On the h = 2 nm wall mesh the same ratio is 1.17 (silicon), 1.23 (gate oxide), 1.42 (separation), 1.17 (HZO). The P1 cotangent weights of these meshes are negative on 17 to 24 % of the edges (obtuse dihedral angles), also on the "structured" mesh, whose tet split is not the Kuhn split.
4. Same code, same models, unmodified DEVSIM, on a Kuhn tet mesh (6 tets per box cell, all dihedral angles <= 90 degrees, so Voronoi couplings are non-negative): relative capacitance error 4e-16 to 6e-15 (table below), on uniform and on graded grids. So the setup is correct and the error comes from the mesh/coupling combination. Stock DEVSIM shows no negative couplings on the Gmsh meshes either (0 in every row), which is consistent with negative contributions being discarded rather than carried; so "0 negative couplings" is not evidence of consistency on its own, and the volume ratio sum(EdgeCouple*EdgeLength)/3 over the true volume is the evidence (1 to round-off on Kuhn, 1.14 to 1.36 on Gmsh).
5. Extraction method (hypothesis e) is not at fault: contact charge from `get_contact_charge` gives the same error as the potential departure.

**Method choice (orchestrator decision 2026-12-08): the Kuhn tensor-product mesh with stock DEVSIM couplings is the primary 3D path; P1-FEM on Gmsh tets is a labelled cross-check.** Why: a Kuhn (path-simplex) subdivision of any rectilinear grid, uniform or not, is Delaunay (all 6 tets of a cell share the cell circumsphere, which contains no other grid node), so DEVSIM's Voronoi couplings are non-negative and exact in volume, and Scharfetter-Gummel remains monotone for Tier T; no override of DEVSIM internals is needed. The wall geometry is rectilinear layers, so the tensor grid has planes at every material interface and conforms exactly (`kuhn_mesh.py`, `build_wall_mesh_kuhn`, numpy only, no Gmsh). Limits: it cannot represent curved or non-rectilinear features without staircase error, and refinement is tensor-wise (planes extend through the whole box), so node counts grow faster than with local refinement.

**Committed outputs** (`docs/software/`, each with `provenance`: git commit, config sha256, run environment; all produced from commit `7b163df`, WSL2 Ubuntu-22.04, DEVSIM 2.12.0, Gmsh 4.15.2, Python 3.12, numpy 2.5.5, Linux x86_64, 8 CPUs): `wall3d_w0_report.json` (commit `7b163df`, config sha256 `47b7546300b4`), `wall3d_w0b_report.json` (commit `7b163df`, config sha256 `03956bb3cf66`), `wall3d_w0b_tight_report.json` (commit `7b163df`, config sha256 `3edb82cfd3e0`), `wall3d_crosscheck_report.json` (commit `7b163df`, config sha256 `828395717266`), `wall3d_probe_report.json` (cost, commit `7b163df`, config sha256 `e8899f548db1`), `wall3d_2d_sanity.json` (commit `7b163df`, config sha256 `5469842a3936`); `wall3d_probe_report_gmsh_stock_historical.json` is the unmodified first-run report (Gmsh + stock couplings, superseded, cost only). The tables below are derived from these files.

**W0 result, primary path** (fixture geometry 20 nm x 20 nm, 4 nm eps 11.7 plus 6 nm eps 3.9, 1 V; limit 2 %; "graded 1.4" = non-uniform grid, geometric growth 1.4 in x, y and z in different directions; volume ratio = sum(EdgeCouple*EdgeLength)/3 over the true volume, per region):

| grid | h (nm) | nodes | C error (2-slab) | max dev from linear (uniform slab, mV) | max abs(volume ratio - 1) | negative couplings |
|---|---|---|---|---|---|---|
| Kuhn uniform | 4.0 | 144 | 4.1e-16 | 1.1e-13 | 1.1e-15 | 0 |
| Kuhn uniform | 2.0 | 726 | 1.6e-15 | 1.1e-13 | 3.3e-16 | 0 |
| Kuhn uniform | 1.0 | 4,851 | 6.1e-15 | 1.1e-13 | 1.9e-15 | 0 |
| Kuhn uniform | 0.5 | 35,301 | 2.9e-15 | 1.1e-13 | 1.7e-15 | 0 |
| Kuhn graded 1.4 | 4.0 | 100 | 2.0e-16 | 1.1e-13 | 6.7e-16 | 0 |
| Kuhn graded 1.4 | 2.0 | 216 | 4.1e-16 | 1.1e-13 | 2.0e-15 | 0 |
| Kuhn graded 1.4 | 1.0 | 512 | 4.1e-16 | 1.1e-13 | 4.4e-16 | 0 |
| Kuhn graded 1.4 | 0.5 | 1,200 | 4.1e-16 | 1.1e-13 | 2.2e-16 | 0 |

Wall mesh (Kuhn, h = 2 nm, 1,728 nodes): volume ratio - 1 by region: silicon +3.3e-15, gate_ox +2.0e-15, wall_sep +3.6e-15, hzo +3.6e-15; negative couplings: 0. The earlier Gmsh values were 0.17 to 0.42 above 1.

**Contrast and cross-check on Gmsh tets** (same plate; `stock` = stock DEVSIM couplings, `P1-FEM` = `coupling="p1fem"`; both reported by `--w0`):

| mesh | h (nm) | nodes | stock DEVSIM: C error | stock: volume ratio - 1 | stock: dev (mV, uniform slab) | P1-FEM: C error | P1-FEM: negative weights |
|---|---|---|---|---|---|---|---|
| Gmsh unstructured | 4.0 | 528 | 29.6 % | 0.36 | 56.7 | 1.2e-15 | 259 |
| Gmsh unstructured | 2.0 | 2,235 | 19.9 % | 0.23 | 36.8 | 4.1e-16 | 799 |
| Gmsh unstructured | 1.0 | 12,375 | 14.7 % | 0.17 | 27.0 | 1.2e-15 | 5,568 |
| Gmsh unstructured | 0.5 | 81,795 | 12.7 % | 0.14 | 13.7 | 2.7e-15 | 44,051 |
| Gmsh transfinite | 4.0 | 432 | 26.9 % | 0.33 | 95.6 | 8.2e-16 | 165 |
| Gmsh transfinite | 2.0 | 2,178 | 32.4 % | 0.33 | 95.7 | 1.0e-15 | 1,050 |
| Gmsh transfinite | 1.0 | 14,553 | 32.4 % | 0.33 | 99.7 | 4.3e-15 | 8,200 |
| Gmsh transfinite | 0.5 | 105,903 | 32.3 % | 0.33 | 101.0 | 1.1e-14 | 64,800 |

The Gmsh stock volume ratio exceeds 1 by 0.14 to 0.36, and 17 to 24 % of edges have negative P1 weights (h = 2 nm meshes) when the override is used; the override is exact but loses monotonicity (see the `apply_p1_fem_couples` docstring).

**Wall cross-check** (`--crosscheck`): equilibrium Poisson of the wall geometry solved two ways, Kuhn + stock couplings versus unstructured Gmsh + P1-FEM, potential interpolated (P1 barycentric) at five silicon probe points (nm: (8.0, 2.5, 8.0), (4.0, 2.5, 8.0), (12.0, 2.5, 8.0), (8.0, 1.25, 4.0), (8.0, 2.5, 14.4)); difference = Kuhn minus Gmsh+P1-FEM, same target h in both:

| h (nm) | Kuhn nodes | Gmsh nodes | P1 (mV) | P2 (mV) | P3 (mV) | P4 (mV) | P5 (mV) | max abs (mV) |
|---|---|---|---|---|---|---|---|---|
| 2.0 | 1,728 | 4,611 | -7.72 | -5.10 | -3.08 | +8.26 | -5.00 | 8.26 |
| 1.0 | 9,384 | 23,415 | -1.13 | -0.05 | +0.74 | -2.07 | -1.09 | 2.07 |
| 0.7 | 27,840 | 61,482 | +0.26 | +0.80 | +1.26 | +0.59 | +3.49 | 3.49 |

Reading: no disagreement larger than 8.3 mV observed at the five probe points (h = 2.0, 1.0, 0.7 nm); trend not established; the meshes differ (Kuhn versus unstructured Gmsh, and different node counts at the same target h), and there is no refinement study of the difference itself (the maximum difference goes 8.3, 2.1, 3.5 mV and is not monotone at P5, z = 0.9 L_g, 1.6 nm from the 1 nm-wide doping step). It is a consistency observation at the few-mV level, not a convergence proof or a validation; no tolerance was pre-registered for it and none is claimed.

**2D sanity check (report only, nothing changed; `tcad/devsim/coupling_consistency_2d.py`, test `test_2d_meshes_have_consistent_voronoi_couplings`, output `docs/software/wall3d_2d_sanity.json`, all six cases printed and recorded).** The same consistency metrics on the 2D DEVSIM meshes of route P / M1 / E07 / G3 (`MosfetZY` at mesh_scale 1.0 and 0.5, `RoutePDevice` with films top+bottom, top, bottom, and the p-device): every region (air, silicon, bot_ox, top_ox, bot_fe, top_fe) has sum(EdgeCouple*EdgeLength)/2 equal to the triangle area to <= 2.2e-16 relative, the same for NodeVolume, zero negative couplings, and a maximum triangle angle of exactly 90.00 degrees (DEVSIM's 2D mesher splits each rectangle into right triangles, which is Delaunay). The 2D Voronoi couplings are therefore consistent and the merged 2D results are not affected by this issue. `src/vtrim/experiments/_electrostatics.py` uses the numpy rectilinear solver (`vtrim.device.mesh`), not DEVSIM Voronoi couplings, so the metric does not apply to it.

**W0 status: PASS on the primary path (Kuhn + stock couplings, uniform and non-uniform grids, every refinement, plate and linear slab at round-off). Tier 2 (scientific reference and discretisation choice), lead approval required before downstream use.** Fidelity F0 numerics; no wall physics claim.

### W0b pre-registration (nonlinear benchmark; committed before the first W0b run, 2026-12-08)

Purpose: test the carrier-charge terms (`NodeVolume`, Boltzmann charge, Newton) of the 3D path, which the linear W0 plate cannot. Benchmark: a 3D extruded MOS capacitor (Poisson with Boltzmann carriers, gate metal, 2 nm SiO2-like oxide with eps_r 3.9, p-type silicon 200 nm with N_A = 1e17 cm^-3, n_i = 1e10 cm^-3 (fixture), 300 K, ohmic body, gate offset phi_i - phi_m = +0.01 V from the fixture; 12 nm lateral extent with free (zero-flux) side faces, so the answer is one-dimensional) on the Kuhn mesh with stock DEVSIM couplings, versus the same stack solved in 2D DEVSIM (internal 2D mesher, independent grid, 1 nm air margin as in `mosfet_zy.py`).

Fixed before the run:

- Gate biases Vg = -0.5, 0.0, 0.5, 1.0, 1.5 V (accumulation, depletion, inversion), ramped from 0 in steps of at most 0.1 V.
- Observable 1: surface potential psi_s (potential at the oxide/silicon interface node minus the body potential) per bias. **Pass: |psi_s,3D - psi_s,2D| <= 2 mV at every bias.**
- Observable 2: gate charge per area from `get_contact_charge` (3D: per area; 2D: per unit depth divided by lateral width). **Pass: |Q_3D - Q_2D| <= 1 % of max over the bias set of |Q_2D|.**
- Mesh convergence of the 3D result: refining the 3D normal and lateral spacing by 1.5 changes psi_s by <= 1 mV at every bias.
- 3D grid (nm; 2D positions are measured from the gate surface, so the silicon starts at 2 nm): normal lines geometric from 0.1 nm at the interface growing by 1.15 in silicon, 0.25 nm cells in the oxide; lateral 3 equal cells of 4 nm in y and a geometric grid in z (first cell 1.5 nm, ratio 1.3), so the grid is non-uniform in all three axes. 2D grid: mesh-line spacings 0.25 nm (gate), 0.1 nm (interface), 0.5 nm at x = 32 nm, 3 nm at x = 102 nm (this is the line the code places at t_ox + 100 nm; the committed text said 100 nm, meaning 100 nm into the silicon), 20 nm at x = 202 nm; lateral 3 nm.
- Verdict rule: W0b is MET iff all three pass at all five biases. Any nonconvergence is a status, counted as not passed. Failure is reported as found; the tolerances are not tuned after the run. Fidelity F0 numerics, classical, fixture parameters (`is_fixture: true`, `classification: assumed`).



### W0b result (run after the commit that fixed the criteria above)

`python tcad/devsim/wall3d_probe.py --w0b`: 3D Kuhn mesh 1,200 nodes (refined x1.5: 2,394), 2D DEVSIM silicon region 915 nodes. Stock couplings on the 3D mesh: volume ratio - 1 below 1e-15 in both regions, zero negative couplings. Lateral spread of psi_s over the interface nodes of the 3D result: 0 (one-dimensional, as expected for free side faces). Gate charge per area at the five biases: -4.97e-4, +1.06e-3, +1.66e-3, +7.39e-3, +1.54e-2 C/m^2 (3D).

| Vg (V) | psi_s 3D (V) | psi_s 2D (V) | diff (mV) | Q diff / max abs Q | 3D refined x1.5: change in psi_s (mV) | verdict |
|---|---|---|---|---|---|---|
| -0.5 | -0.04451 | -0.04453 | +0.022 | -2.5e-05 | -0.002 | pass |
| +0.0 | 0.36515 | 0.36521 | -0.056 | +6.3e-05 | +0.000 | pass |
| +0.5 | 0.83057 | 0.83065 | -0.080 | +9.0e-05 | +0.001 | pass |
| +1.0 | 0.99836 | 0.99850 | -0.140 | +1.6e-04 | +0.122 | pass |
| +1.5 | 1.03672 | 1.03689 | -0.167 | +1.9e-04 | +0.446 | pass |

**Independent closed form (informational, not a criterion).** At Vg = 0 the depletion approximation `psi_s + sqrt(2 eps_si q N_A psi_s)/C_ox = Vg + 0.01 V - psi_body` (no mobile charge, no kT term; C_ox = 1.727e-2 F/m^2) gives psi_s = 0.36310 V, against 0.36515 V (3D) and 0.36521 V (2D): a 2.0 mV difference, the expected size of the neglected mobile-charge term at this bias, and well below the kT scale. This is one point only, in depletion: the 3D-versus-2D comparison shares the model equations, the Boltzmann charge, the doping and the Newton solver, so a common-mode error in them would not show; only this closed form is independent of the numerical Poisson path, and strong inversion has none.

**W0b: MET** at all five biases (maximum |psi_s difference| 0.17 mV against the 2 mV limit; maximum charge difference 1.9e-4 of the largest |Q| against 1 %; largest 3D refinement change 0.45 mV against 1 mV, at Vg = +1.5 V in strong inversion). The agreement tests the Boltzmann charge, NodeVolume and Newton path on a non-uniform Kuhn grid against an independent 2D mesh; it does not test transport, 3D corner effects, or quantum confinement. Newton tolerance: see the deviation log (the setting changed after the first execution). Tight-tolerance re-check (`--w0b-tight`, absolute 1e-14, relative 1e-13, same grids): psi_s and Q are identical to the loose run at all five biases for both the 3D and the 2D device (differences 0 for psi_s and at most 2.2e-19 C/m^2 for Q), and the verdict is MET again; so the loose absolute gate (`absolute_error = 1.0`, which effectively leaves only the relative criterion) did not hide an unconverged solution here. It is still a loose gate in general.

## 4. Observable

Wall-adjacent n device, 3D, trim film charge drawn in the geometry (route P: fixed polarization dP as `P.n` bound charge on the HZO faces, no extra surface charge; positive P along n_tc, from the film toward the channel, per `docs/INTERFACES.md`). Sign convention (ADR 0005 section 7): `dVth = -dpsi/alpha_g`; `Vg_eff = Vg - dVth`; psi the channel electrostatic potential; Vth_p < 0 handled by the sign `s`.

Primary observable (3D M1 analogue, large-signal, no K and no alpha_g):

- `psi_eff` = flux-weighted barrier on the cross-section at the barrier plane z = L_g/2, `psi_eff = s Ut ln( (1/A) integral exp(s psi / Ut) dA )` over the silicon cross-section (x, y), the same metric as route P generalised from a line to an area.
- `dVth_3D(dP)` = the gate bias Vg* that restores the dP = 0 baseline `psi_eff(Vg_read; 0)` at read condition (Vd = 50 mV equivalent in the plan; **Tier P as run has Vd = 0**, see the not-like-for-like paragraph in section 5; trim clamped at its read voltage, 300 K), minus Vg_read; secant, 15 iterations, residual 1e-6 V, otherwise `ROOT_NOT_CONVERGED` and `null`.
- Corner effect is included automatically (psi_eff is area-flux weighted over x and y), which the z-y cut and the F1 area mean cannot do.

Two fidelity tiers, always labelled:

- **Tier P (reduced order, section 7):** 3D Poisson with frozen quasi-Fermi levels. Label `F0 numerics, frozen-QF proxy, not transport`.
- **Tier T (full):** 3D drift-diffusion constant-current Vth, as in route P (constant-current extraction, same window rules). Label `F1-informed F0, classical, fixture`.

The Tier P to Tier T difference is itself reported when both exist.

## 5. Pre-registered pass criteria (written before any pilot result)

No pilot run exists at the time of writing. These criteria and tolerances are frozen in the commit that adds this file; a change needs a dated deviation record below and marks the affected run `not preregistered`. The tolerance is the route P / G3 single-film rule, not loosened: `|dVth_3D - dVth_ref| <= max(1 mV, 5 % |dVth_ref|)`.

Preconditions (all variants):

- **W0** 3D parallel-plate benchmark within 2 % at the working mesh size (PASSES on the Kuhn tensor-product mesh with stock DEVSIM couplings, section 3; fails on Gmsh tets with stock couplings; P1-FEM on Gmsh tets is the cross-check). Later items are `NOT_EVALUATED` if W0 is not met.
- **W1** zero-P identity: dP = 0 gives dVth_3D = 0 to 1e-6 V (root finder identity).
- **W2** mesh: two refinements (h and h/1.5) change dVth_3D(+1 uC/cm^2) by at most 1 mV; GCI over three levels reported when run, status `nonconverged` otherwise (ADR 0003 A18).
- **W3** sign: dVth_3D(dP > 0) < 0 and dVth_3D(dP < 0) > 0 for the n device; all points converged (a gap is `NOT_EVALUATED`, counted not passed).

Per variant, in order. The reference for each is the existing F1 wall map named in section 1 unless stated:

1. **V1 (primary, segmented, `trim_n` drives the n wall).**
   - Observable: `dVth_3D(dP)` of the n device for dP in {-1, -0.5, +0.5, +1} uC/cm^2 on `trim_n`.
   - **V1-A (map check):** `|dVth_3D - dVth_E07map| <= max(1 mV, 5 %)` at all four core levels, where `dVth_E07map = -K_psi[n, trim_n] dP / alpha_g` from `e07.build_mapping()` on the same dP. Pass: the E07 wall map is **validated for V1** at fixture parameters, same bias, same gate set. Fail: the E07 wall map is **replaced** for V1 by a 3D large-signal lookup (M1 table method, one variable, same grid), reported as such. A fail is reported, not tuned.
   - **V1-B (nonlinearity):** the +-2 levels reported with their own verdict, not required.
   - **V1-C (cross-coupling, stage 2, two-tier geometry):** `dVth_3D[n]` due to `trim_p` at dP = +-1 versus the map `K[n, trim_p]`, same rule. Not required for V1-A.
2. **V2 (shared FE electrode, same P on both films).** Stage 2 (needs two tiers). `dVth_3D[n](P shared)` versus the E07/E08 `k_eff` (sum of the n-tier row of K, `SHARED_CONTROL`), same rule, plus superposition: shared response equals the sum of the `trim_n` and `trim_p` responses within 1 mV.
3. **B1 (passive wall, no film).** No trim charge exists, so there is no dVth(Q) observable. Observable: 3D gate leverage `alpha_g,3D = d psi_eff / d Vg` and baseline `psi_eff` penalty versus the F1 transverse values for the same wall footprint. Pass (informational for the wall geometry penalty): `alpha_g,3D` within max(0.02, 5 %) of the F1 `alpha_g`. This tests the one thing E08 states it does not model (B1 gate-control loss) and produces a result either way; it does not support any trim claim.
4. **B2 (nonpolar wall, volatile bias).** Observable: `dVth_3D` versus the applied trim-electrode voltage `dV_trim` (no P, linear dielectric in the film), versus the F1 coupling to the trim terminal voltage (`d psi / d V_trim` from the same `extract_coupling` solve; E08 currently uses V1's P-based K with an assumed `P_MAX clip(v / V_HI)` scale). Pass: same rule at dV_trim in {-0.5, -0.25, +0.25, +0.5} V (assumed levels; no pilot config exists yet, they are to be frozen in the pilot config of the 12-11 to 12-13 schedule row, with its sha256, before any B2 run). B2 uses its own trim work function, 4.5 V (`b2.trim_electrode_work_function`, nominal case 1), not the 4.15 V V1/V2 fixture of the probe; the matched comparison with V1/V2 (4.15 V, case 2) is reported separately, and only B2-minus-V1/V2 differences are reported, as the config requires.

Verdict rule: the pilot for a variant is **MET** iff W0 to W3 and that variant's required check pass. Anything else is **NOT MET**, reported as found. A V1 MET does not transfer to V2, B1 or B2 geometry beyond what each check itself tests. A Tier P pass is reported as "frozen-QF proxy agreement", never as a transport result.

### Pilot pre-registration (frozen config, Tier P run), 2026-12-08

The Tier P pilot (W1 to W3, V1-A, V1-B, then B1 and B2; V2 and V1-C are not run because they need the stage-2 two-tier geometry; no Tier T) is run against the frozen JSON `tcad/devsim/wall3d_pilot_config.json` (LF line endings), **sha256 `46528c6202e7a2c9e6e5524c4617c381e66727ae73f4ef9d5320baa5651edf40`**. It is committed alone, before any pilot run; that commit is the dated pre-registration. It fixes: the Tier P definition (frozen quasi-Fermi levels at the source level, Vs = Vd = 0, the 50 mV read drain bias is not represented), the observable (psi_eff on the plane z = L_g/2, secant root finder, 15 iterations, residual 1e-6 V), Vg_read = 0 V (the bias of the F1 map), the V1 core levels dP = -1, -0.5, +0.5, +1 uC/cm^2 and the +-2 informational levels, the B2 levels dV_trim = -0.5, -0.25, +0.25, +0.5 V with the B2 trim work function 4.5 V (V1: 4.15 V), the W1 to W3 criteria and tolerances, the working mesh h = 1.0 nm and the levels h = 1.5, 1.0, 0.667 nm (r = 1.5), the solver settings, the geometry values with classifications, and the F1 reference numbers (K_Vth[n,trim_n] = -0.73705399 V m^2/C and alpha_g = 0.97875356 from `e07.build_mapping()`; B1 alpha_g = 1.0; B2 d psi / d V_trim = 0.0207212 with alpha_g 0.9787536), all computed from F1 on main before any 3D pilot number existed. The G3 rule is unchanged: `|dVth_3D - dVth_ref| <= max(1 mV, 5 % |dVth_ref|)`. Any deviation is recorded in the deviation log with its date and marks the affected result `not preregistered`.

### Pilot results (Tier P, F0 numerics, frozen-QF proxy, not transport), 2026-12-08

Pre-registration commit `6636f33c2cd10f4c1efdd5cc5f64d9bd9737b7b8` (2026-12-08 01:33:57 -06:00, config sha256 above). The runner `wall3d_pilot.py` was committed after it (`549104d`, 01:38:07 -06:00); it refuses to run if the config hash differs. Reports (with provenance, `preregistered: true`): `docs/software/wall3d_pilot_v1_report.json`, `wall3d_pilot_b1_report.json`, `wall3d_pilot_b2_report.json`. Kuhn mesh, stock couplings; working mesh h = 1.0 nm (9384 nodes, 45024 tets); 3 mesh levels h = 1.5, 1.0, 0.667 nm (3903, 9384, 29875 nodes); the whole V1 run took 215 s (memory was not measured; the node counts are far below the 64k reference of the plan). Nothing was tuned after seeing a result.

**V1 overall: NOT MET** (W1 MET, W2 NOT MET, W3 MET, V1-A NOT MET).

| Check | Result | Verdict |
|---|---|---|
| W1 identity (dP = 0) | dVth = 0 (root finder converges in 0 iterations); psi_eff after a +1 uC/cm^2 excursion and return differs by 1.4e-17 V | MET (limit 1e-6 V) |
| W2 mesh (dP = +1, h = 1.0 vs 0.667) | -77.60 mV vs -62.89 mV, difference 14.7 mV | NOT MET (limit 1 mV) |
| W2 GCI (informational) | levels -96.30, -77.60, -62.89 mV; differences 18.7 and 14.7 mV; observed order 0.59, GCI of the fine level 67.9 mV | asymptotic range not reached, so no converged value exists |
| W3 sign | all four core levels converged; dP > 0 gives dVth < 0, dP < 0 gives dVth > 0 | MET |
| V1-A dP = -1 | 3D +31.06 mV vs E07 map +7.37 mV | NOT MET |
| V1-A dP = -0.5 | 3D +20.38 mV vs +3.69 mV | NOT MET |
| V1-A dP = +0.5 | 3D -33.67 mV vs -3.69 mV | NOT MET |
| V1-A dP = +1 | 3D -77.60 mV vs -7.37 mV | NOT MET |
| V1-B dP = -2 / +2 (informational) | +40.55 mV vs +14.74 mV; -177.36 mV vs -14.74 mV | not required; no pass |

All V1 solves converged (2 to 3 secant iterations). Other numbers: 3D alpha_g (V1 geometry) = 0.835 against F1 0.979.

**B1 (informational): MET (informational).** alpha_g_3d = 0.9524 against the F1 value 1.0; difference -0.0476 against the tolerance max(0.02, 5 %) = 0.05, so it passes with 0.0024 to spare, at one mesh level only (no refinement was run for B1, so treat the margin as unresolved). The finite 3D device with grounded source and drain leaks about 5 % of the gate coupling relative to the infinite-z F1 strip.

**B2: NOT MET** (W1 MET, W2 NOT MET, W3 MET, B2 rule NOT MET). W2 at dV_trim = +0.5 V: -60.54 mV (h = 1.0) vs -48.59 mV (h = 0.667), difference 11.9 mV against 1 mV. B2 rule against F1 (-dpsi/dV_trim/alpha_g, slope -0.02117 V/V): dV = -0.5 V 3D +13.08 mV vs +10.59 mV; -0.25 V +8.51 mV vs +5.29 mV; +0.25 V -19.53 mV vs -5.29 mV; +0.5 V -60.54 mV vs -10.59 mV; none within max(1 mV, 5 %). The matched-work-function comparison (4.15 V) was not run.

**Not run.** V2 and V1-C (they need the stage-2 two-tier geometry), Tier T (transport), (the informational tight-tolerance re-check of the baseline and V1 dP = +1 was run afterwards as an addendum: identical, see the deviation log 2026-12-09), and the B2 matched comparison.

**Reference is not like-for-like (independent review of this PR).** The NOT MET verdicts stand as recorded and must not be read as "a correct reference disagrees with 3D"; the F1 K-map and the 3D pilot differ in several ways at once, so the gap is not attributable to any one of them from this run. (1) Observable: 3D uses `psi_eff = Ut ln(area-mean exp(psi/Ut))` at z = L_g/2 with a large-signal secant `dVth`; F1 uses `channel_potential()` (`coupling.py`), an area-mean phi, with the linear `K_Vth = -K_psi/alpha_g`. (2) Channel physics: F1 treats Si as a dielectric (no carriers, no doping, all terminals at 0 V, no work-function offsets); the 3D device has Boltzmann carriers, doping, n+ source/drain and work-function offsets, which gives nonlinear screening consistent with the asymmetry in dP. (3) Boundary conditions and geometry: F1 has SiO2 fill, both tiers and an infinite strip in z; the 3D device has one tier, zero-flux free faces, finite z with grounded source/drain, and the wall z-extent set equal to L_g. (4) alpha_g: 0.835 (3D) against 0.979 (F1). (5) The trim charge is a face charge in 3D and a volume polarization in F1: equivalent at the channel-side face, no error found. (6) Mesh: a converged F1 reference is compared with a 3D result at h = 1.0 nm, which itself fails W2. (7) Read bias: Vd = 0 in Tier P against 50 mV in the plan (section 4). B2 inherits all of the V1 mismatches. Two checks are weak by construction: W1 is near-tautological as implemented (the root finder restores the baseline it started from, so a zero shift is close to guaranteed), and the Newton gate is loose (`absolute_error = 1.0`); the tight-tolerance re-check below shows no effect for the cases tested. Post-hoc diagnostics that separate these ingredients are in `WALL3D_DIAGNOSTICS.md` (separate PR, exploratory, does not change a verdict).

**What the numbers say, and what they do not.** The 3D frozen-QF psi_eff gives |dVth| from about 4 to 11 times the F1 K-map at the four core levels and is strongly nonlinear and asymmetric in dP (for example -77.6 mV at +1 against +31.1 mV at -1 uC/cm^2, where the F1 map is linear and antisymmetric), and it is not mesh converged at h = 0.667 nm (the successive changes shrink only slowly, order 0.59). A plausible, untested explanation is that psi_eff is an exp-weighted barrier that follows the highest-potential part of the cross-section, which sits next to the wall where a bound sheet charge acts, whereas F1 uses an area-mean psi; the finite z length with zero-flux end faces and grounded source/drain, against the infinite-z F1 strip, is a second candidate. Neither was tested here, and the pilot does not show which observable is the physical one. What is supported: the F1 wall map (K_Vth) does not reproduce the 3D Tier P psi_eff shift under the frozen rule, the 3D shift is not yet converged in h, and the pre-registered consequence of failure applies (the E07 wall map is not validated for V1; a 3D large-signal lookup would replace it for V1, reported not tuned). Because the mesh is not converged, the NOT MET verdicts on V1-A should be read as "fails at the working mesh" and not as a measured converged discrepancy. No transport, I-V, subthreshold swing or DIBL claim follows from this run.

## 6. Reduced-order fallback (clearly labelled)

If full 3D drift-diffusion is infeasible (time, memory, convergence): **Tier P**, 3D Poisson with frozen quasi-Fermi levels. Carrier charge is `n = n_i exp((psi - phi_n)/Ut)` with `phi_n = 0` (source level, equilibrium and low Vd), electrons only in the weak-inversion window; Vg stepped by Newton continuation. `psi_eff` and `dVth_3D` are defined as in section 4, and the criteria of section 5 apply unchanged. What it keeps: the 3D electrostatics of the wall, corners, finite wall length, and screening by mobile charge in the barrier region. What it loses: transport (no Id, no constant-current Vth, no Vd dependence, no current crowding), and it is valid only for weak inversion at low Vd. This is the same equivalence M1 used in 2D (constant psi_eff at fixed small Vd), so Tier P versus the z-y result is a like-for-like check of the 3D discretisation: run Tier P on a z-y-equivalent extruded top-film slab and compare with M1 (0.061 mV level) as additional benchmark **W0c** (not run; W0b is the 3D-versus-2D MOS capacitor of section 3) before trusting it on the wall.

## 7. Risks

1. **W0 (resolved, with a caveat).** Cause isolated (section 3); the Kuhn tensor-product mesh with stock couplings passes and keeps Voronoi couplings non-negative (SG monotone). Residual risk: staircase-only geometry and tensor refinement growth; P1-FEM cross-check is not for transport.
2. Mesh: 2 nm layers in a micron-scale box is not an issue at this size, but thin-film refinement plus a 3-level study multiplies nodes about 8x per level in uniform refinement; use graded refinement.
3. Convergence of drift-diffusion in 3D (junction doping step, inversion), no measured data beyond Poisson.
4. Fixture dependence: doping, work functions, wall z-extent, S/D length and permittivities are assumed; the result is a method check at fixture values.
5. Solver sharing: M1-3D and transport share the solver, so they test the Vth criterion and nonlinearity, not the F1 solver or an independent code; an independent check is the 3D Poisson versus E07 map comparison only to the extent of W0.
6. Scope: single tier hides V2 and cross-coupling; stage 2 doubles the cost.
7. Optional backends (DEVSIM, Gmsh) may be unavailable in some environments; the probe reports `unavailable`.
8. The DEVSIM glibc AVX-512 FPE workaround is required on some CPUs (DEVSIM_FPE.md); the probe ran with it.
9. Quantum confinement (sheet 5 nm, below the flag threshold): classical only, flag carried.

## 8. Schedule against the 2026-12-27 go/no-go

Written 2026-12-07 (20 days to go/no-go); W0 and W0b rows updated 2026-12-08. Effort in working days for one modeler, estimates only.

| Window | Task | Exit |
|---|---|---|
| 12-08 (done) | W0: isolate the 3D discretisation error and fix it (Kuhn mesh, stock couplings); W0 and W0b benchmarks | W0 and W0b pass on the Kuhn path (section 3); lead approval pending |
| 12-11 to 12-13 | Commit the pilot config (levels, tolerances, hash) before any run (this document's criteria frozen as a JSON config) | config sha256 recorded |
| 12-13 to 12-17 | Tier P for V1: W1 to W3, V1-A, with W0c against M1 (3D extruded top-film slab versus the M1 0.061 mV level) | V1 Tier P verdict |
| 12-17 to 12-21 | One-bias drift-diffusion probe at 60k nodes (measured cost) and decision on Tier T | Tier T feasible or not, measured |
| 12-21 to 12-25 | If feasible: Tier T for V1 at the core dP and two mesh levels. Otherwise B1 and B2 observables at Tier P | V1 Tier T or B1/B2 Tier P |
| 12-25 to 12-26 | Stage-2 two-tier geometry only if time (V2, V1-C); otherwise listed as not run | |
| 12-27 | Go/no-go: report measured numbers and verdicts | ADR 0006 G3 row |

## 9. Recommendation

- **Tier P (3D Poisson, frozen quasi-Fermi) for V1 is feasible before 12-27**, contingent on W0. Cost at about 60k nodes is seconds per Poisson solve, so the V1 grid (four dP levels, secant roots, two mesh levels) is hours at most.
- **Full 3D drift-diffusion transport for all wall variants is not shown feasible before 12-27.** It may be possible for a single V1 bias-point series, but nothing yet measures a drift-diffusion solve in 3D, and the Poisson benchmark passes on the Kuhn mesh (W0, W0b). I would plan on Tier P as the deliverable and treat Tier T as an optional upgrade decided on 12-21 from a measured probe.
- W0 and W0b pass on the Kuhn path; their lead approval is pending, and until then treat wall results as pre-registration only.

## 10. Probe usage

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell
uv run --locked --extra tcad --extra mesh python tcad/devsim/wall3d_probe.py --h-nm 1.0 --json wall3d_report.json   # Kuhn mesh, stock couplings (default)
... wall3d_probe.py --w0 --json w0.json          # W0 refinement tables (Gmsh rows need Gmsh)
... wall3d_probe.py --w0b --json w0b.json        # W0b MOS capacitor, 3D Kuhn vs 2D
... wall3d_probe.py --crosscheck --h-nm 1.0      # wall: Kuhn+stock vs Gmsh+P1-FEM (needs Gmsh)
```

Equations in the module docstring. Tests: `tests/unit/test_wall3d_probe.py` (Kuhn and W0b tests need DEVSIM only; Gmsh contrast and cross-check tests are `needs_gmsh`; all skip cleanly; the mesh-writer test and the unavailable path need no backends).

## Deviation log

- **2026-12-08, W0 method change.** The first fix (committed in 6d70401) overrode DEVSIM's EdgeCouple and NodeVolume with P1-FEM values on Gmsh tets. On the orchestrator's decision the primary path became the Kuhn tensor-product mesh with stock couplings (Delaunay, non-negative couplings, SG-monotone), and P1-FEM was kept as the labelled cross-check `coupling="p1fem"`. The W0 verdict now rests on the Kuhn path.
- **2026-12-08, W0b Newton tolerance changed after the first execution.** The first W0b run used `absolute_error = 1e-40`, which DEVSIM cannot reach (residual floor about 1e-17) and so reported nonconvergence at every bias; the setting was then changed to `absolute_error = 1.0, relative_error = 1e-10`, the convention of the W0 plate solve. This is author-reported and not verifiable from git (the first run was not committed). No pre-registered criterion (tolerances 2 mV, 1 %, 1 mV, biases, grids) was changed.
- **2026-12-08, tight-tolerance re-check.** With absolute 1e-14 and relative 1e-13 the W0b psi_s and Q are identical to the loose run (differences 0, and at most 2.2e-19 C/m^2 for one 2D Q), verdict MET (`docs/software/wall3d_w0b_tight_report.json`).
- **2026-12-08, caveat.** `absolute_error = 1.0` is a loose gate: with equation residuals far below 1 in these units it leaves only the relative criterion. The tight re-check above covers W0b; the W0 plate and wall solves use the same loose convention (their linear systems converge in one Newton step).
- **2026-12-08, W0b pre-registration clarification.** The committed 2D grid text said "3 nm at 100 nm"; the code line is at 102 nm from the gate (100 nm into the silicon). Clarified in the text; the committed criteria and the run are unchanged.
- **2026-12-08, naming.** The Tier P benchmark against M1 in section 6 is renamed W0c (W0b is now the 3D-versus-2D MOS capacitor); the schedule row for 12-13 to 12-17 follows.
- **2026-12-08, pilot run.** The pilot runner was committed after the pre-registration (`549104d` after `6636f33`); it implements the frozen config unchanged and checks its hash at start. No criterion, level, tolerance, mesh or solver setting was changed after the first result. The first background launch of the V1 run produced no output (the detached process was killed when the WSL shell exited) and was rerun unchanged; no result was discarded. The pilot tests (`tests/unit/test_wall3d_pilot.py`) were added after the run and were not part of it. The optional B2 matched comparison was not run; the tight-tolerance re-check was run later (next entry).
- **2026-12-09, tight-tolerance re-check (addendum, informational).** Run after the pilot reports were committed, with the unchanged runner and the frozen `solver.tight_recheck` settings (absolute 1e-14, relative 1e-13), baseline and V1 dP = +1 at h = 1.0: psi_eff baseline 0.07072796776238764 V and dVth = -77.5985369058 mV are identical to the loose run (differences 0). Script `tcad/devsim/wall3d_pilot_tight.py`, output `docs/software/wall3d_pilot_tight_recheck.json`. The loose gate did not hide an unconverged solution in these two cases; it remains loose in general. No verdict changed.
