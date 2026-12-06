# Contributing

## Setup

Follow the [setup guide](docs/SETUP.md) for Windows or Linux. Run
`uv run --locked python scripts/check.py` before opening a PR. It runs the same
development checks as CI.

## Workflow
1. **Issue first.** Use a template (feature / experiment / bug). State the objective, files in scope, acceptance tests and the evidence produced.
2. **Branch** from `main`: `feat/E0X-topic`, `fix/E0X-topic`, `docs/topic`.
3. **Small PR** (≈ ≤ 400 lines) with tests. Fill in the PR template: run command, manifest, limitations.
4. **CI green** (ruff, mypy strict, pytest, schema validation).
5. **Review.** Follow the [merge approval rules in AGENTS.md](AGENTS.md#git-workflow). Physics PRs need the workstream owner. Interface changes need the integration owner.
6. **Squash-merge** to `main`. Tag milestones at each gate (`g1-scaffold`, `g2-baselines`, …).

## Workstream owners
| Workstream | Scope | Owner |
|---|---|---|
| A Device | geometry, mesh, electrostatics, coupling | TBD |
| B Materials | FE state, programming, reliability | TBD |
| C Circuit | compact model, netlists, measurement | TBD |
| D Control | calibration controller | TBD |
| E Integration | core, CLI, runner, CI, demo, statistics | TBD |

Fill in owners, then mirror them in `.github/CODEOWNERS`.

## Adding a parameter value
Add a candidate row to `research/parameter_registry.csv` with the DOI and figure/table. Changing `configs/**` from `unresolved` to a value requires a PR that cites the registry row and is approved by the workstream owner.

## Changing a contract
Edit `src/vtrim/core/interfaces.py` and/or `schemas/`, bump `schema_version` if the data shape changes, and add a migration note to `docs/INTERFACES.md`. The integration owner must approve.

See also [AGENTS.md](AGENTS.md) and [agents/](agents/README.md).
