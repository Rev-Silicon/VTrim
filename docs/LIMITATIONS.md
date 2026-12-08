# Limitations and claim boundary

> **Status: v0.1, updated 3 Dec 2026. No VTrim experiment has run; there are no results to limit yet.** The only executed code is fixture-level verification of the first electrostatics and mesh modules on synthetic inputs (§2.1; [VALIDATION.md §2.1](VALIDATION.md)). Fixture output is not a result. This page fixes *in advance* what kinds of statements the eventual evidence can and cannot support, so the boundary is not drawn after seeing the numbers. Source: engineering spec v0.1 (§01, §04, §06, §13, §16, §17) plus the verification and statistics plan in [VALIDATION.md](VALIDATION.md). Assumption IDs refer to [ASSUMPTIONS.md](ASSUMPTIONS.md).

> **Simulation is not experimental validation** (spec §01).

---

## 1. What kind of project this is

VTrim is a **simulation prototype**. Its job is to test whether a localized HZO trim wall *could* compensate CFET mismatch, and whether that *could* reduce sense-amplifier offset under stated assumptions. Every result is conditional on:
- the model fidelity level (§2)
- the assumption register
- the verification gates in VALIDATION.md

No fabricated device, production PDK or measured VTrim data exists or is planned (spec §01).

## 2. Fidelity ladder F0–F4 and the claim boundary

The ladder is from spec §13. It is implemented as `vtrim.core.results.Fidelity` and recorded in every run manifest (`model_fidelity`).

| Level | What the model is | Claim boundary (spec §13) | Wording we may use | Wording we must not use | Planned in VTrim? |
|---|---|---|---|---|---|
| **F0** analytical / surrogate | Closed-form or surrogate models; e.g. a MOS compact model with a parameterized VTO shift (A-022) | Scenario / sensitivity only | "In a surrogate sensitivity study, a threshold shift of *x* would change simulated offset by *y*." | "VTrim reduces offset by *y*." / "The device achieves…" | Yes (default for circuit-level results) |
| **F1** electrostatic | 2D fixed-charge Poisson solve with polarization; coupling matrix K (A-001, A-002) | Field and coupling, not transistor I–V | "Electrostatic simulation of the 2D cross-section indicates a channel-potential leverage of *k* per unit polarization (per unit length, fixed-charge model)." | Any statement about drain current, subthreshold swing, DIBL or an extracted Vth as a transistor property | Yes (E01, E03) |
| **F2** transport | Self-consistent Poisson + carrier statistics / drift-diffusion (DEVSIM or imported TCAD) | Device characteristics within simulated assumptions | "Within the simulated transport assumptions, the extracted ΔVth at *V_ds*, *T* is…" | "Measured", "the real device will…" | Stretch goal (spec fallback if not working by 20 Dec) |
| **F3** calibrated | A model fitted to relevant external evidence, with uncertainty | Fit to relevant external evidence, with uncertainty | "Fitted to [source, figure, conditions] with uncertainty *u*, the model predicts…" | "Validated", "foundry-calibrated" (spec §06: no claim of foundry calibration from public examples) | Possibly for single components (e.g. HZO loop parameters), never for the whole stack |
| **F4** experimental | Measurements of an actual VTrim device | — | — | — | **No** (spec §13: "not planned") |

**Weakest-link rule (A-038).** A pipeline result carries the *lowest* fidelity of any stage that produced it. For example, F1 coupling feeding an F0 surrogate compact model and ngspice circuit gives an **F0** offset result. The runner sets `model_fidelity`; it is never edited by hand. Each slide states the fidelity of each number.

### 2.1 Where the code stands today (3 Dec 2026)

The first electrostatics and mesh code exists and passes its fixture tests ([VALIDATION.md §2.1](VALIDATION.md)). It sits **below** the F1 row above:
- It solves Poisson's equation with *prescribed* polarization (bound charge) and free charge, with no mobile carriers and no self-consistent ferroelectric coupling (A-048). The polarization path passes the fixture benchmarks in `tests/physics/test_polarization.py` (ELECTROSTATICS.md §7 B3, B5, B6, B8, B9: closed-form MFIM stack, bound charge counted once, P = 0 reproduces Laplace). MMS order tests (V-E01-1) are still planned, so the F1 "leverage per unit polarization" claim is not yet supported.
- All field tests use one synthetic permittivity (A-051) and synthetic nanometre-scale dimensions (A-056), with an insulating outer boundary (A-049), ideal electrodes without work functions (A-050) and one sheet per tier (A-046).
- Output is per metre out of plane (A-001), and the fixture preview prints JSON labelled `is_fixture: true` / `classification: assumed`. It writes no run manifest, and the fixture preview is separate from `vtrim run E01`, which now runs the F1 gate-capacitance mesh study.

So the passing tests show only that the solver reproduces closed-form cases, conserves charge and respects mirror symmetry **on test inputs**. They say nothing yet about VTrim's coupling, leverage or offset.

## 3. What VTrim can and cannot conclude

### 3.1 Can conclude, once the evidence exists and passes its gates
All statements are conditional on the fidelity level, the assumptions and the swept parameter ranges.

1. **Electrostatic feasibility (H1, F1):** whether, in the modelled cross-sections, retained polarization produces a channel-potential leverage that survives the chosen screening models (A-003). This includes its magnitude per unit P, with numerical (GCI) and parameter uncertainty.
2. **Controllability:** the K matrix, its singular values and condition number, and therefore whether *independent* n/p trimming is electrostatically plausible for segmented (V1) vs shared (V2) electrodes.
3. **The gate-coverage penalty:** B1 vs B0, kept separate from any trim effect (A-023).
4. **Closed-loop behaviour in simulation (H2, F0 unless upgraded):** whether a bounded, observation-only controller reduces simulated input-referred offset for the stated variation model. Reported with:
   - the success rate, with a Wilson CI
   - pulse counts
   - failure reasons
   - the delay, energy, leakage and programming-energy costs
5. **Robustness scenarios (H3):** how the simulated benefit changes under the drift, temperature, disturb and endurance *scenarios* of E09.
6. **Relative standing:** where V1 sits between B0/B1 (no trim), B2 (volatile biased trim) and UB (ideal, non-physical bound), on matched samples.
7. **Negative findings**, which are equally valid. Examples: screening removes most of the leverage; K is too ill-conditioned for independent trim; the trim range is too small for the assumed mismatch; overheads outweigh the gain.

### 3.2 Cannot conclude, whatever the simulations show

| Out of bounds | Why | Source |
|---|---|---|
| That a VTrim device can be fabricated or integrated in a CFET flow | No process simulation; geometry is a proposal "not to scale or fabrication-ready" | spec §01, Fig. 1 caption |
| Quantitative manufacturing yield | Explicitly out of scope | spec §01 |
| Retention lifetime, endurance limit, reliability qualification | Retention and imprint are scenarios, not fitted models (A-018); no lifetime claim | spec §05, §17 |
| Real CFET mismatch magnitudes or distributions | Variation inputs are unresolved, assumed or swept (A-035, A-036) | spec §09, §13 |
| Transistor I–V, subthreshold swing, DIBL, drain current from F1 | A fixed-charge 2D model cannot establish them | spec §04 |
| That trim acts only as a threshold-voltage shift, or any trim effect on mobility, subthreshold slope or DIBL | **Modeling limitation (F0/F1 simplification), not an established physical property:** `CompactParams.dVth_trim_V` treats trim as a pure Vth shift, and the other effects are not modelled ([A-058](ASSUMPTIONS.md)) | ADR 0003 A7 |
| Silicon area or routing cost | Geometry/routing proxy only (A-029) | spec §07 |
| Foundry calibration of compact models | Public model cards do not imply foundry calibration | spec §06 |
| Novelty, priority ("first") or patentability | Prior-art comparison only; IP review is separate | spec §01, §17 |
| Behaviour at untested operating points (V_CM, V_DD, T, clock) | Trim is set at one calibration point (A-027) | — |
| The exploratory figures from early discussion (6.1% leverage, 7.3% gate-control loss, 10–50 mV target) as facts | Not reproduced; hypotheses to audit only (A-042) | spec §06 |
| Any experimental validation in the ASME V&V sense | No measured data of the real system exists; see §4 | spec §01; VALIDATION.md §1 |
| Anything about trim leverage, coupling magnitude or offset from today's passing fixture tests | They use fixture polarization on synthetic geometry and permittivity, with no carriers or screening (A-048, A-051, A-056) | §2.1; spec §11 |

## 4. The validation gap, stated plainly

In V&V terms, *verification* asks whether we are solving the equations right. *Validation* asks whether we are solving the right equations, by comparison with experiments on the real system [Roy 2005, *Review of code and solution verification procedures for computational simulation*, DOI 10.1016/j.jcp.2004.10.036]. VTrim can do rigorous code verification (MMS), solution verification (GCI, timestep refinement) and internal consistency checks.

It **cannot validate** the integrated trim-wall model, because no VTrim device exists. The nearest substitutes are:
- comparing individual components (e.g. HZO switching behaviour) against published measurements, labelled as F3 only when the fit carries uncertainty
- analytic benchmarks

Neither makes the combined CFET + HZO + circuit prediction "validated". Slides should say "verified simulation" or "simulation evidence", never "validated design".

## 5. Known risks and mitigations

### 5.1 Project risks from the spec (§16 fallbacks, §17 risk table)

| Risk | Effect on the evidence | Mitigation (spec + this plan) |
|---|---|---|
| Unknown exact submitted Stage-1 abstract | Claims or terminology might not match the official statement | Obtain the approved text before geometry freeze (G0). Re-check the claims register afterwards (A-047). |
| Screening / gate-control penalty | Trim leverage may be small, or may cost more drive than it recovers | B0/B1 isolation, carrier-charge sensitivity, mesh validation (spec). Screening sweep V-E03-7. Report a null result if leverage is lost. |
| Insufficient independent trim (ill-conditioned K) | V1 may not trim n and p separately | Analyse K conditioning; compare segmented vs shared electrodes; investigate shared-wall or single-branch compensation rather than forcing perfect correction (spec §16). |
| HZO stack or retention uncertainty | Trim range and stability unknown | Literature extraction with DOI and conditions, ranges, explicit assumptions, no lifetime claim (spec). Scenario sweeps (E09). |
| Process / area overhead | The benefit could be outweighed by integration cost | Cross-section and routing proxy; mentor review of integration steps (spec). Overheads reported next to every gain (V-E10-3). |
| Novelty and IP | Over-claiming originality | Compare forksheet, FeFET, split-gate and trimming patents; never claim "first" or patentability (spec). See PRIOR_ART.md. |
| Deadline / licensed tool access | No F2/TCAD results | Open-source default; freeze verified artifacts early (spec). If transport/TCAD is not working by 20 Dec, ship validated electrostatics plus a separately labelled compact sensitivity sweep (spec §16). |
| Slow circuit runs | Fewer MC samples | Use smaller paired samples and report CIs and runtime (spec §16). Drop p99 claims below n = 299 (VALIDATION.md §9.3). |

### 5.2 Evidence-integrity risks (added by workstream E)

| Risk | Effect | Mitigation |
|---|---|---|
| Unconverged meshes or poorly resolved thin films | Spurious coupling values | MMS order tests and GCI ≤ 2% gates (VALIDATION.md §3–§4). Report absolute error for near-zero quantities. |
| Sign-convention error (signed Vth_p, polarization direction) | Trim applied in the wrong direction; nonsense conclusions | A-012. Sign tests V-E03-2, V-E05-3. Mirror antisymmetry V-E06-4. |
| Polarization charge double-counted | Field and coupling overestimated, possibly by ~2× | Analytic FE/DE stack benchmark V-E01-6. MMS case M4. |
| Fixture output leaking into results | Fabricated-looking evidence | `is_fixture` flag; V-E08-5; the demo reads only non-fixture manifests (spec §11). |
| Hidden-information leak to the controller | Calibration looks better than achievable | Import rule, information-flow canary and oracle-dominance tests (V-E07-1, -2, -7). |
| Noise-free calibration | Overstated success rate | Measurement-noise sensitivity (A-034). |
| Gaussian tails assumed silently | p95/p99 under- or over-stated | Explicit covariance spec plus a heavy-tail sensitivity rerun (A-035). |
| Too few samples for tail metrics | Unsupported p99 claims | Wilks minimum (n ≥ 299 for a one-sided 95% bound on p99) and order-statistic CIs (VALIDATION.md §9.3). |
| Failures silently excluded | Survivorship bias | Conditional and unconditional statistics, worst-case rule, status counts summing to n_requested (VALIDATION.md §9.6). |
| Analysis flexibility after seeing data (metric, subset or seed shopping) | False positives | Single pre-registered primary endpoint; root entropy committed before final runs (VALIDATION.md §11, X1); deviations log. |
| Simulator numerical artifacts (ngspice timestep, tolerances) | Wrong delay or offset | Solution-verification gates V-E05-5, V-E06-7. |
| Fidelity mixing | A surrogate result presented with electrostatic credibility | Weakest-link rule (A-038). Fidelity shown on each figure. |
| Environment drift before submission | Results not reproducible | `uv.lock`, manifests with versions and hashes, clean-checkout rerun at G6 (spec §15). |
| Interface contracts change before freeze ([ADR 0002](decisions/0002-interface-v0.1-freeze.md), proposed; decision owner unassigned) | K would become a labelled matrix (V1 2 × 2, V2 2 × 1), polarization a tuple of states, temperature an explicit input. Gates and manifests built on the draft contract would need rework; an unlabelled K risks swapping n/p columns | Freeze the contract (gate G1) before any E03 evidence. Gate V-E03-1 already targets labelled shapes. Tests reject mislabelled K shapes (ADR 0002 acceptance criteria). |
| Tests that pass for weak reasons | Exact-in-1D cases with loose tolerances, uniform permittivity or symmetric layouts can hide discretization, interface or material-mapping bugs | Review notes RN-1 to RN-5 in VALIDATION.md §2.2: tighter round-off checks for exact cases, a fringing case, a multi-material 2D case and a reciprocity test. |
| AI-assisted code errors; competition policy | Incorrect code; policy breach | Human scientific review; no agent-only approval; disclose AI assistance as the organizer requires (spec §14). |

## 6. Negative and null results are valid

The spec states: "A negative or null result remains valid evidence" (spec §09). The judging rubric rewards correctness and traceable evidence, not a winning number (spec §01).

**Definitions (proposal, to freeze with the mentor).**
- **Negative result:** the CI for the primary endpoint excludes the pre-registered "useful improvement" threshold, or shows harm. For example, V1 is worse than B0 once the gate-coverage penalty is included.
- **Null / inconclusive result:** the CI includes both zero and the useful-improvement threshold.
- **Mechanistic negative:** a verified physical reason the concept fails under the stated assumptions, such as screening, an ill-conditioned K, or a trim range too small.

**Rules.**
1. Negative and null results are registered as claims (`CLM-nn`) and reported with the same tables, CIs and manifests as positive ones ([VALIDATION.md §10](VALIDATION.md)).
2. Report what was **ruled out**, not just "no effect". For example: "an improvement larger than the upper 95% bound *u* is excluded under assumptions A-…".
3. Do not swap the metric, subset, seed or comparison after seeing the data. If an analysis changes, log it as a deviation and label the new analysis exploratory.
4. Simulator failures are results too. Report them as status counts with reasons, never as zero offset or a dropped sample (spec §07, §09).
5. A spec fallback (§5.1) is a documented design pivot recorded by ADR, not a silent change of goal.
6. A mechanistic negative is presented as a finding, with its evidence chain. It can be the project's most useful contribution, for example "segmented trim walls are electrostatically ill-conditioned below dimension *d*".

## 7. Standard limitation statement for slides and the report

Fill in the brackets for each figure or claim. Do not shorten it below the first two sentences.

> *Simulation evidence at fidelity [F0/F1/F2] ([2D fixed-charge electrostatics / surrogate compact model / …]); not experimentally validated. Depends on assumptions [A-…]. Variation model [variation_id, distribution variant]; calibration at [V_CM, V_DD, T]; retention and drift are scenarios, not lifetime predictions. Run [run_id], config [short hash].*
