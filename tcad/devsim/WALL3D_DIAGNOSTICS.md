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
