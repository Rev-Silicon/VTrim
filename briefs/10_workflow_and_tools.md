# Brief 10 — How we build and run VTrim

## What it is

VTrim is a Python-first simulation. Each stage has a small check with a known answer
before we connect it to the next stage. A result used in the project links back to
the input settings and the Git commit that produced it.

## Why it matters for VTrim

The Linux setup and the circuit simulator can come later. We can verify the first
electric-field calculations with the locked Python environment now, then repeat
the same checks on Linux.

## Key facts (sourced)

| Tool | In plain language |
|---|---|
| uv | Sets up the project with its pinned Python dependencies |
| NumPy and SciPy | Store grid data and solve for electric potential |
| pytest, Ruff and mypy | Check results against known answers, enforce formatting and catch type mistakes |
| ngspice | Runs the inverter and sense-amplifier circuits that we want to trim |
| Matplotlib and Streamlit | Plot saved outputs and show them in the demo |
| Gmsh and DEVSIM | Optional higher-detail meshing and semiconductor device simulation |

The full tool list, install commands, and troubleshooting entry points are in
the [setup guide](../docs/SETUP.md).

## What we will do

1. Start with a capacitor whose electric field and charge can be calculated by hand.
   The first two F1 electrostatic benchmarks and the V1 field fixture run today.
2. Build on the existing CFET mesh to model how pulses change the HZO state and how
   that state couples to each transistor.
3. Build the circuit baseline, measure the offset and close the loop with a bounded
   program-and-verify controller.
4. Compare device variants on the same input samples and report uncertainty and failures.

At each completed milestone, update [brief 00](00_project_overview.md) and the relevant
topic brief with what ran, where to find the check or manifest, and what comes next.
The [roadmap](../docs/ROADMAP.md) gives the gate criteria.

## Open questions

The Linux setup still needs verification on the target machine. The first actual
ngspice circuit smoke run comes with its netlist. The current capacitor and CFET
checks use synthetic test inputs.
