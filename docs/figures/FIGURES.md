# Figure registry

Every figure here is a **conceptual** drawing made with Matplotlib patches and polygons. None shows simulation output, field maps, curves or numbers that could be read as results. Colors are visualization conventions only. Regenerate all with `uv run --locked python scripts/figures/build_all.py` (each figure writes SVG, PNG at 200 dpi and PDF). Figures generated from run artifacts (class `numerically verified` or `validated`) belong in `validation/`, `results/` and `demo/`, which are reserved for that purpose.

Geometry basis: `src/vtrim/device/geometry.py` (B0, B1, V1 builders) and assumptions A-046 and A-052 to A-056. Unresolved (H-08): stacking order, sheets per tier, trim segmentation. Drawings show n over p and one sheet per tier as illustrative choices, and carry no dimensions.

| Figure | Path (without extension) | Script | Class | Caption |
|---|---|---|---|---|
| README hero, V1 cross-section | `device/vtrim_cfet_hero` | `scripts/figures/hero.py` | conceptual | Conceptual proposed VTrim device architecture. Not to scale. Final geometry and physical feasibility remain subject to simulation and validation. |
| B0 conventional CFET | `device/conventional_cfet_xsec` | `scripts/figures/device_xsec.py` | conceptual | same as hero |
| V1 VTrim CFET | `device/vtrim_cfet_xsec` | `scripts/figures/device_xsec.py` | conceptual | same as hero |
| B0, B1, V1 comparison (V2 noted) | `device/cfet_comparison` | `scripts/figures/device_xsec.py` | conceptual | same as hero |
| Exploded axonometric view | `device/vtrim_exploded` | `scripts/figures/vtrim_exploded.py` | conceptual | same as hero |
| Polarization to channel potential | `methodology/polarization_channel_coupling` | `scripts/figures/methodology.py` | conceptual | Conceptual illustration of the proposed VTrim mechanism. Not to scale; no numerical results are shown. Details remain subject to simulation and validation. |
| Vth correction mechanism | `methodology/vth_correction_mechanism` | `scripts/figures/methodology.py` | conceptual | same as above |
| StrongARM baseline vs VTrim | `methodology/strongarm_baseline_vs_vtrim` | `scripts/figures/strongarm.py` | conceptual | Conceptual illustration of the proposed VTrim sense-amplifier use. Not to scale; no numerical results are shown. Details remain subject to simulation and validation. |
| Software integration pipeline | `architecture/software_integration` | `scripts/figures/software_integration.py` | conceptual | Conceptual proposed VTrim simulation architecture. Not to scale; no numerical results are shown. Details remain subject to simulation and validation. |

Notes on content:

- Software integration: solid outlines and links mark what exists today (F1 electrostatic solver, Preisach model and the polarization input to the solver, ngspice with synthetic level-1 cards, E06 run lifecycle and manifests). Dashed marks planned work. Gmsh, DEVSIM, FerroX, BSIM-CMG and OpenVAF are not integrated.
- Vth correction: the relation `delta_Vth_trim = -delta_psi / alpha_g` is shown as a conceptual mapping under investigation; the sign convention is to be established.
- StrongARM: device names MN0 to MP10 follow `src/vtrim/circuit/netlist.py`; the topology is `assumed` (H-08), and which devices are trimmed is unresolved.
