# G3 single-film mapping (ADR 0006 gate G3, route P follow-up)

Status: **PRE-REGISTRATION.** No G3 run existed when this section was committed. Results are appended below "Results" in a later commit. Tier 2 (science claim, lead approval needed).

Fidelity: F1-informed F0 (classical 2D z-y drift-diffusion, fixed-polarization film), fixture parameters (`is_fixture: true`, `classification: assumed`). Not experimental validation.

## Problem

Route P (`docs/software/ROUTE_P.md`) found that the small-signal map `dVth = -K_psi dP / alpha_g` fails for a single film: transport -59.29 mV against mapped -52.62 mV at +1 uC/cm^2 (6.7 mV residual, 2.6 mV limit). The single-film response is nonlinear in dP and K is taken by moving the film in small steps while alpha_g moves both gates together. The trim geometry is single-sided or wall-type, so this blocks G3.

M1 replaced the failed K-map after route P's A11 failure, i.e. it is a post-failure method change, pre-registered (ddc8f5c) before its own run.

Freeze scope: the config and the criteria were frozen at ddc8f5c. `g3_single_film.py` first appears in 9cf2419, so the code was not frozen at ddc8f5c and the `tol_ok` residual fix made before the study is unauditable from the commit history.

## Candidates and choice (written before any run)

- (i) Large-signal electrostatic map (M1): solve the same DEVSIM device at the read condition with the drawn dP and find the gate bias that restores the baseline flux-weighted `psi_eff`. No linearisation in dP or Vg, no K, no alpha_g, no fit.
- (ii) One-sided quadratic (M2): `K1`, `K2` from `psi_eff` at small and +-0.5 uC/cm^2 steps, divided by alpha_g. Needs an assumed truncation of the series.

M1 is gated; M2, M3 (`-[psi_eff(Vg_read; dP) - psi_eff(Vg_read; 0)]/alpha_g`) and M0 (old K-map) are informational columns only and are never substituted if M1 fails. Reason for M1: it is nonlinear in both dP and the gate shift, which is the failure mode seen, and it has no free coefficient. Justification for the criterion: at fixed small Vd in weak inversion the constant-current Vth selects a fixed flux-weighted barrier `psi_eff`, so Vth is the gate bias restoring that barrier.

Partially independent: M1 uses the geometry, dP and the baseline (dP = 0) Vth only. The transport dVth(dP != 0), the current integration and the constant-current interpolation are not used; transport dVth is computed separately and compared. It tests that the constant-current Vth criterion is equivalent to constant psi_eff with the nonlinearity handled; it does not test F1, K or alpha_g. Limitation: M1 shares the DEVSIM solver and device with transport, so it tests the Vth criterion and the nonlinearity, not an independent solver (the transverse F1 solver is not exercised here).

## Frozen config

`tcad/devsim/g3_single_film_config.json` (sha256 of canonical JSON via `mosfet_zy_extract.config_hash` is in the pre-registration commit message). Stack, read condition (Vd = 50 mV, floating body, 300 K), constant-current extraction (two-stage window, X1a gap rules), alpha_g definition and K step are inherited unchanged from `route_p_config.json` and `mosfet_zy_config.json`.

## Grid and cases

dP (uC/cm^2): core gated {-1, -0.5, +0.5, +1}; extended {-2, +2} (same tolerance, own verdict, not required for G3); identity 0. Cases: n top-only, n bottom-only, p top-only, p bottom-only; regression n both films at {-1, 0, +1}; mesh scale 1.5 and 0.6667 for n top-only at {0, +1} (exact 2/3 triggers a DEVSIM FPE, route P deviation 1).

## Extraction method

Transport: unchanged from route P (stage-1 locate, stage-2 27-point window, constant-current Vth, non-OK gives null). Map M1: secant on `psi_eff(Vg; dP) - psi_eff(Vg_read; 0)` from the starting points `Vg_read` and `Vg_read - 0.05 sign(dP)` (direction guess only), at most 15 iterations, converged when the residual is at most 1e-6 V; otherwise status `ROOT_NOT_CONVERGED` and `null` (never zero). `psi_eff` is the route P flux-weighted metric on the mid-gate column (s = +1 n, -1 p).

## Tolerance (route P A11 rule, not loosened)

`|dVth_transport - dVth_map| <= max(1 mV, 5 % |dVth_map|)`. Justification is the route P "Tolerance justification" section (1 mV equals the frozen Vth noise floor; 5 % is an a priori judgement from the frozen mosfet_zy record). No tolerance changes after results. If a reviewer believes the rule is wrong, that is argued separately and any such argument does not rescore this run.

## Acceptance spec

| ID | Check | Required for G3 |
|---|---|---|
| G3A1 | dP = 0 identity of the root finder | yes |
| G3A2 | n top-only and bottom-only agree at +-0.5, +-1 | yes |
| G3A3 | p top-only and bottom-only agree at +-0.5, +-1 | yes |
| G3A4 | same at +-2 (extended) | no, reported |
| G3A5 | n both films at +-1 still agree (regression) | yes |
| G3A6 | top/bottom mirror of map and of transport, 1 mV | yes |
| G3A7 | n/p mirror of the map, 1 mV | yes |
| G3A8 | signs match, transport and map | yes |
| G3A9 | mesh 1.5 and 0.6667 agree with their own transport at +1, map change <= 1 mV | yes |
| G3A10 | all points converge; a gap gives NOT_EVALUATED, counted as not passed | yes |

G3 single-film is MET iff every required check passes. Anything else is NOT MET and is reported as found.

Scope: gate-stack film on one side of the z-y cut, low Vds, clamped read, classical, fixture parameters. It does not validate lateral-wall films, floating or separately biased trim electrodes, operating Vds, switching, quantum effects or any device. A pass would not close the wall-type geometry, which lies outside the z-y cut (ADR 0006 3D pilot).

## Run

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell
uv run --locked --extra tcad --extra mesh python tcad/devsim/g3_single_film.py --json g3_report.json
```

## Results

Run on WSL2 Ubuntu 22.04, DEVSIM, 7 workers, 221 s wall. Report: `docs/software/g3_single_film_report.json`. Config sha256 `fc0bad99...1ef1` (pre-registration commit ddc8f5c). All points converged, every root find converged (|psi residual| <= 1e-6 V). No tolerance or criterion was changed after the run. Label: F1-informed F0, classical, fixture parameters.

Pre-run note (not a deviation): a unit-test run before the study caught a bug in my first `tol_ok` call (it compared the transport value, not the residual, to the A11 limit) and a status-handling bug (non-OK points gave FAIL instead of NOT_EVALUATED). Both were fixed in code before the study; the frozen criteria text was unchanged.

### n device, dVth in mV (top-only; bottom-only identical to the digit)

| dP (uC/cm^2) | transport | M1 (new) | M1 residual | M0 old K-map | M3 | M2 |
|---|---|---|---|---|---|---|
| -2.0 (ext.) | +81.604 | +81.543 | +0.061 | +105.240 | +81.807 | +78.748 |
| -1.0 | +45.980 | +45.951 | +0.029 | +52.620 | +46.067 | +45.997 |
| -0.5 | +24.592 | +24.579 | +0.013 | +26.310 | +24.622 | +24.654 |
| +0.5 | -28.053 | -28.036 | -0.017 | -26.310 | -27.933 | -27.966 |
| +1.0 | -59.294 | -59.280 | -0.014 | -52.620 | -58.502 | -59.243 |
| +2.0 (ext.) | -128.954 | -128.924 | -0.030 | -105.240 | -118.297 | -131.732 |

The p device equals the n device mirrored (dVth_p(dP) = -dVth_n(-dP)); this is a fixture symmetry, not independent evidence. Both films n at +-1: transport +-112.94, M1 within 0.006 mV. Mesh 1.5 and 0.6667 at +1.0: transport -59.332 / -59.275, M1 -59.319 / -59.261, map change 0.058 mV. This is a two-level sensitivity (0.058 mV), not a GCI.

### Checks against the frozen criteria

G3A1 to G3A10: all PASS, including the extended +-2 levels (G3A4). Largest M1 residual 0.061 mV against a limit of 1 mV (5 % of the map exceeds 1 mV only above 20 mV). The old M0 K-map fails the same rule at dP = -2, -1, -0.5, +0.5, +1 and +2 for all four single-film cases (it passes only at dP = 0 and for both films at +-1); M2 and M3 are informational (M3 degrades at +-2, M2 fails the 5 % rule at +-2).

**G3 single-film:** route P demonstrated in the z–y cut for top and bottom films. A DEVSIM large-signal constant-ψ_eff map (M1) matches transport within 0.061 mV (pre-registered, ddc8f5c). The F1 small-signal K/α_g map FAILS single-film (6.7 mV vs 2.6 mV), so the K→Vth mapping stays unvalidated. M1 shares the solver with transport, covers z–y gate-stack films only (walls need the 3D pilot), and is F1-informed F0 with fixture parameters.

### Limits of this evidence

M1 and transport share one DEVSIM device and solver, and constant-current Vth at fixed small Vd in weak inversion is essentially a constant-psi_eff criterion, so the agreement is expected and tests the nonlinearity and the Vth criterion, not an independent solver. M1 needs a nonlinear solve of the device per dP; it is not the closed-form K/alpha_g map and is not yet a surrogate-ready formula. It does not cover wall films (3D pilot), floating or separately biased trim, operating Vds, switching, quantum effects or any measured device.

## Downstream use (implemented in the M1 lookup PR)

- `tcad/devsim/m1_table.py` runs M1 on a 21-point grid (+-2 uC/cm^2, step 0.2) for n/p x top/bottom and on 11 points (+-1) for n both films, and writes `data/mappings/m1_dvth_table.json` (95 points, SI units, `content_sha256`, provenance: commit, three config sha256, DEVSIM version, mesh scale). Label: "F1-informed F0, DEVSIM-derived, unvalidated for walls"; `is_fixture: true`, `classification: assumed`.
- `vtrim.electrostatics.m1_table` reads it in pure Python: monotone PCHIP, exact at grid points, `out_of_range` (null, never extrapolated) outside the grid, `point_unavailable` next to a null point. The loader pins the table hash; a mismatch is a load status.
- Interpolation check, off-grid: PCHIP at dP = +-0.5 (not grid points) differs from the independent G3 solves by at most 0.3 uV.
- E07/E08 option `mapping=auto|k_map|m1_table`. `auto` uses M1 only for gate-stack variants. The configs describe V1, V2 and B2 as wall variants (outside the M1 scope), so `auto` keeps the K-map (label `unvalidated_mapping`) for all of them. `m1_table` forces the lookup onto the wall plant as a labelled what-if (`m1_table_applied_to_wall_unvalidated`), refuses to run if the table does not load, and clamps the trim polarization to the table grid.
- The table inherits every limit of M1 above (shared solver, z-y gate-stack only, fixture parameters). Regenerating it requires updating the pin `M1_TABLE_SHA256`.
- Scale caveat for E07/E08: under `m1_table` the polarization is clamped from the requested 0.14 C/m^2 to the table grid (0.02 C/m^2; recorded in `mapping_choice.plant`). The trim range is R = min(R_plus, R_minus) with R_plus = 81.5 mV and R_minus = 128.9 mV at +-2 uC/cm^2 (M1 is asymmetric). A gate-stack film has much more leverage than a sidewall, so on a wall the M1 R is about 5.5 times the K-map wall reach at the same P: `m1_table` on a wall is a magnitude what-if, not a correction, and millivolt metrics are not comparable across mappings. E07/E08 therefore also report offset/R and tolerance/R. No variant geometry is covered by M1 (all trim variants are walls); wall validation depends on the 3D wall pilot (PR #62).
