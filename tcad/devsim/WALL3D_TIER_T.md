# 3D wall Tier T: which observable matches transport dVth (pre-registration)

Status: **pre-registration written 2026-12-09, before any Tier T bias sweep or level run.** Tier 2 (science plan and criteria; lead approval needed). Fidelity of the run: Tier T, 3D drift-diffusion with constant mobility, `F1-informed F0, classical, fixture`; not experimental validation. Every value is a fixture or an `assumed` input (`is_fixture: true`).

## Question

The Tier P pilot (`WALL3D_PILOT.md`, V1 NOT MET) and its diagnostics (`WALL3D_DIAGNOSTICS.md`, D1 to D4) found that in the wall geometry the frozen-QF `dVth` depends strongly on the observable: the exp-weighted `psi_eff` (A) gives about -48 mV at +1 uC/cm^2 on the finest graded mesh, the area-mean (B) about -9.4 mV, and the E07 K-map -7.4 mV. The 2D G3 validation could not discriminate (column spread 0.003 Ut). **Which of A and B predicts the constant-current Vth shift of a 3D drift-diffusion device in the wall geometry?**

Prior constraint on B: `docs/software/ROUTE_P.md` (about line 19) already flags `area_mean` as invalid when the column spread exceeds 2 Ut, and the wall sections have 2 to 8 Ut (about 7.2 Ut at +1 uC/cm^2 on the primary mesh). This is recorded as a prior argument against B; it does not change the rule below, and both A and B are tested against transport.

## Frozen config

`tcad/devsim/wall3d_tier_t_config.json`, **sha256 `5e3d5b20792ee8a0a4913fa13f02e25a6ba84e381041ce20eabbca817c6bba39`** (LF line endings; pre-registration commit `96095e12bc3e080a5d92800c71ea51c82c7f7220`, 2026-12-09 18:54:34 -06:00). It fixes everything that decides the answer:

- **Device.** The V1 pilot geometry unchanged (one tier, finite z, n+ source/drain, gate on three sides, 2 nm separation, 10 nm HZO, trim at 0.46 V), inherited by hash from the frozen pilot config (`46528c62...`). Meshes (Kuhn tensor-product graded, h_max = 2.0 nm, growth 0.4): **M1** h_min = 0.079 nm (30967 nodes, the finest D3 level, primary); **M0** h_min = 0.1185 nm (21426 nodes, T1 partner, ratio 1.5); and an informational h_max study at h_min = 0.2667 nm with h_max = 2.0 (**H2**, 9304 nodes) and 1.0 nm (**H1**, 18795 nodes). The finest level is limited by run time (minutes per DD bias point), not by the 8 GB cap (Tier P peaks at 0.9 GB on M1).
- **Physics.** Poisson, electron and hole continuity, Boltzmann statistics, Scharfetter-Gummel fluxes (DEVSIM `simple_physics`), constant mobility mu_n = 0.05 and mu_p = 0.02 m^2/Vs (assumed, the 2D fixture values), no generation or recombination, floating body, ohmic source/drain at equilibrium, Vs = 0, **Vd = 50 mV**. Same Newton conventions as the frozen 2D record (`mosfet_zy`).
- **Vth definition (primary).** The gate voltage at which Id (drain contact electron + hole current) equals `Iref = Id(Vg = 0, Vd = 50 mV, dP = 0)` of the same mesh, found by a secant on ln Id (tolerance |ln(Id/Iref)| <= 0.002, about 0.15 mV; 12 iterations; otherwise a status, never zero). Setting Iref at the Tier P read point (Vg_read = 0 V) makes the comparison at the same operating point as the predictions. Iref is reported as an absolute current and as Id/W with W_eff = 37 nm (gated perimeter 5 + 16 + 16 nm); at pre-registration the only number seen was the coarse-mesh probe Id(Vg = 0) = 3.8e-13 A (dP = 0). **Sensitivity (not a criterion):** the same at 10 x Iref, M1 only, reported against the same predictions.
- **Levels.** dP = -1, -0.5, +0.5, +1 uC/cm^2; `dVth = Vth(dP) - Vth(0)`, route P bound face charge as in the pilot.
- **Predictions to test** (Tier P frozen-QF `dVth`, computed on exactly the mesh each Tier T run uses, from `wall3d_diag.DiagDevice`; no Richardson values; written into the config before the run):

| mesh | observable | -1 | -0.5 | +0.5 | +1 uC/cm^2 |
|---|---|---|---|---|---|
| M1 | A exp-weighted (mV) | +21.45 | +13.29 | -20.43 | -48.13 |
| M1 | B area-mean (mV) | +9.44 | +4.72 | -4.72 | -9.43 |
| M0 | A | +22.08 | +13.74 | -21.22 | -49.98 |
| M0 | B | +9.55 | +4.77 | -4.77 | -9.54 |
| H2 | A | +28.79 | +18.61 | -30.19 | -70.10 |
| H2 | B | +10.41 | +5.20 | -5.20 | -10.39 |
| H1 | A | +23.13 | +14.52 | -22.76 | -53.56 |
| H1 | B | +9.65 | +4.82 | -4.82 | -9.64 |

(full precision in the config; the H1 and H2 rows show that h_max = 2 nm contributes to the Tier P value, which is why the prediction is taken on the same mesh.)

## Rule (applied exactly)

An observable is **MET** if `|dVth_TierT - dVth_pred| <= max(1 mV, 5 % |dVth_pred|)` at all four levels, on M1, primary criterion; a non-converged DD or root counts as not passed. Also reported: for each observable the sum over the four levels of the absolute error and the maximum relative error; the smaller sum is "closer". Outcomes: A only MET, B only MET, both MET (not discriminating), neither MET (report which is closer; the wall map stays unvalidated). The verdicts are always computed; if T0 or T1 is NOT MET they are labelled not mesh-converged and not a clean verdict.

## Preconditions

- **T0** (M1, dP = 0): DD converges at Vg = -0.3 ... +0.3 V (step 0.1) at Vd = 50 mV, Id increases monotonically, minimum subthreshold slope >= 59.5 mV/dec (the 300 K Boltzmann limit is 59.6; the 60 mV/dec of the plan is read as this limit), and |Id + Is| <= 1e-3 |Id|. The pre-registration probe on a coarse mesh (h_min = 0.4 nm, 6264 nodes) was monotone with 68 to 73 mV/dec.
- **T1:** |dVth(+1; M1) - dVth(+1; M0)| <= 1 mV (primary criterion), otherwise NOT MET. The h_max study (H1 against H2 at +1) is informational.
- **T2 (informational):** psi_eff of the DD device at (Vg = 0, Vd = 0) against the Tier P baseline on M1, and at Vd = 50 mV; no verdict.

## Pre-registration probes (before freezing)

Mechanical feasibility only, all at dP = 0, none a result: the DD device converged and the T0 sweep passed on the coarse mesh (0.39 GB, 120 s for 7 bias points); a T0 sweep on M1 was started to time it (about 7 minutes per bias point with another job running, 2.5 GB) and was stopped without using its output. Tier P predictions were computed on M1, M0, H2 and H1 before freezing (they are the table above).

## Deviation log

(entries are added here with dates; none yet)
