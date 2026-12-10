# Parameter research plan

> **Status: v0.1, 5 Dec 2026, planning only.** Task breakdown for the 64 values in `configs/**` (all unresolved at planning time; 57 now wired, 54 from the H-10 proposal and HZO Ec+, Ec− and Ps from PR #49; 7 remain unresolved). Contains no parameter values. Part of the [knowledge base](../docs/KNOWLEDGE_BASE.md). Proposed owner: Codex researcher role (local branch docs/h10-parameter-evidence in progress; owner decision pending) for the [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md) research (`agents/researcher.md`); nothing here has been executed.

## 1. Recount (from `configs/**`, 5 Dec 2026)

Every `parameter_id` entry has `classification: unresolved`, `value: null`, `source: null`.

| File | Count | Parameters |
|---|---|---|
| `configs/devices/B0.yaml` | 9 | channel_width, channel_thickness, sheet_count, sheet_pitch, channel_length, logic_dielectric_eot, logic_dielectric_physical_thickness, inter_tier_spacing, isolation_thickness |
| `configs/devices/B1.yaml` | 9 | same nine |
| `configs/devices/B2.yaml` | 12 | the nine plus hzo_thickness, trim_logic_separation_dielectric, trim_electrode_work_function |
| `configs/devices/V1.yaml` | 12 | same twelve as B2 |
| `configs/devices/V2.yaml` | 12 | same twelve as B2 |
| `configs/devices/UB.yaml` | 0 | no parameters (ideal bound) |
| `configs/materials/hzo.yaml` | 7 | relative_permittivity, remanent_polarization, coercive_field_positive, coercive_field_negative, saturation_polarization, switching_time_constant, thickness_nominal |
| `configs/materials/hfo2.yaml` | 1 | relative_permittivity |
| `configs/materials/si.yaml` | 1 | relative_permittivity |
| `configs/materials/sio2.yaml` | 1 | relative_permittivity |
| **Total** | **64** | 54 device + 10 material |

H-10 in OPEN_QUESTIONS cites 54 (devices only); the true count is 64 (54 device + 10 material). OPEN_QUESTIONS.md is owned by Codex and is not edited here; the correction is pending with that owner. `configs/experiments/E01–E10.yaml` hold no parameter entries (E06 has `samples: null`, `success_thresholds: null`). `configs/circuits/` and `configs/calibration/` are empty.

The 28 rows at planning time (79 data rows now) in [parameter_registry.csv](parameter_registry.csv) were not wired at planning time; the H-10 proposal inputs have since been wired into configs (69 of 70 values at the time; 74 of 75 at 322963b after the A-064 interlayer values, #76; after the 2026-12-07 sheet-pitch, work-function and kinetics wiring; 1 remains unresolved, the stand-alone HZO tau).

## 2. Groups and priority

Priority = effect on the conclusions if the value is wrong, not effort. P1 first.

### G1 CFET geometry (54 of the 64 values; P1)

The nine shared device parameters across B0, B1, B2, V1, V2 (45 entries: 5 variants x 9) plus the 3 trim-stack values for each of B2, V1 and V2 (9 entries) make 54. A single sourced set should feed all variants, so the research is about **12 distinct parameters**, not 54. Group totals: G1 54 + G2 7 + G3 3 = 64.

| Distinct parameter | Variants | Linked ids | Notes |
|---|---|---|---|
| channel_width, channel_thickness, sheet_count, sheet_pitch, channel_length | all | Q-DEV-02, H-10 | one reference node or one stated scenario; no fabrication node is chosen |
| logic_dielectric_eot, logic_dielectric_physical_thickness | all | Q-DEV-02, Q-FE-02 | EOT and physical thickness must be consistent with the dielectric permittivity used |
| inter_tier_spacing, isolation_thickness | all | Q-DEV-05 | controls the off-diagonal terms of K |
| hzo_thickness | B2, V1, V2 | Q-FE-06, Q-PRC-01 | must match the HZO source stack in G2 |
| trim_logic_separation_dielectric | B2, V1, V2 | Q-PRC-02 | wall construction; mentor input (MENTOR_QUESTIONS) |
| trim_electrode_work_function | B2, V1, V2 | none yet | unit is volts; electrode material not chosen. New question needed |

Topology, tier order and trim segmentation (H-08) change which variants exist; resolve before fixing G1.

### G2 HZO material (7 values; P1)

| Parameter | Linked ids | Notes |
|---|---|---|
| relative_permittivity, remanent_polarization, saturation_polarization | Q-FE-02, Q-FE-05, H-10 | take from one coherent stack; registry already mixes sources |
| coercive_field_positive, coercive_field_negative | Q-FE-05, Q-DEV-04 | asymmetry is itself a result; set the depolarization bound |
| switching_time_constant | Q-FE-03 | temperature of the source data is open |
| thickness_nominal | Q-FE-06, Q-PRC-01 | pair with G1 hzo_thickness |

Rule: do not mix values from different films (different electrodes, thickness or anneal) without recording the mixture as a scenario (SCIENTIFIC_RISKS R-11).

### G3 Semiconductor and dielectric physics (3 values in configs; P2, plus gaps)

| Parameter | Linked ids | Notes |
|---|---|---|
| si, sio2, hfo2 relative_permittivity | Q-FE-02 | current registry rows cite theses; seek primary measurements |
| Not in configs yet: channel doping, carrier density and screening model, work functions, mobility, temperature dependence | Q-DEV-03, A-003 | needed once screening studies and DEVSIM begin; add rows rather than assuming |

### G4 Variability (0 values in configs; P1 for E08)

None of these exist as config entries yet. They must be added as unresolved rows, never as plausible defaults.

| Parameter | Linked ids | Notes |
|---|---|---|
| A_VT for n and p nanosheet/CFET devices, or a sigma sweep range | Q-DEV-01, A-036 | the central scale of the problem; if no source exists, run a stated sweep and say so |
| Local vs global split | VALIDATION §8 | covariance specification is already documented |
| n to p correlation | VALIDATION §8, A-036 | vertical stacking may correlate n and p |
| Retention and imprint scenario ranges | Q-FE-07, A-018 | scenario parameters only |

### G5 Circuit (0 values in configs; P2)

| Parameter | Linked ids | Notes |
|---|---|---|
| VDD, VCM, temperature corners | Q-CIR-03, A-059 | currently assumed in code and level-1 cards (synthetic) |
| Load capacitance, device sizing, clock period or sampling time | A-059, H-08 | assumed in `src/vtrim/circuit/strongarm.py`; tied to topology |
| Model card source | Q-CIR-01..04 | licensing decides what may be committed |
| Programming pulse amplitude and width | Q-PRC-01 | against logic-dielectric limits |

## 3. Per-parameter record

Each resolved parameter gets one record (CSV row in the registry plus a note where needed):

| Field | Rule |
|---|---|
| name | stable `parameter_id` (permanent) |
| symbol | as used in docs |
| value or range | numeric, or an explicit range |
| SI unit | SI internally; conversions only at user-facing boundaries |
| primary source | the original measurement or standard, not a summary |
| DOI or URL | verified; never guessed |
| conditions | temperature, stack, electrodes, thickness, anneal, frequency, extraction method |
| applicability | where it may and may not be used |
| uncertainty | stated, or `null` with a reason |
| confidence | high / medium / low, with the reason |
| classification | one of: `literature-sourced`, `assumed scenario`, `synthetic fixture`, `numerically verified`, `experimentally calibrated`, `unresolved` |
| approval status | `unapproved`, `approved by <person, date>`, or `rejected`. **Mentor or lead approval is never recorded unless it was actually given.** |

The existing registry columns (`classification`, `source_doi`, `figure_or_table`, `temperature_K`, `sample_geometry`, `extraction_method`, `applicability`, `uncertainty`, `added_by`) cover most fields. Adding confidence and approval status is a schema change to be proposed separately; this plan does not change schemas.

## 4. Task breakdown

| Task | Output | Depends on | Role |
|---|---|---|---|
| P-01 Choose the reference geometry source or declare a scenario | one decision note | H-08, Q-DEV-02 | researcher, then human |
| P-02 Source G1 distinct parameters | registry rows | P-01 | researcher |
| P-03 Source one coherent HZO set (G2) | registry rows with conditions | Q-FE-05, Q-FE-06 | researcher |
| P-04 Primary permittivities for Si, SiO2, HfO2 | registry rows | Q-FE-02 | researcher |
| P-05 A_VT search or declared sigma sweep | rows or a documented absence | Q-DEV-01 | researcher |
| P-06 Circuit ranges and model-card licensing | rows and a licensing note | Q-CIR-01..04 | researcher |
| P-07 Wire approved rows into configs | PR changing `classification` | approval, H-10 | engineer, human review |
| P-08 Retention and imprint scenario ranges | scenario rows | Q-FE-07 | researcher |

Order: P-01, P-03 and P-05 first, because they set the scale of the answer. P-07 only after a human approves the rows. Every row needs a verified DOI or URL. If a value cannot be found, the parameter stays `unresolved` and the dependent claim stays a scenario.
