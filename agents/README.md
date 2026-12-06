# Agents

General-purpose **roles** for AI coding agents and human contributors on VTrim. There are seven roles, not one agent per task. Each role works across every workstream (A device, B materials, C circuit, D control, E integration). Each file spells out what that role actually does in each area, step by step.

| Role | One line | Typical output |
|---|---|---|
| [orchestrator](orchestrator.md) | Turns goals into small, testable issues; delegates; integrates; verifies | Issue plan, task briefs, merged & verified PRs |
| [researcher](researcher.md) | Finds, reads and records sources, parameters and prior art | `parameter_registry.csv` rows, `docs/` sections, briefs |
| [modeler](modeler.md) | Turns physics into validated numerical code | Solvers, FE model, compact/circuit models + benchmarks |
| [engineer](engineer.md) | Builds the software around the physics: contracts, CLI, runner, CI, demo | `core/`, `cli.py`, runner, workflows, `apps/demo` |
| [experimenter](experimenter.md) | Runs experiments E01–E10, does statistics, makes figures | Run directories, manifests, figures, results tables |
| [reviewer](reviewer.md) | Independently checks correctness, provenance and claims | Review reports with blocking / non-blocking findings |
| [writer](writer.md) | Turns verified evidence into briefs, docs, slides and pitch | `briefs/`, `docs/`, `submission/` |

## Model allocation

The role is the stable abstraction; tool-specific adapters select an available model. The
checked-in defaults keep planning, physics and independent review on the strongest reasoning
tier, while execution-heavy roles use the general engineering tier.

| Role | Claude adapter | Codex adapter | Why |
|---|---|---|---|
| orchestrator | **opus** | **gpt-6.2-astra / high** | Planning, integration and final verification; mistakes here cascade |
| modeler | **opus** | **gpt-6.2-astra / high** | Physics and numerics are the critical path; sign and charge errors are subtle |
| reviewer | **opus** | **gpt-6.2-astra / high** | Independent, skeptical review must catch what the author missed |
| researcher | **sonnet** | **gpt-6.2-sol / high** | High-volume source work under strict provenance rules |
| engineer | **sonnet** | **gpt-6.2-sol / high** | Typed plumbing against frozen contracts and tests |
| experimenter | **sonnet** | **gpt-6.2-sol / high** | Defined experiments, statistics and artifact checks |
| writer | **sonnet** | **gpt-6.2-sol / medium** | Evidence-bound technical prose and submission material |

Escalate an execution role to the strongest reasoning tier when a task changes a shared
contract, derives physics, interprets a surprising result, establishes the initial evidence
base, or has already failed review. Use a faster model only for mechanical work such as link
checks, renames, formatting and CSV/YAML hygiene.

## How roles are used

- **One role per session or task.** Pick the role that matches the task's *output*. Writing the Poisson solver is a modeler task. Wiring it into `vtrim run E01` is an engineer task. Running the mesh study is an experimenter task.
- **Roles hand off through artifacts**, not chat: issues, PRs, manifests, docs. Every role file ends with "hands off to".
- **Hard rules apply to every role.** See [`AGENTS.md`](../AGENTS.md) at the repo root. The short version: never invent data, citations, model cards or results; keep PRs small; respect the interface contracts; humans approve science (Tier 2 in the AGENTS.md merge tiers). Before implementing, consult [`docs/KNOWLEDGE_BASE.md`](../docs/KNOWLEDGE_BASE.md), the relevant ADRs, `docs/ASSUMPTIONS.md` and `docs/VALIDATION.md`; update the matching docs in the same PR.

## Using these with tools

- **Shared source:** `agents/*.md` defines each role's procedure, boundaries and handoff. Edit
  these files first.
- **Claude Code:** `.claude/agents/*.md` is a tracked copy with Claude-compatible frontmatter.
  Run `make agents` after editing a shared role.
- **Codex:** `.codex/agents/*.toml` contains native project-scoped custom-agent definitions.
  Each definition selects a Codex model and instructs the agent to load its shared role file;
  the role body is not duplicated.
- **Other agents:** point the agent at `AGENTS.md` and the role file, for example: "Act as
  `agents/modeler.md`; task: issue #12."
- **Humans:** use the same shared files as role checklists.

Run `make agents-check` to verify that the role names match, Claude copies are current, and
every Codex TOML has the required fields and canonical-role reference. `make check` includes
this validation.

## Role ↔ workstream map

|  | A Device | B Materials | C Circuit | D Control | E Integration |
|---|---|---|---|---|---|
| researcher | CFET geometry, mismatch data | HZO parameters, reliability data | SA topologies, model cards | trim/calibration prior art | prior art, references |
| modeler | Poisson, mesh, K extraction | Preisach FE, pulses | compact model, netlists | controller algorithm | — |
| engineer | solver backend plumbing | state serialization | ngspice runner, log capture | budget/stop plumbing | CLI, runner, CI, demo |
| experimenter | E01, E03 | E02, E09 | E04–E06 | E07 | E08, E10 |
| reviewer | all | all | all | all | all |
| writer | brief 01, 03 | brief 02 | brief 04 | brief 05 | brief 00, 06, 07, slides |
