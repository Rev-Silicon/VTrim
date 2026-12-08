# Preliminary run log

> **purpose=preliminary for every run below. Not final, not production.** The RunManifest has no run-purpose field yet (pending contract change), so purpose is recorded here only. Plan: [PRELIMINARY_PLAN.md](PRELIMINARY_PLAN.md) (pre-registration commit `f3b7f1b`). Plan commit f3b7f1b was made 05:00:57Z (reflog); the first run started 05:01:03Z (E07 seed 42 manifest). The push ran before the run loop in the same session, but no push timestamp is available, so the push time is unverified. Result directories are not committed (generated, large). All runs executed on commit `f3b7f1baa94a4066550f2a44ecf884c55393d611` (`git_dirty: false` for E07).

Fidelity labels in every manifest: `model_fidelity: F0_surrogate`, `is_fixture: true`. E07 additionally: F1-informed F0, `mapping_status: unvalidated_mapping`, parameters assumed (H-10 proposal inputs). E06: synthetic level-1 cards, assumed topology and sizing (A-059).

| run_id | purpose | command | seed | samples | manifest sha256 (first 16) | status | wall |
|---|---|---|---|---|---|---|---|
| E07-20261208T050103Z-05d931 | preliminary | `uv run --locked vtrim --results-dir <out> --executor process --max-workers 6 run E07 --seed 42 --samples 200` | 42 | 200 (187 converged) | 6af2000db46c8d9b | partial | 70 s |
| E07-20261208T050214Z-a3f038 | preliminary | same, `--seed 1` | 1 | 200 (189) | 6b7b95961e3f1978 | partial | 81 s |
| E07-20261208T050337Z-3dbe78 | preliminary | same, `--seed 2` | 2 | 200 (190) | 50769a8bda2b65dd | partial | 150 s |
| E07-20261208T050607Z-cdbd9c | preliminary | same, `--seed 3` | 3 | 200 (184) | 69c0b7d576cbbc57 | partial | 109 s |
| E07-20261208T050756Z-37a3b4 | preliminary | same, `--seed 4` | 4 | 200 (193) | f7255a9975c00dc5 | partial | not captured (seed 4 wall time was not recorded; mean runtime uses four timed runs) |
| E06-20261208T050417Z-346199 | preliminary | WSL Ubuntu-22.04: `uv run --locked vtrim --results-dir <out> --ngspice ~/.local/bin/ngspice run E06 --seed 42` | 42 | 1 | 831cf74c57301fe7 | passed | 26 s |
| E06-20261208T050444Z-7b532f | preliminary | same, `--seed 1` | 1 | 1 | 8f9c38ba40a35271 | passed | 27 s |

`partial` is the runner roll-up when some samples did not converge; no sample crashed (`n_crashed = 0` in all five E07 runs).

Notes. (1) E06 manifests have `git_commit: null` and `git_dirty: null`: git was not usable from WSL on the Windows-mounted worktree. Same commit f3b7f1b (asserted, unverified: git_commit and git_dirty are null in the E06 manifests). (2) Wall time includes interpreter and environment start-up and ran while other work shared the machine; E07 used 6 worker processes, E06 one core in WSL. (3) Two smoke runs (E07 seed 1, 6 samples; E06 seed 1) preceded the plan and are not reported as results. (4) ngspice 45.2 for E06 (`~/.local/bin/ngspice` in WSL). Windows has no ngspice, so E06 cannot run there.
