# Brief 00: VTrim project overview and phases

*Read time: ~5 min. Status as of 3 Dec 2026: B0, B1 and V1 mesh previews and the first F1 electrostatic fixture checks are runnable. Full CFET experiments are pending.*

## The problem in one paragraph

A **CFET** stacks an nFET directly on top of a pFET to save chip area. Two transistors that are meant to be identical never quite are: their **threshold voltage (Vth)**, the gate voltage at which a transistor turns on, differs by a few to tens of millivolts. In a **sense amplifier**, the circuit that decides "is this signal a 0 or a 1?", that mismatch becomes an **offset**: a built-in bias toward one answer. Designers usually fix this with extra trim circuitry or bigger transistors, both of which cost area and energy.

## The VTrim idea

Put a thin **ferroelectric (HZO) layer and a separate "trim" electrode** on one face of each nanosheet, next to the normal logic gate. A short voltage pulse on the trim electrode flips the ferroelectric's polarization, and that polarization **stays after power-off**. The retained charge nudges the channel's Vth. After fabrication, you measure each sense amp's offset and pulse the trim until the offset is near zero. It works like tuning a guitar string once and having it stay tuned.

## What we must show (hypotheses)

| | Question | Evidence we need |
|---|---|---|
| **H1** | Does retained polarization shift Vth usefully, despite screening and losing one gate side? | Electrostatics + coupling matrix K (E01–E03) |
| **H2** | Does that shift reduce sense-amp offset within a bounded pulse budget? | Circuit sim + closed-loop calibration (E05–E08) |
| **H3** | Does the fix survive read bias and drift, at acceptable delay/energy/area cost? | Reliability scenarios + baseline comparison (E09–E10) |

A **null or negative result is valid evidence**. We are judged on rigour, not on whether VTrim "wins".

## How the simulation is built

```mermaid
flowchart TD
  P[Geometry + material parameters<br/>configs/, SI units, sourced] --> ES[Electrostatics<br/>potential, field, coupling]
  ES --> FE[Ferroelectric state<br/>pulse history → polarization]
  FE --> CM[Compact model<br/>signed ΔVth]
  ES --> CM
  CM --> CIR[ngspice circuit<br/>inverter → sense amp]
  CIR --> CAL[Calibration controller<br/>measure → pulse → verify]
  CAL -. reprogram .-> FE
  CAL --> EXP[Experiment runner<br/>Monte Carlo, statistics, demo]
```

We compare six device variants on the same mismatch samples:

| ID | Device | Why it's there |
|---|---|---|
| B0 | Normal 4-sided gate, no trim | Reference |
| B1 | 3-sided gate + passive wall | Cost of giving up a gate side |
| B2 | 3-sided gate + biased (non-ferroelectric) trim | Volatile alternative: needs constant bias |
| V1 | Ferroelectric wall, separate n/p electrodes | **The VTrim proposal** |
| V2 | Ferroelectric wall, one shared electrode | Cheaper wiring, less control |
| UB | Ideal correction | Upper bound only, not physical |

## Phases (52 days, 3 Dec → 24 Jan)

| # | Phase | Dates | Gate: what "done" means |
|---|---|---|---|
| 0 | **Admin** | → Dec 8 | **G0**: participation confirmed; exact Stage-1 abstract recovered; team roles, mentor, AI-use and IP policy clarified |
| 1 | **Foundation** | Dec 3–12 | **G1**: repo scaffold, frozen interfaces, schemas, fixtures, parameter registry, toolchain check *(scaffold done; interface freeze pending)* |
| 2 | **Physics + FE models** | Dec 8–20 | **G2**: Poisson solver passes analytic benchmarks; FE model unit tests pass |
| 3 | **Circuit baseline** | Dec 10–20 | **G2**: ngspice inverter + sense amp reference runs; offset search validated |
| 4 | **Coupling + calibration** | Dec 20–Jan 3 | **G3**: K-matrix sensitivity results; compact mapping labeled by fidelity; controller in the loop |
| 5 | **Monte Carlo + limits** | Jan 3–13 | **G4**: paired MC with failure accounting; retention scenarios; B0/B1/B2 comparison |
| 6 | **Demo + narrative** | Jan 13–18 | **G5**: demo reads only verified artifacts; every claim maps to a manifest; mentor review |
| 7 | **Freeze + submit** | Jan 21–24 | **G6**: clean-checkout rerun, 8–12 PDF slides, ≤7-min pitch, code submitted, receipt verified |

**Latest check** — The 2D capacitor and layered dielectric fixtures agree with their
analytic references. The V1 preview drives one trim electrode at a time on a region-tagged
mesh. Next for E01 is to connect sourced inputs and run the mesh study. The circuit smoke
run starts once we have ngspice and an inverter netlist. The [setup guide](../docs/SETUP.md)
has the exact preview command.

**Critical path:** physics validation. **Fallbacks** if it slips:
- If transport/TCAD isn't working by Dec 20, ship validated electrostatics plus a labeled compact sensitivity sweep.
- If n/p trimming can't be done independently (ill-conditioned K), study shared-wall or single-branch compensation.
- If circuit runs are slow, use smaller paired samples with honest confidence intervals.

## Deliverables (competition)

Simulation evidence, 8–12 PDF slides, a ≤7-minute recorded pitch, and documented code. Rubric: technical depth 25%, innovation 20%, feasibility 20%, industry relevance 15%, presentation/teamwork 20%.

## Decisions waiting on you

1. Recover the exact submitted Stage-1 abstract; it overrides the spec where they differ.
2. Assign owners for workstreams A–E (device, materials, circuit, control, integration).
3. Confirm the submission channel (email vs portal) and the organizer's AI-assistance policy.
4. Pick a mentor checkpoint date to freeze numeric success thresholds before final runs.

## Where to go next

- Getting started: [Brief 10 — Workflow and tools](10_workflow_and_tools.md) and the [setup guide](../docs/SETUP.md).
- Research topics: [briefs index](README.md).
- Full detail: [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md), [docs/PHYSICS.md](../docs/PHYSICS.md), [docs/ROADMAP.md](../docs/ROADMAP.md)
- How agents and people work in the repo: [agents/README.md](../agents/README.md)
