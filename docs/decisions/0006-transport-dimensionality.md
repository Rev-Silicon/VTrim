# ADR 0006: Transport dimensionality for F2 (transverse cross-section versus longitudinal and 3D)

- **Status:** accepted, option (a) (project lead, 2026-12-05). The go/no-go checkpoint (2026-12-27) and the F0 fallback apply as written.
- **Date:** 2026-12-05
- **Decision owner:** project lead (contract owner; interim, H-05)
- **Related:** [ADR 0003](0003-interface-v0.1-signoff.md) (A4, A14), [ADR 0004](0004-execution-environment.md), [ADR 0005](0005-contract-v0.2-proposal.md), `docs/physics/ELECTROSTATICS.md` (sections 1, 3.4, 9, 13), `docs/physics/COMPACT_MODEL.md` (sections 5, 6, 10)

This is a design document. It changes no code, schema or contract. It contains no results; every number below is a placeholder to be set by an experiment config or marked as a decision for the owner.

## Context

The F1 solver is a 2D cross-section **transverse** to transport: x is sheet width, y is stack height (tier direction), and transport runs along z, out of plane (`ELECTROSTATICS.md` section 2). All extensive outputs are per unit channel length. That plane contains no source or drain, so a drift-diffusion solve on it has no terminal current path:

- the only contacts on the plane are the gate and trim metals, which are insulated from the silicon;
- the silicon has no source/drain boundary to drive a current, so no Id, no Id-Vg, no SS, no DIBL, no gm;
- any "threshold" taken from it is a **potential-based proxy**: the gate-equivalent shift `dVth = -dpsi/alpha_g` (`ELECTROSTATICS.md` section 9; `psi` is the electrostatic potential, ADR 0005 section 7), valid at best for long-channel subthreshold.

The compact-model chain (`COMPACT_MODEL.md` section 6) requires F2 Id-Vg and Id-Vd for B0, B1 and V1 at several P. The F2 level (ADR 0005 section 6) therefore needs a geometry that has a source-to-drain direction. This ADR decides which one, given the 24 Jan 2027 deadline and a one-person-scale compute budget.

What the transverse plane does give, and must keep giving, is electrostatic coupling that depends on the 2D cross-section: the trim-to-channel leverage `K_psi`, the gate leverage `alpha_g`, and non-uniformity around the sheet (wall coverage, corners). Any option below must reuse that, not replace it.

## Options

Common notation: z is the transport direction, y the stack height, x the sheet width, L the gate length, W and T the sheet width and thickness, N_sheet the sheets per tier.

### (a) 2D longitudinal (z-y) nanosheet transport, width scaling, coupling from the transverse solve

Drift-diffusion (S3 in `ELECTROSTATICS.md` section 3.4) on a z-y cut through the sheet center: source, channel under gate, drain, gate stack above and below (and the trim film on the wall side, represented as an effective electrode or fixed-P layer). Current per unit width is multiplied by an effective width.

**Width scaling (needs justification, not assumed).** Id = W_eff * J(z-y), with W_eff taken from the B0 gated perimeter `N_sheet * 2(W+T)` for all variants (`COMPACT_MODEL.md` section 5 already fixes this so B0, B1 and V1 share one current target). Two corrections are needed and must each be bounded by the transverse solve rather than asserted:

1. Wall coverage: in B1 and V1 the right-hand gate is replaced by the wall, so the gated perimeter is `2W+T`, not `2(W+T)`.
2. Corner and width non-uniformity of psi around the sheet cross-section (corner inversion first in subthreshold).

**Measurable bound.** Both corrections are reported, not just noted. Report criterion: (i) the ratio of the wall-covered gated perimeter to the B0 perimeter, `(2W+T)/(2(W+T))`, computed from the config geometry and stated for each variant; (ii) from the transverse solve at the threshold bias, the fractional change of area-mean psi and of flux-weighted `psi_eff` when corners are excluded versus included, with a config limit above which the width-scaled current target for that variant is flagged `unbounded` and its Id is not reported as an absolute number. Thresholds are config values, not set here.

**Coupling and the circularity trap.** Two ways exist to bring the trim into the z-y model, and they must not be mixed.

- **Route P (charge drawn in the geometry).** The trim film or its fixed polarization charge is drawn in the transport geometry and `P` is imposed there. The transport model then computes its own threshold shift from the imposed charge, independently of the transverse K.
- **Route O (offset).** The transverse prediction `dVth = -diag(alpha_g)^-1 K_psi dP` is applied as a gate offset, `Vg_eff = Vg - dVth`, on the z-y gate. This is one-way (transverse to longitudinal) and propagates the shift through the transport model.

**Never both.** Never draw `P` in the geometry and also apply the offset; that double counts. Each run states its route.

**Route O is not an independent test.** If the z-y model receives the shift as a gate offset, the extracted `dVth_direct` returns the injected offset (to within extraction error), so a K-to-Vth "agreement" is circular. Route O shows only that the offset propagates through the transport model (Codex research note, local branch `docs/kpsi-threshold-mapping`, unmerged, and Codex research note, local branch `docs/h08-device-evidence`, unmerged, make the same distinction). **Precondition for any F2 mapping agreement:** the trim film or fixed polarization charge is drawn in the transport geometry (route P). Without it the agreement record is capped at F1 (ADR 0005 M6) and may be reported only as "offset propagation".

**Lateral wall.** The lateral wall lies in x (the sheet width direction). A z-y cut through the sheet centre therefore cannot contain it. For the lateral-wall variants (B1, V1, V2) an independent K-to-Vth test needs a 3D pilot (small extruded device with finite coverage and source/drain access) or a separately verified transverse-to-transport coupling. A z-y cut can independently test the K mapping only for charged interfaces it actually contains (for example a top or bottom film). **A route P pass in z-y validates the mapping method for that top or bottom film geometry. It does not validate the B1, V1 or V2 lateral-wall design**, because an F2 K-to-Vth claim transfers only to the geometry that was tested. The wall variants stay "offset propagation only" until the 3D pilot (or a separately verified coupling) passes.

| Aspect | Captured | Lost or approximated |
|---|---|---|
| Gate-length effects, DIBL, SS degradation | Yes, along z, for the cut plane | Width dependence of the 2D longitudinal potential: the z-y cut is the sheet center and ignores the lateral (x) variation |
| Terminal current, Id-Vg, Id-Vd, gm | Yes | Absolute current depends on W_eff; at F2 only the relative shift is defensible |
| Wall coverage along the channel | Not for the lateral wall (it lies in x, outside the cut); only a film in the z-y plane (top or bottom) can be drawn, uniform in x | Variation of coverage along x; the lateral wall itself |
| Corner effects | No (a corner is an x-y feature) | Corner-dominated subthreshold current; must be bounded by the transverse solve or reported as a limitation |
| Trim leverage | Through the one-way offset from the transverse K | Any z-dependence of the trim film (fringing near source/drain) is lost unless the film is drawn in z-y |

Validation route:
- analytic long-channel checks: threshold of a long-channel device against the textbook closed form for a double-gate or gate-all-around stack with the same oxide and silicon thickness [UNVERIFIED reference choice, section "Literature" below]; subthreshold current `~ exp(q psi / kT)` slope equals `kT/q ln10 * (1 + C_dep/C_ox)` in the long limit;
- ohmic limit: at small Vds, Id/Vds equals the integrated carrier sheet conductance;
- zero-P symmetry and sign: P = 0 gives the B1/V1 nominal Id-Vg; flipping the sign of P reverses the sign of the shift;
- **K-to-Vth cross-check (central test), conditional on route P:** Vth extracted directly by the constant-current criterion at P and at P = 0 (difference = `dVth_direct`), with the trim film or fixed charge **drawn in the transport geometry**, compared with `-diag(alpha_g)^-1 K_psi dP` from the transverse solve, within a config tolerance, with the residual reported (ADR 0005 section 7). Run for n and p separately. Without route P this is not a test (see above). The comparison has three expected, **non-bug** sources of mismatch that must be reported rather than tuned away:
  1. *Screening mismatch.* Transverse `alpha_g` and `K_psi` come from F1 with no free carriers; the z-y model has carrier screening, which reduces `K` and `alpha_g` in different ratios (the ratio depends on the spatial response; Codex research note, local branch `docs/kpsi-threshold-mapping`, unmerged). A residual from this is expected and is not a bug. It is a finding about the F1 proxy.
  2. *Bias point.* K and `alpha_g` are taken at the same bias point as the direct extraction: the recorded gate bias at the threshold crossing, the recorded Vds (low-drain and operating), Vbs and T, and the same `trim_read_condition` (grounded, clamped or floating). The bias point is stored in the validity record; a mapping used at another bias is flagged extrapolated.
  3. *Like with like.* The z-y cut sees only the top and bottom gates, not the four-sided transverse `alpha_g`. The comparison therefore uses a transverse `alpha_g` and `K_psi` recomputed for the **same gate set** as the z-y geometry (top and bottom only), or reports the four-sided and two-gate results both. Comparing a 4-sided `alpha_g` with a 2-gate transport shift is not like with like.
- the mesh study of ADR 0003 A18 applied to Vth (GCI over three levels).

Effort: moderate. DEVSIM supports 2D, Gmsh import and user-defined equations (`ELECTROSTATICS.md` section 11). The z-y mesh builder, contacts, doping and mobility model are new. Risk: medium. Main risks are the width-scaling argument and the one-way coupling hypothesis.

### (b) Quasi-3D / reduced order: transverse electrostatics gives dpsi and alpha_g; a 1D or 2D longitudinal model gives Id-Vg; defined coupling

Same split as (a), but the longitudinal model is reduced: a 1D surface-potential or compact solve along z (a long-channel charge-sheet or a Poisson-Boltzmann channel with a characteristic natural length for short-channel correction), parameterized by the transverse solve. The coupling is explicit and testable:

- the transverse solve supplies, per tier, `alpha_g(Vg)`, the `psi_eff(Vg, P)` of M3, and a channel-area or perimeter weighting;
- the longitudinal solve takes `Vg_eff = Vg - dVth` and returns Id(Vg, Vd);
- coupling variable: the gate-equivalent shift only, with the sign rule `dVth = -dpsi/alpha_g` (psi the electrostatic potential) stated once in ADR 0005 section 7. This is route O by construction, so it is never an independent test of K.

| Aspect | Captured | Lost |
|---|---|---|
| Id-Vg shape in long channel | Yes (analytic or 1D) | Self-consistent 2D short-channel effects unless a scale-length model is added |
| DIBL, SS at short L | Only through a scale-length correction (a model assumption, not a result) | Real 2D longitudinal fields |
| Wall coverage and corners | Through the transverse solve only, as an averaged psi or alpha_g | Their coupling to the longitudinal potential |
| Trim leverage | Exact electrostatic in the transverse plane | Nothing new vs (a), but no independent check |

Validation route: analytic long-channel checks are strongest here (closed forms exist); the K-to-Vth cross-check is **weaker** than in (a) because both halves share the same `alpha_g` assumption, so agreement is partly by construction. It therefore needs the independent check of (a) or (c) at one or two points.

Effort: low to moderate. Risk: low numerically but high for claims: it can only support F2 as "model-assumption transport", and DIBL/SS statements would be assumptions. The coupling risk is circularity (the same `alpha_g` is used to define the shift and to validate it).

### (c) Full 3D DEVSIM with Gmsh

Mesh the full 3D device (source, drain, gated sheets, trim film on the wall) in Gmsh, import into DEVSIM, solve 3D drift-diffusion.

| Aspect | Captured |
|---|---|
| Gate-length, DIBL, SS, wall coverage along the channel, corner effects, width non-uniformity, all in one model | Yes, within classical drift-diffusion |
| Quantum confinement | No (classical; same limitation as everywhere else) |

Cost and feasibility by 24 Jan 2027 (to be verified by a 1-day pilot, not asserted here):
- mesh: thin HZO (about nanometres) next to micron-scale source/drain forces strong anisotropic refinement; node count and the sparse-LU memory use in 3D are the limiting factors on a laptop. No numbers are stated here because none were measured;
- DEVSIM 3D is supported by the tool, but a 3-level mesh study (ADR 0003 A18) multiplies cost by about eight per level of uniform refinement, and every Id-Vg point is a Newton continuation;
- the number of required runs is large (B0, B1, V1 times P values times biases times mesh levels), plus Monte Carlo is out of reach, so it can only be a **reference** for a few points;
- Gmsh and DEVSIM are optional backends and report `unavailable` when missing (AGENTS.md, ADR 0004).

Validation route: it is the independent cross-check that (a) and (b) lack. Effort: high. Risk: high (convergence, mesh, time). Reward: strongest.

### (d) Other approaches from the literature

Each item below is a candidate for the researcher role to read; none was fetched in this session, so all are **UNVERIFIED** until a source is read and recorded in `research/`.

- **Scale-length (natural length) models** for short-channel Vth roll-off and DIBL in double-gate and gate-all-around devices. Search keys: "scaling theory for cylindrical fully-depleted surrounding-gate MOSFETs", Auth and Plummer 1997 (IEEE Electron Device Letters); Yan, Ourmazd and Lee 1992 (IEEE TED). **Doubtful:** the attribution of this reference as a double-gate scale-length paper is probably wrong (it is believed to be a bulk-to-SOI paper); do not cite it for double-gate scale length until read. UNVERIFIED: citations from memory, no source read.
- **Ballistic / quasi-ballistic top-of-barrier model** (Natori; Lundstrom): a 1D or 0D transport model driven by a barrier-top potential, a natural consumer of `psi_eff`. UNVERIFIED. Search key: "Lundstrom Ballistic transport in MOSFETs Natori". Applicable to short channels only; classical drift-diffusion above is the F2 premise in `COMPACT_MODEL.md`, so this adds a different model class.
- **Codex research notes** (local branches `docs/kpsi-threshold-mapping` and `docs/h08-device-evidence`, unmerged): unreviewed Codex proposals, used here only for the route P/O distinction, the lateral-wall 3D-pilot requirement and the quantum flag; their own literature links were not re-verified here.
- **Mode-space / NEGF nanowire and nanosheet solvers** (quantum transport, includes confinement). UNVERIFIED. Out of scope and effort for the window; listed to state the limitation, not as a candidate.
- **TCAD import** (Sentaurus, Silvaco): allowed only as a future optional adapter with no licensed deck committed (AGENTS.md). Not an option for this window.
- **Gmsh** is the mesher for (c): Geuzaine and Remacle 2009, "Gmsh: a three-dimensional finite element mesh generator with built-in pre- and post-processing facilities", Int. J. Numer. Meth. Engng, DOI 10.1002/nme.2579 (https://doi.org/10.1002/nme.2579). **UNVERIFIED**: on 2026-12-05 doi.org redirected to a Wiley page that refused the automated request (HTTP 403), so title and authors were not read. DEVSIM: Sanchez 2022, JOSS, DOI 10.21105/joss.03898 (https://doi.org/10.21105/joss.03898), already cited in `ELECTROSTATICS.md` section 11. **UNVERIFIED** for authorship and year: doi.org redirected to a JOSS paper page (HTTP 200) on 2026-12-05, but the page content was not read, so only that the DOI resolves is established.
- **Lookup-table devices in ngspice** (C1 in `COMPACT_MODEL.md` section 6): table-based device support in ngspice was not verified (section 6 there). Not a transport option.

## Comparison

| | Id-Vg | DIBL / SS | Wall coverage along z | Corners | Independent K-to-Vth check | Effort | Risk |
|---|---|---|---|---|---|---|---|
| (a) 2D z-y + transverse K | Yes | Yes (center cut) | Top/bottom film only; lateral wall not in the cut | No | Method check only, top/bottom film, route P; wall variants offset propagation only until 3D pilot passes | Moderate | Medium |
| (b) reduced order | Yes | Assumed via scale length | No | No | Weak (circular) | Low-moderate | Medium (claims) |
| (c) full 3D | Yes | Yes | Yes | Yes | Yes (reference) | High | High |
| (d) literature variants | Varies | Varies | No | No | No | Varies | Unverified |

## Recommendation

**Adopt (a) as the F2 baseline: a 2D longitudinal z-y DEVSIM nanosheet model, one-way coupled to the transverse F1 solve (route P where the interface is in the cut, route O otherwise, never both), with (b)'s analytic long-channel closed forms used as its unit-test oracle, and a small 3D run (c) as an optional reference if the pilot shows it is feasible.** Rationale: (a) is the cheapest option that yields a real Id-Vg with a source-to-drain direction and an independent route to check the K-to-Vth mapping method on interfaces inside the cut (not the lateral-wall design); (b) alone is partly circular; (c) is the best physics but its schedule risk to 24 Jan 2027 is high and unmeasured.

The label stays **F2_transport** (ADR 0005 section 6), classical, 2D, within simulated assumptions, with no experimental validation claim.

### Acceptance criteria (all thresholds are set in the experiment config; none is a result)

1. **Analytic long-channel gate:** long-channel Vth and subthreshold slope agree with the closed forms within a config tolerance; the long-channel limit of the z-y model converges as L grows.
2. **Zero-P and sign:** P = 0 reproduces the nominal Id-Vg; Vth shift is odd in P to within a tolerance (linear regime).
3. **K-to-Vth consistency (central, conditional):** applies only under route P, trim film or fixed polarization charge drawn in the transport geometry. `dVth_direct` (constant-current criterion, `COMPACT_MODEL.md` section 5, B0 gated perimeter, recorded Vds, Vbs, T, `trim_read_condition`) versus `-diag(alpha_g)^-1 K_psi dP`, for n and p separately, with the like-with-like gate set, at the recorded bias point. The residual is reported with the ADR 0005 validity record, together with the expected screening mismatch. A residual above the config limit sets the mapping record `validated: false` and downgrades every downstream surrogate to labeled F1-informed F0. Under route O the criterion is not evaluated; the result is reported only as "offset propagation". The tolerance config is hashed before the runs (ADR 0005 M6).
4. **Mesh convergence:** three levels, GCI on Vth within the config limit (A18 style), or status `nonconverged`.
5. **Width scaling:** the B0 gated perimeter is used for the current target in all variants; wall coverage (`2W+T` versus `2(W+T)`) and corner effects meet the report criterion above (ratio stated, psi sensitivity bounded or the variant flagged `unbounded`), never silently dropped.
6. **Provenance:** every extraction records the backend id and version (ADR 0005 section 5), mesh hash and config hash; failures give `None` with a status.
7. **Deliverable not claimed as:** DIBL or SS claims are made only for L values simulated and flagged as 2D classical.
8. **Quantum-confinement limit flag:** every F2 result carries `quantum_confinement: classical_only` and the ADR 0005 M8 `quantum_limit_flag` (true where any sheet is below 4 nm; the value is a config flag threshold taken from the Codex research note, local branch `docs/h08-device-evidence`, unmerged, and is not a validated VTrim limit). Not prose only.

### Go/no-go checkpoint (proposed)

**Proposed date: 2026-12-27.** This is a proposal for the owner to confirm or move, not an agreed date. Rationale: it lies inside the existing roadmap, before G3 on 3 Jan 2027 (the roadmap's Coupling and calibration phase runs 2026-12-20 to 2027-01-03) and well before the 24 Jan 2027 deadline. Checkpoint criteria carry their own labels **G1 to G5** to keep them apart from the acceptance criteria 1 to 8 above. All thresholds come from config; none is stated here.

- **G1** A z-y mesh builds and the nominal (P = 0) Id-Vg converges for B0 at one L, status OK, backend id and version recorded.
- **G2** Acceptance criteria 1 (analytic long-channel) and 2 (zero-P and sign) pass.
- **G3** Route P is demonstrated for at least one interface inside the cut, and the 3D pilot is judged feasible or infeasible with measured mesh size and run time (no number stated here; none was measured).
- **G4** The tolerance config (I0, `W_eff` normalization, mapping tolerance, linear range) is committed, with the commit SHA recorded, before any mapping-agreement run (ADR 0005 M6).
- **G5** The remaining work fits before the 3 Jan 2027 gate, measured as: the engineer's estimated remaining effort in person-days (listed per task, recorded at the checkpoint) is at most the person-days available (people assigned times days from the checkpoint to 3 Jan 2027, net of known absences), with the contingency factor fixed by the owner at the checkpoint. The estimate and the days remaining are both written into the checkpoint record; the figures are not stated here because none exists yet.

**What each failure selects (exact):**

| Failure | Consequence |
|---|---|
| G1, G2, G5, or acceptance criterion 1, 2 or 4 (mesh convergence), or the model cannot be built by the date | **Fallback to the F0 surrogate chain** (below): no valid F2 transport exists. |
| G3 (route P unavailable or not demonstrated), G4, or acceptance criterion 3 fails | **No fallback of the transport.** F2 transport results (Id-Vg, SS, DIBL as simulated, classical 2D) stand if G1 and G2 pass. Only the **K-to-Vth mapping claim** is dropped or capped at F1 (ADR 0005 M6); any surrogate that uses the mapping is labelled an **unvalidated mapping**; wall variants remain "offset propagation only". |

### Fallback

Selected only by the first row above.

1. Fall back to **(b)** as an F0/F1-informed surrogate chain: `dVth = -dpsi/alpha_g` driving the level-1 card (current E06 route), labeled F0 with the explicit statement that no transport was simulated and Vth is a potential proxy. The mapping is untested here, so it is labeled an **unvalidated mapping** in every figure and table.
2. Keep (c) as a post-deadline item, documented as "not run".
3. Do not claim F2, I-V, SS or DIBL in the submission.

## Decisions needed from the owner

1. Approve (a) as the F2 baseline, or choose another option.
2. Confirm or move the proposed go/no-go date for the z-y model and for the optional 3D pilot (section above).
3. Set the criterion current I0 and the Vth tolerance (H-series open question; `COMPACT_MODEL.md` section 5 states I0 is unresolved).
4. Decide whether the trim film is drawn in the z-y plane (route P, needed for any F2 K-to-Vth agreement; the lateral wall cannot be drawn there) or kept purely as the transverse offset (route O, offset propagation only).
5. ~~Confirm the proposed go/no-go date~~ The date (2026-12-27) and criteria G1 to G5 were accepted with this ADR on 2026-12-05. The G5 contingency factor is still open.

## Consequences

- F2 gets a defined geometry and an independent test of the K-to-Vth mapping method for a top or bottom film inside the cut. The lateral-wall variants get no such test from z-y; their K-to-Vth claim waits for the 3D pilot.
- The submission can state exactly where the one-way coupling is an assumption.
- Cost: a new mesh builder (z-y), a DEVSIM backend (optional, `unavailable` when missing), and a pilot study to measure 3D feasibility.
- Not decided here: the exact doping, mobility and contact models for the z-y device; these are parameters that must be sourced, not invented.

## Review changes (2026-12-05)

Reviewed before acceptance (the project lead accepted on 2026-12-05). Changes after independent review:

- Circularity: option (a) now separates route P (trim charge drawn in the transport geometry) from route O (gate offset). Route P is a precondition for any F2 mapping agreement; route O shows only that the offset propagates. "Never both" rule added. The lateral wall (in x) is outside a sheet-centre z-y cut and needs a 3D pilot or a separately verified coupling.
- Expected mismatch stated: transverse F1 has no free carriers, z-y does, so K and `alpha_g` change in different ratios; the bias point and `trim_read_condition` are fixed in the record; the comparison uses the same gate set (top and bottom), not the four-sided `alpha_g`.
- Sign: `dVg,eq` renamed `dVth = -dpsi/alpha_g`, `Vg_eff = Vg - dVth`, `psi` electrostatic potential; n and p tested separately (ADR 0005 section 7).
- Wall coverage `2W+T` versus `2(W+T)` and corner effects now have a report criterion, with an `unbounded` flag when not bounded.
- Added a proposed go/no-go date (2026-12-27, before G3 on 3 Jan 2027) and the criteria it is judged on; the F2 tolerance config is hashed before runs (ADR 0005 M6).
- Quantum-confinement limit is a flag on F2 results (ADR 0005 M8), not only a note.
- Literature: Yan/Ourmazd/Lee attribution marked doubtful; Gmsh and DEVSIM DOIs marked UNVERIFIED with what was checked; a mapping that fails criterion 3 is labelled an "unvalidated mapping" when used as the fallback surrogate.

Second re-review fixes (2026-12-05, same day):

- Transfer of the K-to-Vth claim: a route P pass in z-y validates the mapping method for a top or bottom film only, not the B1, V1 or V2 lateral-wall design; wall variants stay "offset propagation only" until the 3D pilot passes. Recommendation, comparison table and Consequences reworded so they cannot be over-read.
- Go/no-go: checkpoint criteria relabelled G1 to G5; a table states exactly which failures select the F0 fallback. Route P unavailable, a missed G4 or failed acceptance criterion 3 drops only the mapping claim; valid F2 transport stands and the surrogate is labelled "unvalidated mapping". G5 is now measurable (estimated person-days against person-days available before 3 Jan 2027).
