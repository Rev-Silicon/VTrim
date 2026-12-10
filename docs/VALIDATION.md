# Verification, validation and statistics plan

> **Status: proposal v0.1, 3 Dec 2026 (workstream E, evidence side); gate status updated the same day (§2.1).** No VTrim experiment has run. The only executed checks are fixture-level verification tests on synthetic inputs. They check code and are not results. Nothing below is a result. Every numeric tolerance marked **(P)** is *proposed; freeze with mentor* before final runs. The freeze is recorded as an ADR in [`decisions/`](decisions/). Tolerances quoted from the spec are marked **(spec)**. They are also only proposals until frozen.

This document lists every acceptance check that VTrim evidence must pass. For each check it gives what is checked, how, the proposed tolerance, the artifacts it produces and the pytest marker that runs it. It also fixes the statistical method for the paired Monte Carlo (E08) and the baseline comparison (E10), and the rule that links every final claim to a run manifest.

Related: [ASSUMPTIONS.md](ASSUMPTIONS.md) (assumption register; IDs `A-0xx` are referenced below) · [LIMITATIONS.md](LIMITATIONS.md) (fidelity ladder and claim boundary) · [INTERFACES.md](INTERFACES.md) (contracts) · physics notes in [`physics/`](physics/) and [METHODOLOGY.md](METHODOLOGY.md), maintained by workstreams A–D.

---

## 1. Terms: what "verification" and "validation" mean here

| Term | Meaning (as used in this repo) | Source |
|---|---|---|
| **Code verification** | Showing, as far as possible, that the code has no mistakes and the algorithm is consistent. Done once per set of coding options. The method of manufactured solutions (MMS) plus an order-of-accuracy test is the recommended procedure. | [Roy 2005, *Review of code and solution verification procedures for computational simulation*, DOI 10.1016/j.jcp.2004.10.036]; [Salari & Knupp 2000, *Code Verification by the Method of Manufactured Solutions*, SAND2000-1444, DOI 10.2172/759450]; textbook treatment: [Oberkampf & Roy 2010, *Verification and Validation in Scientific Computing*, Cambridge UP, ISBN 978-0-521-11360-1] |
| **Solution verification** | Estimating the numerical error (round-off, iterative, discretization) of *each* simulation that differs significantly from previous ones. | [Roy 2005, DOI 10.1016/j.jcp.2004.10.036] |
| **Validation** | Comparing simulation with experimental data for the real system: "solving the right equations". | [Roy 2005]; [ASME V&V 20-2009, *Standard for Verification and Validation in Computational Fluid Dynamics and Heat Transfer*, https://www.asme.org/about-asme/news-media/press-releases/asme-announces-a-new-standard-for-verification-and]; [ASME V&V 10-2019, *Standard for V&V in Computational Solid Mechanics*, https://www.asme.org/codes-standards/find-codes-standards/standard-for-verification-and-validation-in-computational-solid-mechanics] |

**What VTrim can and cannot do.** We can do full code verification and solution verification. **Validation in the ASME sense is not possible** for VTrim, because no VTrim device exists and fidelity level F4 (experimental) is not planned (spec §13). What we do instead, under labelled names:

- **Benchmark checks**: comparison against analytic solutions. Strictly these are verification.
- **Plausibility and calibration checks**: comparison of model components (e.g., HZO loop shape) against published measurements. When a fit with uncertainty exists this is F3; otherwise it is a plausibility check only.
- **Internal consistency checks**: invariants and symmetries that any correct implementation must satisfy.

We never call these "validated device performance". See [LIMITATIONS.md §2](LIMITATIONS.md).

ASME V&V 20 treats validation as estimating model error at a specific validation point, using the comparison error between simulation and data and a validation uncertainty. That uncertainty combines numerical, input-parameter and experimental uncertainty [ASME V&V 20-2009; application example: US NRC NUREG-2238, https://www.nrc.gov/reading-rm/doc-collections/nuregs/staff/sr2238/index]. We reuse the *budget* idea: separate the numerical, parameter and Monte Carlo contributions (§11, X3). We do not claim the standard's validation result, because we have no data D.

---

## 2. Test tiers, markers and gate status

| Tier | Directory | Marker | Runs in CI (spec §15) | What belongs here |
|---|---|---|---|---|
| **Code (unit)** | `tests/unit/` | *(none)* | every PR | Contracts, units, schemas, sign conventions, import rules, serialization, seed registry, statistics functions |
| **Physics** | `tests/physics/` | `physics` | simulation smoke (small mesh); nightly (refinement) | MMS order tests, analytic benchmarks, invariants, FE model properties |
| **Integration** | `tests/integration/` | `integration` (+ `needs_ngspice`) | simulation smoke | Pipeline slices: field → K → compact → netlist → offset search → controller |
| **Regression** | `tests/regression/` | `regression` **(proposed marker)** | nightly / release | Golden manifests, published worked examples, reproducibility (same entropy + commit gives the same metrics) |
| Long runs | any | `slow` | nightly / manual | GCI on 3+ meshes, MC coverage tests, ≥100-sample runs |
| Statistics method tests | `tests/unit/` | `stats` **(proposed marker)** | nightly | Known-truth coverage checks of CI code (§9.7) |

Existing markers are `physics`, `integration`, `slow` and `needs_ngspice` ([`pyproject.toml`](../pyproject.toml)). `regression` and `stats` must be registered there by the integration owner before use. This document does not edit that file.

**Gate status lifecycle.** A gate is implemented as a test. Until the code exists it stays `xfail(strict=True, raises=NotImplementedError)`, as in [`tests/physics/test_placeholder_benchmarks.py`](../tests/physics/test_placeholder_benchmarks.py). Remove the xfail only when the check genuinely passes. A gate may be *waived* only by an ADR that states why and what claim is withdrawn as a result. A failing gate blocks any claim that depends on it (§10).

**Gate IDs** are `V-Exx-n`. Placeholder names are kept as aliases in the "alias" column. Two of them, `parallel_plate_capacitor_within_2pct` and `dielectric_interface_normal_D_continuity`, are now real tests in [`tests/physics/test_parallel_plates.py`](../tests/physics/test_parallel_plates.py). Five remain strict xfail placeholders.

### 2.1 Implementation status snapshot (3 Dec 2026)

Snapshot taken by running `uv run --locked pytest -q` on the working tree while writing this update: **79 passed, 5 xfailed**. The five xfails are the placeholders listed below. All of these tests use synthetic inputs (`is_fixture: true`, `classification: assumed`). They verify code; they are **not VTrim results** and write no run manifest ([SETUP.md](SETUP.md)). Re-run before quoting these counts; they will change.

**Legend**
- **PASS**: an implemented test asserts the gate and passes.
- **PARTIAL**: part of the gate is implemented and passing; the rest is planned.
- **XFAIL**: a strict placeholder in `tests/physics/test_placeholder_benchmarks.py`.
- **N/A**: does not apply to the current implementation.
- *planned*: not started.

The **Status** column of every table in §3–§5 uses these labels.

| Area | Status today | Test files |
|---|---|---|
| E01 electrostatics, code verification | **PASS**: 1D-exact plates, two-layer stack, hand-solved non-uniform-ε grid, degenerate grid, charge balance (P = 0), input validation. **PARTIAL**: V1 mirror symmetry, equal-voltage gauge case. **PASS (F1 polarization)**: superposition and the film depolarization field against the closed form (`test_polarization.py`). *Planned*: MMS, fringing, reciprocity | [`tests/physics/test_parallel_plates.py`](../tests/physics/test_parallel_plates.py), [`tests/physics/test_cfet_fields.py`](../tests/physics/test_cfet_fields.py) |
| E01 geometry and mesh | **PASS**: region areas, terminal tags vs `configs/devices`, tier swap, input rejection | [`tests/unit/test_device_mesh.py`](../tests/unit/test_device_mesh.py) |
| E01 preview command | **PASS**: fixture labelling and status reporting | [`tests/integration/test_e01_fixture.py`](../tests/integration/test_e01_fixture.py) (runs [`scripts/e01_fixture.py`](../scripts/e01_fixture.py)) |
| E01 solution verification (GCI) | **PASS (fixture)**: K_psi on the synthetic V1 fixture, subdivisions 4/8/16 (V-E01-13). **PARTIAL**: V-E01-14 | [`tests/physics/test_coupling.py`](../tests/physics/test_coupling.py) |
| E01/E07 solution verification on the config V1 cross-section with the two-layer gate stack (A-064) | **PASS (fixture)**: K_nn and alpha_g,n GCI at 4/8/16 are 0.31% and 0.006% (limit 2%), and 0.04% and 0.0006% at 8/16/32, with the 0.35 nm IL meshed; mesh-column EOT equals the config 0.66 nm. This replaces the evidence for E07's mapping gate (`downstream_use_allowed`), which was earlier obtained on the single-layer stack (GCI 0.96%). Fixture inputs, IL assumed; not validation against a device | [`tests/unit/test_gate_stack.py`](../tests/unit/test_gate_stack.py), [`docs/software/GATE_STACK_AUDIT.md`](software/GATE_STACK_AUDIT.md) |
| E02 FE model (F0 relay, fixture populations) | **PASS (fixture)**: V-E02-1, -2, -3, -4, -5, -7, -8. **PARTIAL**: V-E02-6 (run target only), V-E02-10 (major loop only), V-E02-12. **PASS (fixture)**: V-E02-11. *Planned*: V-E02-9, accumulating/stochastic NLS. `vtrim run E02` repeats V-E02-1 to 8 as `check.*` metrics on the configured assumed HZO values (see rows) | [`tests/physics/test_ferroelectric.py`](../tests/physics/test_ferroelectric.py), [`tests/unit/test_e02.py`](../tests/unit/test_e02.py) |
| E03 coupling (F1 K_psi = Δψ/P, not ΔVth) | **PASS (fixture)**: V-E03-5, V-E03-6. **PARTIAL**: V-E03-1, V-E03-2, V-E03-4 | [`tests/physics/test_coupling.py`](../tests/physics/test_coupling.py) |
| E04–E10 | *planned*, except V-E07-1 (**PASS**) | [`tests/unit/test_import_rules.py`](../tests/unit/test_import_rules.py) |
| Scaffold contracts (not catalogue gates) | Pass: schemas, units, refusal of unresolved parameters, manifest round-trip, import rules, registry, CLI. These back A-044 and part of V-E02-12 | `tests/unit/test_core.py`, `test_configs.py`, `test_import_rules.py`, `test_interfaces_and_cli.py` |

`python scripts/check.py` runs ruff, ruff format check, mypy, `pytest -m "not slow"` and `scripts/check_agents.py`. `make smoke` runs the `physics or integration` markers.

### 2.2 Review notes: where this document and the tests differ

For implemented gates, the Tolerance column now quotes what the test **actually asserts**. Where this differs from the earlier proposal, or the test could be stronger, the difference is listed here for owner A and the mentor to decide. This document does not edit tests.

- **RN-1 (V-E01-2).** The parallel-plate test asserts E_y and C′ at 2%, the spec's "after refinement" figure. However, the case has insulated side walls, so the exact solution is linear and the scheme reproduces it: φ is already asserted to 1e-12 V. In a check run during this review, C′ and E_y matched the analytic values to round-off at refinements 1, 2 and 4. The 2% assertions therefore cannot catch a flux- or field-extraction regression smaller than 2%. Suggestions:
  - add tight assertions (e.g. relative ≤ 1e-9 **(P)**) alongside the spec-named check
  - add the fringing case (V-E01-3), where the spec's 2% "after refinement" criterion is meaningful
- **RN-2 (V-E01-4, V-E01-5).** The two-layer stack is also 1D-exact (round-off agreement in the same review check) and is asserted at 2%. This document's earlier proposal was 10× solver tolerance. Normal-D continuity along non-planar interfaces (V1 corners) is not yet tested.
- **RN-3 (V-E01-11, V-E01-2).** The charge-balance assertions are tighter than this document's earlier 0.5% proposal, and are now adopted. Two thresholds are absolute and therefore scale-dependent:
  - 1e-23 C/m on plate charges: the fixtures have charges of order 1e-11 C/m
  - 1e-5 V/m on E_x: the fixtures have fields of order 1e8 V/m

  They would loosen, or fail spuriously, if dimensions or ε change. Suggest relative forms, as the V1 test already uses (|ΣQ| < 1e-10 · max|Q|).
- **RN-4 (V-E01-7, V-E01-11, all E01 fixtures).** The fixtures use synthetic dimensions and one uniform permittivity for every V1 cell (A-051, A-056). They verify discretization and assembly, not material mapping. Repeat the mirror and balance checks with per-material ε once registry values are sourced.
- **RN-5 (V-E01-10).** The V1 test compares Q(trim_n), with trim_n at 1 V, against Q(trim_p), with trim_p at 1 V. That is mirror equality of self-capacitances, not reciprocity C_np = C_pn. In a mirror-symmetric geometry both hold trivially. A meaningful reciprocity test needs an asymmetric fixture; the current builder makes both tiers identical.
- **RN-6 (V-E01-12).** `poisson.py` uses a direct sparse LU, so the iterative "≥ 3 orders residual reduction" criterion does not apply. Suggest recording the relative residual ‖Aφ − b‖/‖b‖ of the direct solve in `FieldResult.residuals` (the contract field exists), so solution verification can cite it.
- **RN-7 (V-E03-1, V-E03-6, A-045).** The proposed [ADR 0002](decisions/0002-interface-v0.1-freeze.md) changes the K contract to labelled axes (V2 becomes 2×1) and removes the default temperature. This catalogue follows the ADR proposal. If the ADR is rejected, revert V-E03-1 to the 2×2 draft and A-045 to the default.

---

## 3. Code verification of the Poisson solver (MMS)

Governing equation (spec §04): `∇·(ε₀ε_r∇φ) = ∇·P − ρ_free`, with `D = ε₀ε_r E + P` and `E = −∇φ`.

### 3.1 Procedure

Roy's six steps [Roy 2005]:
1. Choose the governing equations.
2. Choose a manufactured solution.
3. Derive the modified equations (analytic source terms).
4. Solve on multiple meshes.
5. Evaluate the global discretization error.
6. Check that the observed order matches the formal order.

Manufactured solutions should be smooth analytic functions (trigonometric or exponential), with no vanishing derivatives (cross-derivatives included). No single term should dominate [Roy 2005]. Generate source terms symbolically, e.g. with SymPy, and commit the generator script, not hand-derived expressions.

Observed order from two meshes when the exact solution is known [Roy 2005, Eq. 6]:

```
p_obs = ln(‖DE₂‖ / ‖DE₁‖) / ln(r),     r = h₂ / h₁ (coarse/fine),   DE_k = f_k − f_exact
```

Round-off and iterative error must be at least 100× smaller than the discretization error when computing `p_obs` [Roy 2005].

### 3.2 Manufactured-solution set (owner A implements; E reviews)

| ID | Case | Purpose | Notes |
|---|---|---|---|
| M1 | Constant ε, all-Dirichlet boundary, smooth φ_m | Baseline order of the Laplacian | e.g. products of sin/exp in x and y |
| M2 | Smooth variable ε(x,y) | Variable-coefficient operator | ε_r bounded away from 0 ("realizable" [Roy 2005]) |
| M3 | Piecewise ε with a straight material interface | Interface flux treatment | φ_m must satisfy continuity of φ and of normal D at the interface. Build each side's profile to meet both conditions, or the MMS itself will be inconsistent |
| M4 | Smooth P(x,y) in a sub-region, and a piecewise-constant P case | `∇·P` source and bound interface charge; **no double counting** (spec §04) | Run both formulations the code offers (volume divergence vs interface charge). They must agree |
| M5 | Mixed boundaries: Neumann (insulating/symmetry) outer edges plus Dirichlet terminals | Boundary-condition implementation | The accuracy of boundary conditions often controls overall accuracy [J. Fluids Eng. *Editorial Policy Statement on the Control of Numerical Accuracy*, item 7, posted with Celik et al. 2008 at https://qa12.asme.org/wwwasmeorg/media/ResourceFiles/Shop/Journals/JFENumAccuracy.pdf] |

Run at least 4 systematically refined meshes, with refinement ratio r = 2 for the code-verification series. Compute the L2 and L∞ error norms of φ and of E on each.

### 3.3 Analytic benchmarks and invariants (method of exact solutions plus physics invariants)

| Gate | Check | Method | Tolerance | Alias | Status |
|---|---|---|---|---|---|
| V-E01-1 | MMS order (M1–M5) | §3.1 on ≥4 meshes | \|p_obs − p_formal\| ≤ 0.2 on the two finest meshes, for φ and E norms **(P)**. Errors decrease monotonically | — | *planned* |
| V-E01-2 | Parallel plate, 1D-exact (insulated side walls) | Linear φ must be reproduced exactly (patch test) | **As asserted:** φ vs linear profile atol 1e-12 V; E_x atol 1e-5 V/m; E_y rtol 2%; C′ = Q_top/ΔV rel 2%; Q_top + Q_bottom abs 1e-23 C/m; zero ΔV → Q_top abs 1e-23 C/m. Earlier proposal (C′ to 10× solver tolerance): RN-1 | `parallel_plate_capacitor_within_2pct` | **PASS**: `test_parallel_plates.py::test_parallel_plate_capacitor_within_2pct` (refinements 1, 2, 4; three bias pairs). RN-1 |
| V-E01-3 | Parallel plate with fringing (open sides) | Refine; compare C′ = ε₀ε_r·W/d | Within 2% after refinement **(spec)**. Report the residual trend | — (spec 2% criterion; not yet a test) | *planned*. The plate solver has insulated side walls only, so there is no fringing case |
| V-E01-4 | Two-layer dielectric stack | Series C: C′ = ε₀W / (t₁/ε_r1 + t₂/ε_r2), standard result | **As asserted:** D_y = ε·E_y in every cell within rtol 2% of the series value (non-uniform x and y spacing); terminal charges rel 2%. Earlier proposal (10× solver tolerance): RN-2 | `dielectric_interface_normal_D_continuity` | **PASS**: `test_parallel_plates.py::test_dielectric_interface_normal_D_continuity`. RN-2 |
| V-E01-5 | Normal-D continuity at interfaces without free charge | Integrate the jump of D_n along each interface | Planar 1D case: as V-E01-4 (rtol 2%). 2D interfaces: decreases under refinement, ≤ 1% of mean \|D_n\| on the finest mesh **(P)**; "bounded residual" **(spec)** | same alias | **PARTIAL**: the planar case passes in the V-E01-4 test; 2D interface jump *planned*. RN-2 |
| V-E01-6 | FE/dielectric stack, both electrodes grounded, uniform P in the FE layer | Derived 1D result: E_f = −P·t_d / (ε₀(ε_f·t_d + ε_d·t_f)). A double-counted P gives ~2× this field | 10× solver tolerance **(P)** | new (no double counting) | **PASS**: depolarization field matches the closed form to 1e-9 in `test_polarization.py::test_mfim_stack_matches_closed_form`; the double-count negative control is `test_bound_charge_is_counted_once` |
| V-E01-7 | Zero P, mirror-symmetric geometry and bias | Mirrored solution. Zero polarization-induced shift | **As asserted (P = 0, V1, uniform ε):** solution with trim_n at 1 V equals the y-flipped solution with trim_p at 1 V, atol 1e-12 V; mirrored self-charge rel 1e-10; terminal nodes hold applied voltages exactly; sign Q(trim_n) > 0, Q(trim_p) < 0. Polarization part: 10× solver tolerance **(P)** | `zero_polarization_symmetry_no_invented_shift` | **PASS (fixture, uniform ε)**: P = 0 mirror part passes in `test_cfet_fields.py::test_v1_zero_differential_voltage_and_mirrored_trim` (subdivisions 1–3); polarization part **PASS** in `test_polarization.py` (V1 mirror for P_x and P_y at subdivisions 1, 2, 4; tol 1e-12). RN-4 |
| V-E01-8 | Superposition (F1 model is linear in V and P) | φ(V₁+V₂, P₁+P₂) = φ(V₁,P₁) + φ(V₂,P₂) | 10× solver tolerance **(P)** | new | **PASS**: `test_polarization.py::test_applied_voltage_superposes_with_polarization` (phi and charges, 1e-9) |
| V-E01-9 | Gauge invariance | Add a constant to every Dirichlet voltage (Neumann outer boundary) → φ shifts by that constant, E and charges unchanged | **As asserted (equal-voltage case):** all terminals at 0.5 V → φ ≡ 0.5 V, E ≡ 0, every Q = 0, exact equality. General shift with nonzero differential: 10× solver tolerance **(P)** | new | **PARTIAL**: equal-voltage case passes in `test_cfet_fields.py`; general shift *planned* |
| V-E01-10 | Capacitance-matrix reciprocity | C_ij = C_ji, standard electrostatics | ≤ 0.5% for flux-based extraction, shrinking with refinement **(P)** | new | *planned*. RN-5 |
| V-E01-11 | Charge balance (Gauss) | Σ terminal charges + enclosed bound/fixed charge ≈ 0 for a closed terminal set | **As asserted:** \|Q_top + Q_bottom\| ≤ 1e-23 C/m (plate and non-uniform-ε cases); \|ΣQ\| < 1e-10 · max\|Q\| (V1). Adopted in place of the earlier 0.5% proposal (RN-3). With polarization: same relative bound unless justified **(P)** | new | **PASS** (P = 0): `test_parallel_plates.py`, `test_cfet_fields.py`. RN-3 |
| V-E01-12 | Linear-solver convergence | Normalized residual reduction | ≥ 3 orders (preferably 4) [Celik et al. 2008]. Iterative error ≤ 1% of the discretization error [Roy 2005] | new | **N/A** today: direct sparse LU (`splu`) in `poisson.py`. Residual logging *planned* (RN-6) |

E01 physics gates run under the `physics` marker. Geometry-tag checks live in `tests/unit/` (no marker), and the preview-command check is `integration`. Mesh-series versions will also carry `slow`. Artifacts: `mms_convergence.csv` (h, norms, p_obs), `benchmarks.json`, error-vs-h log–log figure, solver log.

---

## 4. Solution verification: Grid Convergence Index (GCI)

This is the procedure of [Celik et al. 2008, *Procedure for Estimation and Reporting of Uncertainty Due to Discretization in CFD Applications*, J. Fluids Eng. 130(7), DOI 10.1115/1.2960953], which builds on [Roache 1994, *Perspective: A Method for Uniform Reporting of Grid Refinement Studies*, DOI 10.1115/1.2910291]. Apply it to every **headline quantity**: channel-potential leverage, terminal capacitance per unit length, each entry of K, and K's singular values.

1. Representative cell size in 2D: `h = [ (1/N) Σ ΔA_i ]^{1/2}`.
2. Three meshes, h₁ < h₂ < h₃, refined systematically. Use r = h_coarse/h_fine > 1.3; this value comes from experience, not derivation [Celik et al. 2008].
3. Apparent order (fixed-point iteration):
   ```
   ε₂₁ = φ₂ − φ₁,  ε₃₂ = φ₃ − φ₂,  s = sign(ε₃₂/ε₂₁)
   p = | ln|ε₃₂/ε₂₁| + q(p) | / ln(r₂₁),     q(p) = ln( (r₂₁^p − s) / (r₃₂^p − s) )
   ```
   ε₃₂/ε₂₁ < 0 means oscillatory convergence. Report it.
4. Extrapolated value: `φ_ext²¹ = (r₂₁^p φ₁ − φ₂) / (r₂₁^p − 1)`.
5. Report the following, together with p:
   - approximate relative error `e_a²¹ = |(φ₁ − φ₂)/φ₁|`
   - extrapolated relative error `e_ext²¹ = |(φ_ext²¹ − φ₁)/φ_ext²¹|`
   - **GCI** `GCI_fine²¹ = 1.25 · e_a²¹ / (r₂₁^p − 1)`

The 1.25 safety factor applies to three or more grids. A factor of 3 is quoted for two-grid studies [secondary, citing Roache: *Evaluating Uncertainties in CFD Simulations of Patient-Specific Aorta Models using Grid Convergence Index Method*, arXiv:2309.05509, https://arxiv.org/pdf/2309.05509]. Iterative convergence must be shown first [Celik et al. 2008].

| Gate | Check | Tolerance | Alias | Status |
|---|---|---|---|---|
| V-E01-13 | GCI_fine of each headline quantity | ≤ 2% **(spec: "coupling changes less than 2% over two refinements")** | `coupling_converged_within_2pct_over_two_refinements` | **PASS (fixture only)**: `test_K_mesh_refinement_and_two_refinement_gate`. Synthetic V1, K_psi; max entry change < 2% of max\|K\| for 4→8 and 8→16; K_nn GCI_fine 0.3% (p ≈ 1.66). Subdivisions 2/4/8 is monotone but pre-asymptotic (p < 0). Real-device geometry pending |
| V-E01-14 | Near-zero quantities (e.g. cross terms K_np, K_pn), where relative error is meaningless | Report **absolute** GCI in V·m²/C (spec: "report absolute error near zero"). Threshold for "near zero": \|φ\| < 1% of max \|K_ij\| **(P)** | same alias | **PARTIAL**: K_np change normalized by max\|K\| is gated (< 2%); absolute GCI of K_np not yet reported |
| V-E01-15 | Apparent order plausibility | **Flag, don't fail**, if p differs from formal order by > 50% **(P)**. Celik et al. note that disagreement is "not necessarily" a sign of a bad calculation | new | *planned* |
| V-E01-16 | GCI implementation correctness | Reproduce the published worked example (reattachment length, Table 1 of Celik et al. 2008: p ≈ 1.53, φ_ext ≈ 6.1685, e_a ≈ 1.5%, e_ext ≈ 1.7%, GCI ≈ 2.2%), to the rounding shown | new, `regression` | *planned* |

If convergence is noisy, use the least-squares GCI variant that Celik et al. 2008 cite [their refs 15–16]. Also report each solution with GCI error bars, as Celik et al. recommend for profiles.

**Solution verification of the other numerics** (same idea, other knobs):

| Gate | Knob | Check | Tolerance | Status |
|---|---|---|---|---|
| V-E02-9 | FE time step (only if the Landau–Khalatnikov backend is used) | Halve dt; final P changes | ≤ 0.5% of P_r **(P)** | *planned* |
| V-E05-5 / V-E06-7 | ngspice transient: max time step and `reltol` | Halve tmax and tighten reltol 10×; delay and offset change | delay ≤ 1% **(P)**; offset ≤ bisection resolution **(P)** | *planned* |
| V-E06-8 | Offset-search resolution | Bisection bracket width is the offset quantization. Report it in every table | Resolution ≤ 1/10 of the smallest offset difference claimed **(P)** | *planned* |
| V-E03-5 | K finite-difference step | Central differences at ΔP = h and h/2 | Agree within 1% **(P)** | **PASS (S0, fixture)**: linear solve, probe P 1e-3 vs 0.3 C/m² agree to 1e-9 (`test_K_is_independent_of_probe_magnitude`) |

---

## 5. Acceptance-gate catalogue, E01–E10

Columns: **Check · Method · Tolerance · Artifacts · Tier/marker · Status** (legend in §2.1). The first E01 gates are listed in §3–§4.

### E01: Geometry and electrostatics (owner A)
Gates V-E01-1 … 16 above. Also:

| Gate | Check | Method | Tolerance | Artifacts | Marker | Status |
|---|---|---|---|---|---|---|
| V-E01-17 | Region tags and terminal tags match the device config | Geometry test against `configs/devices/*.yaml` | Terminal sets exact, no node shared between conductors; region areas equal analytic rectangle areas (`pytest.approx`, default rel 1e-6) | `geometry.json` (planned) | unit | **PASS**: `tests/unit/test_device_mesh.py::test_region_areas_and_terminal_tags`, `::test_tier_order_swaps_trim_placement` |
| V-E01-18 | Outer-boundary independence (A-004) | Move outer boundary outward 2×; headline quantities change | ≤ 1% **(P)** | `boundary_study.csv` | physics, slow | *planned* |
| V-E01-19 | Discrete exact solution with non-uniform ε | Hand-derived node balances on a 2×2-cell grid with one high-ε corner, so flux runs horizontally as well as vertically | **As asserted:** φ atol 1e-12 V; ΣQ abs 1e-23 C/m | test log | physics | **PASS**: `test_parallel_plates.py::test_lateral_flux_balances_with_nonuniform_permittivity` |
| V-E01-20 | Degenerate grid: one cell row, no interior nodes | Parallel-conductance charge, computed by hand | **As asserted:** rel 1e-12 | test log | physics | **PASS**: `test_parallel_plates.py::test_single_row_has_two_fixed_plates_and_no_interior_nodes` |
| V-E01-21 | Invalid inputs are rejected, never solved | Bad grid edges (too few, not increasing, non-finite), non-positive or NaN ε, shape mismatch, non-finite bias, overlapping/out-of-range/empty terminal node sets, missing or forbidden wall, unsupported variant, bad dimensions | `ValueError` with matching message | test log | physics, unit | **PASS**: `test_parallel_plates.py::test_rejects_*`, `test_cfet_fields.py::test_invalid_terminal_assignments_fail`, `test_device_mesh.py::test_rejects_missing_or_unsupported_geometry_inputs`, `::test_invalid_dimensions_fail` |
| V-E01-22 | E01 preview is honestly labelled | Run `scripts/e01_fixture.py` for B0, B1, V1 | JSON has `is_fixture: true`, `classification: assumed`. V1: `field_status: ok`, F1 label, potential span ≈ 1 V. B0/B1: `not_run` with `field: null` | stdout JSON (no manifest) | integration | **PASS**: `tests/integration/test_e01_fixture.py` |

### E02: Ferroelectric model (owner B)

| Gate | Check | Method | Tolerance | Alias / marker | Status |
|---|---|---|---|---|---|
| V-E02-1 | Zero or read field leaves the state unchanged (ideal no-drift) | Apply E=0 and read-bias field for long times | domain states bitwise identical | `fe_zero_field_state_unchanged` · physics | **PASS (fixture)**: both relay modes, with and without imprint, widths 1 ns to 1e6 s; `tests/physics/test_ferroelectric.py`; `vtrim run E02`: `check.zero_field_invariance`, `check.nls_zero_field_invariance` (`test_e02.py::test_all_property_checks_pass_on_fixture_and_none_vacuous`) |
| V-E02-2 | Bounded polarization and saturation | Pulse sweep to large \|E\| | \|P\| ≤ Σw_i·P_s exactly; saturates monotonically | `fe_pulse_sweep_bounded_history_saturation` · physics | **PASS (fixture)**: amplitude × width grid, exact ±P̄_s saturation; `tests/physics/test_ferroelectric.py`; `vtrim run E02`: `check.bounded`, `major.saturated` (same test; `test_unsaturated_loop_reports_no_saturation_instead_of_a_default`) |
| V-E02-3 | History dependence | Two histories ending at the same field differ in P | must differ (non-trivial) | same | **PASS (fixture)**: three histories, three distinct P; `tests/physics/test_ferroelectric.py`; `vtrim run E02` `check.history_dependent`: histories with the same last extremum and endpoint but different earlier interior extremum must end at different P, both partial (`test_e02.py::test_all_property_checks_pass_on_fixture_and_none_vacuous`; negative: `test_history_ignoring_model_fails_history_check`, `test_degenerate_populations_are_vacuous_not_pass`; PASS only when nontrivial, else vacuous) |
| V-E02-4 | Serialization | Save, reload, apply the next pulse | identical next state, bitwise | `fe_serialization_identical_next_pulse` · unit | **PASS (fixture)**: JSON round trip, both modes; sha256 tamper and unknown keys rejected; `tests/physics/test_ferroelectric.py`; `vtrim run E02`: `check.serialization_round_trip`, in-memory strict JSON, both modes (same test) |
| V-E02-5 | **Wiping-out (return-point memory)** | A minor-loop excursion returning to a prior reversal extremum restores the state | domain states identical | new · physics | **PASS (fixture)**: `static_relay`, minor loop nested in the major loop; `tests/physics/test_ferroelectric.py`; `vtrim run E02` `check.wiping_out`: interior non-saturating reversals (m, -b, u2, d2, u2, m), return to u2 and to m restore the state; vacuous if any reversal saturates or the excursion changes nothing (`test_e02.py::test_all_property_checks_pass_on_fixture_and_none_vacuous`, `test_saturating_reversals_make_memory_checks_vacuous`) |
| V-E02-6 | **Congruency** of minor loops between the same input extrema | Compare loop shapes after different histories | equal to 1e-12 relative **(P)** | new · physics | **PARTIAL**: `vtrim run E02` `check.congruency` runs on interior d, u after three histories that differ in at least 5% of relays at d, deviation <= 1e-12 relative (`test_e02.py::test_all_property_checks_pass_on_fixture_and_none_vacuous`); a run-target fixture check only, with no non-saturating congruency test in `tests/physics` yet; classical static relay only |
| V-E02-7 | Monotonicity | Larger same-polarity pulse from the same start never gives less switching | exact | new · unit | **PASS (fixture)**: non-decreasing in amplitude and in width (`nls_deterministic`); `tests/physics/test_ferroelectric.py`; `vtrim run E02`: `check.monotone_amplitude`; `check.<set>.switched_fraction_monotone_in_width` (`test_e02.py::test_switched_fraction_monotone_in_width`) |
| V-E02-8 | Finite switching time | A pulse shorter than the duration criterion does not switch | exact, per model definition | new · unit | **PASS (fixture)**: t_p < τ∞(ln 2)^(1/n) at 1e12 V/m; longer pulses switch at lower amplitude; `tests/physics/test_ferroelectric.py`; `vtrim run E02`: `check.finite_switching_time_relay` (set A), `check.<set>.finite_switching_time_law`, `check.alessandri2018_merz.relay_matches_law` (`test_e02.py::test_set_a_is_graded_and_set_b_is_a_labelled_step`, `test_sets_are_never_mixed`) |
| V-E02-10 | Odd symmetry (symmetric hysteron distribution only) | P(−history) = −P(history) | exact | new · unit | **PARTIAL**: major loop exact with E_b = 0 and shifted by exactly −E_b with imprint; general histories *planned*; `tests/physics/test_ferroelectric.py` |
| V-E02-11 | Retention/imprint scenario requires explicit elapsed time and parameters | Call without them | raises an error; no default lifetime | new · unit | **PASS (fixture)**: `test_e09.py::test_retention_requires_explicit_time_and_loss` (missing arguments raise `TypeError`, invalid values `ValueError`), `test_retention_loses_requested_fraction_and_ignores_time` (elapsed time is a label), `test_scenario_input_validation`, `test_run_without_scenario_raises` |
| V-E02-12 | Parameter provenance | Every hysteron-distribution parameter is in the registry with its source, or is a labelled assumed scenario | exact (`UnresolvedParameterError` otherwise) | unit | **PARTIAL**: generic refusal of unresolved/assumed parameters passes (`test_core.py`, `test_configs.py`); FE-specific: `PopulationSpec` refuses `unresolved` and carries `classification`/`is_fixture`; registry linkage *planned* |

Rationale for V-E02-5/6: wiping-out and congruency together characterize the classical Preisach model [Mayergoyz 1986, *Mathematical Models of Hysteresis*, Phys. Rev. Lett. 56, 1518, DOI 10.1103/PhysRevLett.56.1518]. A correct classical implementation must pass both. If workstream B adds time-dependent, imprint or depolarization effects, these tests are *expected* to fail for that model variant. They must then be re-scoped by ADR, not deleted. Artifacts: major/minor loop CSVs, pulse-train trace, parameter source table.

### E03: Threshold and coupling, K matrix (owners A + C)

| Gate | Check | Method | Tolerance | Marker | Status |
|---|---|---|---|---|---|
| V-E03-1 | Units and shape | K in V·m²/C, rows labelled (n, p), one column per trim electrode: 2×2 for V1, 2×1 for V2 (proposed ADR 0002; current draft contract says 2×2; RN-7). Signed Vth_p < 0 convention (A-012) | exact | unit | **PARTIAL**: `CouplingResult` K_psi (V·m²/C, rows (n, p), labelled columns, 2×2 / 2×1); not yet in `FieldResult` |
| V-E03-2 | Sign test | A documented fixture polarity gives the documented sign of ΔVth | exact | physics | **PARTIAL**: F1 sign of K_psi only (P along n̂_tc → diagonal > 0); ΔVth sign needs α_g mapping at F2 |
| V-E03-3 | Linear range (A-010) | Fit residual over the claimed ΔP range | ≤ 5% of max shift **(P)**, else switch to nonlinear interpolation (spec §06) | physics | *planned* |
| V-E03-4 | Conditioning report | Singular values, rank, condition number, with GCI and parameter uncertainty | reported, never thresholded silently | physics | **PARTIAL**: singular values, rank (round-off floor), κ; GCI/parameter uncertainty not yet in the rank threshold |
| V-E03-5 | FD step convergence | §4 | ≤ 1% **(P)** | physics | *planned* |
| V-E03-6 | V2 controllability | One shared control input means the reachable (ΔVth_n, ΔVth_p) set is one-dimensional | exact by construction | unit | **PASS (proxy)**: shared state on both V1 films gives 2×1, rank 1, σ₂ = 0 (`test_shared_control_is_rank_one`); no V2 geometry yet |
| V-E03-7 | Screening sensitivity (A-003) | Sweep the screening model choice; report the spread of K | reported | physics, slow | *planned* |

Artifacts: `K.json` (matrix, uncertainty, σ_i, cond), sensitivity CSV, GCI table.

### E04: Transistor characterization (owner C)

| Gate | Check | Method | Tolerance | Marker | Status |
|---|---|---|---|---|---|
| V-E04-1 | Injection round-trip | Inject ΔVTO = δ into the surrogate; extract ΔVth with the constant-current criterion (A-024) | \|ΔVth − δ\| ≤ 1% of δ **(P)** | integration, needs_ngspice | partial: **PASS (F1 predictive-PDK card, relative only)** on ASAP7 via `DELVTRAND`, both polarities, ±25/±50/±100 mV: slope 1.0000, residual < 3e-6 mV (`tests/unit/test_circuit_trim_asap7.py::test_real_delvtrand_round_trip_both_polarities`, [ASAP7_TRIM_INJECTION.md](software/ASAP7_TRIM_INJECTION.md)); level-1 path *planned* |
| V-E04-2 | Basic sanity | I_d(V_ds=0) = 0; I_d monotonic in V_gs above threshold; n/p polarity signs | ngspice abstol | integration, needs_ngspice | *planned* |
| V-E04-3 | Fidelity label | I–V claims require F2 | Manifest `model_fidelity` ≥ F2, or the claim is withdrawn | unit | *planned* |
| V-E04-4 | Fit error (when F2 exists) | Report fit RMS error and extraction criterion, V_ds and T | reported | integration | *planned* |

### E05: Inverter (owner C)

| Gate | Check | Method | Tolerance | Marker | Status |
|---|---|---|---|---|---|
| V-E05-1 | **VTC point symmetry** for complementary (mirrored) n/p parameters | Derived property: V_out(V_DD − V_in) = V_DD − V_out(V_in). Switching threshold V_M = V_DD/2 | \|V_M − V_DD/2\| ≤ 0.1% V_DD **(P)** | needs_ngspice | *planned* |
| V-E05-2 | Monotonic VTC, rails reached | Sweep V_in | strictly decreasing beyond solver noise; output within 1% V_DD of the rails **(P)** | needs_ngspice | **PARTIAL (F1 predictive-PDK card, relative only)**: the guard (monotone, Vout within 10 mV of [0, VDD]) holds for the 15 E05 cases in each of TT, FF and SS (`asap7_corners_smoke.json`); the n-only -50 mV case, once a non-physical DC root, is fixed by the Vout seed and flagged otherwise (A-067; `test_circuit_trim_asap7.py::test_real_e05_minus_50mV_n_only_regression`, `test_nonphysical_dc_solution_is_flagged_not_returned`); the 1% VDD rail criterion is not tested |
| V-E05-3 | Direction test | Raising Vth_n raises V_M; raising \|Vth_p\| lowers V_M | sign exact | needs_ngspice | **PASS (F1 predictive-PDK card, relative only)** on ASAP7 TT: `test_circuit_trim_asap7.py::test_real_e05_direction_and_delay_smoke`; same sign and a both-device slope of 1.000 in FF and SS (development runs, [`asap7_corners_smoke.json`](software/asap7_corners_smoke.json)) |
| V-E05-4 | B0 vs B1 penalty reported with identical supply, load and input | Matched-config check (shared fields hash-equal) | exact | integration | *planned* |
| V-E05-5 | Transient solution verification | §4 | ≤ 1% **(P)** | needs_ngspice, slow | *planned* |

### E06: Sense amplifier and offset search (owner C)

| Gate | Check | Method | Tolerance | Marker | Status |
|---|---|---|---|---|---|
| V-E06-1 | **Latch regeneration** | Small initial imbalance: the differential output grows as exp(t/τ_reg) in the regeneration phase [Razavi 2015, *The StrongARM Latch*, IEEE SSC Mag. 7(2):12–17, DOI 10.1109/MSSC.2015.2418155] | Linear fit of ln\|ΔV\| vs t: R² ≥ 0.99 in the window **(P)**; decision sign = sign of imbalance | needs_ngspice | *planned* |
| V-E06-2 | Zero-mismatch offset | Ideal symmetric SA | \|V_os\| ≤ bisection resolution **(P)** | needs_ngspice | *planned* |
| V-E06-3 | **Known-offset injection** | Add a DC source V_inj in series with one input; the measured offset must equal −V_inj | within ± resolution **(P)** | needs_ngspice | *planned* |
| V-E06-4 | Mirror antisymmetry | Swap left/right mismatch: V_os(m′) = −V_os(m) | \|sum\| ≤ 2 × resolution **(P)** | needs_ngspice | *planned* |
| V-E06-5 | Reset / history independence | Bisection in ascending, descending and random trial order gives the same boundary | within resolution | needs_ngspice | *planned* |
| V-E06-6 | Status integrity | No-bracket, timeout and ambiguous runs are reported as `SimStatus`, never as 0 V (spec §07) | exact | integration | *planned* |
| V-E06-7, -8 | Transient tolerance and resolution | §4 | §4 | slow | *planned* |
| V-E06-9 | Noise mode (if transient noise is enabled) | Fit the 50% decision point (probit) from repeated trials, as in Razavi's noisy-comparator procedure [Razavi 2015]; seed recorded | report CI of the 50% point | slow | *planned* |

### E07: Calibration controller, tested against the oracle (owner D)

| Gate | Check | Method | Tolerance | Marker | Status |
|---|---|---|---|---|---|
| V-E07-1 | No hidden mismatch, static check | Existing import rule ([`test_import_rules.py`](../tests/unit/test_import_rules.py)) | exact | unit | **PASS**: `test_import_rules.py::test_calibration_has_no_hidden_mismatch_access` |
| V-E07-2 | **Information-flow canary** | Change the latent mismatch while holding `MeasurementHistory` fixed → the controller's action is unchanged | exact | unit | **PASS** (F0 fixture plant): `tests/unit/test_e07.py::test_information_flow_canary_same_history_same_action` |
| V-E07-3 | Budget compliance | Property-based tests: no pulse exceeds the max voltage or duration; count and total exposure are within `PulseBudget` | exact | unit | **PASS** (F0 fixture plant): `tests/unit/test_e07.py::test_budget_compliance_and_determinism` |
| V-E07-4 | Every run ends with a stop reason | {success, pulse_limit, saturation, no_improvement, sim_failure} | exact | unit | *planned* |
| V-E07-5 | Noise-free linear-plant fixture (`is_fixture: true`) | Known K, no noise, target inside the trim range | 100% converge within budget **(P)** | integration | *planned* |
| V-E07-6 | Saturation honesty | Target outside the trim range | stop reason `saturation`, never `success` (with an unknown sign, only after both polarities stalled, V-E07-11) | integration | **PASS** (F0 fixture plant): `tests/unit/test_e07.py::test_out_of_range_target_is_saturation_or_limit_never_success` |
| V-E07-11 | **Bidirectional probe** (sign prior `None`) | A positive ramp that stalls (n_stall quiet pulses at the cap) is followed by a negative ramp from `v_start_V`; SATURATION only if both polarities stall. Sign prior given or first polarity working: unchanged. Observations only | all-+1 and all-−1 railed plants converge; both-polarity stall is SATURATION; positive-only stall probes negative; no pulse above the cap | unit | **PASS** (F0 fixture plant): `tests/unit/test_e07.py::test_rail_saturated_plant_converges_with_unknown_sign`, `test_rail_saturated_unreachable_in_both_directions_is_saturation`, `test_probe_goes_negative_after_positive_stall_and_never_exceeds_cap`, `test_both_polarities_stalled_reports_saturation_from_history`, `test_noisy_rail_saturated_plant_converges_in_most_seeds` (>= 45/50 seeds at read sigma 0.005 R). **Known limitation:** on noisy rail-saturated plants a small residual false-sign failure rate remains: about 1 to 1.5% SATURATION on the all-+1 rail (reviewer: 5 to 6 per 400; my re-run 4/400) and 0 to 0.5% on all-−1 (re-run 1/400), against about 99% SATURATION on all-+1 before the change. Cause: about 26 quiet pulses at the 4.24 sigma threshold (3 hypot(u,u)) give a per-run false-learn chance of a few percent. Requires `uncertainty_V` to be supplied |
| V-E07-7 | **Oracle dominance** | The UB/oracle uses the hidden mismatch (explicitly labelled). Per sample, residual_controller ≥ residual_oracle − resolution | exact up to resolution; a violation is a bug in the oracle or the measurement | integration | *planned* |
| V-E07-8 | Read verification | Verify step has no active pulse; trim-terminal read boundary is set per A-030 | exact | integration | *planned* |
| V-E07-9 | Determinism | Same seed stream → identical pulse history | bitwise | regression | **PASS** (F0 fixture plant): `tests/unit/test_e07.py::test_budget_compliance_and_determinism` |
| V-E07-10 | Off-point residual | UB corrects Vth at the calibration point only. Re-measure UB and V1 at other V_CM/T to expose non-Vth mismatch | reported | slow | *planned* |

### E08: Paired Monte Carlo (owner E)
Statistical method in §9. Gates:

| Gate | Check | Tolerance | Marker | Status |
|---|---|---|---|---|
| V-E08-1 | Pairing integrity: all configs consume identical latent-variation draws per sample index | exact (hash of the per-sample variation vector equal across configs) | unit | partial (E08 V1/V2 inherit the small-signal K-map error, about 13% at +1 uC/cm2 single-sided per #52; M1 planned in #56; it rescales reach and tolerance): `tests/unit/test_e08.py` checks the shared draw (hash recorded per sample); registry-keyed streams (9.2) not yet used |
| V-E08-2 | Seed registry reproducibility: same root entropy + commit + lockfile → identical draws; adding samples never changes earlier ones | bitwise | regression | *planned* |
| V-E08-3 | Failure accounting complete: Σ status counts = n_requested for every config | exact | unit | covered by `tests/unit/test_e08.py` (aggregate counts, per variant) |
| V-E08-4 | CI code coverage on known-truth synthetic data (§9.7) | empirical coverage ∈ [0.93, 0.97] for nominal 0.95 **(P)** | stats, slow | *planned* |
| V-E08-5 | No fixture leakage: final manifests have `is_fixture: false` | exact | unit | *planned*. The field `RunManifest.is_fixture` exists; round-trip tested in `test_core.py` |
| V-E08-6 | Reporting table complete (§9.8): no blank cells. Undefined quantities are written "n/a (reason)" | exact | unit | *planned* |

### E09: Reliability sensitivity (owner B)

| Gate | Check | Tolerance | Marker | Status |
|---|---|---|---|---|
| V-E09-1 | Each scenario states elapsed time, temperature and parameter sources; no lifetime extrapolation | exact | unit | **PARTIAL (fixture)**: scenario inputs are required with no defaults and recorded in the job data with `classification: assumed` (`test_scenario_input_validation`, `test_unapplied_scenarios_are_none_not_zero`); temperature scenarios not implemented |
| V-E09-2 | Direction sanity: more modelled depolarization drift never *reduces* post-drift residual offset in the fixture | sign exact | physics | **PASS (fixture) with caveat**: per sample on the noise-free column only when the pre residual and the loss-induced shift have the same sign (`test_e09.py::test_true_offset_non_decreasing_in_loss_when_sign_aligned`); in general a loss can cancel an opposite-sign residual, so "never reduces" is not a per-sample guarantee. Aggregate median of measured reads over 12 fixed seeds, loss 0, 0.3, 0.6: `test_more_retention_loss_does_not_reduce_median_offset` |
| V-E09-3 | Re-uses E08 paired samples (same indices) | exact | unit | **PASS (fixture)**: `test_e09.py::test_pre_state_is_e08_v1_state` (pre offset, converged flag and draw hash equal E08's V1 for the same sample seeds) |
| V-E09-4 | Read disturb is quasi-static: flips exactly the relays whose threshold the read bias reaches, repeated reads idempotent; the time-dependent part is `None` with status `unavailable` unless the A-062 kinetics inputs are given (V-E09-6 to 9), never 0 | exact | unit | **PASS (fixture)**: `test_e09.py::test_read_disturb_quasi_static_threshold`, `test_unapplied_scenarios_are_none_not_zero`, `test_aggregate_all_crashed_is_none` |
| V-E09-5 | Failure accounting: crashed jobs and nonconverged runs stay in every denominator; recovery fraction is `None` when no sample is degraded | exact | unit | **PASS (fixture)**: `test_e09.py::test_aggregate_counts_and_failures_stay_in_denominators`, `test_aggregate_all_crashed_is_none`; zero-loss no-op on the true view: `test_zero_loss_is_noop_on_true_state_and_noise_only_on_measured` |
| V-E09-6 | Kinetics laws match their closed forms: set A tau at a chosen E, KAI fraction 1 - 1/e at t = tau; set B t(E) equals the inferred form (18.1 ns at 2.5 V on 10 nm, about 9% below the paper's quoted 20 ns; order-of-magnitude consistency only) | rel 1e-12 / 1% (form), 10% (vs quoted) | unit | **PASS (fixture)**: `test_e09_kinetics.py::test_set_a_tau_and_kai_fraction`, `test_set_b_time_and_quoted_value` |
| V-E09-7 | Disturb is monotone in time and field; zero reads give no flips; the two sets are never mixed (`both` equals the two single-set runs) | exact | unit | **PASS (fixture)**: `test_monotone_in_time_and_field`, `test_zero_reads_no_flips_both_sets`, `test_more_reads_never_fewer_flips`, `test_sets_are_not_mixed` |
| V-E09-8 | Extrapolation flag fires outside each set's fitted field/time range; missing kinetics inputs raise; absent inputs leave the time-dependent part `unavailable` | exact | unit | **PASS (fixture)**: `test_extrapolation_flags`, `test_missing_or_bad_inputs_raise`, `test_absent_kinetics_stays_unavailable` |
| V-E09-9 | Per-set aggregate keys and sweep declaration (numeric keys sweepable, `kinetics_set` categorical via `--set`) | exact | unit | **PASS (fixture)**: `test_aggregate_per_set_keys`, `test_declared_sweepable_and_categorical`. Not validated against any measured read-disturb data (F0, assumed sets, stack mismatch) |
| V-E09-10 | A re-trim that stops on `saturation` (CF-ISPP probed both polarities and both stalled, so the target is unreachable, e.g. drift beyond the trim range; since #67 the all-+1 state recovers and is no longer classified this way) is classified `controller_limited`, counted separately and excluded from the recovery fraction (None when all excluded), never reported as not recovered | exact | unit | **PASS (fixture)**: `test_saturation_retrim_is_controller_limited_not_unrecovered` (drift beyond reach) and `test_all_plus_one_retrim_now_recovers` (the one-polarity limitation, fixed by #67) |

### E10: Baseline comparison (owner E)

| Gate | Check | Tolerance | Marker | Status |
|---|---|---|---|---|
| V-E10-1 | Matched comparison: identical sample indices, V_DD, load, V_CM, timing across B0/B1/B2/V1/V2/UB (spec §03) | hash-equal shared fields | unit | partial (**PASS (fixture)** for sample index and latent draw: `test_e10.py::test_paired_with_e08_same_seed`; V_DD, load, V_CM, timing not applicable, no circuit path) |
| V-E10-2 | UB residual at calibration point ≤ resolution, and ≤ every physical config per sample | exact up to resolution | integration | *planned* |
| V-E10-3 | Every offset improvement is reported next to its delay, energy, leakage and programming-energy deltas | exact (table check) | unit | partial: delay, energy and leakage are computed from the A-066 ASAP7 inverter table when `inv_load_F` is supplied (F1 predictive-PDK card, relative only, capmod caveat; smoke numbers in ROADMAP/PR), `None` with a stated reason otherwise; programming energy and area proxy stay `None`; programming time is reported; `test_e10.py::test_unavailable_overheads_are_none_with_reason` |
| V-E10-4 | Fidelity of each row is the **lowest** fidelity of any stage in its pipeline (A-038; weakest-link rule) | exact | unit | *planned* |
| V-E10-5 | The iso-offset area factor (`iso_offset_area_factor_assumed_inputs`) is not evidence until A_VT is sourced and V1's residual comes from a measured stopping criterion; until then it is reported only with its assumption-only expectation, suppressed below n = 30, and labelled "do not quote" | exact (label and suppression check) | unit | **PASS (fixture)** for labelling: `test_e10.py::test_iso_area_caveat_label_present`, `test_aggregate_suppresses_factor_below_30_pairs` |

---

## 6. Regression tier

- **Golden manifests**: selected reference manifests (small, committed, per spec §10). They are compared on every nightly run: metrics within the documented tolerance; artifact hashes equal for deterministic artifacts.
- **Published worked examples** as fixtures: the Celik et al. GCI table (V-E01-16); Wilson and Clopper–Pearson values cross-checked against SciPy (§9.5).
- **Clean-checkout reproduction** (spec §15, release gate): `uv sync --locked`, then `vtrim reproduce --manifest …`. Bitwise on the same platform and lockfile. Across platforms, within a tolerance frozen by ADR (proposed 1e-6 relative for circuit metrics **(P)**).

---

## 7. FE, circuit and calibration checks in one view

The full list is in §5. This summary is for reviewers:
- **FE**: unchanged at zero field, bounded, history-dependent, serializable, wiping-out, congruency, monotonic, finite switching time, explicit retention.
- **Circuit**: transistor injection round-trip, inverter VTC point symmetry and direction, latch exponential regeneration, SA zero-mismatch, injected offset, mirror antisymmetry and order independence, timestep and tolerance refinement.
- **Calibration**: information-flow canary, budget, stop reasons, saturation honesty, oracle dominance, read-verify boundary, determinism.

---

## 8. Variation model: global vs local, with an explicit covariance spec

The spec requires covariance and a global-vs-local split, and forbids silently imposing independent Gaussians (spec §09).

**Structure.** For Monte Carlo sample *i* and transistor *j*:

```
θ_ij = θ_nom,j + g_i(role_j) + l_ij
g_i  ~ G   (global, shared by every transistor in sample i; n/p components correlated via Σ_G)
l_ij ~ L_j (local mismatch; independent across distinct device sites unless Σ_L says otherwise,
            e.g. a stacked n-over-p pair in the same footprint may share a component, ρ_stack)
```

**Local Vth magnitude (starting parameterization).** Pelgrom's area law: σ(ΔV_T) between two identical devices = A_VT/√(WL). The full model also has a distance term [Pelgrom, Duinmaijer & Welbers 1989, *Matching properties of MOS transistors*, IEEE JSSC 24(5):1433–1439, DOI 10.1109/JSSC.1989.572629]. Per device, for independent identical devices, σ(V_T) = A_VT/√(2WL) (derived). A_VT for CFET nanosheets is **unresolved** (A-036). Sweep it; do not import a planar-CMOS value as evidence. Background on mismatch in analog design and offset: [Kinget 2005, *Device mismatch and tradeoffs in the design of analog circuits*, IEEE JSSC 40(6):1212–1224, DOI 10.1109/JSSC.2005.848021]; [Drennan & McAndrew 2003, *Understanding MOSFET mismatch for analog design*, IEEE JSSC 38(3):450–456, DOI 10.1109/JSSC.2002.808305].

**Covariance spec (template; every value null until sourced).** Proposed home: `configs/variation/<id>.yaml`. Owner B holds `reliability/variability.py`; E validates.

```yaml
schema_version: 0.1.0
variation_id: mc_global_local_v0
independence_assumed: false          # true requires a written justification + ADR
parameters:                          # list order = covariance index order
  - id: vth_global_n                 # level: global → one draw per MC sample
    level: global
    unit: V
    distribution: {family: null, params: null}   # normal | student_t | lognormal | empirical | bounded_uniform
    classification: unresolved
    source: null
  - id: vth_global_p
    level: global
    unit: V
    distribution: {family: null, params: null}
    classification: unresolved
    source: null
  - id: vth_local
    level: local                     # one draw per transistor site
    applies_to: [all]
    unit: V
    sigma_model: {kind: pelgrom_area, A_VT_V_m: null}   # SI: 1 mV·µm = 1e-9 V·m
    distribution: {family: null, params: null}
    classification: unresolved
    source: null
  - id: beta_local                   # current-factor mismatch, relative
    level: local
    unit: '1'
    distribution: {family: null, params: null}
    classification: unresolved
    source: null
correlation:
  global: {matrix: null}             # Σ_G as a correlation matrix over the global entries
  local:  {rho_stack: null, rho_vth_beta: null}
sampling: {method: null}             # cholesky (Gaussian) | gaussian_copula (non-Gaussian marginals) | empirical_bootstrap
```

**Rules.**
1. All variation is generated in Python from the seed registry. It is written explicitly into each generated netlist (spec §07). Do not use simulator-internal random functions (e.g. ngspice `agauss`) for mismatch, because their seeding would be a second, harder-to-audit RNG.
2. Run every headline E08 result under the chosen distribution **and** one heavier-tailed alternative with the same covariance (A-035). Report whether the p95/p99 conclusions change.
3. Global variation mostly moves the operating point. Local variation drives offset. Report results with global variation on and off, so the two effects can be told apart.

---

## 9. Statistical methodology (E08, E10)

### 9.1 Estimands (proposal; freeze in the pre-registered plan)
For sample *i* and configuration *c*, let `O_ic` be the signed input-referred offset in volts, measured at the read condition after calibration (or untrimmed for B0/B1). The status of the measurement is recorded alongside it.

- **Primary (P)**: the paired difference `p95(|O_V1,post|) − p95(|O_B0|)` and the ratio `σ(O_V1,post)/σ(O_B0)`, on the same samples, unconditional (§9.6). B0 is the reference because it includes no gate-coverage penalty.
- **Secondary (exploratory, labelled as such)**: V1 pre vs post; V2 vs V1; B2 vs V1 (volatile vs retained); B1 vs B0 (geometry penalty); UB (bound); median |O|; p99 |O|; success rate; pulses used; delay, energy and leakage deltas.

Note that `p95(|A|) − p95(|B|)` is **not** the p95 of paired differences. Paired resampling (§9.5) handles this correctly.

### 9.2 Paired design with a SeedSequence registry
**Common random numbers.** Every configuration sees the same latent variation for sample *i*. For a paired difference, `Var(d̄) = (Var A + Var B − 2 Cov(A,B))/n`. Positive correlation induced by shared inputs reduces variance; negative correlation would increase it [Wikipedia, *Variance reduction*, https://en.wikipedia.org/wiki/Variance_reduction]; [Glasserman & Yao 1992, *Some Guidelines and Guarantees for Common Random Numbers*, Management Science 38(6):884–908, DOI 10.1287/mnsc.38.6.884]. With Var A = Var B, the paired variance is (1 − ρ) times the independent-sample variance (derived). Report the observed ρ.

**Registry.** NumPy's `SeedSequence` mixes each child's position in the spawn tree into the seed. This gives independent streams with very high probability; the pessimistic collision bound is ≈ n²·2⁻¹²⁸ for n streams [NumPy, *Parallel Random Number Generation*, https://numpy.org/doc/stable/reference/random/parallel.html]. NumPy recommends 128-bit root entropy (e.g. `secrets.randbits(128)`) over human-chosen seeds, and logging `SeedSequence.entropy` for reproducibility [same; NumPy `SeedSequence` API, https://numpy.org/doc/stable/reference/random/bit_generators/generated/numpy.random.SeedSequence.html].

```python
# Fixed, versioned spawn-key layout. Never reorder; append new kinds only.
from enum import IntEnum
from numpy.random import SeedSequence, default_rng

class Stream(IntEnum):
    LATENT_VARIATION = 0   # keyed by sample only  -> shared by all configs (CRN)
    FE_DOMAINS = 1         # keyed by sample (+ device site)
    MEAS_NOISE = 2         # keyed by sample AND config -> configs isolated
    CONTROLLER = 3         # keyed by sample AND config
    BOOTSTRAP = 4          # analysis only; never touches simulation

def rng_for(root_entropy: int, experiment: int, kind: Stream, sample: int,
            config: int | None = None):
    key = (experiment, int(kind), sample) + (() if config is None else (config,))
    return default_rng(SeedSequence(root_entropy, spawn_key=key))
```

`spawn_key` is documented as the position in the spawn tree and is "typically" set only by `spawn()` [NumPy SeedSequence API]. Owner E should either use this direct keyed form with a unit test showing it equals `spawn()`-derived children, or build the same tree with `spawn()`. Either way:
- Sample *i*'s draws do not depend on how many samples ran before it, so going from 100 to 1,000 samples keeps samples 1–100 unchanged (V-E08-2).
- Following simulation-study practice, seed once per repetition, store the RNG state at the start of each repetition, and use separate streams for parallel chunks [Morris, White & Crowther 2019, *Using simulation studies to evaluate statistical methods*, Stat. Med. 38(11):2074–2102, DOI 10.1002/sim.8086].
- The manifest records the root entropy, the spawn-key layout version, the bit-generator name and the NumPy version.

Two notes on `seed`:
- The current `E0x.yaml` files use `seed: 42`. That is fine for smoke and exploratory runs. For final runs, generate the 128-bit entropy once and commit it in the pre-registered plan *before* running (X1). This removes any possibility of seed shopping, which Morris et al. name as a way simulation results get distorted.
- `RunManifest.seed` is an integer. 128-bit integers are valid JSON, but some non-Python readers lose precision above 2⁵³. Consider also storing it as a decimal string; that is an interface change and needs owner approval.

### 9.3 Sample-size guidance
The spec's staging is 20 smoke → 100 exploratory → ≥1,000 final if runtime permits (spec §09). The table shows what each stage can support. All numbers are computed from the stated standard formulas at 95% confidence; none is a VTrim result.

| Quantity | Formula / method | n = 20 | n = 100 | n = 1,000 |
|---|---|---|---|---|
| σ of offset (if Gaussian) | exact χ² CI: s·√((n−1)/χ²) | 0.76–1.46 × s | 0.88–1.16 × s | 0.958–1.046 × s |
| σ of offset (general) | Var(s²) = (μ₄ − σ⁴(n−3)/(n−1))/n; heavier tails give wider intervals [Wikipedia, *Variance*, https://en.wikipedia.org/wiki/Variance] | — | — | — |
| Expected samples beyond p95 / p99 | n(1−q) | 1 / 0.2 | 5 / 1 | 50 / 10 |
| Distribution-free 95% CI for p95 | order statistics + binomial [SciPy `quantile_test`, https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.quantile_test.html] | no finite upper bound | X₍₉₀₎ … X₍₁₀₀₎ | X₍₉₃₆₎ … X₍₉₆₄₎ |
| Distribution-free 95% CI for p99 | same | none | no finite upper bound | X₍₉₈₃₎ … X₍₉₉₇₎ |
| Success-rate Wilson 95% CI at p̂ = 0.9 | §9.5 | 0.699–0.972 | 0.826–0.945 | 0.880–0.917 |
| Upper 95% bound on failure rate with 0 failures | Clopper–Pearson one-sided 1 − 0.05^{1/n}; rule of three ≈ 3/n | 13.9% (3/n: 15%) | 3.0% | 0.30% |

**Minimum n for tail claims.** Wilks's tolerance-limit argument applies: the sample maximum is a one-sided upper bound on quantile q with confidence β when 1 − qⁿ ≥ β, so n ≥ ln(1−β)/ln(q) [Wilks 1941, *Determination of sample sizes for setting tolerance limits*, Ann. Math. Statist. 12:91–96, DOI 10.1214/aoms/1177731788]. This gives **n ≥ 59 for p95** and **n ≥ 299 for p99** at β = 0.95 (computed). For a two-sided equal-tailed interval whose upper end is the maximum, p99 needs n ≥ 368 (computed).

**Recommendations (P).**
- n = 20: pipeline check only. No statistical claim.
- n = 100: σ, median and p95 (wide). Never p99.
- Final ≥ 1,000 paired samples for the primary endpoint. Report p99 only with its order-statistic CI.
- If runtime forces fewer than 299 samples, drop p99 claims entirely. This follows the spec fallback: smaller paired samples with honest CIs and runtime.

**Planning n for a paired mean difference.** Use `n = ((z₁₋α/₂ + z₁₋β)·σ_d/δ)²` (standard normal approximation). With α = 0.05 two-sided and power 0.8: δ/σ_d = 0.2 → n = 197; δ/σ_d = 0.1 → n = 785 (computed). Estimate σ_d from the n = 100 exploratory run, then fix the final n in the pre-registered plan.

**Monte Carlo standard error.** Report the MCSE of each performance estimate, and choose n so that the MCSE of key measures is acceptable [Morris et al. 2019]. For a proportion, MCSE = √(p(1−p)/n). For a quantile, the asymptotic SE is √(q(1−q)/n)/f(ξ_q) [Wikipedia, *Order statistic*, https://en.wikipedia.org/wiki/Order_statistic]. The density f is unknown here, so prefer order-statistic or bootstrap intervals.

### 9.4 What a Monte Carlo CI does and does not cover
MC confidence intervals cover **sampling error only**, under the assumed variation model. They do not cover discretization error (§4), unknown parameters (A-0xx), or model-form error (fidelity). Every headline number carries all three in the reporting table, or a pointer to where they are bounded (X3).

### 9.5 Interval methods
- **Paired differences: bootstrap, BCa.** BCa was introduced by Efron to correct for bias and skewness in the bootstrap distribution [Efron 1987, *Better Bootstrap Confidence Intervals*, JASA 82(397), DOI 10.1080/01621459.1987.10478410]. Implementation: `scipy.stats.bootstrap((a, b), statistic, paired=True, method='BCa', n_resamples=9999, confidence_level=0.95, rng=<BOOTSTRAP stream>)`. `paired=True` resamples one index array and applies it to all arrays [SciPy `bootstrap`, https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html]. If SciPy raises `DegenerateDataWarning` or returns NaN, fall back to the percentile method and record the fallback in the manifest's `warnings`. Bootstrap distributions of high quantiles are coarse when few observations lie in the tail, so cross-check p95/p99 with the order-statistic CI.
- **Success rate: Wilson score interval.** Brown, Cai and DasGupta recommend Wilson (or Jeffreys) for small n and document the erratic coverage of the Wald interval [Brown, Cai & DasGupta 2001, *Interval Estimation for a Binomial Proportion*, Stat. Sci. 16(2):101–133, DOI 10.1214/ss/1009213286]. Wilson's form [Wilson 1927, *Probable inference, the law of succession, and statistical inference*, JASA 22:209–212, DOI 10.1080/01621459.1927.10502953]:
  ```
  center = (k + z²/2) / (n + z²),   half-width = z/(n + z²) · √( k(n−k)/n + z²/4 )
  ```
  Use the conservative Clopper–Pearson exact interval as a sensitivity check [Clopper & Pearson 1934, Biometrika 26(4):404–413, DOI 10.1093/biomet/26.4.404]. Implementation: `scipy.stats.binomtest(k, n).proportion_ci(method='wilson'|'exact')` [SciPy, https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats._result_classes.BinomTestResult.proportion_ci.html].
- **Zero failures.** Report the one-sided upper bound (Clopper–Pearson), with the rule of three (≈ 3/n) as a sanity check [Hanley & Lippman-Hand 1983, *If Nothing Goes Wrong, Is Everything All Right?*, JAMA 249(13):1743–1745, DOI 10.1001/jama.1983.03330370053031]. Never report "0% failure".
- **Multiplicity.** Exactly one pre-registered primary endpoint (§9.1). All other comparisons are labelled exploratory, and their CIs are not presented as confirmatory.

### 9.6 Failure accounting: conditional vs unconditional
Morris et al. treat the number of missing estimates (e.g. from non-convergence) as the **first** performance measure to assess. Missingness is implausibly "completely at random", so it can bias every other summary [Morris et al. 2019]. Our rules:

1. **Status taxonomy** per (sample, config): `SimStatus` ∈ {ok, nonconverged, timeout, ambiguous, no_bracket, unavailable, failed} for the *measurement*. For calibrated configs, also the controller `stop_reason` ∈ {success, pulse_limit, saturation, no_improvement, sim_failure}.
2. **Calibration failure ≠ missing data.** A run that stops at `pulse_limit` still has a verified final offset. It is included in all offset statistics and counts as a non-success in the success rate.
3. **Conditional statistics** use only samples whose final measurement is `ok`. Always label them "conditional (n_valid = …)".
4. **Unconditional statistics** use all n_requested samples:
   - Success rate = successes / n_requested.
   - For |O| quantiles and the median, an invalid sample counts as **|O| = +∞** (worst case). Unconditional p95 is therefore finite only if fewer than 5% of samples are invalid; otherwise report "undefined (invalid fraction = x%)". This rule needs no assumptions and cannot flatter the result.
   - Mean and σ are not defined unconditionally. Report them conditionally, next to the invalid count.
5. **Paired comparisons.** A pair is complete when both configs are valid. Report the paired statistic on complete pairs (conditional) **and** the worst-case-imputed version (unconditional), plus the number of pairs lost per config and per reason.
6. These rules match the "composite" handling of intercurrent events in clinical-trial estimand practice, where the event (here, failure) becomes part of the outcome [ICH E9(R1) addendum, *Estimands and Sensitivity Analysis in Clinical Trials*, FDA guidance, https://www.hhs.gov/guidance/sites/default/files/hhs-guidance-documents/FDA/32470419fnl-E9-%28R1%29-Statistical-Principles-for-Clinical-Trials-Addendum-Estimands-and-Sensitivity-Analysis-in-CLinical-Trials-Guidance-for-Industry.pdf]. This is cited as an analogy only.
7. Store the RNG state of every failed repetition so it can be re-run and diagnosed [Morris et al. 2019].

### 9.7 Verifying the statistics code
Treat `analysis/statistics.py` like a solver: check it against a known truth (V-E08-4). Generate synthetic paired data from known distributions (Gaussian, heavy-tailed, skewed) where the true p95 difference, σ ratio and success probability are known. Run ≥ 2,000 replications (`stats`, `slow`) and check that the empirical coverage of each 95% interval falls in [0.93, 0.97] **(P)**. At 2,000 replications, the MCSE of a 95% coverage estimate is √(0.95·0.05/2000) ≈ 0.5% (computed).

### 9.8 Required reporting table (template)
Every E08/E10 figure or slide number must come from a table of this form, generated by code from manifests and never typed by hand.

**Header block:** `run_id` · git commit · `config_sha256` · root entropy · spawn-key layout version · NumPy/SciPy/ngspice versions · fidelity (weakest link) · `is_fixture: false` · ADR of the frozen thresholds · variation spec ID · distribution variant (base / heavy-tail).

**Table A: per-configuration summary**

| Config | Fid. | n_req | n_valid | ok / noncv / timeout / ambig / no_bracket / unavail / failed | mean O [CI] (cond.) | σ(O) [CI] (cond.) | median \|O\| [CI] (uncond.) | p95 \|O\| [CI] (uncond.) | p99 \|O\| [CI] or "n/a (n < 299)" | success [Wilson CI] (uncond.) | pulses med / max | Δdelay | Δenergy | Δleakage | prog. energy | resolution |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 | | | | | | | | | | n/a | n/a | ref | ref | ref | n/a | |
| … | | | | | | | | | | | | | | | | |

**Table B: paired comparisons**

| Comparison | Statistic | Estimate | 95% CI (method) | n_pairs complete | pairs lost (by reason) | MCSE | ρ (pairing) | Unconditional estimate [CI] | Primary / exploratory |
|---|---|---|---|---|---|---|---|---|---|
| V1-post vs B0 | Δ p95 \|O\| | | (BCa) | | | | | | **primary** |
| V1-post vs B0 | σ ratio | | (BCa) | | | | | | **primary** |
| … | | | | | | | | | exploratory |

**Table C: uncertainty context** (per headline number): GCI-based numerical uncertainty · parameter-sensitivity range · MC CI · assumptions relied on (A-IDs).

---

## 10. Claim → evidence → manifest traceability rule

**Rule: no claim without evidence, and no evidence without a manifest.** It applies to the report, slides, pitch script and demo, and is checked at G5 and G6.

1. Every quantitative or comparative statement in the submission is a **claim** with an ID (`CLM-nn`) in a claims register. Proposed location: `submission/claims.yaml`, owned by the writer role.
2. Each claim lists:
   - the hypothesis it bears on (H1, H2 or H3)
   - its fidelity level, worded per [LIMITATIONS.md §2](LIMITATIONS.md)
   - the figure or table ID
   - the `run_id`(s)
   - the manifest path and SHA-256
   - the artifact SHA-256(s)
   - the statistic with its CI, and whether it is conditional or unconditional
   - the gates it depends on (`V-…`)
   - the assumptions it depends on (`A-…`)
3. A claim is admissible only if:
   - every cited manifest has `status: passed` (or `partial`, with the gap stated) and `is_fixture: false`
   - every gate it depends on passes
   - its wording does not exceed its fidelity
4. Every figure carries its `run_id` and short config hash in the caption or footer (see also [agents/experimenter.md](../agents/experimenter.md)).
5. Negative and null results are claims too. They are registered and reported with the same rigour (see [LIMITATIONS.md §6](LIMITATIONS.md)).
6. A clean-checkout rerun before submission must reproduce every cited manifest (§6). If any number changes, the claim is re-checked.

This follows two rules from [Sandve et al. 2013, *Ten Simple Rules for Reproducible Computational Research*, PLOS Comput. Biol. 9(10):e1003285, DOI 10.1371/journal.pcbi.1003285]: rule 1 ("For every result, keep track of how it was produced") and rule 9 ("Connect textual statements to underlying results"). Rule 6 (note random seeds) is §9.2. The manifest maps naturally onto W3C PROV's core idea that provenance is information about the entities, activities and people involved in producing data [W3C 2013, *PROV-Overview*, https://www.w3.org/TR/prov-overview/]:
- a run is an *activity*
- configs, netlists and meshes are *entities used*
- outputs are *entities generated*
- students and coding agents are *agents*

Recording which agent produced what also supports the spec's AI-assistance disclosure duty (spec §14).

---

## 11. Proposed extensions (not yet adopted)

These are **proposals**. None is in force until the team adopts it by ADR.

| ID | Proposal | Why it helps | Cost / risk |
|---|---|---|---|
| **X1** | **Pre-registered analysis plan** frozen as `docs/decisions/00NN-analysis-plan.md` before final E08/E10 runs. It fixes the primary endpoint and estimands (§9.1), n, the 128-bit root entropy, success thresholds, failure rules (§9.6), the variation spec, and a deviations log. The git history then shows the plan predates the final manifests. | Separates prediction from postdiction [Nosek et al. 2018, *The preregistration revolution*, PNAS 115(11):2600–2606, DOI 10.1073/pnas.1708274114]. Writing simulation protocols before code guards against selective reporting and seed selection [Morris et al. 2019]. Visible rigour for judges (25% technical depth). | ~1 day. Any later change must be logged as a deviation, not hidden. |
| **X2** | **Sequential sampling with a width-based stop.** Run in batches of 100 paired samples. Stop when the primary-endpoint CI half-width ≤ a pre-registered target, or when the runtime budget is spent. | Spends compute where uncertainty is. Fixed-width sequential intervals have a theory basis [Chow & Robbins 1965, *On the asymptotic theory of fixed-width sequential confidence intervals for the mean*, Ann. Math. Statist. 36:457–462; DOI 10.1214/aoms/1177700156 per a single index, to be verified]. | Stop on **width only, never on the estimate's value**. The rule must be in X1. The theory is asymptotic, so keep the 1,000-sample target as the default. |
| **X3** | **One error bar, three sources.** For each headline number, a budget u_total = √(u_num² + u_param² + u_MC²): u_num from GCI (converted to a standard uncertainty with a documented coverage factor), u_param from sensitivity over registered parameter ranges, u_MC from the bootstrap SE. Shown as a stacked "where does the uncertainty come from" bar. | Root-sum-square of uncorrelated standard uncertainties is the GUM law of propagation [JCGM 100:2008, *Evaluation of measurement data — Guide to the expression of uncertainty in measurement*, ISO-hosted text, Annex E: https://www.iso.org/sites/JCGM/GUM/JCGM100/C045315e-html/C045315e_FILES/MAIN_C045315e/AE_e.html]. The same spirit as V&V 20's separation of numerical, input and data uncertainty [ASME V&V 20-2009]. Tells the team which effort reduces uncertainty most. | Correlations between sources are ignored unless estimated. The GCI → standard-uncertainty conversion is an assumption to register. |
| **X4** | **Automated claim checker.** A `vtrim claims check` command (or CI job) that, for every figure in `submission/`, reads the embedded `run_id` and hash (PNG text chunk / PDF metadata), resolves the manifest, verifies the hashes, and fails on orphan figures, fixture manifests or claims whose gates fail. Slides show a short hash in the footer. | Makes §10 mechanical. Judges can click from slide to manifest. | Needs figure metadata embedding in `analysis/plotting.py`. |
| **X5** | **W3C PROV export.** Emit a PROV-JSON sidecar per manifest (activity = run; used = config, netlist, mesh; generated = artifacts; associated agent = person or coding agent). | Machine-readable provenance [W3C PROV-Overview 2013]. Aligns with FAIR principles for research software [Barker et al. 2022, *Introducing the FAIR Principles for research software*, Sci. Data 9:622, DOI 10.1038/s41597-022-01710-x]. | Small. A pure export, no schema change. |
| **X6** | **Seed-robustness replicate.** Rerun the primary endpoint on an independent second root entropy (e.g. 200 samples) and show the CI overlaps. | Direct evidence that the conclusion is not a seed artifact [Morris et al. 2019 warn about seed selection]. | Extra runtime. |
| **X7** | **Blind analysis.** Freeze analysis scripts on fixture data, and have the reviewer see configs as A/B/C… until the scripts are frozen. | Reduces analysis-choice bias. A common practice in experimental physics; we found no source for it in this session, so it is listed as a team idea only. | Process overhead. Needs a reviewer who is not the analyst. |

---

## Sources

All sources below were located in this working session. They support methodology only; none is evidence that VTrim works.

**Verification & validation**
- Roy, C. J. 2005. *Review of code and solution verification procedures for computational simulation.* J. Comput. Phys. 205:131–156. DOI 10.1016/j.jcp.2004.10.036
- Celik, I. B., Ghia, U., Roache, P. J., Freitas, C. J. (author list varies by record; BibBase also lists Coleman and Raad) 2008. *Procedure for Estimation and Reporting of Uncertainty Due to Discretization in CFD Applications.* J. Fluids Eng. 130(7). DOI 10.1115/1.2960953. Text read from ASME's posted policy PDF: https://qa12.asme.org/wwwasmeorg/media/ResourceFiles/Shop/Journals/JFENumAccuracy.pdf
- Roache, P. J. 1994. *Perspective: A Method for Uniform Reporting of Grid Refinement Studies.* J. Fluids Eng. 116(3):405–413. DOI 10.1115/1.2910291
- Roache, P. J. 2002. *Code Verification by the Method of Manufactured Solutions.* J. Fluids Eng. 124(1):4–10. DOI 10.1115/1.1436090
- Salari, K., Knupp, P. 2000. *Code Verification by the Method of Manufactured Solutions.* Sandia SAND2000-1444. DOI 10.2172/759450 (https://www.osti.gov/biblio/759450)
- Oberkampf, W. L., Roy, C. J. 2010. *Verification and Validation in Scientific Computing.* Cambridge University Press, ISBN 978-0-521-11360-1 (chapter DOI prefix 10.1017/CBO9780511760396)
- ASME V&V 10-2019 (reaffirmed). *Standard for Verification and Validation in Computational Solid Mechanics.* https://www.asme.org/codes-standards/find-codes-standards/standard-for-verification-and-validation-in-computational-solid-mechanics
- ASME V&V 20-2009. *Standard for Verification and Validation in Computational Fluid Dynamics and Heat Transfer.* https://www.asme.org/about-asme/news-media/press-releases/asme-announces-a-new-standard-for-verification-and
- US NRC. NUREG-2238 (application of V&V 20). https://www.nrc.gov/reading-rm/doc-collections/nuregs/staff/sr2238/index
- JCGM 100:2008 (GUM), *Evaluation of measurement data — Guide to the expression of uncertainty in measurement*. ISO-hosted text, Annex E (law of propagation of uncertainty): https://www.iso.org/sites/JCGM/GUM/JCGM100/C045315e-html/C045315e_FILES/MAIN_C045315e/AE_e.html

**Devices, circuits, hysteresis**
- Pelgrom, M. J. M., Duinmaijer, A. C. J., Welbers, A. P. G. 1989. *Matching properties of MOS transistors.* IEEE JSSC 24(5):1433–1439. DOI 10.1109/JSSC.1989.572629
- Kinget, P. R. 2005. *Device mismatch and tradeoffs in the design of analog circuits.* IEEE JSSC 40(6):1212–1224. DOI 10.1109/JSSC.2005.848021
- Drennan, P. G., McAndrew, C. C. 2003. *Understanding MOSFET mismatch for analog design.* IEEE JSSC 38(3):450–456. DOI 10.1109/JSSC.2002.808305
- Razavi, B. 2015. *The StrongARM Latch.* IEEE Solid-State Circuits Magazine 7(2):12–17. DOI 10.1109/MSSC.2015.2418155
- Mayergoyz, I. D. 1986. *Mathematical Models of Hysteresis.* Phys. Rev. Lett. 56:1518. DOI 10.1103/PhysRevLett.56.1518

**Statistics & Monte Carlo**
- Glasserman, P., Yao, D. D. 1992. *Some Guidelines and Guarantees for Common Random Numbers.* Management Science 38(6):884–908. DOI 10.1287/mnsc.38.6.884
- Wikipedia. *Variance reduction* (common random numbers). https://en.wikipedia.org/wiki/Variance_reduction
- Wikipedia. *Variance* (variance of the sample variance). https://en.wikipedia.org/wiki/Variance
- Wikipedia. *Order statistic* (asymptotic distribution of sample quantiles). https://en.wikipedia.org/wiki/Order_statistic
- *Evaluating Uncertainties in CFD Simulations of Patient-Specific Aorta Models using Grid Convergence Index Method.* arXiv:2309.05509 (secondary source for the two-grid vs three-grid GCI safety factor). https://arxiv.org/pdf/2309.05509
- Wilks, S. S. 1941. *Determination of sample sizes for setting tolerance limits.* Ann. Math. Statist. 12:91–96. DOI 10.1214/aoms/1177731788
- Efron, B. 1987. *Better Bootstrap Confidence Intervals.* JASA 82(397). DOI 10.1080/01621459.1987.10478410
- Wilson, E. B. 1927. *Probable inference, the law of succession, and statistical inference.* JASA 22(158):209–212. DOI 10.1080/01621459.1927.10502953
- Clopper, C. J., Pearson, E. S. 1934. *The use of confidence or fiducial limits illustrated in the case of the binomial.* Biometrika 26(4):404–413. DOI 10.1093/biomet/26.4.404
- Brown, L. D., Cai, T. T., DasGupta, A. 2001. *Interval Estimation for a Binomial Proportion.* Statist. Sci. 16(2):101–133. DOI 10.1214/ss/1009213286
- Hanley, J. A., Lippman-Hand, A. 1983. *If Nothing Goes Wrong, Is Everything All Right? Interpreting Zero Numerators.* JAMA 249(13):1743–1745. DOI 10.1001/jama.1983.03330370053031 (DOI from an index record)
- Chow, Y. S., Robbins, H. 1965. *On the asymptotic theory of fixed-width sequential confidence intervals for the mean.* Ann. Math. Statist. 36:457–462 (DOI 10.1214/aoms/1177700156 from a single index; verify)
- Morris, T. P., White, I. R., Crowther, M. J. 2019. *Using simulation studies to evaluate statistical methods.* Stat. Med. 38(11):2074–2102. DOI 10.1002/sim.8086 (read via arXiv:1712.03198)
- ICH E9(R1) addendum. *Estimands and Sensitivity Analysis in Clinical Trials* (FDA guidance). https://www.hhs.gov/guidance/sites/default/files/hhs-guidance-documents/FDA/32470419fnl-E9-%28R1%29-Statistical-Principles-for-Clinical-Trials-Addendum-Estimands-and-Sensitivity-Analysis-in-CLinical-Trials-Guidance-for-Industry.pdf
- SciPy docs: `scipy.stats.bootstrap` https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html · `BinomTestResult.proportion_ci` https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats._result_classes.BinomTestResult.proportion_ci.html · `scipy.stats.quantile_test` https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.quantile_test.html

**Reproducibility & provenance**
- NumPy. *Parallel Random Number Generation.* https://numpy.org/doc/stable/reference/random/parallel.html · *SeedSequence* API https://numpy.org/doc/stable/reference/random/bit_generators/generated/numpy.random.SeedSequence.html
- Sandve, G. K., Nekrutenko, A., Taylor, J., Hovig, E. 2013. *Ten Simple Rules for Reproducible Computational Research.* PLOS Comput. Biol. 9(10):e1003285. DOI 10.1371/journal.pcbi.1003285
- W3C 2013. *PROV-Overview* (PROV-DM, PROV-O Recommendations, 30 Apr 2013). https://www.w3.org/TR/prov-overview/
- Barker, M., Chue Hong, N. P., Katz, D. S., et al. 2022. *Introducing the FAIR Principles for research software.* Sci. Data 9:622. DOI 10.1038/s41597-022-01710-x
- Nosek, B. A., Ebersole, C. R., DeHaven, A. C., Mellor, D. T. 2018. *The preregistration revolution.* PNAS 115(11):2600–2606. DOI 10.1073/pnas.1708274114
