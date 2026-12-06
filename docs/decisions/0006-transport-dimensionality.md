# ADR 0006: Transport dimensionality for F2 (transverse cross-section versus longitudinal and 3D)

- **Status:** proposed: requires project-lead approval
- **Date:** 2026-12-05
- **Decision owner:** project lead (contract owner; interim, H-05)
- **Related:** [ADR 0003](0003-interface-v0.1-signoff.md) (A4, A14), [ADR 0004](0004-execution-environment.md), [ADR 0005](0005-contract-v0.2-proposal.md), `docs/physics/ELECTROSTATICS.md` (sections 1, 3.4, 9, 13), `docs/physics/COMPACT_MODEL.md` (sections 5, 6, 10)

This is a design document. It changes no code, schema or contract. It contains no results; every number below is a placeholder to be set by an experiment config or marked as a decision for the owner.

## Context

The F1 solver is a 2D cross-section **transverse** to transport: x is sheet width, y is stack height (tier direction), and transport runs along z, out of plane (`ELECTROSTATICS.md` section 2). All extensive outputs are per unit channel length. That plane contains no source or drain, so a drift-diffusion solve on it has no terminal current path:

- the only contacts on the plane are the gate and trim metals, which are insulated from the silicon;
- the silicon has no source/drain boundary to drive a current, so no Id, no Id-Vg, no SS, no DIBL, no gm;
- any "threshold" taken from it is a **potential-based proxy**: the gate-equivalent shift `dVg,eq = -dpsi/alpha_g` (`ELECTROSTATICS.md` section 9), valid at best for long-channel subthreshold.

The compact-model chain (`COMPACT_MODEL.md` section 6) requires F2 Id-Vg and Id-Vd for B0, B1 and V1 at several P. The F2 level (ADR 0005 section 6) therefore needs a geometry that has a source-to-drain direction. This ADR decides which one, given the 24 Jan 2027 deadline and a one-person-scale compute budget.

What the transverse plane does give, and must keep giving, is electrostatic coupling that depends on the 2D cross-section: the trim-to-channel leverage `K_psi`, the gate leverage `alpha_g`, and non-uniformity around the sheet (wall coverage, corners). Any option below must reuse that, not replace it.

## Options

Common notation: z is the transport direction, y the stack height, x the sheet width, L the gate length, W and T the sheet width and thickness, N_sheet the sheets per tier.

### (a) 2D longitudinal (z-y) nanosheet transport, width scaling, coupling from the transverse solve

Drift-diffusion (S3 in `ELECTROSTATICS.md` section 3.4) on a z-y cut through the sheet center: source, channel under gate, drain, gate stack above and below (and the trim film on the wall side, represented as an effective electrode or fixed-P layer). Current per unit width is multiplied by an effective width.

**Width scaling (needs justification, not assumed).** Id = W_eff * J(z-y), with W_eff taken from the B0 gated perimeter `N_sheet * 2(W+T)` for all variants (`COMPACT_MODEL.md` section 5 already fixes this so B0, B1 and V1 share one current target). Two corrections are needed and must each be bounded by the transverse solve rather than asserted:

1. Wall coverage: in B1 and V1 the right-hand gate is replaced by the wall, so the gated perimeter is `2W+T`, not `2(W+T)`.
2. Corner and width non-uniformity of psi around the sheet cross-section (corner inversion first in subthreshold).

**Coupling from the transverse solve.** The longitudinal model sees the trim as an additional gate-equivalent potential offset on the channel. Taking `dVg,eq = -K_psi dP / alpha_g` (transverse) as an offset on the longitudinal gate bias is the explicit coupling hypothesis; it is one-way (transverse to longitudinal), so the longitudinal model does not feed back.

| Aspect | Captured | Lost or approximated |
|---|---|---|
| Gate-length effects, DIBL, SS degradation | Yes, along z, for the cut plane | Width dependence of the 2D longitudinal potential: the z-y cut is the sheet center and ignores the lateral (x) variation |
| Terminal current, Id-Vg, Id-Vd, gm | Yes | Absolute current depends on W_eff; at F2 only the relative shift is defensible |
| Wall coverage along the channel | Only if the trim/wall is drawn in the z-y plane as an electrode of finite length; uniform in x | Variation of coverage along x |
| Corner effects | No (a corner is an x-y feature) | Corner-dominated subthreshold current; must be bounded by the transverse solve or reported as a limitation |
| Trim leverage | Through the one-way offset from the transverse K | Any z-dependence of the trim film (fringing near source/drain) is lost unless the film is drawn in z-y |

Validation route:
- analytic long-channel checks: threshold of a long-channel device against the textbook closed form for a double-gate or gate-all-around stack with the same oxide and silicon thickness [UNVERIFIED reference choice, section "Literature" below]; subthreshold current `~ exp(q psi / kT)` slope equals `kT/q ln10 * (1 + C_dep/C_ox)` in the long limit;
- ohmic limit: at small Vds, Id/Vds equals the integrated carrier sheet conductance;
- zero-P symmetry and sign: P = 0 gives the B1/V1 nominal Id-Vg; flipping the sign of P reverses the sign of the shift;
- **K-to-Vth cross-check (central test):** Vth extracted directly by the constant-current criterion at P and at P = 0 (difference = `dVth_direct`) must agree with `-K_psi dP / alpha_g` from the transverse solve within a tolerance set by the experiment config and reported with its residual. This is the ADR 0005 section 7 validity record.
- the mesh study of ADR 0003 A18 applied to Vth (GCI over three levels).

Effort: moderate. DEVSIM supports 2D, Gmsh import and user-defined equations (`ELECTROSTATICS.md` section 11). The z-y mesh builder, contacts, doping and mobility model are new. Risk: medium. Main risks are the width-scaling argument and the one-way coupling hypothesis.

### (b) Quasi-3D / reduced order: transverse electrostatics gives dpsi and alpha_g; a 1D or 2D longitudinal model gives Id-Vg; defined coupling

Same split as (a), but the longitudinal model is reduced: a 1D surface-potential or compact solve along z (a long-channel charge-sheet or a Poisson-Boltzmann channel with a characteristic natural length for short-channel correction), parameterized by the transverse solve. The coupling is explicit and testable:

- the transverse solve supplies, per tier, `alpha_g(Vg)`, the `psi_eff(Vg, P)` of M3, and a channel-area or perimeter weighting;
- the longitudinal solve takes `Vg_eff = Vg - dVg,eq` and returns Id(Vg, Vd);
- coupling variable: the gate-equivalent shift only, with the sign rule `dVth = -dpsi/alpha_g` stated once in ADR 0005.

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

- **Scale-length (natural length) models** for short-channel Vth roll-off and DIBL in double-gate and gate-all-around devices. Search keys: "scaling theory for cylindrical fully-depleted surrounding-gate MOSFETs", Auth and Plummer 1997 (IEEE Electron Device Letters); Yan, Ourmazd and Lee 1992 (IEEE TED, double-gate scale length). UNVERIFIED: citations from memory, no URL fetched.
- **Ballistic / quasi-ballistic top-of-barrier model** (Natori; Lundstrom): a 1D or 0D transport model driven by a barrier-top potential, a natural consumer of `psi_eff`. UNVERIFIED. Search key: "Lundstrom Ballistic transport in MOSFETs Natori". Applicable to short channels only; classical drift-diffusion above is the F2 premise in `COMPACT_MODEL.md`, so this adds a different model class.
- **Mode-space / NEGF nanowire and nanosheet solvers** (quantum transport, includes confinement). UNVERIFIED. Out of scope and effort for the window; listed to state the limitation, not as a candidate.
- **TCAD import** (Sentaurus, Silvaco): allowed only as a future optional adapter with no licensed deck committed (AGENTS.md). Not an option for this window.
- **Gmsh** is the mesher for (c): Geuzaine and Remacle 2009, "Gmsh: a three-dimensional finite element mesh generator with built-in pre- and post-processing facilities", Int. J. Numer. Meth. Engng, DOI 10.1002/nme.2579 (https://doi.org/10.1002/nme.2579). DEVSIM: Sanchez 2022, JOSS, DOI 10.21105/joss.03898 (https://doi.org/10.21105/joss.03898), already cited in `ELECTROSTATICS.md` section 11.
- **Lookup-table devices in ngspice** (C1 in `COMPACT_MODEL.md` section 6): table-based device support in ngspice was not verified (section 6 there). Not a transport option.

## Comparison

| | Id-Vg | DIBL / SS | Wall coverage along z | Corners | Independent K-to-Vth check | Effort | Risk |
|---|---|---|---|---|---|---|---|
| (a) 2D z-y + transverse K | Yes | Yes (center cut) | Yes if drawn | No | Yes | Moderate | Medium |
| (b) reduced order | Yes | Assumed via scale length | No | No | Weak (circular) | Low-moderate | Medium (claims) |
| (c) full 3D | Yes | Yes | Yes | Yes | Yes (reference) | High | High |
| (d) literature variants | Varies | Varies | No | No | No | Varies | Unverified |

## Recommendation

**Adopt (a) as the F2 baseline: a 2D longitudinal z-y DEVSIM nanosheet model, one-way coupled to the transverse F1 solve through the gate-equivalent shift, with (b)'s analytic long-channel closed forms used as its unit-test oracle, and a small 3D run (c) as an optional reference if the pilot shows it is feasible.** Rationale: (a) is the cheapest option that yields a real Id-Vg with a source-to-drain direction and an independent route to check the K-to-Vth mapping; (b) alone is partly circular; (c) is the best physics but its schedule risk to 24 Jan 2027 is high and unmeasured.

The label stays **F2_transport** (ADR 0005 section 6), classical, 2D, within simulated assumptions, with no experimental validation claim.

### Acceptance criteria (all thresholds are set in the experiment config; none is a result)

1. **Analytic long-channel gate:** long-channel Vth and subthreshold slope agree with the closed forms within a config tolerance; the long-channel limit of the z-y model converges as L grows.
2. **Zero-P and sign:** P = 0 reproduces the nominal Id-Vg; Vth shift is odd in P to within a tolerance (linear regime).
3. **K-to-Vth consistency (central):** `dVth_direct` (constant-current criterion, `COMPACT_MODEL.md` section 5, B0 gated perimeter, recorded Vds, Vbs, T) versus `-diag(alpha_g)^-1 K_psi dP`: the residual is reported with the ADR 0005 validity record. A residual above the config limit sets the mapping record `validated: false` and downgrades every downstream surrogate to labeled F1-informed F0.
4. **Mesh convergence:** three levels, GCI on Vth within the config limit (A18 style), or status `nonconverged`.
5. **Width scaling:** the B0 gated perimeter is used for the current target in all variants; wall-coverage and corner corrections are reported as bounded or as a stated limitation, never silently dropped.
6. **Provenance:** every extraction records the backend id and version (ADR 0005 section 5), mesh hash and config hash; failures give `None` with a status.
7. **Deliverable not claimed as:** DIBL or SS claims are made only for L values simulated and flagged as 2D classical.

### Fallback

If any of criteria 1, 3 or 4 fails or the z-y model cannot be built by the decision date (project lead to set; the plan assumes a go/no-go checkpoint well before 24 Jan 2027):

1. Fall back to **(b)** as an F0/F1-informed surrogate chain: `dVth = -dpsi/alpha_g` driving the level-1 card (current E06 route), labeled F0 with the explicit statement that no transport was simulated and Vth is a potential proxy.
2. Keep (c) as a post-deadline item, documented as "not run".
3. Do not claim F2, I-V, SS or DIBL in the submission.

## Decisions needed from the owner

1. Approve (a) as the F2 baseline, or choose another option.
2. Set the go/no-go date for the z-y model and for the optional 3D pilot.
3. Set the criterion current I0 and the Vth tolerance (H-series open question; `COMPACT_MODEL.md` section 5 states I0 is unresolved).
4. Decide whether the trim film is drawn in the z-y plane (as an electrode of finite length) or kept purely as the transverse offset.

## Consequences

- F2 gets a defined geometry and an independent test of the K-to-Vth mapping.
- The submission can state exactly where the one-way coupling is an assumption.
- Cost: a new mesh builder (z-y), a DEVSIM backend (optional, `unavailable` when missing), and a pilot study to measure 3D feasibility.
- Not decided here: the exact doping, mobility and contact models for the z-y device; these are parameters that must be sourced, not invented.
