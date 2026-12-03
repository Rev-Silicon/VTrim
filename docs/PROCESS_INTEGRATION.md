# Process integration and feasibility

*Status: plausible-flow discussion, 3 Dec 2026. This is not a validated or manufacturable process. VTrim has no results, and no fabricated device exists. Every step below is a hypothesis for mentor review, built by analogy to published flows. Evidence labels: **[sourced]** = page read this session; **[snippet]** = search-result excerpt only; **[unverified]** = no source found this session; **[assumption]** = team reasoning.*

## 1. What is being integrated

VTrim (V1) adds, on one nanosheet face, a thin HZO layer and a trim electrode that is separate from the logic gate. The logic gate loses one side of coverage (the B1 geometry penalty). A programming pulse on the trim electrode sets a retained polarization. The questions for feasibility are: where it enters the flow, at what temperature, how the electrode is contacted and routed, and what voltage the neighboring dielectrics must survive.

## 2. Plausible insertion point (by analogy to the forksheet wall)

The closest published analogy is imec's outer-wall forksheet. There the dielectric wall is formed late: after nanosheet release, source/drain etch-back and source/drain epitaxy, by etching a trench into the wide Si/SiGe stack and filling it with dielectric, and the replacement metal gate step finishes the flow. The wall is plain SiO2 about 15 nm wide, and a few nm of it can be etched back in the final RMG step [F1] **[sourced]**. The wall-last approach spares it the aggressive front-end steps [F2] **[snippet from search summary]**.

By analogy, one plausible flow for a trim wall in a monolithic CFET [assumption]:

1. Form the nanosheet stack, dummy gate, spacers, source/drain epitaxy and the dielectric isolation between tiers as in the baseline flow (high-temperature steps are all complete).
2. At the wall-last point, open a trench next to the channel stack (the same position the forksheet wall occupies), line it with a thin interface dielectric, deposit HZO by ALD, and deposit the trim electrode metal.
3. Crystallize the HZO at a low temperature that is compatible with everything already built (Section 3). Whether a crystallization step can be combined with an existing anneal is unknown.
4. Complete RMG for the logic gate on the remaining faces. The logic gate must not contact the trim electrode, which needs a defined dielectric gap (specified in the spec as an explicit dielectric between logic gate and trim conductor).
5. Contact the trim electrode (Section 4), then proceed to middle-of-line and BEOL.

Why this is not a clean copy of the forksheet wall: the forksheet wall is a passive SiO2 plug and sits at the cell boundary in the outer-wall version [F1], while the trim wall must be a thin active film against the channel at an inner position, needs a conductive electrode, and needs an electrical interface to the channel through the IL. Placement relative to the inner/outer wall positions, and how a trim wall coexists with a common n-p gate (the inner-wall forksheet blocked the common gate that about 90% of designs use [F2] **[snippet]**), are open. Note that in a CFET the nFET and pFET share a vertical stack, so a trim face on one side of the stack may serve both tiers or need separate electrodes (V1 versus V2).

## 3. Thermal-budget compatibility

| Item | Reported temperature | Compatible with a 400 C-class HZO step? | Source / status |
|---|---|---|---|
| HZO crystallization, conventional | Dedicated RTA anneal is common; temperature **[unverified]** this session | Not assumed | **[unverified]** |
| HZO crystallization in BEOL window | 5-20 nm HZO functionalized by a 400 C furnace treatment equal to interconnect formation; 10 nm looked most promising | Yes, by definition of that study | Fraunhofer, publica 262773 **[snippet]** |
| Low-temperature HZO, 300-400 C anneal | Remanent polarization about 30 uC/cm2 for 10 nm films annealed 300-400 C; the abstract compares to an IRDS requirement above 24 uC/cm2 | Yes in that study; unit and measure (Pr vs 2Pr) must be checked in the paper | 2025 MRS Spring abstract **[snippet; conference abstract]** |
| Low-temperature routes | Oxidant, precursor, dopant, ALD temperature and stressors can push crystallization below 400 C; slower at lower temperature (JMAK); a 350 C result is attributed to a denser film from anhydrous H2O2 oxidant | Possible | ALD reviews found via search **[snippet]** |
| Sub-5 nm HZO | BEOL thermal limit stated as 400 C; an interfacial layer can lower the crystallization temperature | Possible with IL engineering | Yu et al., IEEE TED 70(6):2962, 2023, DOI 10.1109/TED.2023.3270397 (metadata read; abstract read only via search excerpt) **[snippet]** |
| Thinner HZO | 2Pr declines quickly for 3-5 nm films annealed at 450 C | Thickness trade-off | 2025 study via search **[snippet]** |
| Premature crystallization | Low crystallization temperature raises risk during top-electrode growth; room-temperature PVD TiN examined | Process-order constraint | MRS Advances paper via search **[snippet]** |
| Monolithic CFET front end | Standard CMOS flow preserved, so every added material and process must fit inside it | HZO must come after all high-temperature steps | Derbyshire 2024 [F3] **[sourced]** |
| Top-tier gate stack, if processed at normal temperature | "Of the order of 900 C" | No: HZO cannot sit under such a step if it is crystallized at 400 C or below. It can come after it | imec 2022 [F4] **[sourced]** |
| Sequential CFET, top tier and layer transfer | About 500 C or below | HZO at 400 C leaves margin, but any HZO already on the bottom tier sees the top-tier thermal exposure, effect on retained polarization **[unverified]** | imec 2022 [F4] **[sourced]**; Semiconductor Engineering: top tier "below 500 C" [F3] **[sourced]**; imec/Soitec: top tier below 525 C [F5] **[snippet]** |
| Back-end metallization | HZO studies equate the BEOL limit to 400 C | HZO should come after any hot front-end step and tolerate later BEOL steps | [F1][F3] **[assumption]** for the specific ordering |

Reading: a wall-last, low-temperature HZO step is thermally plausible on paper for a monolithic flow. For a sequential flow the ordering constraint gets tighter, and VTrim should not choose a flow until a mentor reviews it. Hydrogen exposure and forming-gas anneals, which are common in CMOS flows, may affect HZO; effect **[unverified]**.

## 4. Trim-electrode access and routing options

Data on trim-wire cost does not exist for CFET. Intel's CFET paper was reported to say that connecting the stacked devices into an inverter consumes much of the area advantage, and that Intel and Samsung contact the bottom transistor from the backside [F6] **[sourced]**. imec's reporting infers that backside power delivery is mandatory for CFET [F7] **[sourced, author's inference]**. Both show that routing in a CFET is already congested, so any extra terminal has to be justified.

| Option | Idea | Pros | Cons / unknowns |
|---|---|---|---|
| A. Dedicated frontside contact per trim electrode | Extra via and local interconnect to each trim wall | Simplest to model | Adds metal tracks in the most congested layers; area penalty is unknown |
| B. Shared trim line per sense-amp group (V2 style) | One electrode drives several devices | Fewer wires; lower area | Single control input, so n and p cannot be set independently (K matrix rank) |
| C. Backside contact | Reach the trim electrode from the backside network | Frees frontside tracks | Depends on backside process that imec/Intel/Samsung use only for specific contacts; whether a trim terminal can use it is **[unverified]** |
| D. Programming-only access | Trim terminal is used only at test, with floating or tied-off read state | No routing during operation | Needs a test-time path (scan-like switching) to select the device; read-state boundary condition must be defined (spec Section 08) |

For the project, area and routing overhead will be a proxy only: number of extra terminals, extra tracks, and cross-section footprint, labeled F0/F1. The spec explicitly says extracted silicon area is out of scope.

## 5. Programming voltage versus dielectric reliability

Key constraint, from published FeFET work (analogy, not VTrim evidence):

- In HZO FeFETs the SiO2 interlayer between HZO and Si carries a field that grows as polarization switches. An arXiv study of an 8 nm HZO / 1 nm SiO2 stack reports that the first switching event exposes the IL to a strong field and generates traps, and that this first switch accounts for about half the traps before the memory window closes. It used +/-3.5 V pulses and measured a 1.5 V maximum window at 3.5 V write [I1] **[sourced]**.
- Gate-insulator breakdown is identified as a main endurance limiter in HZO FeFETs, with time-to-breakdown depending exponentially on interlayer field [I2] **[snippet]**.
- Reported mitigations include a nitrided higher-permittivity interlayer (endurance above 10^10 cycles with about 4.5 nm HZO, +/-3 V, 250 ns pulses) [I3] **[snippet]**, reducing the voltage dropped across the interlayer by changing permittivity or area ratio [I4] **[snippet]**, and removing the interlayer problem with a channel-last oxide semiconductor [I2] **[snippet]**.

For VTrim [assumption]:
- The programming voltage is set by the coercive voltage of the HZO plus the voltage drop across the interface layer, and that voltage appears across the dielectric between the trim electrode and any neighboring conductor (the logic gate, the other tier's trim electrode, source/drain). That dielectric must hold the programming voltage with adequate TDDB lifetime. The required isolation thickness is therefore tied to programming voltage; it is a design sweep in E01, not a known value.
- Because trimming is write-once or few-write, the endurance demand is low compared with memory (a few pulses per device per calibration). That is a real potential advantage, but it relies on the claim of low cycling, which is the team's design choice, not a result.
- The ferroelectric is not in the logic gate stack in V1. The logic gate keeps its normal high-k dielectric and sees normal logic voltages. That separation is the reason for the design, and it avoids the endurance and charge-trapping behavior of a ferroelectric gate that switches every operation. But the trim wall still sits next to the channel, so charge trapping at the trim-side IL can shift Vth over time as a drift term.
- Programming from the same supply rails as logic is **[unverified]**. HZO programming voltages of about 3 V are reported in the studies above, so a charge pump or a higher-voltage test mode is probably required [assumption].

## 6. Risks and unknowns

| # | Risk / unknown | Why it matters | Mitigation in project | Status |
|---|---|---|---|---|
| R1 | Gate-control loss from removing one gate side (B1 penalty) | Could erase the benefit | B0 vs B1 separation; report it | Open (E01, E05) |
| R2 | Low-temperature HZO polarization and thickness on a nanosheet wall | A 30 uC/cm2 figure comes from planar films [snippet]; 3D wall may differ | Treat Pr as a swept parameter with provenance | Open |
| R3 | Polarization screening and depolarization field | Reduces retained shift; discussed as a retention factor in FeFET work [I5] **[snippet]** | Screening sensitivity sweep (E03) | Open |
| R4 | Interface-layer charge trapping and first-switch trap generation | Drift of Vth; limits pulse count [I1] **[sourced]** | Drift scenarios (E09); cap pulse count | Open |
| R5 | Wake-up and imprint | Early-pulse behavior of the polarization changes. A damage-mitigation process reduces wake-up in one study [I6] **[snippet]** | Include as scenario; do not fit without data | Open |
| R6 | Retention at temperature | One study extrapolates retention beyond 10 years at 55 C for naturally aged HZO and notes interface traps as limits [I7] **[snippet]** | Explicit time and temperature scenarios; no lifetime claim | Open |
| R7 | Cross-coupling between n and p trim (K off-diagonal) | May make independent trim impractical | K matrix conditioning, V2 comparison | Open (E03) |
| R8 | Programming voltage vs neighboring dielectric TDDB | Section 5 | Bound pulse amplitude; sweep isolation thickness | Open |
| R9 | Etch and fill of a thin wall trench with ALD HZO and electrode in a narrow high-aspect-ratio space | Monolithic CFET already has very high-aspect-ratio vertical structures [F4] **[sourced]** | None in simulation; flag for mentor | **[unverified]** |
| R10 | Compatibility with the sequential flow's thermal budget | Section 3 | Choose monolithic assumption, flag | Open |
| R11 | Routing/area overhead of trim terminals | Section 4 | Terminal-count proxy | Open |
| R12 | Test-time and programming-time cost per die | Industry metric | Report pulses x duration x devices | Open (E07) |
| R13 | Read disturb from the trim electrode during sensing | Could drift the trim state | Read-bias scenarios (E09) | Open |

## 7. Proposed extensions (not yet adopted)

These need a decision recorded in `docs/decisions/` before anyone builds on them.

1. **Write-once trim mode.** Allow only monotonic or single-pass programming (program, verify, lock by removing the program path). Aim: bound pulse count so endurance and charge-trapping risks shrink to a few events. Cost: no re-trim for aging.
2. **Share the trim contact with an existing via level.** Look at whether the trim electrode can land on an existing local-interconnect or backside via level so no new metal tracks are added. Needs layout input from a mentor; benefit unquantified.
3. **Test-time calibration flow cost model.** Add a simple model of measure-program-verify time per sense amp and per group, using the E07 pulse history, so that "programming time per die" can be reported as a number with assumptions.
4. **Group-level trim.** Trim one electrode per group of sense amps based on a sampled offset, and measure how much of the offset sigma it removes. This directly addresses the "millions of sense amps" objection.
5. **Isolation-thickness versus programming-voltage sweep.** Sweep dielectric thickness between trim electrode and logic gate against programming amplitude to find the safe window, as an input to risk R8.
6. **Interlayer variants as scenarios.** Run SiO2 versus higher-permittivity interlayer scenarios in the FE model to see how the voltage division changes, following the published mitigation concept [I3][I4].

## Sources

Verification key: **sourced** = fetched and read this session; **snippet** = search-result excerpt only, full text not read.

- [F1] imec, "Outer wall forksheet: bridge between nanosheet and CFET device architectures", 11 Jun 2025 (VLSI 2025), https://www.imec-int.com/en/articles/outer-wall-forksheet-bridge-nanosheet-and-cfet-device-architectures-logic-technology (sourced).
- [F2] Tom's Hardware and imec coverage of the inner-wall and outer-wall forksheet, https://www.tomshardware.com/tech-industry/semiconductors/imecs-next-gen-high-speed-chip-transistor-addresses-manufacturing-concerns-outer-wall-forksheet-design-simplifies-production-but-may-sacrifice-density ; IEEE Spectrum, https://spectrum.ieee.org/forksheet-transistor (snippets).
- [F3] Derbyshire, K., "Building CFETs with monolithic and sequential 3D", Semiconductor Engineering, 22 Feb 2024, https://semiengineering.com/building-cfets-with-monolithic-and-sequential-3d (sourced).
- [F4] imec, "CFETs entering the logic technology scaling roadmap", 16 Jun 2022 (VLSI 2022), https://www.imec-int.com/en/articles/imec-puts-complementary-fet-cfet-logic-technology-roadmap (sourced).
- [F5] imec and Soitec sequential 3D planar device below 525 C, https://www.eejournal.com/industry_news/imec-and-soitec-demonstrate-sequential-3d-planar-device-achieving-high-reliability-at-low-temperature/ ; CEA-Leti 500 C nMOS, https://cea.fr/cea-tech/leti/Pages/actualites/Communique de presse/CEA-Leti-reports-record-performance-of-nMOS-Devices--fabricated-with-a-maximum-temperature-of-500C.aspx (snippets).
- [F6] IEEE Spectrum, "Intel, Samsung, and TSMC Demo 3D-Stacked Transistors", IEDM Dec 2023, https://spectrum.ieee.org/cfet-intel-samsung-tsmc (sourced).
- [F7] Shilov, A., Tom's Hardware, 29 Jun 2026, imec 2026 roadmap, https://www.tomshardware.com/tech-industry/semiconductors/imecs-2026-roadmap-details-0-3nm-nodes-by-2038-cfet-transistors-become-viable-at-0-7nm-company-redefines-moores-law-as-cell-sizes-gain-importance-for-density (sourced).
- HZO thermal budget: Fraunhofer, https://publica.fraunhofer.de/handle/publica/262773 ; 2025 MRS Spring meeting abstract, https://mrs.org/meetings-events/annual-meetings/archive/meeting/presentations/view/2025-mrs-spring-meeting/2025-mrs-spring-meeting-4207010 ; Yu, Lyu, Si, Ye, Roy, IEEE TED 70(6):2962-2969, 2023, DOI 10.1109/TED.2023.3270397, https://engineering.purdue.edu/~yep/Papers/TED_2023_Interfacial_Layer_Engineering_in_Sub-5-nm_HZO_Enabling_Low-Temperature_Process_Low-Voltage_Operation_and_High_Robustness.pdf ; low-temperature ALD routes https://par.nsf.gov/servlets/purl/10467529 and https://www.osti.gov/pages/servlets/purl/2267559 ; MRS Advances, https://link.springer.com/content/pdf/10.1557/s43580-021-00118-w.pdf (snippets; values need checking against full papers).
- [I1] Ravikumar, P., Venkatesan, P., Park, C., Afroze, N., Tian, M., Chern, W., Datta, S., Yu, S., Mahapatra, S., Khan, A., "The First Switch Effect in Ferroelectric Field-Effect Transistors", arXiv:2601.21107, https://arxiv.org/html/2601.21107v1 (sourced; preprint, not peer-reviewed as far as checked).
- [I2] Toprasertpong et al., "Breakdown-Limited Endurance in HZO FeFETs: Mechanism and Improvement Under Bipolar Stress", and channel-last oxide-semiconductor work by Abhishek et al., as described by search results; exact venue and links not verified (snippet).
- [I3] Interlayer and thin-ferroelectric endurance work, https://arxiv.org/pdf/2103.08806.pdf (snippet).
- [I4] Interlayer SiO2/SiON study, https://pdf.arxiv.org/pdf/2107.03854 (snippet).
- [I5] Pesic et al., "Variability sources and reliability of 3D FeFETs", 2021 (venue unverified: PDF filename says IEDM21, Crossref lists IRPS 2021; confirm before citing), https://discovery.ucl.ac.uk/10188323/1/Pesic_Variability_sources_and_reliability_of_3D__FeFETs_IEDM21.pdf (snippet).
- [I6] Damage-mitigation and wake-up, RSC J. Mater. Chem. C 2025, https://pubs.rsc.org/en/content/articlehtml/2025/tc/d4tc02460e (snippet).
- [I7] Senapati et al., "Long-term reliability of naturally aged hafnium oxide...", CRPS, 7 Jan 2026, https://iris.unimore.it/retrieve/7c0a51e6-3504-4afb-b5d4-5d93cb0f2c13/%28A.%20Senapati%20-%20CRPS%207%2c%20Jan%202026%29%20Long-term%20reliability%20of%20naturally%20aged%20hafnium%20oxide....pdf (snippet).
