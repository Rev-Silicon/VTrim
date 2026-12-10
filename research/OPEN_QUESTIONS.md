# Open questions

The research queue for VTrim. Each question is one that a research agent (Codex, role [`agents/researcher.md`](../agents/researcher.md)) or a teammate can answer from sources. Questions only a person can answer (organizer, mentor, team) are listed separately at the end.

## How to work a question

1. Pick an `open` question and set its status to `in progress (name/agent, date)`.
2. Research primary sources. Follow [`AGENTS.md`](../AGENTS.md): never invent values, DOIs or claims, and cite only what you opened.
3. Write the answer **under the question** in the "Answers" section using the template below, then set the status to `answered` or `blocked`.
4. Propagate the result:
   - Add parameter values to [`parameter_registry.csv`](parameter_registry.csv).
   - Add references to [`references.bib`](references.bib) and [`docs/REFERENCES.md`](../docs/REFERENCES.md).
   - Fix the doc listed in "Raised in" when your answer changes it.
5. One question per commit/PR, on a `docs/q-<id>` branch.

```
### Q-XXX-NN — answer (YYYY-MM-DD, who)
**Answer:** one or two sentences.
**Evidence:** [citation, DOI/URL, figure/table/page]
**Confidence:** high / medium / low, and why
**Changes made:** files updated
**Follow-ups:** new questions, if any
```

Priority: **P1** blocks a gate or a model, **P2** affects a figure or claim, **P3** is nice to have.

---

## Device & electrostatics (workstream A)

| ID | P | Question | Why it matters | Raised in | Status |
|---|---|---|---|---|---|
| Q-DEV-01 | P1 | Is there any measured Vth mismatch coefficient (A_VT, mV·µm) for GAA nanosheet or CFET devices, separately for n and p? | Sets the mismatch the trim must correct. None was found; without it, mismatch is an assumption. | [briefs/01](../briefs/01_cfet_and_mismatch.md), COMPACT_MODEL | open |
| Q-DEV-02 | P1 | What are the published nanosheet/CFET dimensions (sheet width/thickness, sheet pitch, inter-tier isolation, gate length) in IRDS tables and imec/IEDM CFET demos? | Fixes the sweep ranges in `configs/devices/*`. IRDS numbers are unverified. | ELECTROSTATICS §0 | open |
| Q-DEV-03 | P1 | How do second-gate/back-gate FeFETs bias the ferroelectric gate during read: grounded, floating or biased? | A floating trim electrode gives zero effect in 1D, so the read boundary condition is first order. | ELECTROSTATICS R-notes | open |
| Q-DEV-04 | P2 | Is the depolarization-limited trim bound ≈ Ec·t_f correct and stated in the literature for MFIS/MFM stacks? | Sets an analytic upper bound on trim range to check the solver against (extension PE-5). | ELECTROSTATICS | open |
| Q-DEV-05 | P2 | What inter-tier isolation materials and thicknesses do monolithic and sequential CFET demos report? | The off-diagonal coupling in K runs through this fill, so cross-talk depends on it. | ELECTROSTATICS R9 | open |
| Q-DEV-06 | P3 | What is the Gmsh citation DOI? | Reference completeness. | ELECTROSTATICS Sources | open |

## Ferroelectric / HZO (workstream B)

| ID | P | Question | Why it matters | Raised in | Status |
|---|---|---|---|---|---|
| Q-FE-01 | P1 | Are there sourced Landau–Khalatnikov coefficients (α, β, γ, ρ) for HZO, with their conventions and units? | Needed only if the optional LK backend is built. None were sourced. | FERROELECTRIC | open |
| Q-FE-02 | P1 | What are primary-measurement sources for the relative permittivity of Si, SiO2 and HfO2? The current rows cite TU Wien theses. | These feed every electrostatic solve. | parameter_registry.csv | open |
| Q-FE-03 | P2 | At what temperature were Alessandri 2018's switching kinetics (τ∞ 236 ns, E_a 2.42 MV/cm) measured? | The pulse model needs a temperature to stay applicable. | FERROELECTRIC, registry | open |
| Q-FE-04 | P2 | For spec ref [4], DOI 10.1109/TED.2025.3611907: is the first author Glasmann or Hacker, and what does the full text say about the multi-domain model? | Correct citation; possible model parameters. | FERROELECTRIC, REFERENCES | open |
| Q-FE-05 | P2 | What are the Preisach/multi-domain model details in Ni et al. 2018 and Deng et al. 2020: domain count, coercive-field distribution, NLS parameters? | Template for our domain sampling. Not read yet. | FERROELECTRIC | open |
| Q-FE-06 | P2 | What are the HZO crystallization anneal temperatures? Check that the "30 µC/cm²" value cited alongside them has the right unit. | Feeds process feasibility; a unit error risk was flagged. | PROCESS_INTEGRATION | open |
| Q-FE-07 | P3 | Is there retention or imprint data for HZO films ≤ 10 nm at 85–125 °C in a form usable as scenario parameters? | E09 drift scenarios. | FERROELECTRIC | open |

## Circuit & calibration (workstreams C, D)

| ID | P | Question | Why it matters | Raised in | Status |
|---|---|---|---|---|---|
| Q-CIR-01 | P1 | Can BSIM-CMG's `DELVTRAND` be set per instance in ngspice, and what are the signs of `DELVTRAND` and `delvto` for p-type devices? | This is how mismatch and trim get injected per transistor. A sign error flips the result. | COMPACT_MODEL, METHODOLOGY | answered (2026-12-09) for `DELVTRAND` on the ASAP7 cards, see Answers; `delvto` (BSIM3/4) not tested |
| Q-CIR-02 | P1 | Do the Ubuntu-apt and Windows ngspice builds support OSDI, and which ngspice version is needed to load BSIM-CMG 111.2.1? | Decides whether the BSIM-CMG path is usable in CI and on Windows. | COMPACT_MODEL | open |
| Q-CIR-03 | P1 | Do the ASAP7 v107 model cards run with the BSIM-CMG version available via OSDI? | The planned realistic model-card path. | METHODOLOGY | answered (2026-12-09): runs with caveats, see Answers |
| Q-CIR-04 | P2 | What are the licences of PTM cards, the BSIM-CMG use agreement and OpenVAF, and is OpenVAF still maintained? | Determines what can be committed and redistributed. | METHODOLOGY, COMPACT_MODEL | open |
| Q-CIR-05 | P2 | What write-verify scheme does Sharifi 2021 use for FeFETs (step sizes, verify reads, stop rules)? | Template for the calibration controller. | METHODOLOGY | open |
| Q-CIR-06 | P3 | Do DEVSIM wheels exist for Python 3.12 on Windows and Linux? | The optional transport backend. | ELECTROSTATICS | open |

## Prior art & industry (workstream E, rubric: innovation 20%, industry 15%)

| ID | P | Question | Why it matters | Raised in | Status |
|---|---|---|---|---|---|
| Q-PA-01 | P1 | Has Mattar et al. 2026 (arXiv:2610.05016) been peer-reviewed or published? What exactly was measured and what was simulated? | The closest prior art; judges may cite it. | PRIOR_ART §5.2 | open |
| Q-PA-02 | P2 | Does ferroelectric back-gate Vth tuning in FDSOI retain its state at zero bias, and for how long? | Separates VTrim from volatile back-gate tuning. | PRIOR_ART | open |
| Q-PA-03 | P2 | Is body-bias tuning effective at all in GAA nanosheet/CFET devices? Only FinFET patent claims were found. | Decides whether body-bias trim is a real competing baseline. | PRIOR_ART, INDUSTRY_RELEVANCE | open |
| Q-PA-04 | P3 | What is the DOI of Ravikumar's TDMR paper? | Reference completeness. | REFERENCES | open |
| Q-PA-05 | P3 | Was Pesic et al. 2021, "Variability sources and reliability of 3D FeFETs", at IEDM or IRPS? | The PDF filename and Crossref disagree. | PROCESS_INTEGRATION [I5] | open |
| Q-IND-01 | P1 | Find a primary source for "≈10 mV of bitline swing per 1 mV of sense-amp offset". | It's a headline industry argument, currently a second-hand quote. | INDUSTRY_RELEVANCE | open |
| Q-IND-02 | P2 | Is there a measured, not modeled, figure for SRAM share of die area at N5/N3? The 17.6%→28.6% figure comes from a hypothetical-chip model. | Slide claim. | INDUSTRY_RELEVANCE | open |
| Q-IND-03 | P2 | Verify the TSMC IEDM 2025 CFET ring-oscillator claim, and check whether TSMC's integrated multi-Vt CFET flow is still "under development". | CFET timing argument. | INDUSTRY_RELEVANCE, COMPACT_MODEL | open |
| Q-IND-04 | P3 | Is there a sourced argument for offset sensitivity in compute-in-memory? | Possible extra use case; currently unsourced. | INDUSTRY_RELEVANCE | open |

## Process feasibility

| ID | P | Question | Why it matters | Raised in | Status |
|---|---|---|---|---|---|
| Q-PRC-01 | P1 | What programming voltages do HZO FeFETs need (≈3–3.5 V reported), and what TDDB limits apply to the adjacent logic dielectric and interfacial layer? | The biggest feasibility risk: programming may damage the logic gate stack. | PROCESS_INTEGRATION | open |
| Q-PRC-02 | P1 | Has HZO and metal been deposited conformally in narrow, high-aspect-ratio trenches or walls, e.g. 3D FeFET or forksheet-wall analogues? | Can the trim wall be built at all? Currently unverified. | PROCESS_INTEGRATION | open |
| Q-PRC-03 | P2 | What thermal budget does a sequential CFET top tier have, compared with HZO crystallization? | Decides the insertion point in the flow. | PROCESS_INTEGRATION | open |

---

## Needs a person, not research

| ID | Question | Who | Due |
|---|---|---|---|
| H-01 | What is the exact Stage-1 submitted abstract? It overrides the spec on scope and terminology. | team | G0, Dec 8 |
| H-02 | Is submission by email or through the portal, and what is the organizer's AI-assistance policy? | organizer | G0 |
| H-03 | The Stage 1 deadline differs between the SEMI homepage and the guide; which is right? | organizer | G0 |
| H-04 | IP: does the university tech-transfer office need to review before public submission? The guide licenses submissions to SEMI. | team / mentor | before Jan 24 |
| H-05 | Who owns workstreams A–E, so CODEOWNERS can be filled in? | team | G1 |
| H-06 | Which numeric success thresholds (offset reduction, overhead limits) get frozen, and when? | mentor | before G4 runs |
| H-07 | **Resolved by [ADR 0003](../docs/decisions/0003-interface-v0.1-signoff.md) (accepted 2026-12-04).** Accept or reject the proposed contract changes: 8 FE mismatches in FERROELECTRIC §13; `Observation.reason`, new `StopReason` values, `Stimulus.noise_seed`, `CircuitConfig.simulator_options` and named `CompactParams.fitted` keys in METHODOLOGY §0; `LocalField` ∂E/∂P. | orchestrator + integration owner | ADR 0002 sign-off |
| H-08 | Design choices: n/p tier order, trim segmentation, and confirming the StrongARM topology. | team / mentor | G2 |
| H-09 | Compute platform (ADR 0004 U1): what Cybertron is (OS, admin/package rights, scheduler), and whether a dedicated workstation is planned. Nothing may be installed on external machines without explicit authorization. | team | before E08 at scale (late Dec) |
| H-10 | All 54 device and 10 material entries have been audited. On 2026-12-07 the project lead adopted the [proposed inputs](H10_PARAMETER_EVIDENCE.md) for 54 of the 64 config values (PR #41), then HZO Ec+, Ec− and Ps from [HZO_FE_EVIDENCE.md](HZO_FE_EVIDENCE.md) (PR #49). On 2026-12-07 the lead then said "run both tau sets as scenarios, wire the #55 values": five `sheet_pitch` (1.5e-8 m), the B2 work function (4.5 V, alternate 4.15 V) and two joint HZO kinetic sets (Alessandri 2018 Merz; Kondratyuk 2022 Lorentzian NLS) are wired. Recount from configs at that date: 70 entries, 69 wired (57 assumed, 10 derived, 2 literature); at 322963b: 75 entries, 74 wired (62 assumed, 10 derived, 2 literature; the five added are the A-064 interlayer thickness, #76). None measured or calibrated. Results that use them are sensitivity sweeps or scenarios. One value remains `unresolved`: the stand-alone `hzo.switching_time_constant` (no single tau; a same-stack TiN/HZO/TiN fit is still missing). Mentor review is still pending, as are wall-kinetics and measured pair-mismatch evidence. | mentor / researcher | before G3 (Jan 3) |

## Answers

<!-- Add answers here using the template above, newest first. -->

### Q-CIR-01 — answer (2026-12-09, engineer agent; Tier 2 evidence, awaiting lead approval)
**Answer:** Yes. `DELVTRAND` is accepted per instance (`N1 ... nmos_rvt NFIN=1 DELVTRAND=0.05`) by ngspice 45.2 with our BSIM-CMG 111.0.0 OSDI, and it moves the extracted threshold exactly. Signs, with Vth signed (ADR 0005, Vth_p < 0): n gives `Vth_new = Vth_old - DELVTRAND` (slope -1.0000), p gives `Vth_new = Vth_old + DELVTRAND` (slope +1.0000). So the VTrim mapping is `DELVTRAND = -polarity * dVth`; the sign differs between n and p. Linear to < 3e-6 mV over +-100 mV, 9 points, RVT, 1 fin, TT, |Vds| = 0.05 V, constant-current criterion k = 100 as in #69. The series-gate-source fallback also works (`Vs = -dVth` for both) and is "DC-equivalent only". The BSIM3/BSIM4 `delvto` sign was not tested (no such card here).
**Evidence:** [ASAP7_TRIM_INJECTION.md](../docs/software/ASAP7_TRIM_INJECTION.md) and `docs/software/asap7_delvtrand_report.json` from `tcad/compact/verify_delvtrand.py`; the only ngspice warnings are the four known ignored card parameters (`version`, `coremod`, `capmod`, `nseg`).
**Confidence:** high for ASAP7 RVT on this OSDI build (exact by construction: the model adds `DELVTRAND` to the gate drive); not evidence that a real polarization shift behaves as a pure gate-drive offset (A-058).
**Changes made:** `src/vtrim/circuit/asap7.py` (mapping, deck lines), E04, E05, E10 wired (A-065, A-066), METHODOLOGY 8.2 and COMPACT_MODEL updated.
**Follow-ups:** the transient difference between `DELVTRAND` and the series source (COMPACT_MODEL "method G" check) is untested; FF and SS corners and other flavours not run.

### Q-CIR-03 — answer (2026-12-09, engineer agent; Tier 2 evidence, awaiting lead approval)
**Answer:** Partly yes, runs with caveats. The ASAP7 `7nm_{TT,FF,SS}_160803.pm` cards (BSIM-CMG **107.0.0**, HSPICE `level = 72`) load and simulate in ngspice 45.2 with our BSIM-CMG **111.0.0** OSDI after a mechanical `.model` header rewrite (`level = 72` to `bsimcmg_va type=+/-1`). All 24 models give finite DC results. ngspice ignores four card parameters (`version`, `coremod`, `capmod`, `nseg`). `capmod = 0` hides a real 107 vs 111 difference (111 always includes accumulation capacitance for `bulkmod = 1`), which is unquantified. RVT Idsat per fin is 35.4 uA (N) and 31.1 uA (P) at VDD = 0.7 V, about 4 to 9 percent below Clark et al. 2016 Tables 3 and 4. A 2-fin RVT inverter has a monotone DC transfer and delays of 8.6 / 9.8 ps at 1 fF (all delay and energy numbers from these cards are F1, uncertain by an unquantified C-V difference, `capmod` in 107 vs 111's always-on accumulation charge, and for relative use only). ASAP7 is a FinFET predictive PDK, not CFET, so it supports relative, scenario-level comparisons only (R-09). It is not yet wired into E04, E05 or E10.
**Evidence:** [ASAP7_BSIMCMG.md](../docs/software/ASAP7_BSIMCMG.md): source `The-OpenROAD-Project/asap7_pdk_r1p7` commit 58d72c9d291e186a77468586ab0c43d8a21eda6a (BSD-3-Clause, `LICENSE` read), card sha256s, warnings, sanity table; Clark et al., Microelectronics Journal 53 (2016) 105-115, doi:10.1016/j.mejo.2016.04.006, Tables 3 and 4, p. 113; BSIM-CMG 107.0.0 and 111.0.0 manuals and Verilog-A from bsim.berkeley.edu.
**Confidence:** high that the cards load and run; medium on the numeric agreement (the paper's Vt and Idsat definitions are not stated, so Vt is indicative only); low on how large the 107 to 111 model-equation differences are (no document lists them; the 107 reference decks were not run).
