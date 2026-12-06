# AGENTS.md: rules for AI agents and contributors

These rules apply to every coding agent (Claude, Codex, others) and every human contributor. Role-specific instructions live in [`agents/`](agents/README.md). *Status: proposed by spec v0.1; the team must review and adopt.*

## Before you write anything
1. Read [`briefs/00_project_overview.md`](briefs/00_project_overview.md), [`docs/PROJECT_SPEC.md`](docs/PROJECT_SPEC.md), [`docs/PHYSICS.md`](docs/PHYSICS.md), [`docs/INTERFACES.md`](docs/INTERFACES.md), and the issue's acceptance criteria.
2. Pick your role from [`agents/`](agents/README.md) and follow its procedure.
3. Read [`docs/KNOWLEDGE_BASE.md`](docs/KNOWLEDGE_BASE.md) (index and current status), the relevant ADRs in `docs/decisions/`, [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md) and [`docs/VALIDATION.md`](docs/VALIDATION.md) before implementing.
4. Do not expand scope without an architecture decision record in `docs/decisions/`.
5. Every significant implementation change updates the matching docs in the same PR (module status in the knowledge base, assumptions, validation gates, claims).

## Scientific integrity (non-negotiable)
- **Never invent** data, parameter values, model cards, citations, DOIs, performance improvements or tool access.
- A missing or failed result is `null` with a status, never a plausible default. Nonconvergence is a status, not zero offset.
- Mark fixtures (`is_fixture: true`) and assumptions (`classification: assumed`). Never ship fixture output as experiment output.
- Preserve negative and null outcomes.
- Exploratory values from early discussion (6.1% trim leverage, 7.3% gate-control loss, 10–50 mV target) are **unreproduced hypotheses**. Do not hardcode them or cite them as evidence.
- State the fidelity level (F0 surrogate → F3 calibrated) with every result. Simulation is not experimental validation.

## Engineering rules
- SI units internally. Convert nm / mV / µC·cm⁻² only at user-facing boundaries. Vth is **signed** (Vth_p < 0).
- `vtrim.core` imports no domain module, physics never imports the UI, and the calibration controller sees observations only (no hidden mismatch, except in the labeled oracle).
- Shared contracts (`src/vtrim/core/interfaces.py`, `schemas/`) change only with owner approval and a migration note in `docs/INTERFACES.md`.
- Optional backends (DEVSIM, Gmsh, TCAD, BSIM-CMG) are lazy-loaded and report `unavailable` when missing.
- Never commit secrets, commercial model cards, licensed TCAD decks, paywalled PDFs or large generated outputs.

## Git workflow
- `main` is protected: changes go through reviewed PRs with green CI.
- Branches: `feat/E01-poisson`, `feat/E02-preisach`, `fix/E06-offset`, `docs/brief-02`.
- One small PR per issue. Include tests, the exact run command, the result manifest (if any) and limitations.
- Do not edit another agent's unmerged files. Partition work by file.
- Run before pushing: `make check` (ruff, mypy, pytest). If you touched the runner or simulators, also run `make smoke`.
- Merge approval is tiered (project lead decision, 2026-12-05):
  - **Tier 1, tooling and presentation:** tooling, CI, test infrastructure, figures, and docs that state no new scientific result or claim. Examples: setup guides, environment reports, and records of software versions and passing tests. These merge after an independent reviewer approves and CI is green. An independent reviewer is a human or agent other than the change's author. Tier 1 needs no human approval because it carries no scientific claim.
  - **Tier 2, science and contracts:** shared contracts (`src/vtrim/core/interfaces.py`, `schemas/`, RunManifest), ADRs, parameter values, derivations, analytic or validation references, and any doc that states a scientific result or claim. These also need the project lead's explicit approval, recorded on the PR (a lead review or comment, or the orchestrator quoting the lead's dated decision) and, for contracts, in the `docs/INTERFACES.md` migration log. An agent review verifies the work but never replaces that approval.
  - If the tier is unclear, treat the PR as Tier 2.
  - Merge ownership: the orchestrator whose agents opened the PR merges it once the approvals above are in place. The agent that wrote a change never merges it. An orchestrator merges the other orchestrator's PR only after an explicit AgentBus handoff.

## Competition policy
Respect the SEMI competition's originality requirements. Confirm the organizer's policy on AI-generated code and disclose assistance as required. Students must understand, verify and own all submitted work.
