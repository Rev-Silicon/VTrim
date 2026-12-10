# Compact-model mapping: from retained polarization to circuit thresholds (workstreams A + C)

> **Status:** design document v0.1 (3 Dec 2026). No compact model, extraction or netlist exists yet (`src/vtrim/compact/*` are stubs). VTrim has **no simulation results**. Equations marked **[derived]** were derived here; facts about tools are cited to sources read on 3 Dec 2026.
> Index: [../PHYSICS.md](../PHYSICS.md) · Electrostatics and K: [ELECTROSTATICS.md](ELECTROSTATICS.md) · Ferroelectric state: [FERROELECTRIC.md](FERROELECTRIC.md) · Contracts: [../INTERFACES.md](../INTERFACES.md), [ADR 0002](../decisions/0002-interface-v0.1-freeze.md)

---

## 1. Purpose and claim boundary

The compact layer turns three inputs into per-transistor `CompactParams` that ngspice can simulate:

* device geometry (B0/B1/V1/…);
* the retained ferroelectric state $P$, from FERROELECTRIC.md;
* the coupling $K$, from ELECTROSTATICS.md.

It answers one question: **what signed threshold (and, at higher levels, what I–V and C–V) does each transistor have in this state?**

Spec §06 defines three model levels. Each can support only some claims:

| Level | Input | Method | Fidelity label (spec §13) | Claim allowed | Claim **not** allowed |
|---|---|---|---|---|---|
| **C0 Surrogate** | ΔVth from F1 K·P, or a hypothetical ΔVth sweep | Documented MOS model with distinct n/p parameter sets; trim applied as a VTO or gate shift (§4) | `F0_surrogate` when ΔVth is hypothetical. F1-informed when K comes from F1; the circuit result is still a surrogate | How sense-amp offset responds to ΔVth; "if the shift were X, the offset would be Y" | Device performance, absolute delay/energy, SS/DIBL |
| **C1 Transport-extracted** | F2 Id–Vg, Id–Vd, gm, C–V from DEVSIM (or imported TCAD) for B0/B1/V1 at several P | Fit compact parameters; extract Vth by the constant-current criterion (§5); report fit error, biases and T | `F2_transport` | Device characteristics *within the simulated assumptions* | Agreement with silicon |
| **C2 BSIM-CMG** | C1 data | BSIM-CMG via ngspice OSDI (§7), fitted to C1 | `F2_transport` if fitted to VTrim's own F2 data; `F3_calibrated` **only** if fitted to relevant external measurements with uncertainty | Realistic multi-gate I–V shape | Foundry calibration from public example cards (spec §06) |

**Fidelity-propagation rule (proposed, §10):** a circuit result is labelled with the lowest fidelity among its inputs.

## 2. The mapping chain

For transistor *k* in tier *t* ∈ {n, p}:

$$V_{th,k}=\underbrace{V^{B0}_{th,t}}_{\text{reference}}+\underbrace{\Delta V^{geom}_{th,t}}_{\text{B1}-\text{B0}}+\underbrace{\Delta V^{stack}_{th,t}}_{\text{V1}(P=0)-\text{B1}}+\underbrace{\big[K\,\mathbf P_{dev(k)}\big]_t}_{\text{polarization trim}}+\underbrace{\Delta V^{mm}_{th,k}}_{\text{mismatch sample}}$$

The terms, all **signed** ($V_{th,p}<0$; [../INTERFACES.md](../INTERFACES.md)):

* **Reference:** threshold of the four-sided-gate B0 device at the documented criterion (§5).
* **Gate-coverage penalty** $\Delta V^{geom}$: the cost of giving up one gate side for a passive wall. In today's mesh, B1 replaces the right-hand gate with a SiO2 block that has the same footprint as V1's wall (`vtrim.device.geometry`).
* **Trim-stack offset** $\Delta V^{stack}$: the effect of putting the V1 stack (separation oxide, HZO background permittivity, trim metal at its read bias and work function) in place of B1's passive wall, with $P=0$. This is a static design offset, not a trim.
* **Polarization trim** $K\mathbf P$: the only term the controller can change after fabrication. $\mathbf P_{dev(k)}$ holds the retained states of the trim segments on the CFET that contains transistor *k*: two in V1, one in V2. To first order the term is $K\mathbf P$; the nonlinear table of ELECTROSTATICS §10.5 replaces it when the linear range is inadequate.
* **Mismatch** $\Delta V^{mm}$: the sampled variation (§8).

### 2.1 Keeping the geometry penalty separate from the polarization shift (spec §06)

1. **Separate experiments.** E04/E05 extract B0, B1 and V1(P = 0) on matched geometry, matched supply and load, and the same mismatch samples (spec §03). The geometry penalty is never fitted together with K.
2. **Separate bookkeeping.** `CompactParams.fitted` stores each term under its own key:
   * `dVth_geom_V`, `dVth_stack_V`, `dVth_pol_V`, `dVth_mm_V`;
   * `Vth_ref_V`;
   * `K_row_V_m2_per_C`;
   * `P_state_C_per_m2` (per electrode).

   `Vth_V` is their sum. A trim result is always reported **relative to V1 at P = 0**, never relative to B0. Otherwise the passive-wall penalty would be mislabelled as trim range.
3. **Not only Vth.** Losing a gate side and adding a grounded trim metal also change subthreshold slope, on-current and gate capacitance (spec §06: compare transfer and output behaviour, on/off current, slope, effective capacitance and delay). In C1/C2 these come from the B0/B1/V1 fits. In C0 they are **not modelled**; the C0 surrogate carries the penalty as a Vth term only and says so.
4. **Bookkeeping test.** Changing P must leave `dVth_geom_V` and `dVth_stack_V` bit-identical. Changing geometry must not change the stored `P_state`.

## 3. Sign conventions used here

| Quantity | Convention |
|---|---|
| $V_{th}$, $\Delta V_{th}$ | Signed, V. $V_{th,n}>0$, $V_{th,p}<0$ for enhancement devices. |
| $P$ (`P_C_per_m2`) | Component along $\hat{\mathbf n}_{tc}$, from the trim metal toward the channel; switchable part only (FERROELECTRIC.md §2; ELECTROSTATICS §2). |
| $K$ | V·m²/C, rows (n, p), columns = trim electrode IDs (ADR 0002 proposal). Display: 1 V·m²/C = 10 mV per µC/cm² **[derived]**. |

**Expected sign [derived, 1D F1 limit, ELECTROSTATICS §7 B4]:** $K_{nn},K_{pp}<0$. So $P>0$ moves *both* signed thresholds negative: the nFET gets stronger ($|V_{th,n}|$ falls) and the pFET weaker ($|V_{th,p}|$ rises). Signs of K are **extracted, never assumed** (spec §06; FERROELECTRIC.md §2). The sign test in §9 checks this.

## 4. Applying a threshold shift in ngspice

Each method below needs a different sign treatment. All were checked against the sources listed.

| Method | Handle | Parameter type | How a signed ΔVth maps | Verified facts |
|---|---|---|---|---|
| **G. Gate-shift source (model-agnostic, recommended for C0)** | DC source between external gate and internal gate node: $V_{g,int}=V_{g,ext}-\Delta V_{th}$ | Netlist element | Same formula for n and p in the signed convention, because for both polarities $I_D(V_{GS};V_{th}+\Delta)=I_D(V_{GS}-\Delta;V_{th})$ **[derived]** | Plain SPICE; works with any model, including OSDI devices. |
| **L1. MOS level 1–3 `VTO`** | `VTO` | Model parameter | $VTO'=VTO+\Delta V_{th}$ (signed) **[derived]** | "VTO is positive (negative) for enhancement mode and negative (positive) for depletion mode N-channel (P-channel) devices" [ngspice manual v47+, §7.6.2.5]. The MOS1 parameter table lists `vto` but **no `delvto`**, so each trim state needs its own model card [ngspice manual, §27.6.1]. |
| **L3. MOS3 / MOS9 `delvto`** | `delvto` ("Threshold voltage Adjust") | **Model** parameter | Sign for PMOS not verified; test first | Listed under MOS3 and MOS9 *model* parameters [ngspice manual, §27.6.3.2, §27.6.5.2]. |
| **B4. BSIM3/BSIM4/BSIMSOI `delvto`** | `delvto` (alias `delvt0`), "Threshold voltage shift", V | **Instance** parameter, intended "for local mismatch and NBTI" modelling | Sign for PMOS not stated in the passage read; test first | [ngspice manual, §7.6.1]. `mulu0` (mobility multiplier) is the matching instance parameter for β mismatch. |
| **CMG. BSIM-CMG `DELVTRAND`** | `DELVTRAND`, "Variability in Vth", V, default 0 | **Instance** parameter (`type="instance"`) | In the core, `DELVTRAND` is **added** to the effective gate drive (`T1 = vgsfb + T0 + DELVTRAND`) and **subtracted** in the operating-point VTH expression. A positive value therefore lowers the threshold in the device's own polarity frame. Map n: `DELVTRAND = −ΔVth_n`. The p mapping was confirmed numerically (Q-CIR-01, [ASAP7_TRIM_INJECTION.md](../software/ASAP7_TRIM_INJECTION.md)): p gives `Vth_new = Vth_old + DELVTRAND` (signed), so `DELVTRAND = -polarity * dVth` | BSIM-CMG 111.2.1 Verilog-A in VA-Models: `bsimcmg_parameters.include` line 40; `bsimcmg_body.include` lines 1652 and 3140 [VA-Models, fetched 3 Dec 2026]. Listed among variability parameters in the 111.0.0 manual §6.7. |
| **CMG. BSIM-CMG `DVTSHIFT`** | `DVTSHIFT`, "Vth shift handle", V | **Model** parameter | Enters `dvth_all`, which is **subtracted** from `vgsfb`, so its sign is opposite to `DELVTRAND`. Needs a card per trim state | `bsimcmg_parameters.include` line 331; `bsimcmg_body.include` lines 1584–1646 [VA-Models]. |
| **CMG. BSIM-CMG `PHIG`** | Gate work function, eV | Model parameter | A flat-band-like shift; not recommended for trim, because it also sets the reference | `bsimcmg_parameters.include` line 169 [VA-Models]. |

**Recommendation:**
* Use **G (gate-shift source)** for C0 and as the cross-check at every level. It is polarity-uniform, needs one netlist template, and makes the injected shift exactly recoverable (§9, CM-2).
* For C2, use `DELVTRAND`, because it is an instance parameter and needs only one model card per polarity. Confirm its p-type sign first.
* **Known differences:** a gate-shift source also offsets the bias of gate-referenced parasitics (overlap and fringe capacitances), whereas a real fixed-charge shift does not. The difference shows up in transients and charge. E05 should quantify it by comparing method G with `DELVTRAND` on the same C2 card **(proposal)**.

## 5. Threshold-voltage criterion (constant current)

The spec requires a documented constant-current criterion and normalization, with $V_{ds}$ and temperature recorded (spec §06). The constant-current method takes Vth as the gate voltage at which a chosen drain current flows. It is one of the extraction methods reviewed by [Ortiz-Conde et al. 2002, "A review of recent MOSFET threshold voltage extraction methods", Microelectronics Reliability 42(4–5):583–596, DOI 10.1016/S0026-2714(02)00027-6].

| Item | VTrim rule |
|---|---|
| Criterion | $\lvert I_D\rvert=I_0\cdot W_{eff}/L_g$, with $I_0$ a single project-wide value frozen in config (**unresolved today**; reference-current conventions differ between publications, so the value must be cited or declared a convention). |
| $W_{eff}$ | The **B0 gated perimeter** $N_{sheet}\cdot2(W+T)$ for *all* variants, so the same silicon gets the same current target. Normalizing B1/V1 by their reduced three-sided perimeter ($2W+T$ in today's geometry, where the wall replaces the right-hand gate) would move the criterion and contaminate the geometry penalty **[derived]**. |
| Bias | Report both $V_{th,lin}$ (small $V_{ds}$) and $V_{th,sat}$ ($V_{ds}=V_{DD}$). Record $V_{ds}$, $V_{bs}$ (if any) and T. |
| p-type | Use $\lvert I_D\rvert$ with signed $V_{GS}<0$. Report signed $V_{th,p}<0$. |
| Numerics | Interpolate $\log\lvert I_D\rvert$ linearly in $V_G$ between the two bracketing samples, and record them. If $I_D$ never crosses the criterion, the status is `no_bracket` and `Vth_V = None`, never 0. |
| Do not use | BSIM-CMG's operating-point `VTH`. The manual defines it as the gate voltage where drift and diffusion components at the source are equal [BSIM-CMG 111.0.0 Technical Manual §3.23]. That is a different criterion, and mixing the two would create a fake shift. |

**F1 cannot produce this Vth.** F1 supplies $K_{F1}$, an *electrostatic gate-equivalent shift* (ELECTROSTATICS §9). A C0 surrogate driven by $K_{F1}$ is labelled accordingly. The F1→F2 bridge check (§10, PE-C1) states how far the two agree.

## 6. From F2 transport to compact parameters (C1)

1. **Data.** DEVSIM drift–diffusion (or TCAD import) gives Id–Vg (linear and saturation), Id–Vd and C–V for B0, B1 and V1 at P ∈ {−P_max, …, 0, …, +P_max} from the FE model, at the same mesh-convergence standard as F1.
2. **Extraction.** Vth by §5, plus SS, $I_{on}$, $I_{off}$ and $C_{gg}$ at documented biases. $\Delta V^{geom}$ and $\Delta V^{stack}$ come from the P = 0 runs; $K_{F2}$ from the P sweep (central differences, as in ELECTROSTATICS §10).
3. **Fit.** C1 can be a simple documented MOS model whose parameters (VTO, KP-like gain, slope) are fitted per variant, or a lookup-table device. ngspice support for table-based devices was **not verified** in this session. Report fit error over the bias window as `validity_range`.
4. **Status.** Failed or unconverged transport runs yield `CompactParams` with `Vth_V = None` and a failure status (ADR 0002 proposes `status` on `CompactParams`).

## 7. BSIM-CMG in ngspice: what was verified

| Topic | Verified fact | Source |
|---|---|---|
| Mechanism | ngspice loads compiled Verilog-A models through its OSDI interface "since release 39". OpenVAF compiles `.va` into OSDI shared libraries. | ngspice manual v47+, §9.1–9.2; ngspice OSDI page |
| Platforms | "Currently Linux and MS Windows are supported, OSDI/OpenVAF for macOS is not yet available." | ngspice manual §9.1 |
| Loading | `pre_osdi <path>.osdi` in a `.control` section, or bulk install via `spinit` (the manual's example `spinit` loads `BSIMCMG.osdi` when `osdi_enabled`). | ngspice manual §9.3.1.6, §13.5.57 and the spinit example |
| Netlist | OSDI instance lines start with **N**; nodes follow the VA `module` statement; instance parameters as defined in the VA code. | ngspice manual §9.3.1.6 |
| Examples | `ngspice/examples/osdi` includes a `bsimcmg` folder (dc characteristics, inverters, ring oscillators). | ngspice manual §9.3.2 |
| Noise | OSDI small-signal noise since ngspice-42, only with the Sparse 1.3 solver, not KLU. | ngspice manual §9.2 |
| QA | "QA actions are not possible due to CMC refusing to provide data." VTrim must run its own sanity tests (§9). | ngspice manual §9.2 |
| Model versions | Berkeley lists **112.1.0 (28 Apr 2026)** as latest standard; earlier 112.0.0 (26 Dec 2024), 111.2.1 (6 Jun 2022), 111.1.0 (14 Jan 2021). Recent betas may be available only to CMC members. | UC Berkeley BSIM-CMG page |
| Distribution | Si2 lists v112.1.0 and v111.2.1; downloads go through a request form that emails an expiring link. | Si2 "Standard Models" page |
| Open VA copy | VA-Models has BSIM-CMG **111.2.1**, marked as checked with ngspice and Xyce. Its `LICENSE.txt` is the Educational Community License 2.0. | VA-Models README and `code/bsimcmg/vacode` |
| Bundled version | A maintainer stated in 2023 that the model in the ngspice distribution is BSIM-CMG 111.1.0, with parameters from the 110.0.0 tarball, and that "Example modelcards are never updated from the Berkeley model group since their version 106 in 2016". | ngspice support request #67 (2023) |
| Nanosheet geometry | `GEOMOD` 5 = "GAAFETs", with instance parameters `TGAA` (sheet thickness), `WGAA` (sheet width) and `NGAA` (bodies per fin). Nanosheet-specific modelling arrived in 111.1.0 (Jan 2021). | VA-Models `bsimcmg_parameters.include` lines 62–88; Dasgupta, MOS-AK 2020 slides |

**Unverified, so checked locally by `vtrim doctor` before use:**
* whether a given ngspice binary (apt package or Windows build) was built with OSDI and ships `BSIMCMG.osdi`;
* OpenVAF availability and its version for Python-free CI;
* whether BSIM-CMG 112.x compiles with OpenVAF.

**Model-card policy:**
* No public model card representing a real nanosheet or CFET technology was found. Public example cards are not linked to any technology (ticket #67), so **no calibration claim** is possible from them (spec §06).
* C2 is meaningful only after fitting to VTrim's own C1 data.
* Commercial or restricted cards are never committed (spec §10).

**Run hygiene (spec §07):** save the input deck, stdout/stderr, return code and waveforms. Nonconvergence is a status, never a zero offset.

## 8. Mismatch injection

* $\Delta V^{mm}_{th,k}$ (and a β multiplier, e.g. `mulu0` in BSIM3/4 or `U0MULT` in BSIM-CMG [BSIM-CMG 111.0.0 manual §6.7]) are sampled per transistor with an explicit covariance (spec §09). The spec forbids silently assuming independent Gaussians.
* Area scaling of random mismatch follows Pelgrom's matching law [Pelgrom, Duinmaijer & Welbers 1989, "Matching properties of MOS transistors", IEEE JSSC 24(5):1433–1439, DOI 10.1109/JSSC.1989.572629 (bibliographic record only)]. The ngspice manual's Monte Carlo example uses this form: `delvto = AGAUSS(0, AVT·1e-9/sqrt(2·W·L·m), 1)` [ngspice manual §19.5.2, eq. 19.2 (ASCO inverter example)]. **A_VT for a CFET nanosheet is unresolved**, and VTrim must source it or treat it as a sweep.
* The same samples are reused across B0/B1/B2/V1/V2 (paired design, spec §09).
* System view: each CFET contributes one nFET and one pFET with their own trim segments. Sense-amp offset is driven by mismatch between *nominally identical* transistors in different CFETs (e.g. the input pair). The system-level trim matrix is block-diagonal in CFETs *only if* inter-device coupling is negligible. That is an assumption to check with the cell-pitch geometry in E03.

## 9. Validation tests for the compact layer (proposed acceptance set)

| ID | Test | Pass condition |
|---|---|---|
| CM-1 | Zero trim | With P = 0, the extracted Vth equals the reference exactly (no invented shift). |
| CM-2 | Injected-shift recovery | Inject ±ΔV by method G and by each model handle in use. Recover it by §5 on simulated Id–Vg. Method G must match to interpolation error; the others must match in **sign** and value within a stated tolerance. This pins the `DELVTRAND`/`delvto` polarity mapping. |
| CM-3 | Signed convention | n and p shifts carry the sign K predicts. No magnitude values leak into `Vth_V`. |
| CM-4 | Separation | Varying P leaves `dVth_geom_V` and `dVth_stack_V` unchanged; varying geometry leaves `P_state` unchanged. |
| CM-5 | Units | All stored values are SI. 1 V·m²/C ↔ 10 mV/(µC/cm²) appears only in display code. |
| CM-6 | Failure status | A forced non-bracketing Id–Vg returns `None` with a status, never 0. |
| CM-7 | Fidelity label | The output carries the lowest fidelity among its inputs. |

## 10. Proposed extensions (not yet adopted)

These are **proposals only**. They enter the plan only through an ADR.

* **PE-C1. F1 → F2 bridge factor.** For the same geometry and P, compute $s=K_{F2}/K_{F1}$, where $K_{F1}$ uses the Boltzmann-weighted $\psi_{\mathrm{eff}}$ (ELECTROSTATICS §9) and $K_{F2}$ the constant-current Vth. Plot $s$ against gate bias and P. If $s$ is stable over the read window, earlier F1-driven C0 circuit sweeps can be rescaled with a stated uncertainty instead of rerun. If it is unstable, F1-only conclusions are flagged.
* **PE-C2. One netlist template for all levels.** Every transistor goes through method G plus a model slot (C0, C1 or C2). Paired circuit runs then differ only in the I–V model, which isolates model-form error in E05/E06.
* **PE-C3. Uncertainty-aware surrogate for Monte Carlo.** Fit a polynomial-chaos or Gaussian-process surrogate of $\Delta V_{th}(P_n,P_p,\theta)$, with $\theta$ = geometry, on F1/F2 samples. Propagate its interpolation error into the E08 offset statistics instead of treating the surrogate as exact.
* **PE-C4. Report the trim's side effects, not only ΔVth.** A grounded trim metal is an extra electrode, so the trim may change SS and β as well as Vth. Extract ΔSS and Δβ against P from C1, and include them in the circuit model at C1/C2.
* **PE-C5. Retained-state Verilog-A wrapper.** A small VA module could hold a state variable updated by trim-terminal pulses inside a transient and feed a gate-shift into the transistor. Programming and sensing would then co-simulate in one ngspice run, compiled through OpenVAF/OSDI. Compatibility of such state-holding constructs with OpenVAF was **not verified**.
* **PE-C6. Fidelity-propagation rule in the run manifest.** The runner computes the result fidelity as the minimum over its inputs (geometry/electrostatics, FE, compact, circuit) and refuses to label a result above it.

---

## Sources

* VTrim Stage 2 Engineering Specification v0.1 (3 Dec 2026), §§03, 06, 07, 09, 10, 13. [../spec/VTrim_Stage2_Engineering_Specification.pdf](../spec/VTrim_Stage2_Engineering_Specification.pdf) (internal).
* VTrim internal docs and code read on 3 Dec 2026: [ELECTROSTATICS.md](ELECTROSTATICS.md), [FERROELECTRIC.md](FERROELECTRIC.md) §2, [../INTERFACES.md](../INTERFACES.md), [ADR 0002](../decisions/0002-interface-v0.1-freeze.md), `src/vtrim/device/geometry.py`.
* H. Vogt, G. Atkinson, D. Warning, P. Nenzi (2026). *Ngspice User's Manual, Version 47+ (ngspice development version)*, dated 15 Nov 2026. §7.6.1 (delvto/mulu0), §7.6.2.5 (VTO sign), §9 (Verilog-A/OSDI), §13.5.57 (pre_osdi), §19.5.2 (ASCO Monte Carlo example, eq. 19.2), §27.6 (parameter tables). https://ngspice.sourceforge.io/docs/ngspice-manual.pdf
* ngspice project. "Ngspice uses OSDI/OpenVAF for including Verilog-A compact device models". https://ngspice.sourceforge.io/osdi.html
* ngspice support request #67 (Aug 2023), BSIM-CMG modelcard and version discussion (H. Vogt, D. Warning). https://sourceforge.net/p/ngspice/support-requests/67
* D. Warning et al. VA-Models repository: README (model status table) and `code/bsimcmg/vacode/` (BSIM-CMG 111.2.1: `bsimcmg.va`, `bsimcmg_parameters.include`, `bsimcmg_body.include`, `bsimcmg_macros.include`, `LICENSE.txt` ECL-2.0), fetched 3 Dec 2026. https://github.com/dwarning/VA-Models
* UC Berkeley BSIM Group. BSIM-CMG model page (versions, release dates, description). https://bsim.berkeley.edu/models/bsimcmg/
* Si2 Compact Model Coalition. "Standard Models" (BSIM-CMG v112.1.0, v111.2.1; download form). https://si2.org/standard-models/
* H. Agarwal, P. Kushwaha, A. Dasgupta, M.-Y. Kao; project directors A. Niknejad, S. Salahuddin, C. Hu. *BSIM-CMG 111.0.0 Multi-Gate MOSFET Compact Model Technical Manual* (§3.23 threshold voltage; §6.7 variability parameters). Copy hosted by a third party: https://simetrix.co.uk/supplementary/Docs/BSIM-CMG/BSIM-CMG_111.0.0_Technical_Manual.pdf
* A. Dasgupta (2020). "Compact Modeling for Gate-All-Around FET Technology", MOS-AK Asia/Pacific (slides; GEOMOD history, GEOMOD = 5 GAA module). https://www.mos-ak.org/asia_pacific_2021/presentations/Dasgupta_MOS-AK_ASP_2020.pdf
* A. Ortiz-Conde, F. J. García Sánchez, J. J. Liou, A. Cerdeira, M. Estrada, Y. Yue (2002). "A review of recent MOSFET threshold voltage extraction methods". *Microelectronics Reliability* 42(4–5):583–596. DOI 10.1016/S0026-2714(02)00027-6 (bibliographic record and abstract summary only).
* M. J. M. Pelgrom, A. C. J. Duinmaijer, A. P. G. Welbers (1989). "Matching properties of MOS transistors". *IEEE Journal of Solid-State Circuits* 24(5):1433–1439. DOI 10.1109/JSSC.1989.572629 (bibliographic record only; DOI resolves to IEEE Xplore document 572629).
