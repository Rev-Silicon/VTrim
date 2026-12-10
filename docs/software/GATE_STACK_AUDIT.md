# Gate stack audit (F1 fix, A-064)

Status: Tier 2 (changes F1 geometry and the numbers of E01, E03, E07 to E10). Fidelity: F1 electrostatics inputs and F0 surrogates; every number here is a fixture result, not a device prediction or an experiment. Written 2026-12-09 against `main` at 1e59a3d.

## 1. The reference stack (configs)

`configs/devices/{B0,B1,B2,V1,V2}.yaml` carry the same logic dielectric:

| Quantity | Value | Config entry | Class |
| --- | --- | --- | --- |
| EOT | 0.66 nm | `<id>.logic_dielectric_eot` (registry `cfet.logic_eot.kola2025`) | assumed |
| Physical thickness | 2.337179 nm | `<id>.logic_dielectric_physical_thickness` | derived |
| SiO2 interlayer (IL) | 0.35 nm | `<id>.logic_interlayer_thickness` (added by this PR; before it was only in the applicability text of the physical thickness) | assumed |
| HfO2 thickness | 1.987179 nm = 2.337179 - 0.35 | derived here | derived |
| eps_r HfO2 / SiO2 | 25 / 3.9 | `configs/materials/{hfo2,sio2}.yaml` | assumed / literature |

Check: 0.35 nm + 1.987179 nm x 3.9/25 = 0.350 + 0.310 = 0.660 nm. All five device files agree.

## 2. Every model against the reference

EOT = sum of t_i x 3.9 / eps_i. "Delta" is EOT minus 0.66 nm.

| Model | Layers (from channel) | Source of values | EOT | Delta | Notes |
| --- | --- | --- | --- | --- | --- |
| **F1 cross-section before this PR** (E01, E03, E07 to E10 via `experiments/_electrostatics.py`) | HfO2 2.337 nm, eps 25 | hardcoded `DIMS` 2.337e-9 and `EPS_R["hfo2"]=25`; `cross_section_regions` tagged every `oxide_*` region "hfo2" | 0.365 nm | -0.295 nm (-44.8%) | the discrepancy this PR fixes. Physical thickness matched config; the IL was lost |
| **F1 cross-section after this PR** | SiO2 0.35 nm (eps 3.9), HfO2 1.987 nm (eps 25) | `vtrim.experiments.gate_stack.gate_stack("V1")`: thicknesses and EOT from `configs/devices/V1.yaml`, eps from `configs/materials/` (EOT recomputed and checked to 1e-6) | 0.660 nm | 0 | mesh-resolved EOT tested in `tests/unit/test_gate_stack.py` |
| E07 to E10 | inherit the F1 cross-section | `e07.build_mapping()`; E08 uses it directly, E09 and E10 through `e07`/`e08` | as F1 | as F1 | only the V1 geometry is meshed; V2 reuses the K-map row sum; B1 has no trim electrode; B2 uses the n-tier K |
| M1 table, `route_p_zy.py`, `route_p_config.json` | SiO2 IL 1.0 nm (3.9), HZO 3.0 nm (30) on the gate-stack side; Si 10 nm | `route_p_config.json` `stack`, inherited device block of `mosfet_zy_config.json`; hash-pinned in `data/mappings/m1_dvth_table.json` | film side 1.39 nm; no-film side 1.5 nm | +0.73 nm (+110.6%); +0.84 nm (+127.3%) | a z-y gate-stack film, not the config's lateral wall. Not touched (hash pinned) |
| `mosfet_zy.py`, `mosfet_zy_config.json`, deviations, study | SiO2 1.5 nm (3.9), no high-k | `device.t_ox_m` 1.5e-9, `eps_r_ox` 3.9 | 1.5 nm | +0.84 nm (+127.3%) | verification fixture (ADR 0006 step 1), not the config stack |
| 3D pilot (`wall3d_pilot.py`, `wall3d_pilot_config.json`), `wall3d_probe.py` | HfO2 2.337 nm, eps 25 | pilot json `geometry.gate_ox` 2.337 and `materials_eps_r.hfo2` 25 (labelled "derived" from the config physical thickness); `wall3d_probe.py` hardcodes `gate_ox_nm=2.337` and eps | 0.365 nm | -0.295 nm (-44.8%) | same simplification as the old F1. Frozen F1 reference values in the pilot json (`alpha_g_F1` 0.97875, `dpsi_dVtrim_F1` 0.0207) come from the old single-layer F1 |
| 3D two-tier (`wall3d_two_tier.py`, A-063 item 8) | HfO2 2.337179 nm, eps 25 | thickness read from the device yaml (`logic_dielectric_physical_thickness`); eps from the pilot json, not from `configs/materials` | 0.365 nm | -0.295 nm (-44.8%) | recorded in A-063(8) only |
| Surrogate compact model (`src/vtrim/compact`) | no gate dielectric parameter | none | none (null) | null | a Vth-shift surrogate; nothing to compare |
| ASAP7 BSIM-CMG cards (`tcad/compact`, `docs/software/ASAP7_BSIMCMG.md`) | external card values (not in the repo, fetched at a pinned commit) | the cards' own parameters; not read by this audit | null | null | no VTrim config EOT is passed to them. Null, not zero: the card EOT was not extracted |
| 1D and Gmsh verification fixtures (`moscap_*`, `polarized_stack_1d.py`, `gmsh_stack_capacitance.py`, `stack_refinement.py`, `tcad/gmsh/oxide_on_silicon.py`) | SiO2 5 nm (moscap default), 2 nm (Gmsh), 1.5/2/1.5 nm dielectric-film-dielectric (polarized stack) | hardcoded fixture values, each with an analytic check | not comparable | not comparable | analytic benchmarks, not device models; no config link intended |
| Unit-test fixtures (A-056) | 1 nm, uniform eps | test constants | not comparable | not comparable | synthetic by design |
| Cross-section figures (`scripts/figures`) | schematic dielectric band | drawing constant | none | none | not a model |

Other F1 values that sit beside the gate stack in `_electrostatics.py` (16 nm width, 5 nm sheet, 10 nm isolation, 2 nm separation, 10 nm film) were not changed or re-audited here; the gate stack is the only item this PR moves to config.

## 3. Effect of the fix on the F1 map

Mesh study, subdivisions 4, 8, 16 (E01/E07 levels) plus 32 (`scripts/gate_stack_mesh_study.py`). IL cells per level: 4, 8, 16, 32 across the 0.35 nm layer.

| Quantity | Level 4 | 8 | 16 | 32 | GCI fine (4,8,16) | GCI fine (8,16,32) |
| --- | --- | --- | --- | --- | --- | --- |
| K_nn two-layer (V m^2/C) | 0.96774 | 0.95627 | 0.95213 | 0.95115 | 0.31% | 0.040% |
| alpha_g,n two-layer | 0.97159 | 0.97198 | 0.97209 | 0.97211 | 0.006% | 0.0006% |
| K_nn single-layer (before) | 0.73552 | 0.72632 | 0.72143 | 0.71988 | 0.96% | 0.13% |
| alpha_g,n single-layer (before) | 0.97833 | 0.97862 | 0.97875 | 0.97879 | 0.014% | 0.002% |

The two-layer K is monotone, order 1.5 then 2.1, and below the 2% gate with the IL meshed. The level 16 values are the ones the experiments use. The fine-mesh K_nn moves by -0.1% between level 16 and 32, so the IL is resolved.

Before and after numbers (level 16, `docs/software/gate_stack_{before,after}.json`):

| Quantity | Before (EOT 0.365 nm) | After (EOT 0.660 nm) | Ratio |
| --- | --- | --- | --- |
| K_psi[n,trim_n] (V m^2/C) | 0.72139 | 0.95213 | 1.320 |
| K_psi[n,trim_p] (V m^2/C) | 0.002590 | 0.003395 | 1.311 |
| alpha_g,n | 0.97875 | 0.97209 | 0.993 |
| dVth/dP, V1 and B2 (mV per uC/cm^2) | -7.371 | -9.795 | 1.329 |
| dVth/dP, V2 shared (mV per uC/cm^2) | -7.397 | -9.830 | 1.329 |
| dVth/dP, B1 | null (no trim electrode) | null | |

A thicker EOT moves the gate further from the channel, so the trim wall couples more strongly (K up 32%) and the gate loses a little leverage (alpha_g down 0.7%). The ratio of K to alpha_g sets the trim shift per polarization.

E07 and E08 development runs, 200 samples, seed 42 (profiles `gate-stack-before` and `gate-stack-after`; run ids: before E07-20261210T020931Z-275007 and E08-20261210T021016Z-8b4bc2 on clean 1e59a3d; after E07-20261210T190550Z-637e20 and E08-20261210T190558Z-968464 on clean a9ed928, results identical to the first after runs made from uncommitted code). The scenario voltages, noise and tolerance are fractions of the trim range R, so every dimensionless result is unchanged and only the volt scale moves with K:

| Metric | Before | After |
| --- | --- | --- |
| R = |K_Vth| P_max (mV) | 103.19 | 137.13 |
| Tolerance (mV) | 4.128 | 5.485 |
| E07 converged fraction / mean pulses | 0.935 / 4.585 | 0.935 / 4.585 |
| E08 success V1 / V2 / B2 / B1 | 0.91 / 0.935 / 0.325 / 0.09 | 0.91 / 0.935 / 0.325 / 0.09 |
| E08 median pre-trim offset V1 (mV) | 18.61 | 24.73 |
| E08 median post-trim offset V1 (mV) | 1.580 | 2.100 |

The success rates are identical by construction (the mismatch sigma is 0.3 R). The absolute mismatch and offsets are not an independent result; they follow R. Anything that quotes absolute volts from E07 to E10 changes by about +33%.

## 4. Future 3D wall-map work

`tcad/devsim/wall3d_*.py` and the pilot json were not edited (another agent works there). When the 3D wall map is built it must adopt the same stack:

- split `gate_ox` into an IL region (SiO2, eps 3.9, 0.35 nm, adjacent to the silicon) and an HfO2 region (eps 25, 1.987 nm), reading both from `vtrim.experiments.gate_stack.gate_stack`, and read eps from `configs/materials` instead of the pilot json;
- the mesh must resolve a 0.35 nm layer (about 1/7 of the gate oxide) with at least two cells; the pilot meshes (the cross-check used h = 2 nm) cannot, and the layer thickness drives the result, so a layer-resolution study is needed;
- the gate EOT, and so psi_eff, alpha_g and the K_3D to K_F1 ratio, change. The 2D F1 sensitivity above (K +32%, alpha_g -0.7%) is indicative only; the 3D value must be recomputed, not scaled;
- the frozen F1 references in `wall3d_pilot_config.json` (`alpha_g_F1`, `dpsi_dVtrim_F1`) and every Tier P comparison against them used the single-layer F1. Both sides were single-layer, so the existing 3D-versus-F1 ratios are internally consistent, but they no longer compare against what `build_mapping()` returns on main. The ratios must be recomputed after both sides move;
- stage 2 two-tier (A-063 item 8) states the same simplification and should reference A-064 when it moves.

The M1 table keeps its own z-y stack (IL 1.0 nm, HZO 3.0 nm, 1.5 nm no-film SiO2). It is a gate-stack film model whose scope excludes the wall; it was not changed and its hash is unchanged. If M1 is ever regenerated on the config stack, the table hash and the route P pre-registration would have to change together, which is a separate decision.

## 5. Limitations

- The 0.35 nm IL is assumed (A-064): it is the config parameter `<id>.logic_interlayer_thickness` (no registry entry; the registry gives EOT only).
- The IL permittivity follows `configs/materials/sio2.yaml`; sweeping `eps_r_sio2` in E01/E03 moves the IL and the isolation oxide together.
- HfO2 permittivity 25 at 2 nm is a bulk value; ultrathin values are process dependent (config note).
- The IL conforms around the channel on every gate-facing side; interface charge, dipoles, the IL in the wall and the metal-dielectric work-function stack are not modelled.
- F1 K stays unvalidated (`unvalidated_mapping`); the route P failure for single-sided films (#52) is untouched by this change.
- Development runs only; none is production evidence.
