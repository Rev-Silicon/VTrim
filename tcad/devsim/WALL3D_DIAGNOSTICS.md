# 3D wall pilot: post-hoc diagnostics (plan)

**Post-hoc exploratory diagnostic; does not change the pre-registered verdict.** The Tier P pilot (PR #68, `WALL3D_PILOT.md`, config sha256 `46528c6202e7a2c9e6e5524c4617c381e66727ae73f4ef9d5320baa5651edf40`) found V1 NOT MET: the 3D frozen-QF `dVth` is about 4 to 11 times the E07 wall K-map and is not mesh converged. Nothing here edits those verdicts, criteria or reports. These diagnostics ask why. They are exploratory, written on 2026-12-08 before any diagnostic run, fidelity F0 numerics (frozen-QF proxy, not transport), fixture parameters (`is_fixture: true`, `classification: assumed`). A diagnostic result is not a G3 result and carries no pass/fail weight.

This plan is committed before the first diagnostic run. The code is `tcad/devsim/wall3d_diag.py`; outputs are `docs/software/wall3d_diag_*.json` with provenance.

## Candidate causes of the pilot gap

1. **Observable.** F1/E07 maps `dVth = -(d psi / dP) dP / alpha_g` with `psi` the area-mean potential of the channel cross-section (metric M1 of `coupling.py`, `kvth_mapping.py`). The pilot uses the exp-weighted `psi_eff = Ut ln(mean exp(psi/Ut))` on the plane z = L_g/2. A sheet charge beside one wall face makes `psi` non-uniform over the 16 x 5 nm section, and the two metrics then differ.
2. **Mobile charge.** F1 has no carriers (silicon is a dielectric); the pilot has Boltzmann carriers and body doping, so the response is nonlinear and screened.
3. **Cross-section.** F1 includes the tier-2 channel, the 10 nm tier isolation, 10 nm SiO2 padding and 3 nm metal; the pilot geometry has a single tier and void (zero-flux) surroundings.
4. **Finite length.** The pilot is 16 nm long with grounded source/drain; F1 is an infinite strip.
5. **Mesh.** The pilot W2 difference was 14.7 mV at +1 uC/cm^2 and the GCI order was 0.59.

## D1: like-for-like extruded test (most important)

Same Kuhn/DEVSIM machinery, but z-invariant: the cross-section extruded over a short z length with zero-flux z faces and no source/drain. Observables computed on the same solves: (a) area-mean `psi` over the n-tier channel (the F1/E07 definition), (b) the pilot exp-weighted `psi_eff`. `dVth` by the pilot secant root finder (restore the baseline observable; 1e-6 V residual, 15 iterations), at the pilot levels dP = -1, -0.5, +0.5, +1 uC/cm^2 (and +-2).

Configurations (each isolates one candidate cause):

| id | cross-section | silicon | purpose |
|---|---|---|---|
| L-F1 | full F1 V1 section (both tiers, isolation, padding, 3 nm metal as Dirichlet) | dielectric, no charge | reproduce the F1 numbers (`K_psi`, `alpha_g`, `dVth`) in 3D machinery; tests machinery and the 3D extruded-versus-2D equivalence |
| L-pilot | pilot section (single tier, void surroundings) | dielectric, no charge | cross-section effect (cause 3), same observable |
| B-pilot | pilot section | Boltzmann, uniform p body, frozen QF | mobile-charge and observable effect (causes 1, 2) |

F1 reference computed here directly from `vtrim` (`extract_coupling`, mesh levels 4, 8, 16), not copied from the pilot config.

Reading: if L-F1 area-mean reproduces the F1 `K`, `alpha_g` and `dVth` (agreement criterion fixed here at 2 % relative for `K_psi` and `alpha_g`; F1's own mesh dependence reported alongside), the pipeline is consistent and the pilot gap comes from definitions, charge or geometry; the later rows apportion it. If L-F1 does not reproduce F1, the K-map extraction or the 3D machinery is suspect, and I compare against `experiments/_electrostatics` and the F1 solver directly (grid-level checks) before reading anything into the pilot gap. Differences between L-F1 and L-pilot are the cross-section effect; between L-pilot and B-pilot, the carrier effect on the same observable; between the two observables in B-pilot, the definition effect.

## D2: observable split in the actual pilot geometry

The pilot geometry (finite z, grounded S/D, h = 1.0 nm, plane z = L_g/2) with both observables at the pilot levels. The difference between D2 and the extruded B-pilot is the finite-length effect; the difference between observables within D2 is the definition effect in the real geometry.

## D3: mesh convergence with tensor grading

Graded tensor mesh (still Delaunay Kuhn), size function `h(d) = min(h_max, h_min + 0.4 d)` of the distance d to the nearest silicon/oxide/wall interface plane, h_max = 2.0 nm, h_min = 0.9, 0.6, 0.4 nm and finer while the node count stays within the memory limit (about 8 GB peak, measured per level as peak RSS; 64k nodes was 1.8 GB in the pilot). Report the +1 uC/cm^2 `dVth` for both observables versus h_min with a Roache GCI (r = 1.5 on h_min; indicative because h_max is fixed). Question: does the exp-weighted `dVth` converge (and does the 14.7 mV W2 difference shrink), or does it keep drifting, which would indicate a corner or interface sensitivity of the observable? Reading: shrinking successive differences with observed order near 1 or 2 would mean the pilot result was under-resolved and the converged value is the one to compare; no shrinkage means the observable is mesh-sensitive and is not a defensible gate quantity as defined.

## D4: which observable the 2D validation used

Documentation check, no new solve: state from `G3_SINGLE_FILM.md` and `ROUTE_P.md` which observable the 2D G3 validation (M1 against transport) used and how non-uniform the cross-section was there. This fixes which observable is justified for a constant-current `Vth` and whether the 2D validation discriminates between them.

## Outcomes that would change the reading

- L-F1 matches F1 and L-pilot also matches: cross-section is not the cause.
- B-pilot area-mean matches F1 but exp-weighted does not: the gap is the observable (definition), and the open question is which one matches transport in a wall geometry (only Tier T can tell).
- B-pilot area-mean also departs from F1: mobile-charge screening or nonlinearity, not just the definition.
- D2 differs from B-pilot: finite-length effect.
- D3 not converging: the 3D numbers are not yet usable either way.

Every result is labelled F0 numerics, frozen-QF proxy, not transport; none supports a transport, I-V, SS or DIBL claim.

## Amendment 2026-12-09 (before any diagnostic run): D1a ingredient ladder

Added on the coordinator's instruction after the independent review of PR #68 found the F1 reference and the 3D pilot differ in several ingredients at once; mismatch (2) (channel physics) is likely the largest. This amendment adds to the plan above and replaces nothing; D1 configurations L-F1, L-pilot and B-pilot, D2, D3 and D4 stay as written (D1's B-pilot is now step 5 of the ladder).

**D1a.** Start from the 3D extruded infinite strip with silicon as a pure dielectric: no carriers, no doping, no work-function offsets, all terminals at 0 V, the F1 observable (area-mean phi over channel_n), on the full F1 V1 cross-section (both tiers, isolation, padding). If the pipeline is consistent this reproduces the E07 K-map (`K_psi`, `alpha_g`, `dVth = -K_psi dP / alpha_g`). Then switch on one ingredient at a time, recording `dVth` at dP = -1, -0.5, +0.5, +1 uC/cm^2 (and +-2) after each step with the pilot secant procedure, so the 4 to 11 times gap is attributed step by step:

| step | ingredient added | observable | geometry |
|---|---|---|---|
| 0 | none (dielectric Si, 0 V terminals) | area-mean | F1 section, extruded |
| 1 | work-function offsets (gate 0.01 V, trim 0.46 V as in the pilot config) | area-mean | same |
| 2 | body doping as fixed charge (uniform p, 1e21 m^-3, no carriers) | area-mean | same |
| 3 | Boltzmann carriers with frozen quasi-Fermi levels | area-mean | same |
| 4 | observable changed to the exp-weighted `psi_eff` (same solves as step 3) | exp-weighted | same |
| 5 | cross-section changed to the pilot section (one tier, void surroundings) | both | pilot section, extruded |
| 6 | finite z with n+ source/drain grounded (the pilot geometry) | both | pilot, h = 1.0 |

Expected before running (stated so the outcome can be wrong): steps 1 and 2 leave `dVth` unchanged, because a dielectric with fixed charge and a uniform bias offset is linear, so only the response to dP and Vg matters; the change should appear at step 3 (screening, nonlinearity) and step 4 (definition). Reading: the step at which `dVth` moves toward the pilot value, and by how much, is that ingredient's contribution; the ladder is order dependent (ingredients interact), so the table is an attribution along one path and not a unique decomposition. Step 0 failing to reproduce the F1 numbers (criterion fixed here: `K_psi` and `alpha_g` within 2 % of the F1 level-16 values) would put the extraction or the 3D machinery in question before any later step is read.

## Results (run 2026-12-09 on the plan and amendment above)

**Post-hoc exploratory diagnostic; does not change the pre-registered verdict.** F0 numerics, frozen-QF proxy, not transport; fixture parameters. Reports: `docs/software/wall3d_diag_d1.json`, `_d2.json`, `_d3_h<hmin>.json` (seven levels) and the collected `wall3d_diag_summary.json` (made by `wall3d_diag_summary.py`). All carry provenance (git commit of the runner, config sha256, run environment), with two limits. (a) The recorded runner commit 421222b is not byte-identical to the code that ran: a later edit moved the `resource` import inside a function (no behaviour change intended). (b) The reports carry no run timestamps, so "plan committed before the run" is inferred from commit order, not recorded: plan 5a9ccae (12-08 01:54), amendment 3977a79 (12-09 17:30:29), runner 421222b (17:31:59), results (17:43:03). The dirty flag could not be measured from WSL, so reports record `git_dirty: null` with `git_dirty_status: "not_measurable_from_WSL"` (an earlier version of the reports wrote `false`, which was not a measurement; corrected without changing any number). The summary JSON carries a `provenance` block with the same statements. Code: `wall3d_diag.py`. The new runner reproduces the pilot at the pilot mesh: D2 gives exactly the pilot numbers (dVth(+1) = -77.60 mV, dVth(-1) = +31.06 mV exp-weighted), which checks the new code path against the committed pilot reports.

### D1a / D1 / D2: ingredient ladder (dVth in mV; E07 K-map: -7.37 at +1, -3.69 at +0.5, +3.69 at -0.5, +7.37 at -1)

| step | ingredient added | observable | -1 | -0.5 | +0.5 | +1 uC/cm^2 |
|---|---|---|---|---|---|---|
| 0 | dielectric Si, 0 V terminals, F1 section extruded, h = 1.0 | area-mean | +7.62 | +3.81 | -3.81 | -7.62 |
| 0 | same, h = 0.5 | area-mean | +7.45 | +3.72 | -3.72 | -7.45 |
| 1 | + work-function offsets (gate 0.01 V, trim 0.46 V) | area-mean | +7.62 | +3.81 | -3.81 | -7.62 |
| 2 | + fixed body doping | area-mean | +7.62 | +3.81 | -3.81 | -7.62 |
| 3 | + Boltzmann carriers (frozen QF) | area-mean | +7.62 | +3.81 | -3.81 | -7.62 |
| 4 | observable changed to exp-weighted psi_eff | exp-weighted | +14.68 | +8.90 | -13.42 | -32.14 |
| 5 | pilot section (one tier, void surroundings), extruded | area-mean | +10.65 | +5.33 | -5.33 | -10.65 |
| 5 | same | exp-weighted | +25.90 | +17.21 | -30.16 | -71.31 |
| 6 | finite z with grounded S/D (the pilot geometry), h = 1.0 | area-mean | +10.51 | +5.26 | -5.25 | -10.50 |
| 6 | same | exp-weighted | +31.06 | +20.38 | -33.67 | -77.60 |

D1a's own 2 % criterion (`K_psi` within 2 % of F1 level 16) was missed at h = 1.0 (+3.3 %) and met only at h = 0.5 (+1.0 %); and F1 itself is not converged in this quantity (`K_psi` 0.7355, 0.7263, 0.7214 at levels 4, 8, 16), so the reference is a moving target at the percent level.

(steps 0 to 5 at h = 1.0 nm uniform unless stated; the step-5 pilot-section exp-weighted value is -58.0 mV at +1 for h = 0.667, so these ladder values are not mesh converged for the exp-weighted observable; D3 below).

- **D1a: the pipeline is consistent.** With silicon as a dielectric and the F1 observable the 3D extruded model reproduces the E07 map. `K_psi` = 0.7453 (h = 1.0) and 0.7289 (h = 0.5) V m^2/C against the F1 level-16 value 0.7214 (+3.3 % and +1.0 %; the 2 % criterion of the amendment is met at h = 0.5, not at h = 1.0; F1's own value moves from 0.7355 to 0.7214 between its levels 4 and 16, the same direction); `alpha_g` = 0.97821 and 0.97858 against 0.97875 (-0.06 %, -0.02 %). `dVth(+1)` = -7.45 mV at h = 0.5 against -7.37 mV (within the 1 mV floor, the `max(1 mV, 5 %)` G3 rule defined in `tcad/devsim/WALL3D_PILOT.md`, pre-registration section). The K-map extraction and the 3D machinery are therefore not the cause.
- **Steps 1 to 3 changed nothing** in the area-mean `dVth` (differences below 1e-6 mV). This contradicts the expectation stated before the run only in the sense that I expected the effect to appear at step 3: the body (1e21 m^-3 acceptors, n_i = 1e16 m^-3, 5 nm thick) is fully depleted, mobile carriers are negligible, and the Boltzmann device is a dielectric with fixed charge, which is linear. So mobile-charge screening is not part of the gap in this Tier P configuration.
- **Step 4, the observable, is the largest single ingredient** in the ladder: -7.62 to -32.14 mV at +1 (4.2 times), and strongly asymmetric (+14.7 at -1). The exp-weighted metric also moves with the work-function offsets: on the dielectric device with 0 V terminals it gives -11.80 mV at +1 (spread of psi over the section 2.1 Ut), and with the offsets -32.14 mV (spread 4.9 Ut). The 0.46 V trim bias (work function 4.15 V) is what makes the potential non-uniform across the section, which is where the exp-weighted observable departs from the area mean. This is an interaction, not a separable contribution.
- **Step 5, the cross-section,** adds +3.0 mV to the area-mean value (-7.62 to -10.65: the tier-2 channel, tier isolation and SiO2 fill of F1 reduce the response by about 28 %) and moves the exp-weighted value from -32.1 to -71.3 mV.
- **Step 6, finite z,** is small: area-mean -10.65 to -10.50, exp-weighted -71.3 to -77.6 (finite length with grounded S/D adds 9 %). Side run: a dielectric device on the pilot section with the area-mean observable gives -10.65 mV, identical to the Boltzmann device, so the cross-section effect is not a carrier effect.

### D3: mesh convergence on a graded mesh (+1 uC/cm^2, pilot geometry, h_max = 2.0 nm, growth 0.4)

| h_min (nm) | nodes | peak RSS (GB, so far in that process) | area-mean dVth (mV) | exp-weighted dVth (mV) |
|---|---|---|---|---|
| 0.9 | 2458 | 0.10 | -13.33 | -119.60 |
| 0.6 | 4091 | 0.13 | -12.54 | -106.53 |
| 0.4 | 6264 | 0.19 | -9.97 | -60.94 |
| 0.2667 | 9304 | 0.25 | -10.39 | -70.10 |
| 0.1778 | 14219 | 0.38 | -9.79 | -54.92 |
| 0.1185 | 21426 | 0.59 | -9.54 | -49.98 |
| 0.0790 | 30967 | 0.90 | -9.43 | -48.13 |

The memory cap was never approached (0.9 GB at h_min = 0.079 nm, 31k nodes; the graded mesh is far smaller than the uniform pilot mesh at comparable wall resolution). The three coarsest levels are under-resolved in the bulk (h_max = 2 nm) and not in the asymptotic range; from h_min = 0.2667 on the sequence is monotone and shrinking. Roache GCI (r = 1.5 on h_min, indicative because h_max is fixed):

- exp-weighted, levels 0.1778, 0.1185, 0.079: observed order 2.41, Richardson value -47.0 mV, GCI of the fine level 1.4 mV (the earlier triple 0.2667, 0.1778, 0.1185: order 2.77, -47.6 mV, GCI 3.0 mV); successive differences 15.2, 4.9, 1.85 mV.
- area-mean, same levels: order 2.09, Richardson -9.35 mV, GCI 0.10 mV; differences 0.60, 0.25, 0.11 mV.

So the pilot W2 difference **does shrink under graded refinement**: the last difference is 1.85 mV against the pilot's 14.7 mV, and it is still falling (about 0.7 mV expected for the next level, not run). The sequence is non-monotone overall (-119.6, -106.5, -60.9, -70.1, -54.9, -50.0, -48.1 mV): it is monotone only from h_min = 0.2667 on, and the asymptotic range is established on only 3 to 4 points. The Richardson values are the **extrapolated h_min to 0 limit at fixed h_max = 2 nm, g = 0.4** (exp-weighted about -47 mV, GCI about 1.4 mV; area-mean -9.35 mV). The GCI excludes h_max and grading error, and the grid is not geometrically similar (the ratio r = 1.5 holds only near the walls), so the GCI is indicative, not a bound on the discretization error of the continuum problem. Against the E07 value -7.37 mV the extrapolated ratios are 6.4 (exp-weighted) and 1.27 (area-mean). The pilot working-mesh value (-77.6 mV, uniform h = 1.0) is 1.65 times the extrapolated exp-weighted value; that comparison mixes a uniform-mesh value with a graded-mesh extrapolation and is indicative only. Only +1 uC/cm^2 was run in D3.

### D4: which observable the 2D validation used

`G3_SINGLE_FILM.md` and `docs/software/ROUTE_P.md` (with `docs/software/route_p_report.json`): the 2D G3 validation (M1 against transport constant-current Vth) used the flux-weighted `psi_eff` on the mid-gate column, with `area_mean` as an informational column; in the z-y film device the column spread was 0.003 Ut and the two metrics agreed to 1e-6 (`docs/software/ROUTE_P.md` line 72 and `docs/software/route_p_report.json`, alpha_g = 0.99494, K_psi = 11.238 V m^2/C for both). So that validation does not discriminate between the observables: where psi is uniform they are the same number. In the wall cross-section the spread at +1 uC/cm^2 is 2 to 9 Ut (2.1 Ut dielectric F1 section without offsets, 4.9 with offsets, 6.9 pilot section, 8.1 pilot geometry at h = 1.0), and the metrics differ by a factor of about 4 to 7. The argument for the exp-weighted metric (constant-current Vth in weak inversion selects a flux-weighted barrier) is physical, and G3 supports it only in the uniform limit. `docs/software/ROUTE_P.md` (line 19) also flags `area_mean` as invalid when the column spread exceeds 2 Ut, and the wall sections here have 2.1 to 8.1 Ut, so the area-mean reference is outside its own stated validity domain in the wall geometry. That is a prior constraint from the 2D work; it does not make the exp-weighted metric correct. It supports calling the question unsettled and weakens reading area-mean as the reference. Which observable gives the transport `dVth` in a wall geometry is therefore not settled by any existing result; only a Tier T (drift-diffusion) comparison in the wall geometry can settle it.

### Reading of the 4 to 11 times gap (diagnostic, not a verdict)

1. The reference and the 3D machinery agree: D1a reproduces the E07 `K_psi`, `alpha_g` and `dVth` (1.0 % at h = 0.5). The E07 K-map is not wrong as an area-mean dielectric calculation.
2. Mobile charge is not the cause (steps 1 to 3 add nothing; the body is fully depleted).
3. The largest single ingredient in the ladder is the observable (this presupposes area-mean as the reference, which D4 shows is outside its validity domain for these sections, so it is the size of the difference between the metrics, not proof that one is wrong): with the pilot's exp-weighted `psi_eff`, a sheet of bound charge beside one wall face and a 0.46 V trim bias make psi vary by several Ut over the 16 x 5 nm section, and the exp-weighted metric follows the highest-psi region (ladder step 4, 4.2 times at the F1 section; 2 to 9 Ut spread).
4. The second cause is the cross-section: the pilot's single-tier geometry without SiO2 fill and tier 2 responds about 40 % more in area-mean (-10.65 against -7.62 mV) and 2.2 times as much in the exp-weighted metric (-71.3 against -32.1 mV).
5. Finite length is minor (about 9 % in the exp-weighted value).
6. Mesh: the pilot's uniform-mesh -77.6 mV (exp-weighted, h = 1.0) sits well above the graded-mesh extrapolated h_min to 0 limit (about -47 mV at fixed h_max = 2 nm, g = 0.4; area-mean -9.35 mV). The implied "about 40 % discretization error" mixes a uniform-mesh value with a graded-mesh extrapolation and is indicative only; the GCI excludes h_max and grading error and the grid is not geometrically similar. The pilot's W2 failure was a real mesh problem and the difference shrinks under graded refinement.
7. What remains at the extrapolated limit: 6.4 times (exp-weighted) or 1.27 times (area-mean) the E07 value. The first is the observable question (D4: unresolved without Tier T), the second is the cross-section difference between F1 and the pilot geometry.

Limits: the ladder is one path through interacting ingredients; steps 4 to 6 are at the uniform h = 1.0 mesh (not converged for the exp-weighted metric); D3 is a single level (+1) and a single geometry; none of this is a transport result; and a converged exp-weighted number is not a validated `dVth` (Vd = 0 in Tier P).

## Deviation log

- **2026-12-09, runs.** The plan (5a9ccae) and the amendment (3977a79) were committed before any diagnostic run. The runner was committed before the runs (commit 421222b; the D1 and D2 reports record it, the D3 reports record the same commit); a later edit moved the `resource` import inside a function so the module imports on Windows (no behaviour change in the runs). No run was in flight at the usage-limit stop (the plan had been committed, the code was not yet written); nothing was rerun for that reason.
- **2026-12-09, D3 levels.** The plan named h_min = 0.9, 0.6, 0.4 "and finer while memory allows". The first three levels showed a non-monotone sequence because the graded mesh was under-resolved in the bulk; I then ran h_min = 0.2667, 0.1778, 0.1185, 0.079 (ratio 1.5), chosen after seeing the first three, and report all seven. The h_max (2.0 nm) and growth (0.4) were not changed. This addition is post-hoc like the rest of this document.
- **2026-12-09, expectation.** The amendment predicted the change to appear at step 3 (screening); it did not (steps 1 to 3 unchanged). Recorded as found.
- **2026-12-09, provenance caveat.** The reports record the runner commit through the launcher (git cannot read a Windows worktree from WSL). The dirty flag is not measurable there; the first version of the reports wrote `git_dirty: false` by default, which was not a measurement. Corrected in review to `git_dirty: null`, `git_dirty_status: "not_measurable_from_WSL"` (no other field changed). The recorded commit 421222b is not byte-identical to the code that ran: the `wall3d_diag.py` that ran for D1 (and possibly D2, which started after the edit) differs only by the later lazy `resource` import. The reports have no run timestamps; plan-before-run rests on commit order (plan 5a9ccae 12-08 01:54, amendment 3977a79 12-09 17:30:29, runner 421222b 17:31:59, results 17:43:03).
