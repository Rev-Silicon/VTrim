# Preliminary run plan (PRE-REGISTRATION)

> **Purpose: preliminary. Not final, not production.** Authorized by the project lead on 2026-12-07 for small runs of experiments already built. The production campaign is NOT authorized ([PRODUCTION_READINESS.md](../PRODUCTION_READINESS.md), PR #54). Every artifact is a fixture or an assumed-input scenario. Simulation is not experimental validation. This file is committed and pushed before any plan run.

**Base commit:** `10b1227` (origin/main). Branch `results/preliminary-2026-12`.
**Contract note:** the RunManifest has no run-purpose field (pending contract change). Purpose is recorded in `PRELIMINARY_RUN_LOG.md`, not in the manifest. No contract file is edited.

## Which experiments are runnable

`src/vtrim/experiments/registry.py` gives a pipeline target to **E06** and **E07** only. E01 and E03 have no `vtrim run` target (E01 is a fixture script; the K matrix and mapping are built inside each E07 sample, see below). (Plan-time statement, 2026-12-08; superseded: by 2026-12-10 E01 to E10 all have run targets on main, #57, #59, #61, #65, #71, #77, and `--set`/`--sweep` exist, #59. The preliminary runs themselves used only E06 and E07.) At plan time E02, E04, E05, E09, E10 were unbuilt and E08 was not merged. None of these is run. At plan time no sweep over `configs/` values was possible through `vtrim run`: targets took no sweep inputs and their parameters were module constants (assumed, H-10 proposal inputs). The only knobs are seed and sample count, so the "sweep" is a seed-and-sample replication, not a parameter sensitivity sweep. A parameter sensitivity sweep is deferred and listed as a gap in the results.

## Pre-run smoke (disclosed)

Two smoke runs were done only to size the plan: E07 `--seed 1 --samples 6` (9 s wall, Windows, 6 workers) and E06 `--seed 1` (9 s wall, WSL). They are not used for any result.

## Plan

| Run group | Command (executor: `--executor process --max-workers 6` for E07) | Seeds | Samples | Est. wall |
|---|---|---|---|---|
| E07-A | `vtrim ... run E07 --seed S --samples 200` | 42, 1, 2, 3, 4 | 200 each (1000 total) | under 30 min |
| E06-A | `vtrim --ngspice <ngspice 45.2> run E06 --seed S` (WSL, serial, 1 core) | 42, 1 | 1 each | under 1 min |

Total estimated wall time is well under 2 hours. If E07 per-sample time is larger than estimated, sample count falls to 100 per seed and the change is logged as a deviation.

## What each run can and cannot show

**E07 (calibration closed loop).** Fidelity: F1-informed F0, `is_fixture: true`, `mapping_status: unvalidated_mapping`; synthetic hysteron trim plant, F0 linear surrogate offset readout (no ngspice), parameters assumed (H-10 proposal inputs). Reported per seed and pooled: convergence count (Wilson 95% interval), nonconverged and crashed counts with stop reasons, pulses, exposure, median and p95 of |final offset| (independent verify read) unconditional and conditional on convergence, and the oracle residual (post-hoc oracle only). Seeds are replications of the same scenario: they show run-to-run spread of the controller on this plant. It **can** show whether the CF-ISPP loop converges on this synthetic plant within its pulse budget and how often it fails. It **cannot** show a device offset, any improvement over a baseline (there is no baseline in E07), the effect of any parameter, or anything about real HZO, because the K to dVth mapping is unvalidated (route P fails for a single film, #52) and the plant is synthetic. Re-run after the Dec 27 route-P check.

**E06 (sense amplifier).** Fidelity: F0, `is_fixture: true`; synthetic level-1 cards, assumed StrongARM topology (pending H-08), assumed sizing, load and capacitance (A-059). The target is deterministic and takes no random inputs, so seeds 42 and 1 are a determinism check, not a statistical sample. It **can** show that the offset search recovers an injected known threshold offset (cases MN1/MN2 at +10 and +20 mV) and the reference decision split. It **cannot** show any real sense-amplifier offset, sizing, or performance.

## Deviations

Any change to this plan after this commit (sample counts, seeds, analysis) is recorded as a deviation in `PRELIMINARY_RESULTS.md`. Statistics are fixed in advance: Wilson intervals for rates, medians and p95 for |offset|, no tuning after seeing results. Failed, timed-out and nonconverged samples are kept in every denominator.

Exploratory hypotheses (6.1% trim leverage, 7.3% gate-control loss, 10 to 50 mV target) are not used.
