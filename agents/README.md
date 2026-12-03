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

The orchestrator (Claude Opus) runs the project and assigns each delegated task to a role and a model. Defaults are set in each file's `model:` frontmatter.

| Role | Default | Why |
|---|---|---|
| orchestrator | **opus** | Planning, integration, final verification; mistakes here cascade |
| modeler | **opus** | Physics/numerics correctness is the critical path; wrong signs and double-counted charge are subtle |
| reviewer | **opus** | Must catch what the author missed; an independent, skeptical, high-reasoning pass |
| researcher | **sonnet** | High-volume search and reading under strict citation rules; reviewer spot-checks |
| engineer | **sonnet** | Well-specified plumbing (CLI, runner, CI) against frozen contracts and tests |
| experimenter | **sonnet** | Runs defined experiments and standard statistics |
| writer | **sonnet** | Prose from verified evidence |

**Escalate to opus** when a task changes a shared contract, derives or implements physics, interprets a surprising result, or failed a review once. Foundational research that sets the evidence base (e.g. the initial literature pass) is also opus.
**Downshift to haiku** for mechanical work: link checks, renames, formatting, CSV/YAML hygiene, filling templates.

## How roles are used

- **One role per session or task.** Pick the role that matches the task's *output*. Writing the Poisson solver is a modeler task. Wiring it into `vtrim run E01` is an engineer task. Running the mesh study is an experimenter task.
- **Roles hand off through artifacts**, not chat: issues, PRs, manifests, docs. Every role file ends with "hands off to".
- **Hard rules apply to every role.** See [`AGENTS.md`](../AGENTS.md) at the repo root. The short version: never invent data, citations, model cards or results; keep PRs small; respect the interface contracts; humans approve science.

## Using these with tools

- **Claude Code**: each role file has subagent frontmatter (`name`, `description`, `model`). Run `make agents` to install them into `.claude/agents/` as invocable subagents. Without make (e.g. Windows Git Bash), run `for f in agents/*.md; do [ "$(basename $f)" = README.md ] || cp "$f" .claude/agents/; done`. `agents/` is the source of truth. The installed copies in `.claude/agents/` are committed so teammates get them on clone; edit here, re-run and commit both.
- **Codex / other agents**: point the agent at `AGENTS.md` and the role file, e.g. "Act as `agents/modeler.md`; task: issue #12."
- **Humans**: the same files work as role checklists for team members.

## Role ↔ workstream map

|  | A Device | B Materials | C Circuit | D Control | E Integration |
|---|---|---|---|---|---|
| researcher | CFET geometry, mismatch data | HZO parameters, reliability data | SA topologies, model cards | trim/calibration prior art | prior art, references |
| modeler | Poisson, mesh, K extraction | Preisach FE, pulses | compact model, netlists | controller algorithm | — |
| engineer | solver backend plumbing | state serialization | ngspice runner, log capture | budget/stop plumbing | CLI, runner, CI, demo |
| experimenter | E01, E03 | E02, E09 | E04–E06 | E07 | E08, E10 |
| reviewer | all | all | all | all | all |
| writer | brief 01, 03 | brief 02 | brief 04 | brief 05 | brief 00, 06, 07, slides |
