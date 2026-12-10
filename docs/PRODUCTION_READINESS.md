# Production-readiness report (Phase 4)

> **Tier 2 (contains a go/no-go recommendation; needs lead approval).**
>
> **Status: items 3 to 14 refreshed 2026-12-10 against main at 322963b (PRs #59 to #77); the item-15 no-go and the Recommendation section below are unchanged from 2026-12-07. Production runs are not authorized.** No VTrim scientific result exists. Every artifact is a fixture or an assumed-input scenario, and simulation is not experimental validation. It restates what merged PRs and docs already say and adds no new result.

**Where the 15 items come from.** No explicit 15-item list exists in ROADMAP.md, SETUP.md, ADR 0004 or VALIDATION.md. The list below was supplied by the project orchestrator.

**Definitions.** *Ready*: built, tested, and evidence is cited. *Partial*: built or documented with a stated gap. *Not ready*: missing, failing, or blocked on a decision.

## Summary

| Status | Count | Items |
|---|---|---|
| Ready | 3 | 1, 2, 7 |
| Partial | 9 | 3, 4, 5, 6, 8, 10, 11, 12, 13 |
| Not ready | 3 | 9, 14, 15 |

## Items

| # | Item | Status | Evidence and gap |
|---|---|---|---|
| 1 | Toolchain and versions | ready | Python 3.12, `uv sync --locked`, reference platform ubuntu-26.04 with ngspice 45.2 ([SETUP.md](SETUP.md), ADR 0004 section 6). Check: `uv run --locked python scripts/check.py`. DEVSIM 2.12.0 and Gmsh 4.15.2 are optional extras, verified on WSL2 Ubuntu 22.04.5 (#44). |
| 2 | CI coverage | ready | Jobs: `check`, `ngspice`, `tcad`, plus the smoke workflow (`.github/workflows/`). CI runs only on GitHub-hosted ubuntu-26.04. The tcad job needs a glibc AVX-512 workaround (#48). No CI on Windows or macOS. |
| 3 | Numerical verification per solver | partial | F1 solver: verified on 1D-exact cases only ([CLAIMS_AND_EVIDENCE.md](CLAIMS_AND_EVIDENCE.md) C1). DEVSIM z–y MOSFET: 13/17 checks (#39), follow-ups 11/15 (#51); failed checks are reported, not closed. Route P: A11 single-film FAIL (6.7 mV residual vs 2.6 mV limit); all other route-P checks pass (ROUTE_P.md). ngspice cards are synthetic level-1. No cross-simulator agreement is established. Since 2026-12-07: the DEVSIM single-film large-signal map M1 matches transport within 0.061 mV in the z-y cut (pre-registered; shares the DEVSIM solver, gate-stack films only; #56, G3_SINGLE_FILM.md). The 3D Poisson benchmarks W0 and W0b pass on the Kuhn mesh (#62, #64); the 3D wall Tier P pilot for V1 is NOT MET (W2 mesh check fails; V1-A fails at all four core levels), B2 NOT MET, B1 MET (informational) (#68, WALL3D_PILOT.md section 5). The Tier T 3D drift-diffusion check is not merged and has no result. |
| 4 | Mesh convergence evidence | partial | K_psi converges on the V1 fixture at levels (4,8,16), GCI about 3e-3 (fixture only; ROADMAP). E07 used levels 4/8/16 with fine-grid GCI 0.96% against a 2% limit (#46). DEVSIM MOSFET mesh refinement used two levels, stability only (#39). Route P GCI passes but is not informative: level differences are solver noise (#52). After the two-layer gate stack (#76, A-064) the E01/E07 GCI at 4/8/16 is 0.31% for K_nn and 0.006% for alpha_g,n, against a 2% limit (VALIDATION.md; replaces the 0.96% figure). M1 table mesh check is two levels (0.058 mV), not a GCI. 3D pilot mesh check W2 fails (14.7 mV between h = 1.0 and 0.667 against a 1 mV limit; observed order 0.59, asymptotic range not reached, #68). |
| 5 | Parameter status | partial | 74 of 75 config values wired, counted from `configs/**` at 322963b (62 assumed, 10 derived, 2 literature; none measured or calibrated); 1 unresolved: the stand-alone HZO switching time constant, superseded by two joint kinetic scenario sets (#41, #49, #53, #63; H-10). The five extra assumed values are the SiO2 interlayer thickness added by A-064 (#76). `sheet_pitch` and the B2 work function are wired as assumed (#63). Mentor review pending. |
| 6 | Fidelity levels per experiment | partial | E01 F1; E02 F0 (#71); E03 F1, mapping unvalidated; E04 and E05 labelled F1 predictive-PDK card, relative only, with the manifest fidelity kept at the lowest rung (level-1 option F0; #77); E06 F0; E07 to E10 F0 (F1-informed) fixtures on an unvalidated mapping (#46, #57, #61, #65); E10 delay, energy and leakage use the same F1 predictive-PDK card, relative only, when a load is supplied (#77). No F2 or F3 result. Labels per [ROADMAP.md](ROADMAP.md) experiment table. |
| 7 | Executor and parallelism | ready | `SerialExecutor` and `ProcessExecutor` (spawn, serial-identical results, per-job timeouts and worker-death statuses), reachable by `--executor process --max-workers N` (#45, #50). Limit: a hung job's thread cannot be killed. Not tested on a cluster or scheduler (H-09). |
| 8 | Run manifests and reproducibility | partial | RunManifest 0.2.0 and 0.3.0 record config hash, seeds and environment (#15, #17). `vtrim reproduce <run_dir>` (#72) re-runs from the recorded seed, samples, overrides, executor settings and config hash, then diffs status, metrics and `outputs/` (exit 0 identical, 1 differs, 2 cannot reproduce) and reports environment drift ([SETUP.md](SETUP.md)). Gaps: the config path and the sweep axes are not recorded, and the re-run does not link back to the original. Reference snapshots are tied to one ngspice version (SETUP.md). Clean-checkout rerun is a G6 task. |
| 9 | Run-purpose and profile manifest fields | not ready | Merged as a draft contract change (RunManifest 0.3.0, #73; migration-log row marked pending human review in [INTERFACES.md](INTERFACES.md)). It still awaits the project lead's explicit approval (AGENTS.md, Tier 2), so the contract is not accepted. New runs record `run_purpose` and `profile`; legacy 0.2.0 manifests read with both `None`. `--purpose production` is refused without a recorded approval reference, which does not change the no-go in item 15. |
| 10 | Failure accounting | partial | Failures are statuses with null metrics, never zero. E07 lists nonconverged samples as failed cases (sample 6 `verify_failed`; run status partial) and refuses to run when `downstream_use_allowed` is false (#46). E08 lists nonconverged variants as failed cases and keeps failures in every denominator (success rate = successes / requested, #57), and the E07 controller probes both polarities before declaring saturation (#67). A run whose job flags itself partial, or whose property checks are vacuous, rolls up to PARTIAL rather than PASSED (#75; E02 flags vacuous checks). The preliminary E07 results keep failures in every denominator: 943 of 1000 converged, 57 failures (PRELIMINARY_RESULTS.md, #58). Fleet-wide failure accounting across E08 to E10 is not shown here. |
| 11 | Known numerical issues | partial | DEVSIM raises a spurious `Uncaught FPE` on AVX-512 runners; mitigated in CI by `GLIBC_TUNABLES` ([software/DEVSIM_FPE.md](software/DEVSIM_FPE.md), #48). Mesh scale exactly 2/3 triggers a DEVSIM FPE (#52). Obtuse triangles are flagged by the Gmsh preflight, which is obtuse-only and not a Delaunay check (#44). The 313x conservation residual in #39 and #51 is undiagnosed. The 3D diagnostic reports (`docs/software/wall3d_crosscheck_report.json`, `wall3d_pilot_tight_recheck.json`) found no disagreement above 8.3 mV at the probe points between two meshes, trend not established, and identical results at tight Newton tolerances; neither resolves the W2 mesh failure. ASAP7 E05 delays carry the capmod caveat (ASAP7_BSIMCMG.md). |
| 12 | Resource estimates | partial | Measured on WSL2, one core: full z–y study about 6 min (#39 PR body); follow-ups a 114 s, b about 185 s, c about 11 s, d 227 s (#51 PR body, "Runtimes"). Slow tests 209 s (#39 PR body). No estimate exists for E08 at scale or the target compute platform (H-09). The 3D two-tier smoke report records measured per-solve times and peak memory (`wall3d_two_tier_smoke.json`); it is a single-machine smoke, not a scale estimate. |
| 13 | Open human decisions H-01 to H-10 | partial | Open: H-01 to H-06, H-08, H-09, H-10 (review of values). H-07 resolved by ADR 0003. Lead decisions on H-10 are recorded (#41, #49, #53, #63). See [OPEN_QUESTIONS.md](../research/OPEN_QUESTIONS.md). G0 items are due Dec 8. |
| 14 | Blockers to production | not ready | G3 not met: the F1 K-map fails single-film A11 (#52); the M1 large-signal map passes single-film in the z-y cut only (#56), and the 3D wall Tier P pilot for V1 is NOT MET (#68). Tier T check not merged, no result; no 3D wall map. The A11 residual is about 13% of the mapped value at +1 µC/cm² (derived from the gated A11 numbers: transport -59.29 mV vs mapped -52.62 mV; the nonlinearity explanation is an untested hypothesis from a post-hoc diagnostic, ROUTE_P.md). E08, E09 and E10 are built as F0 fixtures with no verdict (H-06 open; #57, #61, #65, #66, #77). The stand-alone HZO switching tau stays unresolved, with two scenario sets wired (#63); the five `sheet_pitch` values are wired as assumed (#63). DEVSIM checks still failing (#39, #51). |
| 15 | Go/no-go | not ready | **No-go.** See below. |

## Recommendation

**No-go for production runs.** Reasons, all from the items above:

1. G3 is not met, so the K to ΔVth mapping cannot support downstream claims (#52).
2. E08 to E10 do not exist, so the paired comparison that the central claim needs cannot be run.
3. Inputs are assumed, and seven are unresolved (item 5).
4. No F2 or F3 evidence exists.

Fixture and sensitivity runs may continue, each labelled with its fidelity. Conditions to revisit: a wall-film check that passes or a documented failure with the consequence stated; E08 to E10 merged and reviewed; the tau model form and `sheet_pitch` values chosen; the manifest purpose and profile fields approved by the project lead; `vtrim reproduce` implemented and a clean-checkout rerun recorded.

## Limitations of this report

- Statuses are the writer's reading of merged PRs and docs. The reviewer has not yet signed off.
- The list of 15 items is not drawn from a repo-defined standard.
- Item 8: whether RunManifest 0.2.0 fields are sufficient for a full rerun was not tested here.
- The 2026-12-10 refresh updates items 3 to 14 only. Item 15 and the Recommendation section were deliberately left as written on 2026-12-07, so some of their wording (for example that E08 to E10 do not exist) is stale and needs a separate lead-approved revision.
