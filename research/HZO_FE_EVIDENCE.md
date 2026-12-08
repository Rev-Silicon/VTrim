# HZO Ec±, Ps and NLS kinetics: literature evidence for H-10

**Tier 2. Lead approval needed before any value below goes into `configs/`.** This file proposes values; it edits no config. Fidelity context: these feed F1/F2 sensitivity inputs, not calibrated F3 results. Nothing here is measured on a VTrim device.

**Question.** Four entries in `configs/materials/hzo.yaml` are `unresolved`: `hzo.coercive_field_positive`, `hzo.coercive_field_negative`, `hzo.saturation_polarization`, `hzo.switching_time_constant`. They block E02 and E09. This pass collects published HZO measurements (about 5 to 10 nm, TiN-containing stacks where possible) to anchor them. The new registry rows are in `research/parameter_registry.csv` (`added_by` = `researcher_hzo_2026-12-07`).

## Source inventory and reading depth

| Key | Source | Access | Read |
| --- | --- | --- | --- |
| Chouprik 2023 | Nanomaterials 13(23):3063, doi:10.3390/nano13233063 | CC BY 4.0, PMC10708351 | Full text |
| Kondratyuk 2022 | Nanomaterials 12(23):4126, doi:10.3390/nano12234126 | CC BY 4.0 | Full text (Table 1 re-read from the page) |
| Koroleva 2022 (existing row) | ACS Omega 7:47084, doi:10.1021/acsomega.2c06237 | PMC9773930, open licence | Full text, retention and imprint sections |
| Siannas 2022 | Commun. Phys. 5:178, doi:10.1038/s42005-022-00951-x | Open access | Full text |
| Xu 2024 | J. Appl. Phys. 136:104101, doi:10.1063/5.0218693 | Publisher page; licence not confirmed | Full text of the minimal page; no numeric fit values in text |
| Lancaster 2022 | arXiv 2312.08956 (APL 120:022901 per listing) | arXiv | Full text, no numeric fit values |
| Koduru 2025 | arXiv 2506.06222 (preprint) | CC BY 4.0 | Section VI and abstract |
| Alessandri 2018 (existing row) | IEEE EDL, doi:10.1109/LED.2018.2872124 | Author copy at strand.nd.edu | Values (Ps 26.4 uC/cm^2, tau 236 ns, Ea 2.42 MV/cm, exponents 3.73 and 2.06) were read from that copy in this pass. The reviewer's later fetch of the same URL returned 404, so they are not independently re-verified; confirm against the IEEE version |
| Park 2026 | Nat. Commun., doi:10.1038/s41467-026-78705-4 (resolves in Crossref, issued 2026-10-29, CC BY) | Open access | **Abstract only** (body did not render) |
| Peng 2025 | arXiv 2508.01707 (TiN/HZO/TiN, 5/9/20 nm) | arXiv | Full text, but only qualitative thickness trends and figures; no Ec numbers in text |
| Chiang 2025, Liang 2026, Jadhav 2025 | arXiv 2507.12353, 2602.02957, 2510.27095 | arXiv | **Abstract only**; no stack or fit numbers in abstracts |

Count: 7 full-text sources contribute numbers or statements; 1 abstract-only source contributes numbers (Park 2026); 3 abstract-only sources contribute none.

## 1. Coercive field Ec+, Ec-, asymmetry and thickness dependence

Fields below are applied voltage divided by nominal HZO thickness unless noted. Series dielectric layers (WOx, TiO2, SiO2) make the true HZO field larger.

| Stack | t (nm) | Ec+ (MV/cm) | Ec- (MV/cm) | Centre (Ec+ + Ec-)/2 | Source and locator | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| W/WOx/HZO/TiN-Al, type 1 | 10 | 1.1 | -1.0 | +0.05 | Chouprik 2023, Sec. 3 text on Fig. 1b,c | Experimental, full text |
| Same, type 2 | 10 | 1.3 | -1.2 | +0.05 | Same | Experimental, full text |
| W/HZO/TiN-Al | 10 | 1.0 | -1.1 | -0.05 | Kondratyuk 2022, Sec. 2 | Experimental, full text |
| TiN/HZO/TiN, no TiO2 inset (existing derived rows) | 10 | 1.50 | -0.97 | +0.265 | Koroleva 2022, Fig. 4d, graph-read | Experimental, graph-read by earlier pass |
| Plasma-engineered TiN/HZO/TiN | 5 | Ec = 0.62 (magnitude) | | | Park 2026, abstract | Experimental, **abstract only** |
| TiN/HZO/p-Ge (MFS, waked-up) | 5 | Vc about 1 V, so about 2.0 | | | Siannas 2022, Results text | Experimental, approximate, MFS |

- **Spread.** The same nominal 10 nm HZO gives 1.0 to 1.5 MV/cm. Two nearly identical W/TiN stacks differ by 0.2 MV/cm (Chouprik 2023), which is a floor for sample-to-sample spread. The 5 nm TiN device in Park 2026 reports 0.62 MV/cm, much lower than 10 nm values, so Ec is not simply rising as thickness falls.
- **Asymmetry and imprint.** The centre of the loop is within about +/-0.05 MV/cm in three W-containing stacks (opposite sign in Kondratyuk 2022), and +0.265 MV/cm in the TiN/TiN loop read from a figure. Koroleva 2022 (full text) states the internal field falls as the TiO2 inset thickens, and that imprint is the root of retention loss there. Epitaxial PLD HZO has an as-grown imprint below 0.4 MV/cm (existing registry row).
- **Thickness law.** Existing registry row: slope -0.61 for epitaxial PLD HZO (2.3 to 37 nm). Koduru 2025 reports about -0.5 for corrected data across doped HfO2 below 100 nm (preprint), and notes that epitaxial films approach -2/3. A reported rise to about -1.75 MV/cm at 5 nm or less appears in the introduction of a 2023 TED paper (Yu et al., doi:10.1109/TED.2023.3270397) as a statement about earlier work; the primary source was not read, so it is **unverified** and not tabulated. The Siannas 2022 text states that films of 4 nm and thinner behave as a normal dielectric, and 5 nm films show pinched loops before wake-up.
- **Not found.** No peer-reviewed table of Ec+ and Ec- versus thickness for ALD TiN/HZO/TiN at 5, 7, 10 nm was retrieved in full text. Lyu et al. (VLSI 2019, Purdue-hosted PDF) gives Pr and Ec versus thickness for WN and TiN electrodes only as figures. Peng 2025 (arXiv 2508.01707) has P-E loops at 5, 9, 20 nm in figures; read them from the figure for numbers.

## 2. Saturation versus remanent polarization

| Quantity | Value (uC/cm^2) | Stack | Source and locator | Note |
| --- | --- | --- | --- | --- |
| Ps from NLS fit | 26.4 | W/HZO(8 nm)/W | Alessandri 2018, Fig. 4 caption (existing row) | Amplitude of the switchable swing, from the P(t) fit with limits -Ps to +Ps |
| 2Pr | 31.5 | TiN/HZO(5 nm)/TiN | Park 2026, abstract | Abstract only; so Pr about 15.8 if symmetric |
| 2Pr | about 28 | TiN/HZO(10 nm)/TiN | Koroleva 2022, Fig. 4b (existing row) | Pr about 14 |
| Pr (convention not stated) | 25 | W/HZO(10)/TiN | Kondratyuk 2022, Sec. 2 | Unverified whether 2Pr |
| Pr (convention not stated) | 26 and 20 | W/WOx/HZO(10)/TiN | Chouprik 2023, Sec. 3 | Same convention issue |
| Pr lower bound | >20 after correction | TiN/HZO(5 nm)/Ge MFS | Siannas 2022 | MFS, not MFIS |

- No retrieved source reports Ps and Pr measured on one film in a way that gives a clean ratio. HZO loops that saturate at about 2 to 3 times Ec have little extra switchable charge above Pr, so Ps and Pr coincide within the spread of the sources, but that statement is an inference, not a measured ratio.
- **Convention risk.** The sources split between a half-swing (Ps, Pr) and a full swing (2Pr). The Ps = 0.264 C/m^2 amplitude is a half-swing; reading a 25 or 26 uC/cm^2 "Pr" as 2Pr would give 0.125 to 0.13 C/m^2, a factor of two lower. This must be resolved before E02 uses a single number.

## 3. NLS kinetics: tau and field dependence

| Parameter set | Form | Values | Stack | Source and locator |
| --- | --- | --- | --- | --- |
| Merz-type fit | tau = tau_inf*exp((Ea/E)^alpha) | tau_inf = 236 ns, Ea = 2.42 MV/cm, alpha = 3.73, stretch 2.06; 0.8 to 2 V, 200 ns to 7.6 ms | W/HZO(8)/W | Alessandri 2018, Fig. 4 (existing rows) |
| Exponential-in-field fit | t = t_inf*exp(alpha/E) = t_inf*exp(V_alpha/V_set) (the paper prints Eq. 6 as exp(V_set/V_alpha); see correction below) | Classical NLS: t_inf = 1e-10 s, alpha 10 to 15 MV/cm. Lorentzian NLS: t_inf = 1e-10 s, alpha = 13 MV/cm. General model: t_inf = 4e-10 s, alpha 18 to 20 MV/cm | W/HZO(10)/TiN-Al, 25 C | Kondratyuk 2022, Table 1 |
| Lorentzian position | Mean switching time | 20 ns at -2.5 V; 2 ns at -5 V (extrapolated above breakdown 4.7 to 4.8 V); Gamma = 0.8 for flat-distribution decay, dimension n = 1 | Same | Kondratyuk 2022, Sec. 3.1 |
| Lorentzian in log t | f(log tau) with centre log tau1 and half-width omega | Measured 100 to 300 K; no numbers in text, values only in figures: **unverified** | TiN/HZO(10)/TiN, ALD 250 C, 400 C anneal, about 2 nm interfacial layer | Xu 2024 |
| Lorentzian in log t | S = 1/2 -/+ (1/pi)atan((log tmean - log t)/Gamma) | 0.5 us to 10 ms pulses, +/-1.5 to 5.4 V; no fit values in text: **unverified** | TiN/HZO(12)/Al2O3(2)/TiN | Lancaster 2022 |

- **Correction (2026-12-07, wiring check).** Kondratyuk 2022 Sec. 3.1 Eq. 6 is printed as t_Lorentz = t_inf*exp(V_set/V_alpha) (MDPI HTML MathML, numerator V_set), and Eq. 5 as log t_Lorentz ~ alpha/E (alpha: activation field). The printed Eq. 6 would make t grow with voltage and gives t < t_inf for the negative V_set used. The alpha/E form matches Eq. 5, alpha = 13 MV/cm (V_alpha about 13 V at 10 nm), and the quoted 20 ns at 2.5 V and 2 ns at 5 V (0.1 ns*exp(13/2.5) = 18 ns; exp(13/5) gives 1.3 ns). VTrim uses the alpha/E form; the printed-typo reading is inferred, not confirmed by the authors. Table 1 (Sec. 3.3), row 2 (NLS with Lorentzian distribution): t_inf = 1e-10 s, alpha = 13 MV/cm, HZO 10 nm. Row 1 classical NLS: 1e-10 s, 10 to 15 MV/cm; row 3 general model: 4e-10 s, 18 to 20 MV/cm.
- **Incompatibility.** tau_inf is 236 ns in one parameterisation and 0.1 to 0.4 ns in another, and alpha differs between 3.73 (exponent) and 13 MV/cm (field scale). The sets describe different equations. Take tau_inf, Ea and the exponents together from one fit, never mix them.
- **Distribution shape.** Kondratyuk 2022 concludes that the Lorentzian-in-log-time form is the most convenient fit, but that the physics behind its long-time tail is unclear. Liang 2026 (abstract only) argues that NLS assumes a constant field and fails under time-varying waveforms. Treat NLS as an empirical fit.
- **Speed context.** A mean switching time of 20 ns at 2.5 MV/cm in a 10 nm film is a measured value, but the paper corrects the data for charge injection and pulse trails. Chiang 2025 (abstract only) reports a material limit of about 210 ps in polycrystalline HZO nanocapacitors.
- **Gap.** No TiN/HZO/TiN fit with numeric tau(E) was found in full text. The Park 2026 body (5 nm TiN, NLS extrapolated to sub-ns) is the likeliest place; its abstract carries no numbers.

## 4. Wake-up, fatigue and retention (brief)

- **Wake-up shifts every value above.** The cited loops were measured after 1e5 cycles (Koroleva 2022 at 3 MV/cm with 3 us pulses; Chouprik 2023 and Kondratyuk 2022 at 3 V with 10 to 100 us pulses). Siannas 2022 reports pinched pristine loops at 5 nm that open with cycling, saturating after about 160 cycles in their model, and attributes the opening to charge injection and trapping that screen the depolarization field (LGD analysis).
- **Switching speed also changes with wake-up.** Kondratyuk 2022 refreshes the film before each point; Lancaster 2022 shows a 1 us pulse train at 4.8 V can wake up a 12 nm film while a standard 6.5 V protocol is the reference. For VTrim, wake-up state should be a stated input, not an assumption of "fresh".
- **Retention.** Koroleva 2022 (full text) finds retention at 85 C is dominated by imprint and that the depolarization contribution is insignificant in their TiN/TiO2/HZO/TiN capacitors. That is MFM; it does not carry over to MFIS.
- **Fatigue.** Park 2026 abstract claims no hard breakdown through 1e12 cycles (abstract only). The registry already holds endurance rows.

## 5. Depolarization in MFIS (brief)

- No MFIS retention number was obtained. Siannas 2022 (MFS on Ge) concludes that depolarization fields stabilise a paraelectric phase and cause pinched loops below 10 nm, and that interface states screening the field restore loops after cycling. The same paper's modelling uses D_it of about 1.4e13 eV^-1 cm^-2 for Ge, which is not transferable to a Si/SiO2 interface.
- Kondratyuk 2022 reports a depolarization field near 1.2 MV/cm for a single-domain 10 nm film with a W/TiN pair (text; simulation of the model, not a measurement).
- The existing F1 stack is the relevant case for VTrim; MFIS retention remains **unverified** from literature in this pass.

## Recommendations for the four config entries

All four stay `assumed` (literature-anchored sweeps) until the lead approves. None is a measured value for our device.

| Entry | Proposed value or sweep | Classification | Basis and caveat |
| --- | --- | --- | --- |
| `hzo.coercive_field_positive` | Nominal 1.1e8 V/m; sensitivity range 0.6e8 to 1.5e8 V/m | assumed, literature-anchored | 10 nm values 1.0 to 1.5 MV/cm (3 full-text sources); the low end is a 5 nm abstract-only value. The current sweep of 0.8e8 to 2.0e8 in the config covers all but the 0.62 MV/cm point |
| `hzo.coercive_field_negative` | Nominal -1.0e8 V/m; sensitivity range -1.5e8 to -0.6e8 V/m | assumed, literature-anchored | Keep as an independent signed branch. Imprint (centre of the loop) range -0.05 to +0.27 MV/cm; sign depends on stack and history. Using Ec- = Ec+ - 2*offset-type rules would mis-state the evidence |
| `hzo.saturation_polarization` | Nominal 0.20 C/m^2 (an unsourced midpoint, not a measured or fitted value); range 0.125 to 0.27 C/m^2 | assumed, literature-anchored | Half-swing for 10 nm class; 0.264 is W/W NLS fit, 0.14 is a TiN half-swing, 0.158 is a 5 nm TiN half-swing (abstract only). The lower bound 0.125 covers the case where the 25 and 26 uC/cm^2 values are 2Pr; if they are half-swing values the range narrows to 0.14 to 0.27. Resolve the Pr versus 2Pr convention first |
| `hzo.switching_time_constant` | Do not set a stand-alone tau. Use the Alessandri set (tau_inf 236 ns, Ea 2.42 MV/cm, exponent 3.73) as one joint option, and the Kondratyuk set (t_inf 0.1 ns, alpha 13 MV/cm) as a separate, incompatible option | assumed | Two parameterisations differ by three orders of magnitude in tau_inf; no TiN/HZO/TiN numeric fit is available. A pulse-length sweep of 1 ns to 10 us covers both |

## Open issues

1. Pr versus 2Pr convention in Kondratyuk 2022 and Chouprik 2023 (checked the text; not stated).
2. Park 2026 body (Ec, tau, NLS fit for 5 nm TiN) is unread (abstract only).
3. Primary source for the -1.75 MV/cm rise at 5 nm is unread (Lyu et al. VLSI 2019 is a candidate; its numbers sit in figures).
4. Numeric log tau1 and omega for TiN/HZO/TiN (Xu 2024, Lancaster 2022) are only in figures or supplement.
5. MFIS retention and depolarization data on Si with a SiO2 interlayer are not retrieved.
6. Imprint sign and size depend on stack and cycling history; no time-dependent dataset was found.
7. Measurement temperature is unstated in most loops; Kondratyuk 2022 and Xu 2024 have temperature-resolved kinetics, only qualitatively read.
8. Nominal-thickness fields ignore series layers; true fields in HZO are larger by the interlayer drop.

## Query log

Web searches: NLS Lorentzian log tau and Merz activation field in HZO/TiN; Ec thickness dependence and Ec+/Ec- imprint in TiN MFM; Kay-Dunn scaling; wake-up and oxygen vacancy; MFIS retention and depolarization; NLS activation field TiN/HZO/TiN. Pages read via direct HTML or PDF text extraction; every number above was seen in that text.
