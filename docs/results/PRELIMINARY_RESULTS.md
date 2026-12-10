# Preliminary results

> **Preliminary, not final, not production.** Every number below is **F0 / F1-informed, `is_fixture: true`**, from **assumed parameters** (H-10 proposal inputs), and E07 additionally carries **`unvalidated_mapping`** (K to dVth mapping unvalidated; route P fails for a single film, #52). Merged #52 (route P) found the small-signal K-map about 13% off at 1 µC/cm² for single-sided films (merged #56 has a DEVSIM large-signal fix for the z–y gate stack only; no wall coverage); the 103.2 mV trim range and 4.13 mV tolerance derive from that K, so every mV figure scales with this error. No number here is a device prediction, an experimental result or evidence for any project claim. Run ids, commands and manifest hashes: [PRELIMINARY_RUN_LOG.md](PRELIMINARY_RUN_LOG.md). Plan: [PRELIMINARY_PLAN.md](PRELIMINARY_PLAN.md). The exploratory hypotheses (6.1%, 7.3%, 10 to 50 mV) are not used.

## Scope

Status note (2026-12-10): E01 to E10 now all have `vtrim run` targets on main (E01/E03 and sweeps #59, E08 #57, E09 #61, E10 #65, E02 #71, E04/E05 #77), but the results below come from the E06 and E07 runs only; none are reported here for the others. The `--set`/`--sweep` inputs (#59) did not exist when these runs were made, so no parameter sensitivity sweep was done. What was run is seed replication of one assumed scenario. Parameter sensitivity remains undone. **No deviation from the plan** (sample counts and seeds as planned).

## E07 closed-loop calibration (F1-informed F0, fixture, unvalidated_mapping, assumed parameters)

Synthetic hysteron plant (400 relays), CF-ISPP controller, 60-pulse budget, F0 linear surrogate readout (no ngspice). Trim range 103.2 mV (from the unvalidated K and assumed P_max), stop tolerance 4.13 mV, mismatch sigma 30% of range, readout noise 0.5% of range (all assumed). Mapping GCI (fine grid) 0.96% (pre-#76 gate stack), under the 2% limit. These milli-volt values are properties of this synthetic scenario, not predictions. Merged #52 (route P) found the small-signal K-map about 13% off at 1 µC/cm² for single-sided films (merged #56 has a DEVSIM large-signal fix for the z–y gate stack only; no wall coverage); the 103.2 mV trim range and 4.13 mV tolerance derive from that K, so every mV figure scales with this error.

Per seed (200 samples each; failures stay in every denominator; |offset| is the independent verify read):

| seed | converged | failed (verify_failed / no_improvement) | median abs offset, all (mV) | p95 abs offset, all (mV) | max abs offset (mV) | median pulses |
|---|---|---|---|---|---|---|
| 42 | 187 (93.5%) | 13 (12 / 1) | 1.66 | 4.27 | 53.79 | 5 |
| 1 | 189 (94.5%) | 11 (11 / 0) | 1.76 | 4.13 | 6.09 | 5 |
| 2 | 190 (95.0%) | 10 (10 / 0) | 1.86 | 4.09 | 5.17 | 4.5 |
| 3 | 184 (92.0%) | 16 (16 / 0) | 1.66 | 4.29 | 5.57 | 5 |
| 4 | 193 (96.5%) | 7 (7 / 0) | 1.85 | 4.06 | 4.51 | 5 |

Pooled, 1000 samples (5 replications of the same scenario, pooled by me from the manifests; no crashes, no timeouts):

| statistic | all samples | converged only (n=943) |
|---|---|---|
| convergence rate | 94.3% (Wilson 95%: 92.7% to 95.6%) | n/a |
| mean abs offset (mV) | 1.95 | 1.74 |
| median abs offset (mV) | 1.75 | 1.66 |
| p95 abs offset (mV) | 4.16 | 3.74 |
| max abs offset (mV) | 53.79 | 4.12 |

Failures: 56 `verify_failed` (loop reported success but the independent verify read was above tolerance) and 1 `no_improvement` (seed 42 sample 144, final 53.8 mV, the single outlier). Failure counts per seed range 7 to 16 of 200 (convergence 92.0% to 96.5%); the pooled interval treats the 1000 samples as independent draws and is conditional on the assumed scenario. The oracle bound is exactly 0 for all 1000 samples: it is max(|mismatch| minus reach, 0), and mismatch sigma (about 31 mV) is far below reach (103 mV), so it carries no information in this scenario. There is no baseline arm in E07, so none of this shows an improvement over anything.

Conditioning: "converged only" statistics drop 57 failures and are optimistic; use the "all samples" column for any rate or offset statement.

## E06 sense amplifier (F0, fixture, synthetic level-1 cards, assumed topology and sizing, A-059)

Two runs (seeds 42 and 1) both passed with identical metrics: the target is deterministic and ignores the seed, so this is a determinism check, not a statistical sample. Offset search against an injected threshold offset on the assumed StrongARM:

| case (injected) | found offset (mV) | search uncertainty (mV) |
|---|---|---|
| symmetric | 0.098 | 0.098 |
| MN1 +10 mV | 10.06 | 0.098 |
| MN1 +20 mV | 20.02 | 0.098 |
| MN2 +10 mV | -10.06 | 0.098 |
| MN2 +20 mV | -20.02 | 0.098 |

Reference split at +10 mV input is 1.000 V (rail-to-rail, a decision check, not an offset). The symmetric case reads 0.098 mV, equal to the search resolution. This shows that the offset-search code recovers a known injected offset to about the search resolution on this synthetic circuit. It says nothing about a real sense amplifier.

## Runtime per sample and scaling to production

| experiment | measured wall per sample | notes |
|---|---|---|
| E07 | about 0.35 to 0.75 s wall at 6 worker processes (70 to 150 s per 200 samples; mean of four timed runs 0.51 s; seed 4 wall time was not captured, so the mean uses four timed runs), so roughly 2 to 4.5 core-seconds per sample | machine was shared; each sample rebuilds the mapping (mesh levels 4/8/16) |
| E06 | 26 to 27 s per run including start-up (deterministic, one run is the whole experiment) | needs ngspice (WSL only here) |

E07 scales to a production campaign: 10^4 samples would take about 1.5 hours on 6 workers at the measured rate (extrapolation, not measured). E06 does not scale in samples (deterministic). A production E07 would still be a fixture run until the mapping is validated, the plant is calibrated and H-10 inputs are reviewed; production is not authorized. Not covered: E01 to E05 and E08 to E10 (not runnable or not built).

## Limits of the evidence

All results rest on assumed inputs and a synthetic plant with an unvalidated mapping. Re-run E07 after the Dec 27 route-P check. Seed replications share one scenario, so spread across seeds is Monte Carlo spread only, not parameter uncertainty.
