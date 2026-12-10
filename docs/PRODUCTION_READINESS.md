# Production-readiness report (Phase 4)

> **Tier 2 (contains a go/no-go recommendation; needs lead approval).**
>
> **Status: 2026-12-07. Production runs are not authorized.** No VTrim scientific result exists. Every artifact is a fixture or an assumed-input scenario, and simulation is not experimental validation. It restates what merged PRs and docs already say and adds no new result.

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
| 3 | Numerical verification per solver | partial | F1 solver: verified on 1D-exact cases only ([CLAIMS_AND_EVIDENCE.md](CLAIMS_AND_EVIDENCE.md) C1). DEVSIM z–y MOSFET: 13/17 checks (#39), follow-ups 11/15 (#51); failed checks are reported, not closed. Route P: A11 single-film FAIL (6.7 mV residual vs 2.6 mV limit); all other route-P checks pass (ROUTE_P.md). ngspice cards are synthetic level-1. No cross-simulator agreement is established. |
| 4 | Mesh convergence evidence | partial | K_psi converges on the V1 fixture at levels (4,8,16), GCI about 3e-3 (fixture only; ROADMAP). E07 used levels 4/8/16 with fine-grid GCI 0.96% against a 2% limit (#46). DEVSIM MOSFET mesh refinement used two levels, stability only (#39). Route P GCI passes but is not informative: level differences are solver noise (#52). |
| 5 | Parameter status | partial | 69 of 70 config values wired (57 assumed, 10 derived, 2 literature; none measured or calibrated); 1 unresolved: the stand-alone HZO switching time constant, superseded by two joint kinetic scenario sets (#41, #49, #53, wiring PR; H-10). Mentor review pending. |
| 6 | Fidelity levels per experiment | partial | E01 F1; E02 F0; E03 F1, mapping unvalidated; E04 to E07 F0; E08 to E10 not built. No F2 or F3 result. Labels per [ROADMAP.md](ROADMAP.md) experiment table. |
| 7 | Executor and parallelism | ready | `SerialExecutor` and `ProcessExecutor` (spawn, serial-identical results, per-job timeouts and worker-death statuses), reachable by `--executor process --max-workers N` (#45, #50). Limit: a hung job's thread cannot be killed. Not tested on a cluster or scheduler (H-09). |
| 8 | Run manifests and reproducibility | partial | RunManifest 0.2.0 and 0.3.0 record config hash, seeds and environment (#15, #17). `vtrim reproduce <run_dir>` re-runs from the recorded seed, samples, overrides, executor settings and config hash, then diffs status, metrics and `outputs/` (exit 0 identical, 1 differs, 2 cannot reproduce) and reports environment drift ([SETUP.md](SETUP.md)). Gaps: the config path and the sweep axes are not recorded, and the re-run does not link back to the original. Reference snapshots are tied to one ngspice version (SETUP.md). Clean-checkout rerun is a G6 task. |
| 9 | Run-purpose and profile manifest fields | not ready | Implemented as a draft contract change (RunManifest 0.3.0; migration-log row marked pending human review in [INTERFACES.md](INTERFACES.md)); not merged. It awaits the project lead's explicit approval (AGENTS.md, Tier 2). Until it merges the manifest records no purpose. `--purpose production` is refused without a recorded approval reference, which does not change the no-go in item 15. |
| 10 | Failure accounting | partial | Failures are statuses with null metrics, never zero. E07 lists nonconverged samples as failed cases (sample 6 `verify_failed`; run status partial) and refuses to run when `downstream_use_allowed` is false (#46). Fleet-wide failure accounting for E08 is not merged. |
| 11 | Known numerical issues | partial | DEVSIM raises a spurious `Uncaught FPE` on AVX-512 runners; mitigated in CI by `GLIBC_TUNABLES` ([software/DEVSIM_FPE.md](software/DEVSIM_FPE.md), #48). Mesh scale exactly 2/3 triggers a DEVSIM FPE (#52). Obtuse triangles are flagged by the Gmsh preflight, which is obtuse-only and not a Delaunay check (#44). The 313x conservation residual in #39 and #51 is undiagnosed. |
| 12 | Resource estimates | partial | Measured on WSL2, one core: full z–y study about 6 min (#39 PR body); follow-ups a 114 s, b about 185 s, c about 11 s, d 227 s (#51 PR body, "Runtimes"). Slow tests 209 s (#39 PR body). No estimate exists for E08 at scale, 3D, or the target compute platform (H-09). |
| 13 | Open human decisions H-01 to H-10 | partial | Open: H-01 to H-06, H-08, H-09, H-10 (review of values). H-07 resolved by ADR 0003. Lead decisions on H-10 are recorded (#41, #49, #53). See [OPEN_QUESTIONS.md](../research/OPEN_QUESTIONS.md). G0 items are due Dec 8. |
| 14 | Blockers to production | not ready | G3 not met: single-film mapping fails A11 (#52); the residual is about 13% of the mapped value at +1 µC/cm² (derived from the gated A11 numbers: transport -59.29 mV vs mapped -52.62 mV; the nonlinearity explanation is an untested hypothesis from a post-hoc diagnostic, ROUTE_P.md). E08 not merged; E09, E10 unbuilt. HZO switching tau model form unchosen. Five `sheet_pitch` values unresolved. DEVSIM checks still failing (#39, #51). |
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
