# VTrim prior-art landscape and positioning

Status: v0.1, 3 December 2026. Owner: prior-art / innovation workstream.
Citations use the BibTeX keys in [`REFERENCES.md`](REFERENCES.md) and
[`../research/references.bib`](../research/references.bib).

> **Read this first.** This document positions VTrim against existing work. It is **not** a
> novelty, patentability or freedom-to-operate opinion. The spec forbids claiming "first" or
> patentability (spec §17, Risks), and the competition guide requires the team's own contribution
> to be identified when it builds on published work (`semi2026guide`, p. 7). The search behind this
> document is a limited web search of Google Patents pages, Crossref metadata, publisher and arXiv
> abstracts and imec/IRDS pages, plus leads passed on by other workstreams and verified here. It did not cover paid patent databases, non-English (CN/KR/JP) patent full
> text or IEEE Xplore full text. "Not found" below means *not found in this search*, not *does not
> exist*.

---

## 1. VTrim broken into comparable elements

| ID | VTrim element (from spec v0.1) |
|----|--------------------------------|
| E1 | Vertically stacked complementary nanosheets (CFET), nFET tier over pFET tier (ordering configurable) |
| E2 | HZO ferroelectric whose **retained** polarization shifts the effective channel threshold |
| E3 | The ferroelectric sits on a **trim electrode separate from the logic gate**; the logic gate itself is non-ferroelectric |
| E4 | The trim electrode is **localized on one nanosheet face**, so the logic gate becomes three-sided (B0 → B1 penalty) |
| E5 | **Per-tier** (segmented, V1) or **shared** (V2) trim electrodes, characterized by a 2×2 coupling matrix K (diagonal plus cross-tier terms) |
| E6 | **Post-fabrication, closed-loop** program/verify using only observed offset, with a bounded pulse budget |
| E7 | Target use: **input-referred offset of a clocked differential sense amplifier** |

Prior art is assessed element by element (section 3) and then as a combination (sections 5 and 6).

## 2. Landscape by family

### 2.1 CFET and forksheet architectures (E1)
- **CFET is established and on industrial roadmaps.** imec proposed CFET for scaling beyond N3
  (`ryckaert2018cfet`) and integrated monolithic CFET on 300 mm wafers (`subramanian2020cfet`).
  Intel showed stacked NMOS-on-PMOS nanoribbons (`huang2020stacked`) and a 60 nm gate-pitch stacked
  inverter with backside contacts (`radosavljevic2023stacked`). TSMC showed CFET devices at 48 nm
  gate pitch (`liao2023cfet`) and a functional monolithic CFET inverter (`liao2024cfet`). Samsung
  showed stacked devices at IEDM 2023 (`moore2023spectrum`, secondary source). imec's current roadmap
  places monolithic CFET at A7 and studies scaling to A3 (`imec2026mcfet`, `yang2025mcfet`,
  `vandooren2024mcfet`). IRDS projects CFET as the next evolution of lateral GAA (`irds2022mm`).
- **Sequential vs monolithic.** Sequential CFET allows independent top and bottom device
  optimization (`imec2022cfet`, `schuddinck2022ppac`). Split, independent gating of the two tiers is
  already patented and simulated without ferroelectrics (`frougier2019cfetgate`,
  `jung2024splitgate`).
- **Threshold voltage in CFET is set at fabrication.** Middle dielectric isolation "allows different
  threshold voltages to be set for the top and bottom devices" (`imec2026mcfet`). Multi-Vt CFETs use
  different work-function metals per device (`frougier2023cfetvt`). None of these sources describes
  post-fabrication adjustment.
- **Forksheet.** The forksheet places n and p sheets on either side of a dielectric wall
  (`weckx2019forksheet`). The outer-wall variant moves a roughly 15 nm SiO2 wall to the cell boundary
  (`imec2025outerwall`, `verschueren2025outerwall`). Forksheet walls are **passive dielectrics**. No
  forksheet with a ferroelectric or programmable wall was found.
- **CFET variability.** Simulation studies report that GAA nanosheet CFET tiers vary differently,
  with p-FETs reported as especially sensitive (`kola2025cfet`). Classic matching theory
  (`pelgrom1989matching`) explains why minimum-size sense-amp pairs have offset.

### 2.2 Ferroelectric hafnia and FeFET memory (E2)
- Ferroelectric HfO2 was reported in 2011 (`boscke2011hfo2`) and extended to the HfO2–ZrO2 system
  in 2012 (`muller2012zro2`). FeFET memory has been integrated in 28 nm HKMG (`trentzsch2016fefet`)
  and 22 nm FDSOI (`dunkel2017fefet`). For overviews, read `mulaosmanovic2021review` and
  `khan2020fefet`.
- A Vth shift from retained polarization is **the defining FeFET mechanism**, so E2 is prior art.
- Device-to-device FeFET variability linked to HZO grain and phase structure is substantial
  (`glasmann2025variability`, spec [4]). Interfacial layers in MIS-type stacks affect internal field
  and endurance (`chae2021hzo`, spec [5]). Both bear on VTrim's trim stack.
- Hafnia has been integrated around stacked GAA nanosheets for hysteresis-free operation
  (`kim2025mpb`), and as a negative-capacitance region on a nanosheet stack top or sidewall
  (`zhang2024nanosheetfe`). Neither is a retained-state trim.

### 2.3 Separate ferroelectric "write" gate and non-ferroelectric "read" gate (E3, E4)
- **Asymmetric double-gate and dual-port FeFETs on 22 nm FDSOI.** Writing goes through the
  ferroelectric gate and reading through the separate non-ferroelectric gate, here the buried oxide
  (`mulaosmanovic2021doublegate`, `zhao2023dualport`). The reported benefits are an amplified memory
  window and a disturb-free read. `zhao2023dualport` explicitly targets **tunable analog
  electronics**, demonstrated with a frequency-tunable ring oscillator.
- **Patents.** These cover a non-ferroelectric second gate driven independently of a ferroelectric
  first gate (`sharma2024doublegate`, Intel), and a ferroelectric program gate over part of the
  channel with a separate select gate over the rest (`vanhoudt2025splitgate`, imec).
- **Localized ferroelectric under dedicated gate segments.** HZO under only the polarity gates of
  an SOI reconfigurable FET gives retained, programmable barrier modulation (`nazzari2025rfet`;
  related `sessi2020nanowire`). In an organic dual-gate FeFET, a non-ferroelectric control gate
  tunes the threshold position (`katsouras2015dualgate`). A simulation compares double-gate and
  back-gated HZO FeFET electrostatics (`wen2022hzo`).
- **Ferroelectric in the back-gate path of FDSOI.** IBM patented a hafnium-oxide ferroelectric in
  the back-gate stack for "enhanced back-gate tunability" (`cheng2021febackgate`). A 2025 simulation
  study reports large back-gate Vth leverage with a ferroelectric BOX (`cristoloveanu2025febox`).
  Whether either provides a *retained* trim at zero back bias was not established in the material
  reviewed.

### 2.4 Post-fabrication trimming and offset calibration (E6, E7)
- **Hot-carrier-injection (HCI) trim of sense-amplifier offset.** This has been demonstrated in a
  40 nm SRAM (`kawasumi2010hci`) and patented with a measure-then-stress loop
  (`kawasumi2011hcipatent`). Staged HC stress with re-measurement for analog pairs was patented
  earlier (`pan2002hcitrim`). These form the closest application-level prior art: nonvolatile,
  per-device, post-fabrication Vth trim of exactly the circuit VTrim targets.
- **Floating-gate trim.** Floating-gate offset trim is used in amplifiers (`hasler2001autozero`,
  `hasler2010fgoffset`, `patel2017fgmismatch`).
- **Charge-trap transistors (CTT).** CTTs give a nonvolatile Vth shift in unmodified HKMG logic
  devices (`khan2017ctt`) and are now used for on-chip DAC mismatch calibration (`zeinali2026ctt`).
- **Body bias and back-gate.** Adaptive body bias works per die (`tschanz2002abb`). FDSOI back-gate
  Vth control is used for comparator offset calibration with a successive-approximation search
  (`feng2020fdsoi`). An Altera patent trims each sense amplifier in an array by stepping a code
  until the output passes a threshold, holding the codes in RAM and converting each to a body bias
  on the input pair (`chan2016bodybias`). All three need the bias held during operation, so the
  trim is volatile. The patent does not say whether the code RAM itself is volatile.
- **Digital and circuit calibration.** Self-calibrating dynamic comparators (`miyahara2008comparator`)
  and fuse-stored trim codes (`kothandaraman2002efuse`) are the mainstream industrial approach.
- **Ferroelectric programming used as a calibration or compensation knob.** Programmable
  ferroelectric IGZO TFTs compensate device-to-device Vth variation in displays (`joch2024igzo`).
  FeFET multilevel states calibrate delay in a 28 nm CMOS in-memory-computing macro
  (`mattar2026fefet`).
- **A programmed FeFET state as a nonvolatile offset trim.** An October 2026 preprint
  (`mattar2026vtc`) uses the multilevel state of a single-gate FeFET in 28 nm HKMG as the
  input-referred offset trim of a voltage-to-time converter. The chip is measured at 10 MS/s, and
  calibration to within 10 mV offset across corners and ±10% supply is shown in post-layout
  simulation. The analog input drives the same gate that is programmed. There is no separate trim
  electrode and no sense amplifier, and retention of the trim is left to future work. This is the
  **closest ferroelectric offset-trim precedent found** (section 5.2).

## 3. Comparison table

"CFET-compatible?" asks whether a source *demonstrates or describes* use in a stacked CFET. Where it
does not, the entry says so; it does not mean the approach is impossible in a CFET.

| # | Approach | Mechanism | Nonvolatile? | Per-device granularity? | CFET-compatible? | Main overhead / limitation | Key reference(s) |
|---|----------|-----------|--------------|-------------------------|------------------|----------------------------|------------------|
| 1 | Fab-time multi-Vt (work-function metal, dipole, MDI) | Gate work function set in RMG; top and bottom tiers can differ | Fixed, not programmable | Per device *type*, not per instance; cannot cancel random mismatch | Yes (described for CFET) | Extra masks; no post-fab correction | `frougier2023cfetvt`, `frougier2019cfetgate`, `imec2026mcfet` |
| 2 | Fuse-stored code + trim DAC / switchable devices | Code selects added current, capacitance or width | Code nonvolatile (eFuse is one-time) | Per circuit, if each SA has a trim bank | Device-agnostic (circuit level) | Trim-bank area, added load, one-time programming | `kothandaraman2002efuse` |
| 3 | Digital self-calibration of comparator offset | Loop adjusts internal imbalance; code held in register | Volatile unless code is stored in NVM | Per comparator | Device-agnostic | Calibration time, logic, parasitics | `miyahara2008comparator` |
| 4 | Body bias / FDSOI back-gate | Substrate or back-gate voltage shifts Vth | Volatile (bias must be held) | Per die/well; per device needs separate wells | Not established in sources reviewed (CFET tiers have no BOX back gate) | Bias generators, routing, well isolation | `tschanz2002abb`, `feng2020fdsoi`, `chan2016bodybias` |
| 5 | Floating-gate trim | Stored charge on isolated gate (tunnelling / hot-electron injection) | Yes | Per device | Not demonstrated in sources reviewed | Tunnelling-capable oxide, high-voltage programming, extra devices | `hasler2001autozero`, `hasler2010fgoffset`, `patel2017fgmismatch` |
| 6 | Hot-carrier-injection trim | HC stress raises Vth of the selected device | Yes (quasi-permanent) | Per device | Not demonstrated in sources reviewed | **Unidirectional** (raises Vth only); uses a degradation mechanism in the logic gate oxide; stress circuitry | `kawasumi2010hci`, `kawasumi2011hcipatent`, `pan2002hcitrim` |
| 7 | Charge-trap transistor (CTT) | Self-heating-enhanced charge trapping in HKMG high-k | Yes (multiple-time programmable) | Per device | Not demonstrated in sources reviewed; uses standard HKMG stack | **No new materials**; programming through logic terminals | `khan2017ctt`, `zeinali2026ctt` |
| 8 | Single-gate FeFET (FE in the logic gate stack) | Polarization in gate dielectric shifts Vth | Yes | Per device | FE in nanosheet gate stacks reported (NC/MPB, not trim) | FE in every logic gate; read disturb; window scales with FE thickness | `mulaosmanovic2021review`, `trentzsch2016fefet`, `dunkel2017fefet`, `kim2025mpb` |
| 9 | Dual-port / asymmetric double-gate FeFET | FE write gate plus separate non-FE read gate | Yes | Per device | Planar FDSOI only in sources reviewed | Second gate/terminal; relies on BOX as second port | `mulaosmanovic2021doublegate`, `zhao2023dualport`, `sharma2024doublegate` |
| 10 | Split-gate FerroFET / localized FE under a gate segment | FE under program/polarity gate on part of channel; separate select/control gate | Yes | Per device | Not described (FinFET mentioned in patent) | Two gates per device; channel partitioned | `vanhoudt2025splitgate`, `nazzari2025rfet` |
| 11 | Ferroelectric back gate / FE BOX in FDSOI | FE in back-gate stack enhances back-bias Vth leverage | Retention not established in sources reviewed | Per back-gate region | No (needs BOX/back gate) | Bonded or special substrate | `cheng2021febackgate`, `cristoloveanu2025febox` |
| 12 | FE programming to cancel Vth variation (display TFTs) | Per-TFT polarization programming | Yes | Per device | No (IGZO TFT) | FE gate stack in every TFT | `joch2024igzo` |
| 13 | FeFET state as calibration knob in a CMOS macro | Multilevel FeFET states set delay | Yes | Per cell | No (28 nm HKMG) | FeFET integration | `mattar2026fefet` |
| 14 | FeFET programmed state as converter offset trim | Multilevel state of the single-gate FeFET that also receives the analog input sets the input-referred offset | Yes (retention of trim not measured) | Per converter (one FeFET) | No (28 nm HKMG; no nanosheet or CFET) | FE in the signal-path gate, so read and trim share one gate; leaker-bias co-calibration | `mattar2026vtc` |
| **15** | **VTrim (proposed; simulation only)** | Retained HZO polarization on a separate trim electrode on one nanosheet face, per tier | **Intended**; retention, imprint and disturb modelled only as scenarios | **Per tier per device** (V1) or shared (V2) | **Target architecture**; no fabricated device | Lost gate coverage (3-sided gate); extra terminal per tier; HZO + dielectric integration; programming voltage; cross-tier coupling | this project (spec v0.1) |

## 4. Element-by-element prior-art map

| Element | Status in found literature | Closest references |
|---------|---------------------------|--------------------|
| E1 CFET | **Clearly prior art** (industrial demonstrations) | `liao2024cfet`, `radosavljevic2023stacked`, `imec2026mcfet` |
| E2 Retained FE polarization shifts Vth | **Clearly prior art** (FeFET principle) | `mulaosmanovic2021review`, `boscke2011hfo2` |
| E3 FE on an electrode separate from the logic/read gate | **Clearly prior art** in planar FDSOI and patents | `mulaosmanovic2021doublegate`, `zhao2023dualport`, `sharma2024doublegate`, `vanhoudt2025splitgate` |
| E4 FE localized to part of the channel periphery | **Partial precedent**: FE on part of channel *length* (split gate, RFET polarity gates) and NC ferroelectric on a nanosheet-stack sidewall. No retained-state trim on one *face* of a GAA sheet was found | `vanhoudt2025splitgate`, `nazzari2025rfet`, `zhang2024nanosheetfe` |
| E5 Per-tier trim in a stacked n/p pair with cross-coupling analysis | **Not found as a ferroelectric trim.** Independent tier gates exist without FE | `frougier2019cfetgate`, `jung2024splitgate` |
| E6 Post-fab nonvolatile program/verify trim | **Clearly prior art** (HCI, FG, CTT) | `kawasumi2011hcipatent`, `pan2002hcitrim`, `zeinali2026ctt` |
| E7 Trimming sense-amp offset specifically | **Clearly prior art** (HCI; body bias) | `kawasumi2010hci`, `chan2016bodybias` |
| FE used to compensate device variation | **Prior art in other device classes** | `joch2024igzo`, `mattar2026fefet` |
| FE programmed state used as a circuit offset trim | **Prior art** (single-gate FeFET in a 28 nm voltage-to-time converter; measured chip, corner calibration in post-layout simulation) | `mattar2026vtc` |
| "Ferroelectric wall" in a forksheet | **Not found**; forksheet walls are passive SiO2 or dielectric | `imec2025outerwall`, `weckx2019forksheet` |

**Reading of the map:** every element E1–E4, E6 and E7 has direct precedent, and so does the
broader idea of using a ferroelectric state to trim circuit offset (`mattar2026vtc`). What the
search did **not** surface is a document that combines all of them. That combination is a CFET in which each
tier carries its own face-localized ferroelectric trim electrode, separate from a non-ferroelectric
logic gate, programmed after fabrication to cancel sense-amplifier offset, with the n/p
cross-coupling treated explicitly. That is the space VTrim occupies. It is a **combination**, and
its value has to be shown by evidence, not asserted.

## 5. Closest prior art: what judges might cite

### 5.1 Dual-port / asymmetric double-gate FeFET (`mulaosmanovic2021doublegate`, `zhao2023dualport`; patent `sharma2024doublegate`)
- **Shared with VTrim:** the core topology. A ferroelectric "write/trim" port is separate from a
  non-ferroelectric "read/logic" port, and retained polarization shifts the threshold seen from
  the read gate. It is explicitly proposed for tunable analog circuits, and its motivation (avoiding
  read disturb) is also why VTrim separates the trim terminal.
- **Different:** planar 22 nm FDSOI with the buried oxide as the second port and one channel per
  device. It is not stacked, does not involve gate-coverage loss in GAA, and is not used for offset
  trimming.
- **Likely judge objection:** "VTrim is a dual-port FeFET moved into a CFET."
- **Suggested response:** accept the lineage openly on a slide. The question VTrim adds is whether
  that principle still works when (i) there is no BOX and the FE must sit on a sheet face, (ii) the
  logic gate loses a face of control, and (iii) two tiers share one footprint and can couple. Then
  show the evidence (DX3, DX4 below).

### 5.2 FeFET multilevel state as a nonvolatile offset trim (`mattar2026vtc`; related `mattar2026fefet`)
- **Shared with VTrim:** the closest *functional* match found. A retained ferroelectric
  polarization state is programmed after fabrication specifically to cancel a circuit's
  input-referred offset, in a foundry 28 nm HKMG FeFET process. It is per device, multilevel and
  nonvolatile in intent. The same group's macro paper uses FeFET multilevel states as a delay
  calibration knob.
- **Different:** a single-gate FeFET whose gate also receives the analog input, so trim and signal
  share one gate. It is a voltage-to-time converter, not a clocked sense amplifier, in planar
  28 nm, not GAA or CFET. No program/verify loop is described, and retention of the trimmed
  offset is listed as future work. The 10 mV corner result is post-layout simulation; the
  linearity improvement is measured.
- **Likely judge objection:** "Ferroelectric offset trim was already shown in 2026, on a real 28 nm
  chip."
- **Suggested response:** agree, and cite it on the lineage slide. VTrim must not claim
  ferroelectric offset trimming as such. Its question is narrower: what changes when the
  ferroelectric is moved **off the signal gate** onto a separate face electrode, in a **stacked
  n/p pair**, inside a **sense amplifier**, with **closed-loop** program/verify. DX5 (read-path
  isolation, with a single-gate "trim in the signal gate" surrogate in the spirit of this paper)
  and DX3 (tier coupling) are the experiments that address exactly this difference.
- **Status:** a preprint (arXiv v1, 4 Oct 2026) with no journal reference listed. Re-check its
  status before submission.

### 5.3 HCI-trimmed sense amplifiers (`kawasumi2010hci`, `kawasumi2011hcipatent`; `pan2002hcitrim`)
- **Shared with VTrim:** the same goal and the same loop. It is a nonvolatile, per-device,
  post-fabrication Vth trim of sense-amplifier offset with measure → stress → re-measure, shown in
  silicon at 40 nm.
- **Different:** it uses a degradation mechanism in the logic transistor's own gate oxide, can only
  raise Vth, and needs no new material or terminal. VTrim uses a separate terminal and a
  ferroelectric that can in principle be programmed in both directions, at the cost of extra process
  and lost gate coverage.
- **Likely judge objection:** "Sense-amp offset was already trimmed after fabrication in 2010."
- **Suggested response:** agree. VTrim's case rests on what a *bidirectional, separately addressed*
  trim adds, such as re-trim after drift or not stressing the logic oxide, and on showing the cost
  honestly (DX1, DX2, DX6). If an HCI-like surrogate matches VTrim on matched samples, report that.

### 5.4 Charge-trap transistor trimming (`khan2017ctt`, `zeinali2026ctt`)
- **Shared with VTrim:** a nonvolatile Vth shift in logic-class transistors used for on-chip
  mismatch calibration (DAC current sources, 2026).
- **Different:** it adds no new materials, which is VTrim's weakest comparison point on process cost.
  Programming goes through the logic terminals.
- **Likely judge objection:** "Why add HZO and an electrode when CTT gives nonvolatile trim for
  free?"
- **Suggested response:** treat CTT as a serious baseline. VTrim must show something CTT-style
  trimming does not give in the CFET context, such as trim-range control per tier, read-path
  isolation or reversibility, or else state the limitation.

### 5.5 Ferroelectric in the back-gate path and body-bias / back-gate offset calibration (`cheng2021febackgate`, `cristoloveanu2025febox`, `feng2020fdsoi`, `chan2016bodybias`)
- **Shared with VTrim:** a ferroelectric in a gate other than the logic gate, used to enlarge Vth
  tuning, and back-gate or body-bias Vth control used for comparator and sense-amp offset
  calibration with a search loop. The Altera patent is an industrial per-sense-amp version with a
  linear-search controller.
- **Different:** these require an FDSOI BOX/back gate, which stacked GAA tiers lack. The IBM patent
  emphasizes negative-capacitance-enhanced *biased* tuning, not retained trim. Back-gate calibration
  and body-bias calibration are volatile, which matches VTrim's B2 baseline.
- **Suggested response:** position VTrim as asking whether a retained, back-gate-like trim can be
  recovered in a geometry with no back gate, and compare against B2 (volatile bias) explicitly.

### 5.6 Ferroelectric variability compensation and split-gate structures (`joch2024igzo`, `vanhoudt2025splitgate`, `nazzari2025rfet`)
- **Shared with VTrim:** `joch2024igzo` uses ferroelectric programming specifically to cancel
  device-to-device Vth spread, the same purpose in a display TFT. The split-gate and RFET devices
  place a ferroelectric under a dedicated gate on part of one channel, the same structural idea.
- **Different:** these are not CMOS logic CFETs or sense amplifiers. The split partitions the channel
  *length*, not one *face* of a GAA sheet.
- **Suggested response:** cite them as evidence that the concept is physically credible, and as
  reasons VTrim does not claim the idea of ferroelectric Vth compensation itself.

### Also worth knowing (name collisions)
- `frank2019fecfet` ("Ferro-electric complementary FET", IBM) is a negative-capacitance device with
  n and p contacts around one gate. It is **not** a stacked CFET and not a trim. Know it in case a
  judge cites it by name.
- `zhang2024nanosheetfe` (IBM) places a ferroelectric region on a nanosheet stack's top or sidewall
  for negative capacitance. It is the closest found *geometry* on a nanosheet, but with a different
  purpose and no retained trim.

## 6. What VTrim may add (positioning, not a novelty claim)

These are hypotheses about where VTrim's contribution could lie. Each one must be backed by the
project's own simulation evidence, or dropped.

1. **A CFET-specific integration question.** In the sources found, separated FE-port devices are
   planar, FDSOI or single-channel. VTrim asks whether a face-localized FE electrode can trim each
   tier of a stacked n/p pair, and reports the full coupling matrix K: singular values, condition
   number and segmented-vs-shared comparison. This question does not arise for a single planar
   device.
2. **Explicit cost accounting.** VTrim separates the geometry penalty of giving up one gate face
   (B0 vs B1) from the benefit of the retained polarization (V1 vs B1). Prior trimming work does not
   need to give up gate control.
3. **A circuit-level, matched-sample evaluation.** The chain runs from device electrostatics to
   ferroelectric state, compact Vth, sense-amp offset and closed-loop program/verify. It is
   evaluated against volatile bias trim (B2), passive wall (B1), shared control (V2) and an oracle
   (UB), all on the *same* mismatch samples. Failures and null results are reported.
4. **Reprogrammability as a testable design property.** HCI trims one way and eFuse is one-time.
   Whether an FE trim can re-centre offset in both directions after drift is a hypothesis to test
   (DX2), not a result.

**Suggested positioning statement (slides and report):**
> *VTrim builds on three established lines of work: dual-port FeFETs that separate a ferroelectric
> write gate from the read gate, post-fabrication offset trimming of sense amplifiers, and the
> recent use of a programmed FeFET state as a nonvolatile offset trim in a 28 nm converter. It
> tests in simulation whether such a trim can be carried into a stacked CFET by placing an HZO trim
> electrode on one face of each nanosheet tier, separate from the logic gate. We quantify the trim
> range, the n/p cross-coupling and the gate-control penalty this requires, and compare it with
> volatile and conventional trimming on identical mismatch samples.*

**Short version (pitch, about 15 s):** "Ferroelectric second gates, ferroelectric offset trims and
sense-amp trimming all exist. VTrim asks whether they still work, and what they cost, inside a
stacked CFET."

**Do NOT claim** (spec §17 and `semi2026guide` p. 7):
- "first", "novel", "unique", "patentable", "no prior art", or "nobody has done this";
- "first ferroelectric (or FeFET) offset trim" or "first nonvolatile ferroelectric calibration".
  `mattar2026vtc` already does this in silicon at 28 nm, and `joch2024igzo` does it for TFT Vth;
- "outperforms HCI / CTT / floating-gate / digital calibration", unless shown on matched samples
  with uncertainty, and even then only within the simulated assumptions;
- "nonvolatile" meaning "permanent" or "zero drift". Retention, imprint, fatigue and disturb are
  scenarios unless fitted to data;
- "validated", "fabrication-ready" or "experimentally demonstrated". The work is simulation, fidelity
  F0–F2;
- the earlier exploratory 6.1% / 7.3% / 10–50 mV figures as results (spec §6);
- "body bias does not work in CFET", unless a source is found and cited. The search did not verify
  this.

## 7. Proposed differentiation experiments

These experiments are designed to make the *distinct* part of VTrim visible to judges. Each maps to
the spec's experiment matrix (E01–E10) and baselines (B0, B1, B2, V1, V2, UB). Any "literature-style"
trim below is a **labelled behavioural surrogate** built in VTrim's compact model. It is not a
reproduction of the cited hardware, and it must be labelled that way on every figure.

| ID | Experiment | What it shows | Spec link | Key output / figure |
|----|-----------|---------------|-----------|---------------------|
| DX1 | **Matched-sample trim ladder.** Same seeds and mismatch samples for B0, B1, B2, V1, V2 and UB, plus two surrogates: **S-HCI** (one-way +ΔVth on one device per step, quantized, no erase) and **S-DAC** (N-bit digital offset code, volatile, with added input capacitance) | Where VTrim sits relative to established mechanisms, not just against "no trim" | E08, E10 | Paired offset distributions (σ, p95\|offset\|, success rate, failures) with bootstrap CIs; delay, energy and programming pulses per method |
| DX2 | **Re-trim after drift.** After first calibration, apply a signed drift scenario (BTI-like ΔVth of either sign), then re-run the controller | Whether bidirectional FE trim recovers cases a one-way trim cannot without over-trimming the partner device | E07, E09 | Fraction of samples re-centred within tolerance, pulses used, failure reasons, FE vs S-HCI |
| DX3 | **Tier independence in the stack.** Extract K = [[Knn, Knp],[Kpn, Kpp]] for V1 (segmented) and V2 (shared) across geometry sweeps | The CFET-specific question: can n and p tiers be trimmed independently? A planar dual-port FeFET has one channel, so its K is scalar | E03 | K, singular values, condition number vs inter-tier spacing and isolation; correctable region in (ΔVth,n, ΔVth,p) space |
| DX4 | **Gate-coverage vs trim-range Pareto.** Sweep trim-face fraction, HZO thickness and inter-electrode dielectric | Whether any geometry gives a net benefit at sense-amp level after paying the B1 penalty. This is the most important honesty figure | E01, E03, E05 | ΔVth range per unit retained P vs on-current, SS (at F2) and inverter delay loss; Pareto front with B0/B1 markers |
| DX5 | **Read-path isolation.** Compute the field across HZO during sense-amp reset/evaluate with the trim terminal grounded vs floating; compare with a surrogate in which the FE sits in the logic gate (single-gate FeFET in the SA, the configuration `mattar2026vtc` uses in a converter) | The design rationale shared with dual-port FeFETs (no read disturb) in VTrim's geometry, and the main measurable difference from single-gate FeFET offset trim | E06, E09 | Peak field across HZO vs switching threshold over many SA cycles; ΔP after N reads (scenario) |
| DX6 | **Overhead accounting.** Terminals per SA, routing proxy, programming energy (tracked separately), time-to-calibrate | That VTrim's cost is stated, not hidden; comparison with S-DAC and fuse-coded trim | E05, E08 | Table: area/routing proxy, read-energy delta, programming energy, pulses (median and p95) |
| DX7 | **Trim-element variability.** Inject FE domain and threshold variability (informed by `glasmann2025variability`) into the trim stack itself | Why closed-loop program/verify is needed, and its residual error when the trim element is variable | E02, E07, E09 | Residual offset vs FE variability level, open-loop vs closed-loop |

**Minimum set if time runs short:** DX1, DX3 and DX4. Together they answer "better than what?",
"is it CFET-specific?" and "at what cost?". A null or negative result in any of them is valid
evidence (spec §9) and should be presented, for example as "the gate-coverage penalty exceeds the
trim benefit for walls narrower than X".

**Presentation hooks for the innovation criterion** (the 20% weight, `semi2026guide` pp. 18–19):
- One "lineage" slide: dual-port FeFET + FeFET offset trim (`mattar2026vtc`) + HCI sense-amp trim
  + CFET → VTrim, with a column for what changes in each.
- One Pareto figure (DX4) and one K-matrix figure (DX3). These are the CFET-specific results. If
  time allows, add DX5, because it separates VTrim from single-gate FeFET trim.
- One matched-sample comparison (DX1) with surrogates clearly labelled.

## 8. Search coverage and open gaps

- **Searched:** CFET and forksheet (imec, Intel, TSMC, Samsung coverage); FeFET fundamentals and
  reviews; dual, double, split and back-gate FeFET; ferroelectric BOX; HCI, floating-gate, CTT,
  body-bias, fuse and digital offset trimming; Google Patents for ferroelectric plus nanosheet,
  CFET, forksheet, back-gate, split-gate and double-gate topics; the competition guide.
- **Queries that returned nothing directly relevant:** "forksheet + ferroelectric wall";
  "CFET + ferroelectric threshold trim"; "FeFET or ferroelectric trim of sense-amplifier or
  comparator offset". These gaps are what the combination positioning rests on. They are search
  results, not proof of absence. The circuit workstream later surfaced `mattar2026vtc`, a
  ferroelectric offset trim in a converter, which this search had missed. It was verified on arXiv
  and is now in section 5.2. Treat that as a reminder that the remaining gaps are provisional.
- **Not covered:** paid patent databases and claim-level full-text search; CN/KR/JP patent full
  text; IEEE Xplore full text (abstract-level only); recent conference proceedings not yet indexed
  by Crossref; dissertations.
- **Recommended before submission:** (1) rerun Google Patents searches for "ferroelectric" with
  "complementary FET" / "stacked nanosheet" and "trim" / "offset" / "calibration", and check
  "cited by" lists of `vanhoudt2025splitgate`, `sharma2024doublegate` and `cheng2021febackgate`,
  and arXiv or Scholar alerts for citations of `mattar2026vtc`;
  (2) read the full text of the closest items in section 5; (3) ask the mentor whether their
  company has internal or published work in this space; (4) if patent options matter to the team or
  university, consult the technology-transfer office before 24 Jan 2027, because the guide grants
  SEMI a licence to feature submissions publicly and warns against disclosing material subject to
  pending applications (`semi2026guide`, p. 7).

## 9. Sources

Every key cited in this document is listed below, grouped as in the bibliography. Full citations,
relevance notes and evidence types are in [`REFERENCES.md`](REFERENCES.md), and BibTeX entries are
in [`../research/references.bib`](../research/references.bib). All 59 keys resolve to entries
there. Each source was found and checked in this session through Crossref metadata, publisher or
arXiv abstract pages, Google Patents pages, or the competition guide PDF. Most journal and
conference items were read at **abstract level only**; see the evidence-type notes in
`REFERENCES.md` before quoting numbers.

**A. Competition and toolchain (spec [1], [6], [7], [8], [9])**

- `semi2026guide`: SEMI Foundation, "Chip the Future Challenge 2026–2027: Official Competition Guide", PDF, 2026. <https://semifoundation.org/wp-content/uploads/2026/09/SEMI_CTF-Competition-Guide_Final.pdf>

**B. CFET and forksheet architecture (spec [2], [3])**

- `imec2026mcfet`: imec, "Performance boosters to scale monolithic CFET across multiple logic technology nodes", imec article, 2026. <https://www.imec-int.com/en/articles/performance-boosters-scale-monolithic-cfet-across-multiple-logic-technology-nodes>
- `imec2025outerwall`: imec, "Outer wall forksheet to bridge nanosheet and CFET device architectures in the logic technology roadmap", imec article, 2025. <https://www.imec-int.com/en/articles/outer-wall-forksheet-bridge-nanosheet-and-cfet-device-architectures-logic-technology>
- `imec2022cfet`: imec, "Imec puts complementary FET (CFET) on the logic technology roadmap", imec article, 2022. <https://www.imec-int.com/en/articles/imec-puts-complementary-fet-cfet-logic-technology-roadmap>
- `ryckaert2018cfet`: Ryckaert et al., "The Complementary FET (CFET) for CMOS scaling beyond N3", 2018 IEEE Symposium on VLSI Technology, 2018. DOI 10.1109/VLSIT.2018.8510618
- `weckx2019forksheet`: Weckx et al., "Novel forksheet device architecture as ultimate logic scaling device towards 2nm", 2019 IEEE International Electron Devices Meeting (IEDM), 2019. DOI 10.1109/IEDM19573.2019.8993635
- `subramanian2020cfet`: Subramanian et al., "First Monolithic Integration of 3D Complementary FET (CFET) on 300mm Wafers", 2020 IEEE Symposium on VLSI Technology, 2020. DOI 10.1109/VLSITechnology18217.2020.9265073
- `huang2020stacked`: Huang et al., "3-D Self-aligned Stacked NMOS-on-PMOS Nanoribbon Transistors for Continued Moore's Law Scaling", 2020 IEEE International Electron Devices Meeting (IEDM), 2020. DOI 10.1109/IEDM13553.2020.9372066
- `schuddinck2022ppac`: Schuddinck et al., "PPAC of sheet-based CFET configurations for 4 track design with 16nm metal pitch", 2022 IEEE Symposium on VLSI Technology and Circuits, 2022. DOI 10.1109/VLSITechnologyandCir46769.2022.9830492
- `radosavljevic2023stacked`: Radosavljević et al., "Demonstration of a Stacked CMOS Inverter at 60nm Gate Pitch with Power Via and Direct Backside Device Contacts", 2023 International Electron Devices Meeting (IEDM), 2023. DOI 10.1109/IEDM45741.2023.10413678
- `liao2023cfet`: Liao et al., "Complementary Field-Effect Transistor (CFET) Demonstration at 48nm Gate Pitch for Future Logic Technology Scaling", 2023 International Electron Devices Meeting (IEDM), 2023. DOI 10.1109/IEDM45741.2023.10413672
- `liao2024cfet`: Liao et al., "First Demonstration of Monolithic CFET Inverter at 48nm Gate Pitch Toward Future Logic Technology Scaling", 2024 IEEE International Electron Devices Meeting (IEDM), 2024. DOI 10.1109/IEDM50854.2024.10873334
- `vandooren2024mcfet`: Vandooren et al., "Monolithic-CFET with Direct Backside Contact to Source/Drain and Backside Dielectric Isolation", 2024 IEEE International Electron Devices Meeting (IEDM), 2024. DOI 10.1109/IEDM50854.2024.10873520
- `yang2025mcfet`: Yang et al., "Multi-node scaling potential of monolithic CFET", 2025 IEEE International Electron Devices Meeting (IEDM), 2025. DOI 10.1109/IEDM50572.2025.11353555
- `verschueren2025outerwall`: Verschueren et al., "Extending the Gate-All-Around (GAA) Era to the A10 Node: Outer Wall Forksheet Enabling Full Channel Strain and Superior Gate Control", 2025 Symposium on VLSI Technology and Circuits, 2025. DOI 10.23919/VLSITechnologyandCir65189.2025.11075021
- `moore2023spectrum`: Moore, "Intel, Samsung, and TSMC Demo 3D-Stacked Transistors", IEEE Spectrum, 2023. <https://spectrum.ieee.org/cfet-intel-samsung-tsmc>
- `irds2022mm`: IEEE, "International Roadmap for Devices and Systems, 2022 Update: More Moore", 2022. <https://irds.ieee.org/images/files/pdf/2022/2022IRDS_MM.pdf>
- `jung2024splitgate`: Jung et al., "Process Emulation and Device Simulation of Monolithic CFET Inverter and Transmission Gate with Split-Gate Structure", 2024 International Conference on Simulation of Semiconductor Processes and Devices (SISPAD), 2024. DOI 10.1109/SISPAD62626.2024.10733193

**C. Variability, mismatch and sense amplifiers**

- `kola2025cfet`: Kola and Li, "Simultaneously Estimating Process Variation Effect, Work Function Fluctuation, and Random Dopant Fluctuation of Gate-All-Around Silicon Nanosheet Complementary Field-Effect Transistors", Nanomaterials, 2025. DOI 10.3390/nano15171306
- `pelgrom1989matching`: Pelgrom et al., "Matching properties of MOS transistors", IEEE Journal of Solid-State Circuits, 1989. DOI 10.1109/JSSC.1989.572629

**D. Ferroelectric hafnia and FeFET fundamentals (spec [4], [5])**

- `boscke2011hfo2`: Böscke et al., "Ferroelectricity in hafnium oxide thin films", Applied Physics Letters, 2011. DOI 10.1063/1.3634052
- `muller2012zro2`: Müller et al., "Ferroelectricity in Simple Binary ZrO2 and HfO2", Nano Letters, 2012. DOI 10.1021/nl302049k
- `trentzsch2016fefet`: Trentzsch et al., "A 28nm HKMG super low power embedded NVM technology based on ferroelectric FETs", 2016 IEEE International Electron Devices Meeting (IEDM), 2016. DOI 10.1109/IEDM.2016.7838397
- `dunkel2017fefet`: Dünkel et al., "A FeFET based super-low-power ultra-fast embedded NVM technology for 22nm FDSOI and beyond", 2017 IEEE International Electron Devices Meeting (IEDM), 2017. DOI 10.1109/IEDM.2017.8268425
- `khan2020fefet`: Khan et al., "The future of ferroelectric field-effect transistor technology", Nature Electronics, 2020. DOI 10.1038/s41928-020-00492-7
- `mulaosmanovic2021review`: Mulaosmanovic et al., "Ferroelectric field-effect transistors based on HfO2: a review", Nanotechnology, 2021. DOI 10.1088/1361-6528/ac189f
- `glasmann2025variability`: Glasmann et al., "Analysis of Short-Channel Hafnia-Based FeFET Device Variability Guided by Piezoresponse Force Microscopy", IEEE Transactions on Electron Devices, 2025. DOI 10.1109/TED.2025.3611907
- `chae2021hzo`: Chae et al., "Hafnium–zirconium oxide interface models with a semiconductor and metal for ferroelectric devices", Nanoscale Advances, 2021. DOI 10.1039/d1na00230a
- `kim2025mpb`: Kim et al., "Stacked Nanosheet Gate-All-Around Morphotropic Phase Boundary Field-Effect Transistors", Advanced Science, 2025. DOI 10.1002/advs.202413090

**E. Multi-gate / split-gate / back-gate FE devices; FE Vth compensation**

- `mulaosmanovic2021doublegate`: Mulaosmanovic et al., "Ferroelectric transistors with asymmetric double gate for memory window exceeding 12 V and disturb-free read", Nanoscale, 2021. DOI 10.1039/D1NR05107E
- `zhao2023dualport`: Zhao et al., "Powering Disturb-Free Reconfigurable Computing and Tunable Analog Electronics with Dual-Port Ferroelectric FET", ACS Applied Materials & Interfaces, 2023. DOI 10.1021/acsami.3c07827
- `katsouras2015dualgate`: Katsouras et al., "Controlling the on/off current ratio of ferroelectric field-effect transistors", Scientific Reports, 2015. DOI 10.1038/srep12094
- `sessi2020nanowire`: Sessi et al., "A Silicon Nanowire Ferroelectric Field-Effect Transistor", Advanced Electronic Materials, 2020. DOI 10.1002/aelm.201901244
- `nazzari2025rfet`: Nazzari et al., "Nonvolatile Reconfigurable Transistor via Ferroelectrically Induced Current Modulation", ACS Applied Materials & Interfaces, 2025. DOI 10.1021/acsami.4c16400
- `wen2022hzo`: Wen et al., "Physical modeling of HZO-based ferroelectric field-effect transistors with a WOx channel", Frontiers in Nanotechnology, 2022. DOI 10.3389/fnano.2022.900592
- `cristoloveanu2025febox`: Cristoloveanu et al., "Enhanced threshold voltage tuning in FD-SOI MOSFET with ferroelectric buried oxide", Solid-State Electronics, 2025. DOI 10.1016/j.sse.2024.109052
- `joch2024igzo`: Joch et al., "Late-News Paper: Precise Compensation of Device Variability in IGZO-based Ferroelectric Thin-Film Transistors for Enhanced Transparent Display Performance", SID Symposium Digest of Technical Papers, 2024. DOI 10.1002/sdtp.17463
- `mattar2026fefet`: Mattar et al., "A Reconfigurable Time-Domain In-Memory Computing Macro Using FeFET-Based CAM With Multilevel Delay Calibration in 28-nm CMOS", IEEE Transactions on Circuits and Systems I: Regular Papers, 2026. DOI 10.1109/TCSI.2026.3664755
- `mattar2026vtc`: Mattar et al., "A FeFET Voltage-to-Time Converter with Offset Trim by Programmed Multilevel State in 28-nm CMOS", arXiv preprint arXiv:2610.05016, 2026. DOI 10.48550/arXiv.2610.05016

**F. Post-fabrication trimming and offset calibration**

- `kawasumi2010hci`: Kawasumi et al., "A Low-Supply-Voltage-Operation SRAM With HCI Trimmed Sense Amplifiers", IEEE Journal of Solid-State Circuits, 2010. DOI 10.1109/JSSC.2010.2065750
- `hasler2001autozero`: Hasler et al., "An autozeroing floating-gate amplifier", IEEE Transactions on Circuits and Systems II: Analog and Digital Signal Processing, 2001. DOI 10.1109/82.913189
- `tschanz2002abb`: Tschanz et al., "Adaptive body bias for reducing impacts of die-to-die and within-die parameter variations on microprocessor frequency and leakage", IEEE Journal of Solid-State Circuits, 2002. DOI 10.1109/JSSC.2002.803949
- `feng2020fdsoi`: Feng et al., "An Automatic Comparator Offset Calibration for High-Speed Flash ADCs in FDSOI CMOS Technology", 2020 IEEE 11th Latin American Symposium on Circuits & Systems (LASCAS), 2020. DOI 10.1109/LASCAS45839.2020.9069018
- `khan2017ctt`: Khan et al., "Charge Trap Transistor (CTT): An Embedded Fully Logic-Compatible Multiple-Time Programmable Non-Volatile Memory Element for High-k-Metal-Gate CMOS Technologies", IEEE Electron Device Letters, 2017. DOI 10.1109/LED.2016.2633490
- `zeinali2026ctt`: Zeinali and Pamarti, "On-Chip Charge-Trap-Transistor-Based Mismatch Calibration of an 8-Bit Thermometer Current-Source DAC", IEEE Solid-State Circuits Letters, 2026. DOI 10.1109/LSSC.2026.3656261
- `kothandaraman2002efuse`: Kothandaraman et al., "Electrically programmable fuse (eFUSE) using electromigration in silicides", IEEE Electron Device Letters, 2002. DOI 10.1109/LED.2002.802657
- `miyahara2008comparator`: Miyahara et al., "A low-noise self-calibrating dynamic comparator for high-speed ADCs", 2008 IEEE Asian Solid-State Circuits Conference (A-SSCC), 2008. DOI 10.1109/ASSCC.2008.4708780

**G. Patents (numbers exactly as shown on Google Patents)**

- `cheng2021febackgate`: Cheng et al., "Fully depleted SOI transistor with a buried ferroelectric layer in back-gate", US Patent US10903332B2, 2021. <https://patents.google.com/patent/US10903332B2/en>
- `vanhoudt2025splitgate`: Van Houdt, "Split gate FerroFET", US Patent US12439673B2, 2025. <https://patents.google.com/patent/US12439673B2/en>
- `sharma2024doublegate`: Sharma et al., "Double-gated ferroelectric field-effect transistor", US Patent US11895846B2, 2024. <https://patents.google.com/patent/US11895846B2/en>
- `frank2019fecfet`: Frank et al., "Ferro-electric complementary FET", US Patent Application US20190157278A1, 2019. <https://patents.google.com/patent/US20190157278A1/en>
- `zhang2024nanosheetfe`: Zhang et al., "Nanosheet transistor with ferroelectric region", US Patent US11973141B2, 2024. <https://patents.google.com/patent/US11973141B2/en>
- `frougier2023cfetvt`: Frougier et al., "Complementary field effect transistors having multiple voltage thresholds", International Patent Application WO2023104536A1, 2023. <https://patents.google.com/patent/WO2023104536A1/en>
- `frougier2019cfetgate`: Frougier et al., "Vertically stacked complementary-FET device with independent gate control", US Patent US10510622B1, 2019. <https://patents.google.com/patent/US10510622B1/en>
- `kawasumi2011hcipatent`: Kawasumi and Urakawa, "Semiconductor integrated memory circuit and trimming method thereof", US Patent US8077499B2, 2011. <https://patents.google.com/patent/US8077499B2/en>
- `pan2002hcitrim`: Pan, "Use of hot carrier effects to trim analog transistor pair", US Patent US6380506B1, 2002. <https://patents.google.com/patent/US6380506B1/en>
- `hasler2010fgoffset`: Hasler et al., "Method and device for performing offset cancellation in an amplifier using floating-gate transistors", US Patent US7714650B2, 2010. <https://patents.google.com/patent/US7714650B2/en>
- `patel2017fgmismatch`: Patel et al., "Mismatch correction in differential amplifiers using analog floating gate transistors", US Patent US9787263B2, 2017. <https://patents.google.com/patent/US9787263B2/en>
- `chan2016bodybias`: Chan et al., "Apparatus and method for sense amplifier offset cancellation", US Patent US9384791B1, 2016. <https://patents.google.com/patent/US9384791B1/en>
