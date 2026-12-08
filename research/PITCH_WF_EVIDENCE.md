# Sheet pitch and B2 trim-electrode work function: literature evidence for H-10

**Tier 2. Lead approval needed before any value below goes into `configs/`.** This file proposes values and edits no config. Fidelity context: F1/F2 sensitivity inputs, not calibrated F3. Nothing here is measured on a VTrim device. Registry rows: `research/parameter_registry.csv`, `added_by` = `researcher_pitchwf_2026-12-07`.

**Question.** Six entries in `configs/devices/` are `unresolved`: `b0.sheet_pitch`, `b1.sheet_pitch`, `b2.sheet_pitch`, `v1.sheet_pitch`, `v2.sheet_pitch`, and `b2.trim_electrode_work_function`. (`v1`/`v2` already carry 4.15 V from Baumgarten 2024.)

## Source inventory and reading depth

| Key | Source | Access | Read |
| --- | --- | --- | --- |
| Lee 2022 | Nanomaterials 12:3349, doi:10.3390/nano12193349 | CC BY 4.0 (PMC9565639) | Full text, Table 1 only (via page fetch) |
| Kuang 2023 | Electronics 12:3419, doi:10.3390/electronics12163419 | CC BY | Full text, Table 1 and Sec. 2.1 (via page fetch) |
| Horiguchi 2022 | imec web article, 11 Feb 2022 | Public web page | Full article; one sentence is relevant |
| Cheng 2025 | arXiv 2503.06448 | arXiv licence | Full text, Table I (read from PDF text) |
| Kola 2025 | Nanomaterials 15:1306, doi:10.3390/nano15171306 | Open access, licence not named in text read | First 100k characters; Table 1 was an image and was **not read** |
| Zhang 2024 | Natl. Sci. Rev. 11:nwae008, doi:10.1093/nsr/nwae008 | CC BY 4.0 | Full text; gives no numeric sheet spacing or WF |
| IRDS More Moore 2022 | irds.ieee.org PDF | IEEE copyright; personal use permitted, redistribution needs permission | Full text; no numeric sheet pitch (see below) |
| Xu 2017 | Nanoscale Res. Lett. 12:311, doi:10.1186/s11671-017-2068-y | CC BY 4.0 | Full text |
| Calzolari 2021 | arXiv 2102.08646 | arXiv | Full text |
| Prodhomme 2011 | arXiv 1112.2163 | arXiv | Full text |
| Kajiwara 2007 | Appl. Phys. Lett. 91:112105, doi:10.1063/1.2783472 | Paywalled | **Abstract only** |
| Jiang 2006 | MRS Proc. 917:E12-01, doi:10.1557/PROC-0917-E12-01 | Paywalled | **Abstract only** |
| Loubet 2017, Baumgarten 2024 | existing registry rows (H-10 pass) | n/a | **Not re-read in this pass**; carried from the earlier row |

Count: 8 sources read in full text or the relevant tables contribute numbers (Lee, Kuang, Horiguchi, Cheng, Kola partial, Xu, Calzolari, Prodhomme); 2 full-text sources contribute no numbers (Zhang, IRDS); 2 abstract-only sources contribute numbers (Kajiwara, Jiang); 2 existing rows were not re-read.

## 1. sheet_pitch (B0, B1, B2, V1, V2)

**Status in configs.** `sheet_count` is 1 in all five variants, so `sheet_pitch` is unused today. It matters only for the three-sheet sensitivity case. All five variants share the same dielectric (2.337e-9 m) and sheet thickness (5e-9 m), so one value serves all five.

**Evidence (all relate center-to-center pitch = sheet thickness + open vertical space).**

| Source | Sheet t | Vertical space | Implied pitch | Type |
| --- | --- | --- | --- | --- |
| Lee 2022, Table 1 | 5 nm | 10 nm | 15 nm | TCAD input |
| Kuang 2023, Table 1 | 5 nm | 10 nm | 15 nm | TCAD input |
| Loubet 2017 (existing row) | 5 nm | 10 nm | 15 nm | measured stack, per earlier pass |
| Cheng 2025, Table I | 5 nm | 9 nm | 14 nm | layout rule, preprint |
| Horiguchi 2022 | n/a | 13 nm reduced to 7 nm | n/a | imec process study; reference planes not defined |

- **Derivable from config.** pitch = t_sheet + 2*(t_ox + t_metal) with t_ox = 2.3372 nm (derived config value) and t_metal = 3 nm. That gives 15.67 nm. The 3 nm metal envelope is an H-10 assumption (`research/h10_proposed_parameters.json`, `logic_gate_metal_envelope_m`) with no registry source, so the derived value inherits that weakness. The same expression reproduces the existing `inter_tier_spacing` (5 + 10 + 2*5.337 = 25.674 nm). Row: `nanosheet.pitch.vtrim_geometry_derived`, classification `derived`.
- **IRDS.** The 2022 More Moore text states qualitatively that spacing between stacked devices "needs to kept smaller" while leaving "adequate space for the gate dielectric and Vt-tuning work function metals" (Sec. 4.2.7). It gives no number in the extracted text. Tables embedded as images were not checked, so a numeric IRDS pitch is **unverified, not absent**.
- **Lower bound.** The dielectric alone needs 2*2.337 = 4.67 nm of open space. With the 7 nm imec space the pitch is 12 nm and the metal fill is 2.3 nm; whether that works as a work-function metal is not established here.

**Proposal.** Nominal 1.5e-8 m, `assumed` (literature-anchored: 5 nm sheet plus 10 nm space; Lee, Kuang and Loubet share one convention, so they are not three independent confirmations). Cross-check: config-derived 1.567e-8 m, within 0.7 nm. Sensitivity range 1.2e-8 to 2.0e-8 m (low end from 5 nm + 7 nm imec space, where Horiguchi's reference planes for "spacer" are undefined, so 1.2e-8 is itself uncertain; the config's current 1.3e-8 low bound would exclude it). Enforce pitch >= t_sheet + 2*t_ox + minimum metal fill in the mesh builder.

**Caveat on definitions.** Lee's TSP and Kuang's "vertical channel space" were not verified as open gaps. Kuang's text never defines it, and Lee's page text could not be retrieved. If either is a center-to-center pitch, the 15 nm pitch derived from them is wrong. Cheng's 9 nm and Horiguchi's 13 to 7 nm also lack verified reference planes.

**Caveat.** Most sources are TCAD inputs, not measurements. No source here reports a measured sheet pitch for a CFET stack with a 2.3 nm dielectric.

## 2. b2.trim_electrode_work_function

**Reference-frame warning.** Values below mix vacuum work functions (UPS, DFT) and effective work functions (from flat-band voltage, referenced to the Si band edges on a dielectric). Fermi-level pinning and interface dipoles (oxygen vacancies at metal/HfO2 interfaces) move the effective value by several hundred meV from the vacuum value. The sample also depends on N/Ti ratio and oxidation. They must not be mixed in a single flat-band model without a defined reference.

| Material | Value (V = eV/q) | Kind | Source and locator | Evidence |
| --- | --- | --- | --- | --- |
| TiN, bare | 4.50 | vacuum, UPS | Xu 2017, Results text, Fig. 3a | Experimental, full text |
| TiN | 4.7 typical, 4.1-5.3 range | vacuum, review statement | Calzolari 2021, Introduction | Review in preprint |
| TiN(111) / (100) / (110) | 4.67 / 2.96 / 3.17 | vacuum, DFT | Calzolari 2021, Sec. on surface termination | Simulation |
| TiN on HfO2, ideal | about 5.0 (4.9-5.2) | effective, ab initio | Prodhomme 2011, abstract and text; experimental C-V spread 4.2-4.9 | Simulation, ideal stack |
| TiN, CFET n-FET | 4.45 (4.53 <200>, 4.33 <111>) | effective, TCAD input | Kola 2025, Sec. 2 WKF paragraph | Simulation input |
| TiN/ALD-HZO interface | 4.15 | effective | existing row Baumgarten 2024 (Fig. 5b, Eq. 5), not re-read | Per earlier pass; stack-specific, oxygen-poor |
| TaN on HfO2 | 4.6 | effective, C-V | Kajiwara 2007, abstract | Experimental, **abstract only** |
| W on HfO2 | 4.84 (W/SiO2 4.67, W/SiON 4.60) | measured from Vfb | Jiang 2006, abstract | Experimental, **abstract only**; authors attribute to extrinsic pinning |

- **Spread.** TiN effective WF on HfO2-like stacks spans 4.15 (HZO interface) to about 5.0 eV (ideal), and experimental C-V spreads 4.2 to 4.9 eV. The variation across process conditions exceeds the difference between candidate metals.
- **Thickness effect.** Xu 2017 reports the UPS-apparent TiN WF falls as HfO2 thickens, attributed by the authors to UV-activated oxygen vacancies. This is a measurement artefact warning for UPS-based values under thick HfO2.
- **Not found.** No full-text measurement of effective WF for a TiN, W or TaN electrode directly on **HZO** other than the Baumgarten row. No measurement for a nonpolar trim electrode on a thin dielectric in a nanosheet geometry.

**Proposal.** The B2 material is not chosen, so I propose two named cases, not one number.

- Nominal 4.5 V, `assumed`: a generic TiN effective WF consistent with Xu UPS (4.50), Kola (4.45), the lower half of Calzolari's 4.7 typical, and the middle of the experimental C-V range.
- Alternate for a matched comparison with V1/V2: 4.15 V, so B2 and V1 differ only by the polar versus nonpolar film. This is the value already wired for V1.
- Sensitivity range 4.15 to 4.85 V (adds TaN 4.6 and W 4.84 abstract-only values). The config's current sweep of 4.0 to 4.8 V does not cover W at 4.84.
- The ceiling of 4.85 V deliberately excludes the ab initio TiN value of 5.0 V (Prodhomme). That value is for a defect-free ideal stack, the authors state real values are usually at or below 5 eV, and measured C-V spreads end at 4.9 eV, so it is an upper idealisation, not a plausible process value.
- Run only differences between B2 and V1 or V2 as results. Absolute flat-band voltage needs the calibration listed as open in ASSUMPTIONS A-050.

## Not verified / open

- Loubet 2017 and Baumgarten 2024 values were taken from existing rows and not re-read.
- IRDS 2022 table images were not examined; Lee 2022 TSP definition and Kola 2025 Table 1 not read.
- Horiguchi 2022 states no reference planes for "spacer".
- Kajiwara 2007 and Jiang 2006: abstract only; extraction methods and process conditions unknown.
- Kadoshima 2003 (MRS 786, abstract states TaN about 4.4 eV after 400 C PMA) and Kita 2009 were read but not used: dielectric and metal not applicable.
- Intel RibbonFET, TSMC and Samsung IEDM nanosheet papers were not accessible in text; no measured foundry sheet pitch is recorded.
