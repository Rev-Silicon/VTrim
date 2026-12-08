# 3D wall pilot: plan and Poisson feasibility probe (ADR 0006 gate G3, lateral wall)

Status: **PLAN, PRE-REGISTRATION OF CRITERIA, plus a feasibility probe.** No pilot result exists. Tier 2 (science plan and criteria; lead approval needed). Written 2026-12-07 on branch `feat/wall3d-pilot`. Every number is a fixture or an `assumed` input unless stated otherwise (`is_fixture: true`). Nothing here is experimental validation.

The probe (`tcad/devsim/wall3d_probe.py`) is a feasibility check. It computes no dVth and makes no G3 claim.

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

## 3. Mesh approach and cost (Gmsh 3D, measured by the probe)

Approach: OCC boxes per region, `fragment` for conformity, physical volumes (`silicon`, `gate_ox`, `wall_sep`, `hzo`), physical surfaces for interfaces (found from surface adjacency) and contacts (source, drain, gate, trim), tetrahedra with a global size `h`, coordinates scaled to cm via `Mesh.ScalingFactor`, gmsh 2.2 ASCII into DEVSIM. Quality is reported (minSICN). Thin layers (2 nm separation, 2.3 nm oxide) need `h` of order 1 nm; local refinement near interfaces and the junctions is the next step.

Measured on the laptop (Intel Core Ultra 9 288V, WSL2 Ubuntu-22.04, DEVSIM 2.12.0, Gmsh 4.15.2, single-thread BLAS, equilibrium Poisson with Boltzmann carriers; `docs/software/wall3d_probe_report.json`). Peak memory is for the whole process including the plate benchmark.

| h (nm) | nodes | tets | mesh s | DEVSIM import s | solve s | status | peak RSS MB | min SICN |
|---|---|---|---|---|---|---|---|---|
| 2.0 | 4,611 | 5,411 | 0.14 | 0.09 | 0.18 | converged | 88 | 0.089 |
| 1.0 | 23,415 | 34,607 | 0.66 | 0.52 | 1.64 | converged | 213 | 0.297 |
| 0.7 | 61,482 | 99,583 | 2.31 | 1.33 | 5.59 | converged | 516 | 0.238 |

Empirical scaling between h = 1.0 and 0.7: time about nodes^1.5, memory about nodes^1.1. **Extrapolations (not measured)**: a three-level study needs about 25k, 60k and 150k to 200k nodes. A three-unknown drift-diffusion system (psi, n, p) has about 3x the unknowns per node and needs a Newton continuation per bias point, so I expect minutes per bias point at 60k nodes and tens of minutes at 150k, with a few GB of memory. These are order-of-magnitude guesses to be replaced by a measured one-bias drift-diffusion probe (W2 below).

### Probe benchmark finding (blocking, reported as found)

Benchmark first: a 3D two-slab parallel plate (20 nm square, 4 nm Si-like plus 6 nm oxide-like), same DEVSIM flux model, closed form `C = A / (t1/eps1 + t2/eps2)`, limit 2 % (fixed before the run).

**It does not meet the limit.** Relative capacitance error (probe, `plate_check`): 19.9 % (h = 2 nm), 14.7 % (1.0), 13.3 % (0.7), 12.7 % (0.5) with unstructured Delaunay tets; 32 % with a structured transfinite tet mesh; 15 % to 19 % with a single uniform dielectric; Gmsh algorithms 4 and 10 gave 40 % and 21 %. In a uniform-dielectric slab the DEVSIM potential deviates from the exact linear profile by up to 96 mV for a 1 V drop. The nonlinear wall Poisson solve converges (Newton), but this benchmark shows the 3D edge-flux discretisation as I set it up is **not accurate**, so the wall probe numbers are **cost numbers only**. I did not find the cause. Hypotheses, none confirmed: (i) the 2D `ElectricField = dPsi * EdgeInverseLength` model is not the consistent 3D form with DEVSIM's tetrahedral edge couplings (the 2D stack check at 1e-3 does pass); (ii) obtuse dihedral angles giving inconsistent couplings; (iii) a mesh import detail (gmsh 2.2 tets and interfaces). Diagnostic switches (`algo3d`, `same_eps`, `structured`) are in `plate_check`.

This is gate **W0** of the plan and it blocks everything that depends on accuracy.

## 4. Observable

Wall-adjacent n device, 3D, trim film charge drawn in the geometry (route P: fixed polarization dP as `P.n` bound charge on the HZO faces, no extra surface charge; positive P along n_tc, from the film toward the channel, per `docs/INTERFACES.md`). Sign convention (ADR 0005 section 7): `dVth = -dpsi/alpha_g`; `Vg_eff = Vg - dVth`; psi the channel electrostatic potential; Vth_p < 0 handled by the sign `s`.

Primary observable (3D M1 analogue, large-signal, no K and no alpha_g):

- `psi_eff` = flux-weighted barrier on the cross-section at the barrier plane z = L_g/2, `psi_eff = s Ut ln( (1/A) integral exp(s psi / Ut) dA )` over the silicon cross-section (x, y), the same metric as route P generalised from a line to an area.
- `dVth_3D(dP)` = the gate bias Vg* that restores the dP = 0 baseline `psi_eff(Vg_read; 0)` at read condition (Vd = 50 mV equivalent, trim clamped at its read voltage, 300 K), minus Vg_read; secant, 15 iterations, residual 1e-6 V, otherwise `ROOT_NOT_CONVERGED` and `null`.
- Corner effect is included automatically (psi_eff is area-flux weighted over x and y), which the z-y cut and the F1 area mean cannot do.

Two fidelity tiers, always labelled:

- **Tier P (reduced order, section 7):** 3D Poisson with frozen quasi-Fermi levels. Label `F0 numerics, frozen-QF proxy, not transport`.
- **Tier T (full):** 3D drift-diffusion constant-current Vth, as in route P (constant-current extraction, same window rules). Label `F1-informed F0, classical, fixture`.

The Tier P to Tier T difference is itself reported when both exist.

## 5. Pre-registered pass criteria (written before any pilot result)

No pilot run exists at the time of writing. These criteria and tolerances are frozen in the commit that adds this file; a change needs a dated deviation record below and marks the affected run `not preregistered`. The tolerance is the route P / G3 single-film rule, not loosened: `|dVth_3D - dVth_ref| <= max(1 mV, 5 % |dVth_ref|)`.

Preconditions (all variants):

- **W0** 3D parallel-plate benchmark within 2 % at the working mesh size (currently FAILS, section 3). Nothing below is evaluated, and every later item is `NOT_EVALUATED`, until W0 passes or the solver is replaced and passes.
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

## 6. Reduced-order fallback (clearly labelled)

If full 3D drift-diffusion is infeasible (time, memory, convergence): **Tier P**, 3D Poisson with frozen quasi-Fermi levels. Carrier charge is `n = n_i exp((psi - phi_n)/Ut)` with `phi_n = 0` (source level, equilibrium and low Vd), electrons only in the weak-inversion window; Vg stepped by Newton continuation. `psi_eff` and `dVth_3D` are defined as in section 4, and the criteria of section 5 apply unchanged. What it keeps: the 3D electrostatics of the wall, corners, finite wall length, and screening by mobile charge in the barrier region. What it loses: transport (no Id, no constant-current Vth, no Vd dependence, no current crowding), and it is valid only for weak inversion at low Vd. This is the same equivalence M1 used in 2D (constant psi_eff at fixed small Vd), so Tier P versus the z-y result is a like-for-like check of the 3D discretisation: run Tier P on a z-y-equivalent extruded top-film slab and compare with M1 (0.061 mV level) as additional benchmark **W0b** before trusting it on the wall.

If DEVSIM 3D cannot pass W0, replace the 3D discretisation (for example a linear-FEM Poisson in scipy on the same Gmsh tets, an unvalidated alternative that has to pass W0 itself) rather than lowering the 2 % limit.

## 7. Risks

1. **W0 failure (observed).** The 3D flux discretisation is inaccurate in the current setup. Mitigation: cause isolation (section 3 hypotheses), then an independent 3D solver as a benchmark.
2. Mesh: 2 nm layers in a micron-scale box is not an issue at this size, but thin-film refinement plus a 3-level study multiplies nodes about 8x per level in uniform refinement; use graded refinement.
3. Convergence of drift-diffusion in 3D (junction doping step, inversion), no measured data beyond Poisson.
4. Fixture dependence: doping, work functions, wall z-extent, S/D length and permittivities are assumed; the result is a method check at fixture values.
5. Solver sharing: M1-3D and transport share the solver, so they test the Vth criterion and nonlinearity, not the F1 solver or an independent code; an independent check is the 3D Poisson versus E07 map comparison only to the extent of W0.
6. Scope: single tier hides V2 and cross-coupling; stage 2 doubles the cost.
7. Optional backends (DEVSIM, Gmsh) may be unavailable in some environments; the probe reports `unavailable`.
8. The DEVSIM glibc AVX-512 FPE workaround is required on some CPUs (DEVSIM_FPE.md); the probe ran with it.
9. Quantum confinement (sheet 5 nm, below the flag threshold): classical only, flag carried.

## 8. Schedule against the 2026-12-27 go/no-go

Today is 2026-12-07; 20 days. Effort in working days for one modeler, estimates only.

| Window | Task | Exit |
|---|---|---|
| 12-08 to 12-11 | W0: isolate the 3D discretisation error; fix or add an independent 3D Poisson; benchmark passes at 2 % | W0 pass, or decision to stop Tier T |
| 12-11 to 12-13 | Commit the pilot config (levels, tolerances, hash) before any run (this document's criteria frozen as a JSON config) | config sha256 recorded |
| 12-13 to 12-17 | Tier P for V1: W1 to W3, V1-A, with W0b against M1 | V1 Tier P verdict |
| 12-17 to 12-21 | One-bias drift-diffusion probe at 60k nodes (measured cost) and decision on Tier T | Tier T feasible or not, measured |
| 12-21 to 12-25 | If feasible: Tier T for V1 at the core dP and two mesh levels. Otherwise B1 and B2 observables at Tier P | V1 Tier T or B1/B2 Tier P |
| 12-25 to 12-26 | Stage-2 two-tier geometry only if time (V2, V1-C); otherwise listed as not run | |
| 12-27 | Go/no-go: report measured numbers and verdicts | ADR 0006 G3 row |

## 9. Recommendation

- **Tier P (3D Poisson, frozen quasi-Fermi) for V1 is feasible before 12-27**, contingent on W0. Cost at about 60k nodes is seconds per Poisson solve, so the V1 grid (four dP levels, secant roots, two mesh levels) is hours at most.
- **Full 3D drift-diffusion transport for all wall variants is not shown feasible before 12-27.** It may be possible for a single V1 bias-point series, but nothing yet measures a drift-diffusion solve in 3D, and the Poisson benchmark currently fails. I would plan on Tier P as the deliverable and treat Tier T as an optional upgrade decided on 12-21 from a measured probe.
- Until W0 passes, treat the wall pilot mesh and solve times as cost data only, and keep the wall variants at "offset propagation only".

## 10. Probe usage

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell
uv run --locked --extra tcad --extra mesh python tcad/devsim/wall3d_probe.py --h-nm 1.0 --json wall3d_report.json
```

Equations in the module docstring. Test: `tests/unit/test_wall3d_probe.py` (`needs_gmsh`, skips cleanly; the unavailable path is tested without backends).

## Deviation log

None.
