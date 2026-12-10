# VTrim annotated reference list

Status: compiled 3 December 2026 for Stage 2 (deadline 24 January 2027). Companion files are
[`PRIOR_ART.md`](PRIOR_ART.md), [`../research/references.bib`](../research/references.bib) and
[`../research/literature/README.md`](../research/literature/README.md).

## How this list was built and how to use it

- Every entry was found during this session. Bibliographic fields were checked against
  Crossref metadata, the publisher or institute page, or the Google Patents page. Patent numbers are
  copied exactly as Google Patents shows them.
- "Relevance" says why the item matters to VTrim. It is not a claim that the item supports VTrim's
  hypotheses. A reference is not evidence that VTrim works.
- Reading depth varies. Entries marked **(abstract-level)** were read only through the abstract,
  the publisher record or a search snippet. Entries marked **(metadata-level)** were checked for
  bibliographic data only. Read the full text before you cite a number from either kind.
- Evidence types are review / experimental / simulation / patent / standard / tool doc. Where the
  type could not be confirmed, the entry says so.
- BibTeX keys appear in brackets and match `research/references.bib`. Spec references [1] to [9]
  are tagged **[S1] to [S9]**.

---

## A. Competition and toolchain (spec [1], [6], [7], [8], [9])

**[S1] `semi2026guide`**: SEMI Foundation, *Chip the Future Challenge 2026–2027: Official
Competition Guide* (PDF; file metadata last modified 3 Sep 2026; accessed 3 Dec 2026).
URL: https://semifoundation.org/wp-content/uploads/2026/09/SEMI_CTF-Competition-Guide_Final.pdf
- Relevance: the authoritative rules. p. 6 covers stages; p. 7 covers Stage 2 deliverables, the
  portal submission, the IP licence and academic integrity ("the team's own original contribution
  must be clearly identified" when building on published work). p. 8 has the rubric overview.
  pp. 18–19 (Appendix B) set the Stage 2 weights: Technical Depth 25%, Innovation & Originality 20%,
  Practical Relevance & Feasibility 20%, Industry Relevance 15%, Presentation & Teamwork 20%. The
  EXCELLENT innovation band reads: "Clearly distinguishable from standard or published approaches."
  p. 20 (Appendix C) gives the 8–12 slide guidance and the PDF/MP4 formats. p. 14 gives the
  24 Jan 2027 deadline. p. 13 (FAQ) confirms that a simulation counts as Stage 2 demo evidence.
  The spec cites pp. 6–7, 18–20; the weight table on p. 8 falls outside that range.
- Evidence type: standard (competition rules).

**[S9] `semi2026ctf`**: SEMI Foundation, "Chip the Future Challenge" (competition homepage;
accessed 3 Dec 2026). URL: https://semifoundation.org/chip-the-future-challenge/
- Relevance: lists the final submission deadline as 24 Jan 2027 and winners on 31 Mar 2027. It
  names five judging criteria without weights and states "Participants retain ownership of their
  intellectual property." Discrepancy: the homepage gives the abstract deadline as 14 Nov 2026,
  while the guide (p. 14) says Stage 1 closed 31 Oct 2026. The final deadline agrees in both.
- Evidence type: standard (competition rules).

**[S6a] `devsim_docs`**: DEVSIM LLC, *DEVSIM TCAD Semiconductor Device Simulator*:
documentation and manual. URL: https://devsim.org/ (source: https://github.com/devsim/devsim)
- Relevance: optional Poisson and drift-diffusion backend in the spec (Enhanced mode).
- Evidence type: tool doc.

**[S6b] `sanchez2022devsim`**: J. Sanchez, "DEVSIM: A TCAD Semiconductor Device Simulator,"
*Journal of Open Source Software*, 7(70), 3898, 2022. DOI: 10.21105/joss.03898
- Relevance: the citable paper for DEVSIM, if it is used.
- Evidence type: tool doc (software paper).

**[S7] `ngspice_manual`**: ngspice developers, *Ngspice User's Manual*. The docs page lists
release version 47 and an updated development manual. URL: https://ngspice.sourceforge.io/docs.html
(HTML: https://ngspice.sourceforge.io/docs/ngspice-html-manual/manual.xhtml)
- Relevance: the circuit backend. The docs page links an OSDI/OpenVAF route for compiled
  Verilog-A models. Confirm BSIM-CMG loading before the advanced mode is relied on.
- Evidence type: tool doc.

**[S8] `bsimcmg_web`**: BSIM Group, UC Berkeley, "BSIM-CMG" model page. URL:
https://bsim.berkeley.edu/models/bsimcmg/ (online technical manual: https://bsim.gitbooks.io/bsimcmg/)
- Relevance: the optional advanced compact model. The page lists release 112.1.0 (dated 04/28/2026),
  says the model is implemented in Verilog-A, and links an "Agreement for Use" that the team should
  read. Public model cards are not foundry-calibrated.
- Evidence type: tool doc.

**`clark2016asap7`**: L. T. Clark, V. Vashishtha, L. Shifren, A. Gujja, S. Sinha, B. Cline,
C. Ramamurthy, G. Yeric, "ASAP7: A 7-nm finFET predictive process design kit", *Microelectronics
Journal* 53 (2016) 105-115. doi:10.1016/j.mejo.2016.04.006 (Crossref metadata checked 9 Dec 2026).
- Relevance: source of the ASAP7 PDK whose cards are tested in `docs/software/ASAP7_BSIMCMG.md`;
  Tables 3 and 4 (p. 113) give per-fin typical-corner Idsat, Ioff, Vt, SS and DIBL at VDD = 0.7 V.
  Full text read (open access, CC BY-NC-ND). Predictive FinFET PDK, simulation only; not CFET and
  not experimental validation.

## B. CFET and forksheet architecture (spec [2], [3])

**[S2] `imec2026mcfet`**: imec, "Performance boosters to scale monolithic CFET across multiple
logic technology nodes," imec article, 26 Feb 2026 (bios listed: S. Yang, A. Vandooren, G. Hellings,
N. Horiguchi). URL: https://www.imec-int.com/en/articles/performance-boosters-scale-monolithic-cfet-across-multiple-logic-technology-nodes
- Relevance: the spec's CFET context [2]. It covers the double-row mCFET for A7, the outer-wall
  forksheet with Ω-gate for A5, and hybrid orientation for A3. Middle dielectric isolation "allows
  different threshold voltages to be set for the top and bottom devices." That is fabrication-time
  Vt setting, the baseline that post-fabrication trim must be compared with. The article does not
  discuss variability or mismatch.
- Evidence type: review (institute summary of IEDM 2024/2025 work).

**[S3] `imec2025outerwall`**: imec, "Outer wall forksheet to bridge nanosheet and CFET device
architectures in the logic technology roadmap," imec article, 11 Jun 2025.
URL: https://www.imec-int.com/en/articles/outer-wall-forksheet-bridge-nanosheet-and-cfet-device-architectures-logic-technology
- Relevance: spec [3]. The outer wall sits at the cell boundary (p-p or n-n wall) and is made of
  "mainstream silicon dioxide" about 15 nm thick, against 8–10 nm for the inner wall. Wall etch-back
  gives an Ω/W-shaped gate. Forksheet walls are passive dielectrics, so expect judges to ask how
  VTrim's "trim wall" relates to them.
- Evidence type: review (institute article summarizing VLSI 2025 simulations).

**`imec2022cfet`**: imec, "Imec puts complementary FET (CFET) on the logic technology roadmap,"
imec article, 16 Jun 2022. URL: https://www.imec-int.com/en/articles/imec-puts-complementary-fet-cfet-logic-technology-roadmap
- Relevance: compares monolithic and sequential CFET. Sequential flow allows different n/p channel
  materials, has a layer-transfer thermal budget of about 500 °C, and an optimized sequential flow
  is called a "valid alternative" for 4T cells.
- Evidence type: review (institute article).

**`ryckaert2018cfet`**: J. Ryckaert et al., "The Complementary FET (CFET) for CMOS scaling beyond
N3," *2018 IEEE Symposium on VLSI Technology*, pp. 141–142, 2018. DOI: 10.1109/VLSIT.2018.8510618
- Relevance: an early imec CFET process-flow and DTCO paper, often cited as the defining CFET
  reference. (abstract-level, via imec press release)
- Evidence type: simulation (TCAD/DTCO).

**`weckx2019forksheet`**: P. Weckx et al., "Novel forksheet device architecture as ultimate logic
scaling device towards 2nm," *2019 IEEE IEDM*, pp. 36.5.1–36.5.4, 2019.
DOI: 10.1109/IEDM19573.2019.8993635
- Relevance: the original forksheet proposal, with a dielectric wall between n and p sheets.
  This is prior art for any "wall between devices" vocabulary. (abstract-level)
- Evidence type: simulation (DTCO).

**`subramanian2020cfet`**: S. Subramanian et al., "First Monolithic Integration of 3D
Complementary FET (CFET) on 300mm Wafers," *2020 IEEE Symposium on VLSI Technology*, 2020.
DOI: 10.1109/VLSITechnology18217.2020.9265073
- Relevance: imec's monolithic CFET integration on 300 mm wafers. (metadata-level)
- Evidence type: experimental.

**`huang2020stacked`**: C.-Y. Huang et al., "3-D Self-aligned Stacked NMOS-on-PMOS Nanoribbon
Transistors for Continued Moore's Law Scaling," *2020 IEEE IEDM*, pp. 20.6.1–20.6.4, 2020.
DOI: 10.1109/IEDM13553.2020.9372066
- Relevance: Intel's first stacked n-on-p nanoribbon demonstration. Its n-over-p ordering matches
  VTrim's default. (metadata-level)
- Evidence type: experimental.

**`schuddinck2022ppac`**: P. Schuddinck et al., "PPAC of sheet-based CFET configurations for 4
track design with 16nm metal pitch," *2022 IEEE Symposium on VLSI Technology and Circuits*,
pp. 365–366, 2022. DOI: 10.1109/VLSITechnologyandCir46769.2022.9830492
- Relevance: monolithic vs sequential CFET PPAC. Secondary coverage notes that sequential flow
  permits independent top/bottom optimization and split gates, which bears on segmented (per-tier)
  control. (abstract-level)
- Evidence type: simulation (DTCO).

**`radosavljevic2023stacked`**: M. Radosavljević et al., "Demonstration of a Stacked CMOS Inverter
at 60nm Gate Pitch with Power Via and Direct Backside Device Contacts," *2023 IEEE IEDM*, 2023.
DOI: 10.1109/IEDM45741.2023.10413678
- Relevance: Intel's functional CFET inverter. Secondary coverage reports three n over three p
  nanoribbons with a 30 nm vertical gap. (abstract-level)
- Evidence type: experimental.

**`liao2023cfet`**: S. Liao et al., "Complementary Field-Effect Transistor (CFET) Demonstration at
48nm Gate Pitch for Future Logic Technology Scaling," *2023 IEEE IEDM*, 2023.
DOI: 10.1109/IEDM45741.2023.10413672
- Relevance: TSMC monolithic CFET devices at 48 nm gate pitch. (metadata-level)
- Evidence type: experimental.

**`liao2024cfet`**: S. Liao et al., "First Demonstration of Monolithic CFET Inverter at 48nm Gate
Pitch Toward Future Logic Technology Scaling," *2024 IEEE IEDM*, 2024.
DOI: 10.1109/IEDM50854.2024.10873334
- Relevance: TSMC's functional mCFET inverter. Secondary reports give 74–76 mV/dec subthreshold
  slope for both device types. (abstract-level)
- Evidence type: experimental.

**`vandooren2024mcfet`**: A. Vandooren et al., "Monolithic-CFET with Direct Backside Contact to
Source/Drain and Backside Dielectric Isolation," *2024 IEEE IEDM*, 2024.
DOI: 10.1109/IEDM50854.2024.10873520
- Relevance: imec mCFET integration modules cited in [S2]. (metadata-level)
- Evidence type: experimental.

**`yang2025mcfet`**: S. Yang et al., "Multi-node scaling potential of monolithic CFET," *2025 IEEE
IEDM*, 2025. DOI: 10.1109/IEDM50572.2025.11353555
- Relevance: the A7→A3 scaling study summarized in [S2]. (metadata-level; described in [S2])
- Evidence type: simulation (DTCO, per [S2]).

**`verschueren2025outerwall`**: L. Verschueren et al., "Extending the Gate-All-Around (GAA) Era to
the A10 Node: Outer Wall Forksheet Enabling Full Channel Strain and Superior Gate Control," *2025
Symposium on VLSI Technology and Circuits*, 2025. DOI: 10.23919/VLSITechnologyandCir65189.2025.11075021
- Relevance: the primary paper behind [S3]. (abstract-level, via [S3])
- Evidence type: simulation.

**`moore2023spectrum`**: S. K. Moore, "Intel, Samsung, and TSMC Demo 3D-Stacked Transistors,"
*IEEE Spectrum*, 16 Dec 2023. URL: https://spectrum.ieee.org/cfet-intel-samsung-tsmc
- Relevance: an accessible overview of the three IEDM 2023 CFET demonstrations for the
  presentation. Not a primary source.
- Evidence type: review (news).

**`derbyshire2024cfet`**: K. Derbyshire, "Building CFETs With Monolithic And Sequential 3D,"
*Semiconductor Engineering*, 22 Feb 2024. URL: https://semiengineering.com/building-cfets-with-monolithic-and-sequential-3d
- Relevance: covers several CFET integration risks. The sequential top tier is generally limited to
  below 500 °C after bonding. A non-vertical stack etch changes the relative top and bottom channel
  lengths and causes asymmetric switching, which is a source of n/p tier asymmetry. A thin middle
  dielectric risks isolation failure. Also cited in `INDUSTRY_RELEVANCE.md` and
  `PROCESS_INTEGRATION.md`.
- Evidence type: review (trade press).

**`shilov2026imec`**: A. Shilov, "Imec's 2026 roadmap details 0.3nm nodes by 2038, CFET
transistors become viable at 0.7nm …," *Tom's Hardware*, 29 Jun 2026.
URL: https://www.tomshardware.com/tech-industry/semiconductors/imecs-2026-roadmap-details-0-3nm-nodes-by-2038-cfet-transistors-become-viable-at-0-7nm-company-redefines-moores-law-as-cell-sizes-gain-importance-for-density
- Relevance: reports imec expecting CFET to become a serious production candidate at A7, around
  2033. It also says imec appears to treat backside power delivery as mandatory for CFET. This places
  VTrim as a node-after-next concept. Also cited in `INDUSTRY_RELEVANCE.md` and
  `PROCESS_INTEGRATION.md`.
- Evidence type: review (trade press).

**`irds2022mm`**: IEEE, *International Roadmap for Devices and Systems, 2022 Update: More Moore*.
URL: https://irds.ieee.org/images/files/pdf/2022/2022IRDS_MM.pdf (topic page: https://irds.ieee.org/irds-more-moore/)
- Relevance: "It is projected that complementary FET (CFET) will be the subsequent evolution of
  lateral GAAs in the 3D form where P devices will be stacked over N devices." Section 4.2.9 links
  lower variability to Vdd scaling and names low-variability work-function metals for Vt variation.
  This gives roadmap-level motivation. Note that IRDS describes P-over-N, while VTrim's default is
  N-over-P.
- Evidence type: review (roadmap).

**`jung2024splitgate`**: S.-W. Jung, I. K. Kim, K.-W. Lee, S.-M. Hong, "Process Emulation and Device
Simulation of Monolithic CFET Inverter and Transmission Gate with Split-Gate Structure," *2024
SISPAD*, 2024. DOI: 10.1109/SISPAD62626.2024.10733193
- Relevance: shows split (independent) gating of CFET tiers is already being simulated. That is
  precedent for per-tier control without ferroelectrics. (metadata-level)
- Evidence type: simulation.

## C. Variability, mismatch and sense amplifiers

**`kola2025cfet`**: S. R. Kola, Y. Li, "Simultaneously Estimating Process Variation Effect, Work
Function Fluctuation, and Random Dopant Fluctuation of Gate-All-Around Silicon Nanosheet
Complementary Field-Effect Transistors," *Nanomaterials*, 15(17), 1306, 2025. DOI: 10.3390/nano15171306
- Relevance: CFET-specific variability simulation. The abstract reports that p-FETs are especially
  sensitive, mainly through parasitic conduction in the bottom sheet. Use it to motivate n/p
  asymmetric mismatch; confirm numbers in the full text. (abstract-level)
- Evidence type: simulation.

**`chuang2024cfetvar`**: M.-H. Chuang, S. R. Kola, Y. Li, "Characteristic Variability of GAA Si NS
CFETs Induced by Process Variation Effect and Intrinsic Parameter Fluctuation," *2024 SISPAD*, 2024.
DOI: 10.1109/SISPAD62626.2024.10733115
- Relevance: CFET variability from nanosheet thickness, width and gate-length variation plus
  work-function and dopant fluctuation. Search snippets say the ranges follow IRDS 2022. Also cited
  in `INDUSTRY_RELEVANCE.md` [V1]. (abstract-level, via search snippet)
- Evidence type: simulation.

**`kola2023ojnano`**: S. R. Kola, Y. Li, "Electrical Characteristic and Power Fluctuations of GAA Si
NS CFETs by Simultaneously Considering Six Process Variation Factors," *IEEE Open Journal of
Nanotechnology*, 4, 229–238, 2023. DOI: 10.1109/OJNANO.2023.3335942
- Relevance: an earlier CFET variability study by the same group, cited in `INDUSTRY_RELEVANCE.md`
  [V1]. (metadata-level)
- Evidence type: simulation.

**`pelgrom1989matching`**: M. J. M. Pelgrom, A. C. J. Duinmaijer, A. P. G. Welbers, "Matching
properties of MOS transistors," *IEEE JSSC*, 24(5), 1433–1439, 1989. DOI: 10.1109/JSSC.1989.572629
- Relevance: the classic area-scaling law for mismatch. It frames why minimum-size sense-amp pairs
  have offset. (metadata-level; classic)
- Evidence type: experimental.

**`wicht2004sense`**: B. Wicht, T. Nirschl, D. Schmitt-Landsiedel, "Yield and speed optimization of
a latch-type voltage sense amplifier," *IEEE JSSC*, 39(7), 1148–1158, 2004. DOI: 10.1109/JSSC.2004.829399
- Relevance: latch-type sense-amp offset and yield analysis, a topology reference for E06.
  (metadata-level)
- Evidence type: not yet confirmed (classify after reading).

**`razavi2015strongarm`**: B. Razavi, "The StrongARM Latch [A Circuit for All Seasons]," *IEEE
Solid-State Circuits Magazine*, 7(2), 12–17, 2015. DOI: 10.1109/MSSC.2015.2418155
- Relevance: a tutorial on the clocked comparator/sense-amp topology the spec suggests starting
  from. (metadata-level)
- Evidence type: review (tutorial).

**`park2016dram`**: J. Park, D.-H. Shin, Y.-H. Cho, K.-W. Kwon, "Inverted bit-line sense amplifier
with offset-cancellation capability," *Electronics Letters*, 52(9), 692–694, 2016.
DOI: 10.1049/el.2015.4368
- Relevance: a circuit-level offset-cancellation competitor for DRAM bit-line sense amplifiers. It
  is the paper behind `INDUSTRY_RELEVANCE.md` [D1], whose authors and DOI were not retrieved there.
  (metadata-level)
- Evidence type: not yet confirmed (classify after reading).

## D. Ferroelectric hafnia and FeFET fundamentals (spec [4], [5])

**`boscke2011hfo2`**: T. S. Böscke, J. Müller, D. Bräuhaus, U. Schröder, U. Böttger,
"Ferroelectricity in hafnium oxide thin films," *Applied Physics Letters*, 99(10), 102903, 2011.
DOI: 10.1063/1.3634052
- Relevance: the discovery paper for ferroelectric (Si-doped) HfO2. The abstract reports remanent
  polarization above 10 µC/cm² at about 1 MV/cm coercive field. That is Si:HfO2, not HZO.
  (abstract-level)
- Evidence type: experimental.

**`muller2012zro2`**: J. Müller et al., "Ferroelectricity in Simple Binary ZrO2 and HfO2,"
*Nano Letters*, 12(8), 4318–4323, 2012. DOI: 10.1021/nl302049k
- Relevance: establishes ferroelectricity across the HfO2–ZrO2 system, the basis of HZO.
  (abstract-level)
- Evidence type: experimental.

**`trentzsch2016fefet`**: M. Trentzsch et al., "A 28nm HKMG super low power embedded NVM technology
based on ferroelectric FETs," *2016 IEEE IEDM*, pp. 11.5.1–11.5.4, 2016. DOI: 10.1109/IEDM.2016.7838397
- Relevance: FeFET memory integrated in a logic HKMG process. (metadata-level)
- Evidence type: experimental.

**`dunkel2017fefet`**: S. Dünkel et al., "A FeFET based super-low-power ultra-fast embedded NVM
technology for 22nm FDSOI and beyond," *2017 IEEE IEDM*, pp. 19.7.1–19.7.4, 2017.
DOI: 10.1109/IEDM.2017.8268425
- Relevance: the 22 nm FDSOI FeFET platform that the later dual-port and double-gate work
  (section E) builds on. (abstract-level)
- Evidence type: experimental.

**`khan2020fefet`**: A. I. Khan, A. Keshavarzi, S. Datta, "The future of ferroelectric field-effect
transistor technology," *Nature Electronics*, 3(10), 588–597, 2020. DOI: 10.1038/s41928-020-00492-7
- Relevance: a perspective on FeFET applications and manufacturing challenges below 10 nm.
  (abstract-level)
- Evidence type: review.

**`mulaosmanovic2021review`**: H. Mulaosmanovic, E. T. Breyer, S. Dünkel, S. Beyer, T. Mikolajick,
S. Slesazeck, "Ferroelectric field-effect transistors based on HfO2: a review," *Nanotechnology*,
32(50), 502002, 2021. DOI: 10.1088/1361-6528/ac189f
- Relevance: the main reference for memory window, retention, endurance, multilevel states and
  device variants. Read it first for FeFET background. (abstract-level)
- Evidence type: review.

**[S4] `glasmann2025variability`**: A. L. Glasmann, W. L. Sarney, C. K. McGinn, C. A. Hacker,
S. Najmaei, "Analysis of Short-Channel Hafnia-Based FeFET Device Variability Guided by Piezoresponse
Force Microscopy," *IEEE Transactions on Electron Devices*, 72(11), 6361–6367, Nov 2025.
DOI: 10.1109/TED.2025.3611907
- Relevance: spec [4]. PFM- and P–E-informed Monte Carlo 2-D simulations of submicrometer planar
  HZO FeFETs (100 configurations). The NIST abstract reports Vth variation up to about 400 mV and SS
  variation of about 20 mV/dec. This suggests the trim element is itself variable, which supports
  program/verify rather than open-loop trim. Author order is from Crossref; the NIST page lists a
  different order. (abstract-level)
- Evidence type: simulation (informed by experimental PFM and P–E data).

**[S5] `chae2021hzo`**: K. Chae, A. C. Kummel, K. Cho, "Hafnium–zirconium oxide interface models
with a semiconductor and metal for ferroelectric devices," *Nanoscale Advances*, 3(16), 4750–4755,
2021. DOI: 10.1039/d1na00230a (a correction to Fig. 7 appeared in 3(17))
- Relevance: spec [5]. DFT stack models comparing MIM and MIS HZO. Dielectric interlayers and
  internal fields in MIS stacks are linked to defect generation and endurance. VTrim's
  Si/dielectric/HZO/metal trim stack is MIS-like. Open access. (abstract-level)
- Evidence type: simulation (DFT).

**`ni2018compact`**: K. Ni, M. Jerry, J. A. Smith, S. Datta, "A Circuit Compatible Accurate Compact
Model for Ferroelectric-FETs," *2018 IEEE Symposium on VLSI Technology*, pp. 131–132, 2018.
DOI: 10.1109/VLSIT.2018.8510622
- Relevance: an FeFET compact-model precedent for the spec's FE state model. Check its formulation
  (e.g. Preisach-type) before citing it as such. (metadata-level)
- Evidence type: simulation (compact model).

**`deng2020fefet`**: S. Deng et al., "A Comprehensive Model for Ferroelectric FET Capturing the Key
Behaviors: Scalability, Variation, Stochasticity, and Accumulation," *2020 IEEE Symposium on VLSI
Technology*, 2020. DOI: 10.1109/VLSITechnology18217.2020.9265014
- Relevance: a multidomain or stochastic FE modelling precedent for partial switching and pulse
  accumulation, which the spec's relay/Preisach model needs. (metadata-level)
- Evidence type: simulation (model).

**`kim2025mpb`**: S. Kim, H.-M. Kim, K.-R. Kwon, D. Kwon, "Stacked Nanosheet Gate-All-Around
Morphotropic Phase Boundary Field-Effect Transistors," *Advanced Science*, 12(18), 2413090, 2025.
DOI: 10.1002/advs.202413090
- Relevance: HZO (mixed FE/AFE phase) integrated around stacked nanosheet GAA channels. It is a
  process precedent for hafnia in stacked sheets, aimed at hysteresis-free operation rather than
  memory. (abstract-level)
- Evidence type: experimental.

## E. Multi-gate, split-gate and back-gate ferroelectric devices; ferroelectric Vth compensation

**`mulaosmanovic2021doublegate`**: H. Mulaosmanovic, D. Kleimaier, S. Dünkel, S. Beyer,
T. Mikolajick, S. Slesazeck, "Ferroelectric transistors with asymmetric double gate for memory
window exceeding 12 V and disturb-free read," *Nanoscale*, 13(38), 16258–16266, 2021.
DOI: 10.1039/D1NR05107E
- Relevance: **closest device-topology precedent.** Writing is done through the ferroelectric gate
  and reading through the separate non-ferroelectric gate. The abstract reports a window amplified
  above 12 V, 4 bits per cell and a disturb-free read. (abstract-level)
- Evidence type: experimental.

**`zhao2023dualport`**: Z. Zhao et al., "Powering Disturb-Free Reconfigurable Computing and Tunable
Analog Electronics with Dual-Port Ferroelectric FET," *ACS Applied Materials & Interfaces*, 15(47),
54602–54610, 2023. DOI: 10.1021/acsami.3c07827 (preprint: arXiv:2305.01484)
- Relevance: **closest functional precedent.** The FE write port and the non-FE read port (the
  buried oxide on 22 nm FDSOI) are used for "tunable analog electronics", demonstrated with a
  frequency-tunable ring oscillator. It does not address offset or calibration. (abstract-level)
- Evidence type: experimental.

**`katsouras2015dualgate`**: I. Katsouras et al., "Controlling the on/off current ratio of
ferroelectric field-effect transistors," *Scientific Reports*, 5, 12094, 2015. DOI: 10.1038/srep12094
- Relevance: a dual-gate organic FeFET in which a non-ferroelectric control gate tunes the
  threshold position. The snippet links this to device-to-device spread. It is an early precedent
  for a second gate adjusting a ferroelectric device's Vth. (abstract-level, via search snippet)
- Evidence type: experimental.

**`sessi2020nanowire`**: V. Sessi et al., "A Silicon Nanowire Ferroelectric Field-Effect
Transistor," *Advanced Electronic Materials*, 6(4), 1901244, 2020. DOI: 10.1002/aelm.201901244
- Relevance: a silicon-nanowire HZO FeFET with a Schottky junction, a step toward nonvolatile
  reconfigurable FETs. (abstract-level, via search snippet)
- Evidence type: experimental.

**`nazzari2025rfet`**: D. Nazzari et al., "Nonvolatile Reconfigurable Transistor via Ferroelectrically
Induced Current Modulation," *ACS Applied Materials & Interfaces*, 17(7), 10784–10791, 2025.
DOI: 10.1021/acsami.4c16400 (preprint: arXiv:2404.19535)
- Relevance: HZO is localized under the polarity gates of an SOI reconfigurable FET, separate from
  the control gate. Retained polarization tunes the Schottky barriers. This is structural precedent
  for a ferroelectric under a dedicated gate segment of the same channel. (abstract-level)
- Evidence type: experimental.

**`wen2022hzo`**: X. Wen, M. Halter, L. Bégon-Lours, M. Luisier, "Physical modeling of HZO-based
ferroelectric field-effect transistors with a WOx channel," *Frontiers in Nanotechnology*, 4, 900592,
2022. DOI: 10.3389/fnano.2022.900592
- Relevance: simulation precedent comparing double-gate and back-gated HZO FeFET electrostatics. It
  reports a larger RH/RL ratio for double-gate devices. (abstract-level)
- Evidence type: simulation.

**`cristoloveanu2025febox`**: S. Cristoloveanu, E. Nowak, J. Barbot, L. Grenouillet, I. Radu,
"Enhanced threshold voltage tuning in FD-SOI MOSFET with ferroelectric buried oxide,"
*Solid-State Electronics*, 224, 109052, 2025. DOI: 10.1016/j.sse.2024.109052
- Relevance: a ferroelectric placed in the back-gate path (BOX) to raise Vth tunability. Snippets
  report back-gate coupling rising from about 4–5% to above 50%, and about 0.5 V of Vth shift for
  1 V on the ground plane. Whether the shift is retained at zero back bias was not verified.
  (abstract-level, via search snippet)
- Evidence type: simulation.

**`joch2024igzo`**: D. Joch et al., "Late-News Paper: Precise Compensation of Device Variability in
IGZO-based Ferroelectric Thin-Film Transistors for Enhanced Transparent Display Performance,"
*SID Symposium Digest of Technical Papers*, 55(1), 100–103, 2024. DOI: 10.1002/sdtp.17463
- Relevance: **same purpose, different device class.** Programmable ferroelectric IGZO TFTs are
  used to compensate device-to-device Vth variation and degradation-induced Vth shift, framed as a
  replacement for compensation circuits. (abstract-level)
- Evidence type: experimental.

**`mattar2026fefet`**: J. Mattar et al., "A Reconfigurable Time-Domain In-Memory Computing Macro
Using FeFET-Based CAM With Multilevel Delay Calibration in 28-nm CMOS," *IEEE TCAS-I*, 73(6),
4036–4047, 2026. DOI: 10.1109/TCSI.2026.3664755 (preprint: arXiv:2504.03925)
- Relevance: FeFET multilevel states used as an on-chip calibration knob (delay steps at or below
  100 ps resolution) in a CMOS macro. It is precedent for FE state as a calibration variable.
  (abstract-level)
- Evidence type: experimental.

**`mattar2026vtc`**: J. Mattar, H. Eqeiq, S. Dünkel, H. Mulaosmanovic, G. Beernink, S. Beyer,
N. Wainstein, "A FeFET Voltage-to-Time Converter with Offset Trim by Programmed Multilevel State in
28-nm CMOS," arXiv:2610.05016 [cs.ET], submitted 4 Oct 2026 (v1; no journal reference listed).
URL: https://arxiv.org/abs/2610.05016 (DOI 10.48550/arXiv.2610.05016)
- Relevance: **closest ferroelectric-trim precedent found.** The programmed multilevel state of a
  single-gate n-FeFET (GlobalFoundries 28SLPe HKMG) is used as a nonvolatile input-referred offset
  trim of a voltage-to-time converter. The analog input drives the same FeFET gate that is
  programmed. Measured at 10 MS/s (HD2 −12.5 dB → −32.2 dB; 5-bit INL 2.42 → 0.92 LSB). The
  "offset within 10 mV, gain within 4%" result across corners and ±10% supply is **post-layout
  simulation**. There is no separate trim electrode, no program/verify loop, no sense amplifier, and
  no CFET or nanosheet. Retention of the trimmed offset is listed as future work. (read via
  abstract page and HTML full text)
- Evidence type: experimental (fabricated 28 nm chip) plus simulation (corner calibration).

## F. Post-fabrication trimming and offset calibration

**`kawasumi2010hci`**: A. Kawasumi, Y. Takeyama, O. Hirabayashi, K. Kushida, Y. Fujimura, T. Yabe,
"A Low-Supply-Voltage-Operation SRAM With HCI Trimmed Sense Amplifiers," *IEEE JSSC*, 45(11),
2341–2347, Nov 2010. DOI: 10.1109/JSSC.2010.2065750
- Relevance: **closest application precedent.** After fabrication, hot-carrier injection shifts Vth
  to trim sense-amp offset in 40 nm CMOS. Indexed abstracts report a 76 mV offset reduction, and at
  0.6 V a 40% read-frequency gain and a sixfold lower failure rate. The page range comes from an
  index record (ISC manuscript inventory), because Crossref lists no pages. (abstract-level)
- Evidence type: experimental.

**`hasler2001autozero`**: P. Hasler, B. A. Minch, C. Diorio, "An autozeroing floating-gate
amplifier," *IEEE TCAS-II*, 48(1), 74–82, 2001. DOI: 10.1109/82.913189
- Relevance: floating-gate charge adapted by tunnelling and hot-electron injection to cancel
  amplifier offset. This is nonvolatile per-device analog trim. (abstract-level)
- Evidence type: experimental.

**`tschanz2002abb`**: J. W. Tschanz et al., "Adaptive body bias for reducing impacts of die-to-die
and within-die parameter variations on microprocessor frequency and leakage," *IEEE JSSC*, 37(11),
1396–1402, 2002. DOI: 10.1109/JSSC.2002.803949
- Relevance: volatile, coarse-grained (per die or block) Vth tuning by body bias. The abstract
  reports a 7x reduction in die-frequency variation on a 150 nm test chip. (abstract-level)
- Evidence type: experimental.

**`feng2020fdsoi`**: Y. Feng et al., "An Automatic Comparator Offset Calibration for High-Speed
Flash ADCs in FDSOI CMOS Technology," *2020 IEEE LASCAS*, pp. 1–4, 2020.
DOI: 10.1109/LASCAS45839.2020.9069018
- Relevance: back-gate Vth control with a successive-approximation search cancels comparator offset
  without extra transistor pairs or load capacitance. It is the FDSOI analogue of the spec's B2
  (volatile bias) baseline and program/verify loop. (abstract-level, via search snippet)
- Evidence type: not confirmed (circuit design paper; check whether results are measured or
  simulated).

**`khan2017ctt`**: F. Khan, E. Cartier, J. C. S. Woo, S. S. Iyer, "Charge Trap Transistor (CTT): An
Embedded Fully Logic-Compatible Multiple-Time Programmable Non-Volatile Memory Element for
High-k-Metal-Gate CMOS Technologies," *IEEE Electron Device Letters*, 38(1), 44–47, 2017.
DOI: 10.1109/LED.2016.2633490
- Relevance: nonvolatile Vth shift in unmodified HKMG logic transistors through self-heating-enhanced
  charge trapping, shown on 22 nm planar and 14 nm FinFET. It needs no new materials, so it is a
  strong competitor to any added-material trim. (abstract-level)
- Evidence type: experimental.

**`zeinali2026ctt`**: M. Zeinali, S. Pamarti, "On-Chip Charge-Trap-Transistor-Based Mismatch
Calibration of an 8-Bit Thermometer Current-Source DAC," *IEEE Solid-State Circuits Letters*, 9,
53–56, 2026. DOI: 10.1109/LSSC.2026.3656261
- Relevance: programmable CTT Vth shifts used to tune near-minimum-size current sources on chip
  (22 nm FDSOI per the SSCS summary). It is recent nonvolatile per-device mismatch calibration
  without added materials. (abstract-level)
- Evidence type: experimental (per title and summary; confirm).

**`kothandaraman2002efuse`**: C. Kothandaraman, S. K. Iyer, S. S. Iyer, "Electrically programmable
fuse (eFUSE) using electromigration in silicides," *IEEE Electron Device Letters*, 23(9), 523–525,
2002. DOI: 10.1109/LED.2002.802657
- Relevance: one-time-programmable storage commonly used to hold trim codes, the
  "fuse + trim DAC" baseline. (metadata-level)
- Evidence type: experimental.

**`miyahara2008comparator`**: M. Miyahara, Y. Asada, D. Paik, A. Matsuzawa, "A low-noise
self-calibrating dynamic comparator for high-speed ADCs," *2008 IEEE A-SSCC*, pp. 269–272, 2008.
DOI: 10.1109/ASSCC.2008.4708780
- Relevance: digital self-calibration of dynamic-comparator offset. The abstract reports
  13.7 mV → 1.69 mV (1σ) in 90 nm CMOS. This is the volatile circuit-level calibration baseline.
  (abstract-level)
- Evidence type: experimental.

## G. Patents (publication numbers as shown on Google Patents)

All patent URLs follow the pattern `https://patents.google.com/patent/<number>/en`. Legal status is
whatever Google Patents displayed on 3 Dec 2026, which is not a legal opinion.

**`cheng2021febackgate`**: K. Cheng, S. P. Fetterolf, T. B. Hook (IBM), "Fully depleted SOI
transistor with a buried ferroelectric layer in back-gate," **US10903332B2**, granted 2021-01-26
(priority 2018-08-22). https://patents.google.com/patent/US10903332B2/en
- Relevance: a hafnium-oxide ferroelectric in the FDSOI back-gate stack. The description cites
  "enhanced back-gate tunability" and a negative-capacitance rationale. Claim 1 is a wafer-bonding
  fabrication method. The pages reviewed do not describe retained (nonvolatile) Vth trim.
- Evidence type: patent.

**`vanhoudt2025splitgate`**: J. Van Houdt (imec), "Split gate FerroFET," **US12439673B2**, granted
2025-10-07 (priority 2021-12-21; earlier publication US20230197807A1).
https://patents.google.com/patent/US12439673B2/en
- Relevance: ferroelectric under a program gate over part of the channel, with a separate select
  gate on a normal dielectric over the rest. It is precedent for a FE electrode controlling only
  part of a channel. FinFET is mentioned; nanosheet and CFET are not.
- Evidence type: patent.

**`sharma2024doublegate`**: A. A. Sharma, B. S. Doyle, R. Pillarisetty, P. Majhi, E. V. Karpov
(Intel), "Double-gated ferroelectric field-effect transistor," **US11895846B2**, granted 2024-02-06
(priority 2017-09-29). https://patents.google.com/patent/US11895846B2/en
- Relevance: a first gate with ferroelectric dielectric and a second gate with non-ferroelectric
  dielectric, independently driven (e.g. write and read). Polarization shifts the Vth seen by the
  device. No nanosheet, GAA or CFET mention was found.
- Evidence type: patent.

**`frank2019fecfet`**: D. J. Frank, P. M. Solomon, X. Sun (IBM), "Ferro-electric complementary FET,"
**US20190157278A1**, published 2019-05-23 (priority 2017-11-22; family lists grant US10615176B2).
https://patents.google.com/patent/US20190157278A1/en
- Relevance: the name overlaps with "ferroelectric CFET", but this is a negative-capacitance device
  with n and p contacts around one gate, not a vertically stacked CFET and not a trim. Useful for
  heading off a name-based objection.
- Evidence type: patent.

**`zhang2024nanosheetfe`**: J. Zhang, R. Vega, M. Wang, T. Ando (IBM), "Nanosheet transistor with
ferroelectric region," **US11973141B2**, granted 2024-04-30 (priority 2021-08-09).
https://patents.google.com/patent/US11973141B2/en
- Relevance: an MFMIS ferroelectric region on top of and optionally on the sidewall of a nanosheet
  stack, between internal and external gates. Framed as negative capacitance, not memory or trim.
  It is the closest found precedent for FE on a nanosheet-stack face.
- Evidence type: patent.

**`then2017fevt`**: H. W. Then, S. Dasgupta, M. Radosavljevic (Intel), "Ferroelectric-based
field-effect transistor with threshold voltage switching for enhanced on-state and off-state
performance," **WO2017171851A1**, published 2017-10-05 (priority 2016-04-01).
https://patents.google.com/patent/WO2017171851A1/en
- Relevance: an HZO-containing gate whose polarization state sets a lower or higher Vt, for RF
  switches. GAA is mentioned as a possible configuration.
- Evidence type: patent.

**`frougier2023cfetvt`**: J. Frougier, N. J. Loubet, R. Xie, M. Bergendahl, J. Rubin (IBM),
"Complementary field effect transistors having multiple voltage thresholds," **WO2023104536A1**,
published 2023-06-15 (priority 2021-12-06). https://patents.google.com/patent/WO2023104536A1/en
- Relevance: multi-Vt CFET through different work-function metals per top or bottom device, set at
  fabrication. This is the fab-time Vt baseline, with no post-fabrication adjustment.
- Evidence type: patent.

**`frougier2019cfetgate`**: J. Frougier, R. Xie, P. H. Suvarna (GlobalFoundries), "Vertically
stacked complementary-FET device with independent gate control," **US10510622B1**, granted
2019-12-17 (priority 2018-07-27). https://patents.google.com/patent/US10510622B1/en
- Relevance: separate gate electrodes and contacts for the upper and lower CFET devices, with
  different work-function materials. It is precedent for per-tier gate access in a CFET.
- Evidence type: patent.

**`kawasumi2011hcipatent`**: A. Kawasumi, Y. Urakawa (Toshiba), "Semiconductor integrated memory
circuit and trimming method thereof," **US8077499B2**, granted 2011-12-13 (priority 2008-08-26).
https://patents.google.com/patent/US8077499B2/en
- Relevance: the patent behind HCI sense-amp trimming. It senses which nMOS is stronger, then
  applies a hot-carrier bias only to that device, repeating a set number of times.
- Evidence type: patent.

**`pan2002hcitrim`**: Y. Pan (Chartered Semiconductor), "Use of hot carrier effects to trim analog
transistor pair," **US6380506B1**, granted 2002-04-30 (priority 1999-11-22).
https://patents.google.com/patent/US6380506B1/en
- Relevance: staged hot-carrier stress with re-measurement until offset meets spec. It is an early
  program/verify trim loop.
- Evidence type: patent.

**`hasler2010fgoffset`**: P. Hasler, V. Srinivasan, G. Serrano, J. Gray (Georgia Tech Research
Corp), "Method and device for performing offset cancellation in an amplifier using floating-gate
transistors," **US7714650B2**, granted 2010-05-11 (priority 2005-08-30).
https://patents.google.com/patent/US7714650B2/en
- Relevance: a floating-gate pair at the differential input cancels op-amp offset. Its background
  cites poly-fuse or laser trimming as costly alternatives.
- Evidence type: patent.

**`patel2017fgmismatch`**: U. N. Patel, A. Marshall, H. J. Stiegler, K. M. Jarreau (Texas
Instruments), "Mismatch correction in differential amplifiers using analog floating gate
transistors," **US9787263B2**, granted 2017-10-10 (priority 2015-11-23).
https://patents.google.com/patent/US9787263B2/en
- Relevance: differentially programmed floating-gate trim devices in each input leg, an industrial
  nonvolatile offset-trim precedent.
- Evidence type: patent.

**`maffitt2020mramtrim`**: T. M. Maffitt, J. K. DeBrosse, M. R. Wordeman (IBM), "Trimming MRAM sense
amp with offset cancellation," **US10726897B1**, granted 2020-07-28 (priority 2019-05-14).
https://patents.google.com/patent/US10726897B1/en
- Relevance: a two-phase sense scheme with separate reference and data trim circuits that correct
  device mismatch. It is an industrial sense-amp trim precedent, cited in `INDUSTRY_RELEVANCE.md`
  [T1].
- Evidence type: patent.

**`chan2016bodybias`**: A. K. Chan, V. Giridharan, S. R. Bahadur (Altera Corp; current assignee
shown as Tahoe Research Ltd), "Apparatus and method for sense amplifier offset cancellation,"
**US9384791B1**, granted 2016-07-05 (priority and filing 2014-12-30).
https://patents.google.com/patent/US9384791B1/en
- Relevance: an industrial per-sense-amp trim. An embedded controller steps an offset code until
  each amplifier's output passes a threshold, stores the codes in a memory-mapped RAM, and converts
  each code to a body bias on the input pair (M1/M2). This is the volatile body-bias trim baseline
  with a linear-search controller, also cited in `METHODOLOGY.md`.
- Evidence type: patent.

## H. HZO stack reliability and low-temperature processing (mostly cited in PROCESS_INTEGRATION.md)

**`yu2023hzo`**: E. Yu, X. Lyu, M. Si, P. D. Ye, K. Roy, "Interfacial Layer Engineering in Sub-5-nm
HZO: Enabling Low-Temperature Process, Low-Voltage Operation, and High Robustness," *IEEE
Transactions on Electron Devices*, 70(6), 2962–2969, 2023. DOI: 10.1109/TED.2023.3270397
- Relevance: thin HZO with an engineered interfacial layer for a low thermal budget and
  low-voltage operation. This bears on whether a late, low-temperature trim-wall step is plausible.
  (metadata-level)
- Evidence type: experimental (per title; confirm).

**`tian2021interlayer`**: F. Tian et al., "Impact of Interlayer and Ferroelectric Materials on Charge
Trapping During Endurance Fatigue of FeFET With TiN/HfxZr1-xO2/Interlayer/Si (MFIS) Gate Structure,"
*IEEE Transactions on Electron Devices*, 68(11), 5872–5878, 2021. DOI: 10.1109/TED.2021.3114663
(preprint: arXiv:2107.03854)
- Relevance: a nitrided (SiON) interlayer suppresses charge trapping compared with SiO2. Lower
  spontaneous polarization slows window degradation, but a very low value collapses the window. This
  bears on interface-layer choices in VTrim's MFIS-like trim stack. (abstract-level)
- Evidence type: experimental.

**`tan2021sinx`**: A. J. Tan, Y.-H. Liao, L.-C. Wang, J.-H. Bae, C. Hu, S. Salahuddin, "Ferroelectric
HfO2 Memory Transistors with High-κ Interfacial Layer and Write Endurance Exceeding 10^10 Cycles,"
arXiv:2103.08806, 2021. URL: https://arxiv.org/abs/2103.08806
- Relevance: a SiNx high-κ interfacial layer under 4.5 nm Zr-doped HfO2, with about 1 V window at
  ±3 V / 250 ns pulses. It is a reference point for programming voltage and pulse budget.
  (abstract-level; preprint, no journal reference listed on arXiv)
- Evidence type: experimental.

**`toprasertpong2022breakdown`**: K. Toprasertpong, M. Takenaka, S. Takagi, "Breakdown-limited
endurance in HZO FeFETs: Mechanism and improvement under bipolar stress," *Frontiers in Electronics*,
3, 1091343, 2022. DOI: 10.3389/felec.2022.1091343 (preprint: arXiv:2301.03742)
- Relevance: gate-insulator breakdown limits HZO FeFET endurance, and opposite-polarity pulses
  extend time-to-breakdown. This bears on the trim-pulse budget and isolation-dielectric
  reliability. It is the paper behind `PROCESS_INTEGRATION.md` [I2], whose venue was unverified
  there. (abstract-level)
- Evidence type: experimental.

**`ravikumar2026firstswitch`**: P. Ravikumar, P. Venkatesan, C. Park, N. Afroze, M. Tian, W. Chern,
S. Datta, S. Yu, S. Mahapatra, A. Khan, "The First Switch Effect in Ferroelectric Field-Effect
Transistors," arXiv:2601.21107, 2026. URL: https://arxiv.org/abs/2601.21107
- Relevance: the first write pulse generates over half of the fatigue traps in Si-channel FeFETs.
  This matters because VTrim's trim is meant to be few-pulse, so early-pulse damage dominates. The
  arXiv page comments that it was published in IEEE TDMR (2025), but no journal DOI was verified.
  (abstract-level)
- Evidence type: experimental.

**`hwang2025damage`**: J. Hwang, H. Shin, C. Kim, J. Ahn, S. Jeon, "Damage mitigation as a strategy
to achieve high ferroelectricity and reliability in hafnia for random-access-memory," *Journal of
Materials Chemistry C*, 13(1), 214–229, 2025. DOI: 10.1039/d4tc02460e
- Relevance: process-side mitigation of wake-up and reliability issues in hafnia, cited in
  `PROCESS_INTEGRATION.md` [I6]. (metadata-level)
- Evidence type: experimental (per title; confirm).

**`pesic2021variability`**: M. Pesic et al., "Variability sources and reliability of 3D — FeFETs,"
*2021 IEEE International Reliability Physics Symposium (IRPS)*, pp. 1–7, 2021.
DOI: 10.1109/IRPS46558.2021.9405118
- Relevance: variability and reliability of 3D FeFETs. Note that Crossref lists this at **IRPS
  2021**, while `PROCESS_INTEGRATION.md` [I5] labels it IEDM 2021 from a repository filename.
  (metadata-level)
- Evidence type: not yet confirmed (classify after reading).

---

**Count:** 82 entries (6 competition/tool, 19 CFET/forksheet, 7 variability/sense-amp,
11 FE fundamentals, 10 multi-gate/FE-compensation, 8 trimming, 14 patents, 7 HZO stack
reliability/process). Every entry has a matching key in `research/references.bib`.

**Searched but not included:** several hits were left out because their bibliographic data or
content could not be confirmed in this session. These include a 28 nm FD-SOI back-gate comparator
paper whose exact title was ambiguous, a "Ferroelectric FinFET" sidewall-spacer patent seen only as
a USPTO snippet, and the following snippet-only items from the teammate docs: the Abu Rahma 28 nm
SRAM quote, the Fraunhofer and MRS low-temperature HZO abstracts, the Senapati CRPS 2026 retention
paper, a 36kr trade report and vendor or slide-deck pages. Add them only after verifying them.

## H-10 source checks

- Loubet et al. report intra-tier sheet dimensions and distinguish layout widths from process data. [Paper](https://doi.org/10.23919/VLSIT.2017.7998183).
- Agrawal et al. report RibbonFET thickness-dependent mobility, threshold and resistance. [Paper](https://doi.org/10.1109/IEDM50854.2024.10873367).
- Gaskins et al. report film capacitance in Table II. Dunlap and Watters directly measure bulk Si. [Film study](https://doi.org/10.1149/2.0091710jss) · [Si measurement](https://doi.org/10.1103/PhysRev.92.1396).
- Alessandri et al. report a jointly fitted W/HZO/W switching profile. Takagi et al. report (100) planar inversion mobilities. [Switching](https://doi.org/10.1109/LED.2018.2872124) · [Mobility](https://doi.org/10.1109/16.337449).
- Shahin et al. report single-device TCAD threshold spreads for separate variability scenarios. [Paper](https://doi.org/10.1109/JXCDC.2025.3568622).
