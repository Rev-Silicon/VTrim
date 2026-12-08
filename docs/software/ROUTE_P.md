# Route P: HZO trim film inside the z-y DEVSIM MOSFET (ADR 0006 option (a))

Status: **PRE-REGISTRATION.** No route-P run existed when this section was committed. Results are appended below the line "Results" in a later commit. Tier 2 (science claim, lead approval needed).

Fidelity: classical 2D z-y drift-diffusion with a fixed-polarization film; labelled F1-informed F0 until ADR 0005 M6 holds. All parameters are fixtures (`is_fixture: true`, `classification: assumed`). Not experimental validation.

## What is tested

The F1-informed map `dVth = -K_psi dP / alpha_g` (ADR 0005 section 7, `src/vtrim/electrostatics/kvth_mapping.py`, sign_applied = +1) against `dVth` measured directly from transport. The film is drawn in the transport geometry as bound charge `P.n_out` on its faces (route P, as verified in `DEVSIM_POLARIZED_STACK.md`, PR 40). Route O (gate offset) is run once as an informational sanity check only; it is circular as a mapping test.

Geometry: the frozen `mosfet_zy` device (read-only, imported) with stack silicon / IL oxide (1.0 nm, eps_r 3.9) / HZO film (3.0 nm, eps_r 30, assumed from `configs/materials/hzo.yaml`) / gate contact on the outer film face, on top, bottom or both gates (gates tied). `P > 0` points along n_tc (film to channel): top film `P_y = -dP`, bottom film `P_y = +dP`. Trim read condition: clamped (film outer face is the logic gate). Gate set for transport, K and alpha_g: top and bottom, same device, same mesh, same bias, with carrier screening (like with like, ADR 0006 mismatch sources 1 to 3).

Read condition: Vd = 50 mV, Vs = 0, floating body, 300 K, constant-current Vth with the frozen I0, W_eff, L_g of `mosfet_zy_config.json`. K and alpha_g are taken at `Vg_read` = the baseline Vth of the same geometry. Operating Vds is not evaluated.

dP levels: gating {-1.0, -0.5, 0, +0.5, +1.0} uC/cm^2 (1e-2 C/m^2 per uC/cm^2); probe {-2.0, +2.0} (not gated). K step 0.05 uC/cm^2, alpha_g step 10 mV (uncertainty from 5 mV).

Extraction: two-stage (locate on a 0.1 V grid, then 27-point 20 mV window centred by `round(Vth/0.02)*0.02`), `extract_vth_constant_current` with ADR 0005 X1a gap rules. A non-OK status gives `dVth = null`; nonconvergence is never zero.

psi metric: flux-weighted `psi_eff = s Ut ln((1/t_si) integral exp(s psi/Ut) dy)` on the mid-gate column (s = +1 n, -1 p); `area_mean` secondary and informational, flagged invalid if the column spread exceeds 2 Ut.

Frozen config: `tcad/devsim/route_p_config.json`, sha256 of canonical JSON (`mosfet_zy_extract.config_hash`) is recorded in the commit message and the report.

## Tolerance justification (written before any run)

1 mV equals the frozen `mesh_vth_V` and `route_O_offset_V` of `mosfet_zy_config.json`, the existing Vth numerical noise floor. 5 % relative is a judgement set a priori from the frozen mosfet_zy record's model-level Vth agreement (about 1 % of Vth against its analytic reference) with a factor of five margin; it is not derived from route-P results. Exact identities (zero-P, no-film control) use solver precision (1e-9 V and 1e-6 V). A tolerance is never changed after results; a change needs a dated deviation entry here and marks the run not preregistered.

## Acceptance-test spec

| ID | Check (criteria in `route_p_config.json` `acceptance`) | ADR 0006 |
|---|---|---|
| A1 | dP = 0 with the polarization term on equals the term off, 1e-9 V | crit. 2 (zero-P) |
| A2 | builder with no film reproduces `MosfetZY` Vth, 1e-6 V | G1 |
| A3 | sign(dVth_n) = -sign(dP) | crit. 2 (sign) |
| A4 | odd symmetry in dP at 0.5 and 1.0 | crit. 2 |
| A5 | linearity: dVth(1.0) vs 2 dVth(0.5), both signs; probe 2.0 informational | crit. 2 |
| A6 | n/p mirror: dVth_p(dP) = -dVth_n(-dP), 1 mV | crit. 2 (sign) |
| A7 | differential Gauss / charge neutrality of contact vs free charge at dP = +1 | crit. 2 |
| A8 | D-continuity on the film face at mid-gate (eps_il E_il = eps_fe E_fe + P_y), top and bottom | crit. 2 |
| A9 | top-only vs bottom-only mirror | crit. 2 |
| A10 | superposition both vs top + bottom | informational but gated |
| A11 | mapping agreement n: both films at all gating levels, top-only and bottom-only at +1.0 | crit. 3, G3 |
| A12 | mapping agreement p at +-1.0 | crit. 3, G3 |
| A13 | GCI on dVth(+1.0), mesh scale 1.5 / 1.0 / 0.667 | crit. 4 |
| A14 | all points converge; a gap in a needed bracket gives NOT_EVALUATED = not passed | G1, I1 |

G-mapping: G1 needs A2 and A14; G2 criterion 2 needs A1, A3 to A8; G3 needs A11 (and A12); G4 is this commit (config committed before runs, SHA recorded); G5 is the lead's effort estimate and is not tested here. Criterion 1 (analytic long-channel) and 5 (width scaling) are not addressed by route P.

Informational, not gated: route-O equivalence, unscreened closed form `dVth = -(t_fe/eps_fe) dP` per film, area_mean comparison, +-2.0 probe.

Scope: validates the mapping method only for a gate-stack film inside the z-y cut at low Vds, clamped read. It does not validate lateral-wall films (B1, V1, V2), separately biased or floating trim electrodes, operating Vds, switching dynamics, quantum effects or any device.

Expected, non-bug mismatches (reported, not tuned): screening, finite-length effects on K and alpha_g, bias point.

## Run

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell
uv run --locked --extra tcad --extra mesh python tcad/devsim/route_p_zy.py --json report.json
VTRIM_REQUIRE_TCAD=1 uv run --locked --extra tcad pytest -q tests/unit/test_route_p_zy.py
```

## Results
Run on WSL2 Ubuntu 22.04, DEVSIM 2.12.0, one core. Report: `docs/software/route_p_report.json` (merged from three runs, see its `provenance` block; `wall_seconds` covers only the last run) (config sha256 `e53df9e9...c00a`, mosfet_zy config unchanged). All Id-Vg points converged (0 gaps). Total compute about 7 minutes (first pass 254 s, two re-run groups 80 s and 70 s, plus a 144 s smoke run of the primary group). Label: F1-informed F0, classical, fixture parameters.

### Deviations (recorded; no tolerance changed)

1. Mesh level 3 was configured as scale 2/3 exactly; DEVSIM raised an uncaught floating point exception (Invalid, Divide-by-zero) in the mesh build for that exact value (0.6667 and 0.7 build). The run used 0.6667 (effective ratio 1.4999). The first pass lost that group to a worker pickling error (harness bug, fixed: errors are now recorded as a status inside the worker) and it was re-run alone. `n_top_diag` below was added after seeing the single-film failure and is post-hoc.
2. The primary-group K and alpha_g are from the first pass; the code was reformatted afterwards (behaviour unchanged, `scripts/check.py` passes).

### Primary result (both films, n device, Vd = 50 mV, Vg_read = baseline Vth = 0.32947 V)

alpha_g = 0.99494 (relative uncertainty 9e-5), K_psi = 11.238 V m^2/C (flux-weighted psi_eff; area-mean gives the same to 1e-6, column spread 0.003 Ut).

| dP (uC/cm^2) | dVth transport (mV) | dVth mapped (mV) | residual (mV) | unscreened F1 closed form (mV) |
|---|---|---|---|---|
| -2.0 (probe) | +225.877 | +225.900 | -0.023 | +225.882 |
| -1.0 | +112.935 | +112.950 | -0.015 | +112.941 |
| -0.5 | +56.469 | +56.475 | -0.006 | +56.470 |
| +0.5 | -56.472 | -56.475 | +0.003 | -56.470 |
| +1.0 | -112.947 | -112.950 | +0.003 | -112.941 |
| +2.0 (probe) | -225.886 | -225.900 | +0.015 | -225.882 |

p device (own K, alpha_g): dP = +1.0 gives -112.935 mV transport vs -112.950 mapped; dP = -1.0 gives +112.947 vs +112.950.

### Single-film cases (FAIL at the frozen tolerance)

| Case | dVth transport at +1.0 (mV) | dVth mapped (mV) | residual (mV) | limit (mV) |
|---|---|---|---|---|
| top film only | -59.294 | -52.620 | -6.674 | 2.63 |
| bottom film only | -59.294 | -52.620 | -6.674 | 2.63 |

Post-hoc diagnostic (not pre-registered, not gated), top film only, dVth in mV at dP = -1, -0.5, +0.5, +1, +2: +45.98, +24.59, -28.05, -59.29, -128.95. The response of a single film is nonlinear in dP (slope about 49 mV per uC/cm^2 at -0.5 and about 59 at +1), so the small-signal K (step 0.05 uC/cm^2) does not predict a 1 uC/cm^2 step. The both-film case is linear. Hypothesis (untested): the mapping is a small-signal relation and a single film puts a finite step outside the linear range of that asymmetric stack. Consequence regardless of cause: the mapped shift is off by about 13 % at 1 uC/cm^2 for a single-sided film, and a wall film is also single-sided, so this bears on G3 for the real trim geometry. This is a finding, not a tolerance to relax.

### ADR 0006 gate status (reviewer-corrected)

G1 met (A2, A14). G2 criterion 2 met (A1, A3 to A8); criterion 1 (analytic long-channel) not addressed. **G3 NOT met**: the single-film A11 fails, and the both-film pass is a near-identity of the 1D geometry. G4 met by commit 452ccd2. G5 not tested.

### Checks against the frozen criteria

| ID | Result | Measured |
|---|---|---|
| A1 zero-P identity | PASS | 0 V |
| A2 no-film control vs MosfetZY | PASS | 0 V |
| A3 sign | PASS | all four levels |
| A4 odd symmetry | PASS | 2.9e-6 V (0.5), 1.2e-5 V (1.0) |
| A5 linearity | PASS | 2.3e-6 V, 3.7e-6 V (probe 2.0: 8.1e-6 V) |
| A6 n/p mirror | PASS | 0 V |
| A7 differential Gauss | PASS | 6e-14 relative (control 1.8e-13) |
| A8 D-continuity at film faces | PASS | at most 1.7e-5 relative |
| A9 top/bottom mirror | PASS | 0 V |
| A10 superposition | PASS, not a superposition success | Residual 5.6 mV against a 5.65 mV limit: it passes only because the 5 % relative tolerance covers the same nonlinearity that fails the single-film A11 |
| A11 mapping, both films n | PASS | residuals at most 1.5e-5 V |
| A11 mapping, top-only, bottom-only | **FAIL** | 6.7 mV vs 2.6 mV limit |
| A12 mapping, p | PASS | residuals at most 1.5e-5 V |
| A13 GCI (levels 1.5, 1.0, 0.6667) | PASS, not informative | The observed order p = 1.31 and GCI 1.4e-8 V come from level differences of about 1e-5 mV, i.e. solver noise. Because of the 1D identity dVth is mesh-insensitive and p is not meaningful. Scale 0.6667 gives a refinement ratio of 1.4999, not 1.5 (GCI used 1.5). Limit 2.26 mV; dVth levels -112.94689, -112.94690, -112.94691 mV |
| A14 all statuses OK | PASS | 0 gaps |

Route O sanity (informational): applying dphi = dVth(+1.0) to the P = 0 stack gives Vth 0.216515 V against 0.216521 V from route P (6e-6 V). The mapping agrees to the unscreened closed form `-(t_fe/eps_fe) dP` to 0.01 % because the read point is weak inversion in a thin fully depleted body, where screening is negligible (alpha_g = 0.995).

### Limits of this evidence

Gate-stack film with the film outer face as the gate (clamped read), linear dielectric plus fixed P, low Vds only, fixture parameters, classical. It does not validate lateral-wall films, separate or floating trim electrodes, operating Vds or switching. The agreement for both films is close to an identity of the geometry (a 1D capacitor series in weak inversion), so it is a method check, not a stringent test of screening; the single-film failure is the informative stress. `preregistered` is for L3 to set from the commit order (pre-registration commit 452ccd2).
