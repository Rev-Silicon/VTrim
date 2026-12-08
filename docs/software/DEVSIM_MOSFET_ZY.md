# DEVSIM z-y double-gate MOSFET (ADR 0006, option (a), step 1)

Status: **F0 numerical verification with a classical 2D fixture.** The standalone report tracks the sweep biases, signed terminal currents, per-point statuses, and threshold extraction methods. This fixture uses the names described in ADR 0005. Its output is for fixture review.

## Files

| File | Role |
|---|---|
| `tcad/devsim/mosfet_zy_config.json` | Frozen fixture device, normalisation (I0, W_eff), sweeps and **all tolerances**. Committed in `7ddc7e5` before the first DEVSIM run (ADR 0005 X6 style pre-registration). |
| `tcad/devsim/mosfet_zy.py` | DEVSIM 2D z-y drift-diffusion device, continuation, sweeps with per-point status. |
| `tcad/devsim/mosfet_zy_analytic.py` | Long-channel double-gate gradual-channel reference (pure numpy/scipy). |
| `tcad/devsim/mosfet_zy_extract.py` | Constant-current and max-gm Vth, subthreshold swing, with ADR 0005 gap rules (pure Python). |
| `tcad/devsim/mosfet_zy_study.py` | Executes the checks and can save a fixture report with the five main sweeps. |
| `tests/unit/test_devsim_mosfet_zy.py` | Extraction tests on synthetic curves (gap, no-bracket, ambiguous), analytic tests, DEVSIM tests (`needs_devsim`, long ones `slow`). |

## Setup

Run from the repository root in WSL2 Ubuntu 22.04 with the locked DEVSIM 2.12.0 extra. See the [WSL2 environment report](../setup/WSL2_ENVIRONMENT_REPORT.md).

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell
uv sync --locked --extra tcad
report_dir=$(mktemp -d)
uv run --locked --extra tcad python tcad/devsim/mosfet_zy_study.py --json "$report_dir/fixture-study.json"
VTRIM_REQUIRE_TCAD=1 uv run --locked --extra tcad pytest -q tests/unit/test_devsim_mosfet_zy.py
```

The full fixture currently returns exit 1 and writes its report because four checks failed at the frozen tolerances. The report carries the config hash, backend version, check measurements and limits, and the five gate and drain sweeps listed below. Missing or invalid current samples are stored as JSON `null` with a per-point status. If DEVSIM is unavailable or raises a fatal backend error, the report records the reason and the driver exits 1. Use a new report path for each run. Add `--quick` for a reduced bias grid and a report marked `mode: quick`.

## Device and model

Double-gate thin-body n-MOSFET in the z-y plane (DEVSIM x = z, y = stack height, 1 cm out-of-plane depth). All values are fixtures (`is_fixture: true`, `classification: assumed`): t_si = 10 nm, t_ox = 1.5 nm (eps_r 3.9) on each side, L_g = 300 nm, 60 nm n+ source and drain (1e26 m^-3, 1 nm smooth junction), p body 1e21 m^-3, eps_r_si 11.7, ni = 1e16 m^-3, mu_n = 0.05 m^2/Vs (constant), mu_p = 0.02 m^2/Vs, phi_m = 4.60 V, phi_i = 4.61 V, T = 300 K. Top and bottom gate contacts carry the same bias. Ohmic S/D contacts, no body contact (floating body). Poisson plus electron and hole continuity, Boltzmann statistics, Scharfetter-Gummel fluxes, no recombination (SRH is implemented but off, `srh_tau_s: null`). Structured rectangular grid split into right triangles: maximum interior angle 90.0 degrees (checked, no obtuse elements), 4011 silicon nodes (7600 triangles); refined level 15539 nodes. SI internally; conversion to DEVSIM cm units only inside `mosfet_zy.py`; DEVSIM per-cm-depth currents are multiplied by 100 to give A/m.

Signs: terminal current is into the terminal (n: Id > 0, Is < 0; p: Id < 0). Vth is signed (Vth_p < 0). Route O offset: `dphi_gate_V` raises the gate work function, `Vg_eff = Vg - dVth`, `dVth = +dphi`.

The fixture uses classical statistics. Its report sets `quantum_confinement: classical_only` and `quantum_limit_flag` from the configured 4 nm threshold in ADR 0005 M8. The flag is false for this 10 nm fixture. The threshold is a reporting convention.

Normalisation (frozen): I0 = 1e-8 A * (W_eff/L_g), W_eff = 1 um (fixture unit-cut width, not a gated-perimeter value), L_g = 300 nm, so criterion = 3.33e-8 A (= 0.0333 A/m). Linear Vds = 50 mV, high Vds = 0.8 V. config hash `004dea8f...f9112`.

## Analytic references and sources

The analytic reference in `mosfet_zy_analytic.py` uses the benchmark definitions from [the transport notes merged in #31](https://github.com/Rev-Silicon/VTrim/tree/ecf7d7ed358251009fba999590a058f88607413c/research).

- Vertical Poisson-Boltzmann first integral for a symmetric double gate with `n = ni exp((psi-V)/Ut)`, `p = ni exp(-psi/Ut)`, giving psi_s, the surface field, the gate relation `Vg - (phi_m - phi_i) = psi_s + (eps_si/eps_ox) t_ox psi'(h)` and the inversion charge. Y. Taur and T. H. Ning, *Fundamentals of Modern VLSI Devices*, 2nd ed., ch. 3 and 5; S. M. Sze and K. K. Ng, *Physics of Semiconductor Devices*, 3rd ed., ch. 4 and sec. 6.2. The unit test integrates the same ODE independently with `solve_ivp` and matches psi_s, psi' and Qn.
- Gradual channel approximation with constant mobility: `Id = (mu/L) * integral_0^Vds Qn(Vg, V) dV` (Pao-Sah type, includes diffusion, so it covers subthreshold). Ideal subthreshold swing `(kT/q) ln10 (1 + C_dep/C_ox)`, 59.53 mV/dec at 300 K when the body is fully depleted by the gates (C_dep -> 0).
- Regime of validity: L >> natural length (lambda about 5.9 nm, L/lambda about 51), classical, Boltzmann, constant mobility, no velocity saturation, gradual channel (no pinch-off physics), no series resistance.
- Max-gm intercept: Vth = Vg* - Id*/gm* - Vds/2 (Taur and Ning sec. 3.2; Schroder, *Semiconductor Material and Device Characterization*, ch. 4).

## Results (full run, L_g = 300 nm)

Every tolerance below is the one committed before the first run. Per-point status: all 41 + 41 + 3 x 21 DEVSIM points converged (`OK`), zero gaps.
Independent Ubuntu 22.04.5 WSL2 runs with DEVSIM 2.12.0 reproduced the 13 passes and four failures at both `bc3bb7f` and `0edefa1`. The second replay retained all 145 bias points and returned exit 1 with its strict JSON report. [Exact-head replay record](https://github.com/Rev-Silicon/VTrim/pull/39#issuecomment-7468084967)

| Check | Measured | Tolerance | Result |
|---|---|---|---|
| a. conservation max `|Is+Id|/|Id|`, all points | 0.313 (idvg_high, Vg = -0.1 V) | 1e-3 | **FAIL** |
| a. convergence gaps | 0 | 0 | PASS |
| b. SS (window 4 to 1 decades below I0) vs GCA | +0.27 % (59.69 vs 59.53 mV/dec) | 3 % | PASS |
| b. SS vs ideal 59.53 mV/dec | +0.27 % | 3 % | PASS |
| b. linear Id vs GCA, Vds = 50 mV, Vg >= Vth + 0.2 V | 4.0 % max | 5 % | PASS |
| b. Id-Vg at Vds = 0.8 V vs GCA, same Vg range | 10.15 % max | 10 % | **FAIL** (marginal) |
| b. Id-Vd (Vg = 0.5, 0.8, 1.1 V) vs GCA | 11.7 % max (Vg = 0.5, Vd = 1.0 V) | 10 % | **FAIL** |
| c. Vth constant current, DEVSIM vs GCA | -3.17 mV (0.3294 vs 0.3326 V), status OK | 5 mV | PASS |
| c. Vth max-gm, DEVSIM vs GCA | None, status AMBIGUOUS (both) | 5 mV | **FAIL** (no number) |
| d. route O, dPhi = +50 mV: dVth - dPhi | -2.6e-5 V | 1 mV | PASS |
| d. route O, dPhi = -50 mV: dVth - dPhi | -4.3e-6 V | 1 mV | PASS |
| e. mesh refined vs base, Vth | 4.1e-6 V | 1 mV | PASS |
| e. mesh refined vs base, Id (21 points) | 0.45 % max | 1 % | PASS |
| f. p-MOSFET Id < 0 at every point | True | True | PASS |
| f. Vth_p < 0 | -0.3294 V, status OK | < 0 | PASS |
| f. mirror Vth_p + Vth_n | 0 | 1 mV | PASS |
| f. mirror `|Id_p + Id_n|/|Id_n|` | 0 | 1e-3 | PASS |

Check d is **route O: offset propagation only, not an independent mapping test** (ADR 0006); it shows the shift passes through the transport model, nothing more. Check e shows stability under refinement only. Check f: the p device is the exact mirror and the DEVSIM equations are exactly antisymmetric, so Id_p = -Id_n bitwise; this tests polarity and sign plumbing, not independent physics.

Vth (constant current, I0 frozen above): DEVSIM 0.3294 V, GCA reference 0.3326 V (bracket 0.32 to 0.35 V, log interpolation on a 30 mV grid). Max-gm: not reportable (see below).

### Diagnosis of the failures (reported, not tuned away)

1. **Conservation.** Violations occur only at deep-subthreshold points (Id below about 2e-7 A/m, more than 5 decades under the criterion current). The absolute error in `Id + Is` never exceeds about 2e-9 A/m, an absolute floor of the contact-current evaluation, which becomes a large ratio when Id itself is 1e-9 A/m. Informational (not a replacement of the check): for points with |Id| >= I0 * 1e-4 (the lower edge of the SS fit window) the maximum ratio is 4.2e-5 (floor 3.3e-6 A/m; the absolute |Id+Is| maximum is 2.2e-9 A/m). The pre-registered check stays FAIL.
2. **High-Vds Id-Vg and Id-Vd (10.15 %, 11.7 %), and the 4 % in the linear case.** DEVSIM/GCA current ratio versus Vg (Vds = 50 mV): 1.16 in subthreshold, falling to 1.06 at Vg = 0.5 V and 0.97 at 1.1 V. The excess at low Vg is the shorter effective length: the n+ to channel transition region (a few natural lengths per side) carries current at higher density than the uniform-channel GCA assumes. The deficit at high Vg is the source and drain access resistance, absent from the GCA. Diagnostic, informational only (`L_scaling_diagnostic`): doubling L to 600 nm roughly halves the excess (ratio 1.158 to 1.073 at Vg = 0.14 V; 1.059 to 1.029 at 0.5 V). This is consistent with a fixed effective-length offset of tens of nm, but it is a diagnosis, not a pass: at the pre-registered L = 300 nm the 10 % tolerances for high Vds fail marginally.
3. **Max-gm.** With constant mobility and no mobility degradation, gm does not roll off, so the maximum slope sits at the edge of the sweep for both DEVSIM and the reference; the extractor correctly returns AMBIGUOUS and `Vth_V = None`. This is a property of this fixture (no gm peak), not a solver bug. The cross-check against max-gm therefore could not be done here; constant-current Vth and SS are the usable extractions. A future step needs mobility degradation or a different linear-extrapolation rule fixed before running.

The config in `7ddc7e5` predates the build debug probe at Vg = 0, 0.3, 0.5 and 1.1 V. The formal run used those pre-registered tolerances.

### Reporting deviations from the original driver

The full WSL2 report for `a1dc807` has SHA-256 `5c872b562d3c5f25dfb73df3a9869f22902c18823c09811efd8b0f694cf5f1b8`. This identifies the recorded report, including its run timings. The replay again returned 13 passes and four failures at the frozen config hash. [Replay record](https://github.com/Rev-Silicon/VTrim/pull/39#issuecomment-7498564934)

- When swing extraction fails, the report now retains the existing ideal-swing check as failed with a null measurement. The original driver omitted that row in its missing-data branch. The full replay populated both swing comparisons and retained the original 17 outcomes.
- The reported GCA current at zero drain bias now comes from the analytic function and is zero. The original driver used a value of 1 A/m as a placeholder. Both drivers exclude zero drain bias from the relative-error check.
- Fatal exceptions at the CLI boundary produce a failed report with null checks and sweeps. The traceback stays on stderr. Only native DEVSIM errors are retried during bias continuation.

### Lead-approved follow-up scope

The project lead approved all four follow-up directions on December 7, 2026. The frozen result above remains the reference. Before each follow-up run, record its numerical limits, analysis windows and control conditions in a dated commit. [Lead decision](https://github.com/Rev-Silicon/VTrim/pull/39#issuecomment-7498601250)

| Frozen failure | Approved follow-up |
|---|---|
| Deep-subthreshold current conservation | Establish an absolute floor from separate equilibrium, bias-reversal and solver-precision controls. Then pre-register a mixed absolute and relative bound on `abs(Is + Id)`. Report the original relative residual alongside it, including near cutoff. |
| High-drain Id–Vg comparison | Use a gate-length series at fixed bias and separate the intrinsic channel voltage drop from the source and drain extensions. Pre-register fresh lengths beyond the existing 300 nm and 600 nm cases and the inversion windows for the GCA comparison. |
| Id–Vd comparison | Fit access resistance only to low-field control runs and use it to predict the internal drain bias. Keep the evaluation drain sweeps out of the fit and report both corrected and uncorrected comparisons. |
| Max-gm threshold | Use constant-current Vth for the constant-mobility fixture and retain the ambiguous max-gm result. Pre-register a separate fixture with an independently justified mobility roll-off and a sweep covering an interior gm peak. |

## Convergence notes

- DEVSIM needs an inert "air" region around the mesh before 2D contacts attach; `devsim.solve` solves every live device at once, so devices are `close()`d before the next is built.
- The device is built at gate potential 0 and ramped; each bias move uses Newton with recursive bias bisection (max depth 7). No point needed more than that; none failed.
- Newton: relative error 1e-10, at most 60 iterations.

## Runtimes (WSL2, one core, full run)

Build 0.7 s; Id-Vg low Vds 20 s; Id-Vg high Vds 35 s; Id-Vd (3 curves) 46 s; GCA reference 101 s; route O (3 devices) 36 s; refined mesh 62 s; p device 11 s; L-scaling diagnostic 45 s; total about 6 min. Unit tests: pure-Python ones take under 5 s; the `--quick` study (21-point grids) is about 3 min and is marked `slow`.

## Limitations

- Classical: no quantum confinement (`quantum_confinement: classical_only`; `quantum_limit_flag` carried on every result).
- Constant mobility, no velocity saturation, no mobility degradation, so no gm peak and a large strong-inversion current; absolute currents are not representative.
- z-y cut only: no lateral wall, no corners, width scaling not tested (ADR 0006 criterion 5 not addressed). Route P (trim film drawn in the geometry) and the 3D pilot are future work; the K-to-Vth mapping is untouched here.
- All parameters are labelled fixtures; no source calibration. Floating body, no generation (SRH off).
- Mesh check is two levels (stability only), not a GCI over three levels (ADR 0006 criterion 4 not met).
- Four pre-registered checks failed at L = 300 nm (current conservation, high-Vds Id–Vg agreement, Id–Vd agreement, and max-gm extraction). The report retains all four.
- F0 numerical verification with assumed fixture inputs.

## Deviation register

### 2026-12-07 pre-registration of the four follow-ups

Registered in `tcad/devsim/mosfet_zy_deviations_config.json`, committed before any follow-up run. The frozen config (blob `a66bb89`) and the 13 pass / 4 fail record are not edited. Independent reviewer conditions, all adopted: (a) the absolute floor comes from separate numerical-resolution controls fixed before the sweeps, and the original relative residual is still reported; (b) fresh data with registered windows, the 600 nm diagnostic is not evidence; (c) access resistance is fitted on low-field runs only and Id-Vd stays held out; (d) the mobility model is an existing library model with its shipped defaults, not tuned to make a peak. Nothing below may change after the first run.

| Item | Frozen failure | Registered check | Tolerance | Data and hold-out |
|---|---|---|---|---|
| a | max `abs(Is+Id)/abs(Id)` = 0.313 vs 1e-3 | `max abs(Id+Is) / (A_floor + 1e-3 abs(Id)) <= 1`; original relative residual reported beside it, also for `abs(Id) >= I0*10^-k`, k = 0..4 | A_floor = 2 x max of equilibrium (Vd = 0), bias-reversal (Vg up then down, Vd = 0.8) and solver-precision (rel. error 1e-12, 1e-13 vs 1e-10) controls at Vg = -0.10..0.20 V; guard A_floor <= 1e-3 I0 | Controls fix the floor first; then the frozen five sweeps are re-run as the evaluation set |
| b | Id-Vg at 0.8 V, 10.15 % vs 10 % | max relative deviation to the GCA at the internal channel voltages, Vds_int = phi_n(drain gate edge) - phi_n(source gate edge), Vgs_int = Vg - phi_n(source gate edge); uncorrected also reported | 0.10 at each of L = 450 nm and 900 nm; trend 900 <= 450 | Fresh lengths, Vg = 0.55..1.10 V step 0.05 (12 points), Vds = 0.8 V |
| c | Id-Vd, 11.7 % vs 10 % | series model `I = GCA(Vg - I Rs, Vds - I (Rs+Rd))`, Rs = Rd = R/2, R fitted by least squares on ln I; max relative deviation on held-out Id-Vd | 0.10 | Fit on Vds = 0.02 and 0.05 V, Vg = 0.55..1.10 V. Held out: Id-Vd at Vg = 0.5, 0.8, 1.1 V, 0..1.0 V. R is frozen in the report before the held-out sweeps run |
| d | max-gm AMBIGUOUS | separate fixture with the Philips surface mobility (DEVSIM `Philips_Surface_Mobility`, shipped default parameters, constant bulk mobility, no velocity saturation); d1 status OK, d2 window within 0.2..2.3 V, d3 fit residual <= 0.02, d4 constant-mobility control on the same sweep stays AMBIGUOUS, d5 no gaps | as listed | Vg = 0..2.5 V step 0.05, Vds = 0.05 V. Constant-current Vth stays on the original device |

Fidelity F0, classical, assumed fixture. Interpretation limits registered with the checks: a pass in (a) says the residual is within a measured numerical floor, not that deep-subthreshold currents are accurate; (b) and (c) test whether stated extension corrections explain the GCA mismatch, not device behaviour; (d) shows the extractor works when a gm peak exists in a library-model fixture, and carries no calibration.

### 2026-12-07 results of the pre-registered follow-ups

Run with `tcad/devsim/mosfet_zy_deviations.py` on the head that contains this section, WSL2, DEVSIM 2.12.0, one core. Registration sha256 and parent blob `a66bb89` are written into each report. Criteria are exactly those registered above. F0, classical, assumed fixture. Reports are not committed (generated output).

| Check | Measured | Registered criterion | Result |
|---|---|---|---|
| a1 controls and floor | A_floor = 2.9e-29 A/m (C1 equilibrium 1.4e-29, C2 reversal 0, C3 solver precision 0; 11 tight re-solves converged) | controls complete | PASS |
| a2 non-vacuity guard | 2.9e-29 A/m | <= 3.3e-5 A/m | PASS |
| a3 mixed bound | max ratio 313.4 (idvg_high[0], Vg = -0.1 V) | <= 1.0 | **FAIL** |
| a4 gaps | 0 of 145 | 0 | PASS |
| b1 internal-voltage Id-Vg, 450 nm | 6.98 % (uncorrected 6.73 %) | <= 10 % | PASS |
| b2 internal-voltage Id-Vg, 900 nm | 3.45 % (uncorrected 3.33 %) | <= 10 % | PASS |
| b3 trend | dev(900) - dev(450) = -3.5 points | <= 0 | PASS |
| c0 fit valid | R_fit = 3.76e-6 ohm m (interior, 24/24 points, max abs ln residual 0.043) | valid | PASS |
| c1 corrected held-out Id-Vd | 11.74 % (Vg 0.5 V, Vd 1.0 V) | <= 10 % | **FAIL** |
| c2 corrected not worse than uncorrected | +0.05 points (uncorrected 11.70 %) | <= 0 | **FAIL** |
| d1 max-gm status | OK, Vth_gm = 0.447 V, fit window 0.6 to 0.8 V | OK | PASS |
| d2 peak margin | window 0.6 to 0.8 V | within 0.2 to 2.3 V | PASS |
| d3 fit residual | 6.3e-4 | <= 0.02 | PASS |
| d4 constant-mobility control | status OK (interior peak, window 0.95 to 1.15 V, Vth_gm = 0.511 V) | AMBIGUOUS | **FAIL** |
| d5 convergence | 102 of 102 | all | PASS |

Reading, without changing any criterion:

- **(a) The residual is not numerical resolution.** The controls give a floor of 3e-29 A/m: equilibrium currents are zero to roundoff, bias reversal and tighter Newton tolerance reproduce Id and Id+Is exactly. The mixed bound therefore reduces to the original relative bound and fails as before. The original relative residual is 0.313 at Vg = -0.1 V; it falls to 4.2e-5 for `abs(Id) >= I0*1e-4`, 1.4e-5 for 1e-3, 1.2e-6 for 1e-2, and 8.2e-9 for `abs(Id) >= I0`. The absolute residual stays at or below 2.2e-9 A/m at 145 points, so it is a deterministic, bias-dependent offset of the contact-current evaluation (not noise); its cause was not diagnosed here.
- **(b) The length series passes, but the internal-voltage correction does nothing.** The uncorrected and corrected deviations are nearly equal (0.2 to 0.3 points apart), because the source and drain extension drops are a few mV. The pass at 450 nm and 900 nm comes from the longer gate (the deviation falls with L, which fits the fixed effective-length offset noted in the frozen diagnosis), not from the correction. These lengths do not show that the 300 nm failure is an access-voltage effect.
- **(c) Access resistance does not explain the Id-Vd mismatch.** The low-field fit gives a small R (3.8e-6 ohm m; at the held-out currents it moves Id by well under 1 %), and the held-out error is unchanged at the Vg = 0.5 V, Vd = 1.0 V worst point. The remaining mismatch there is not a series-resistance effect.
- **(d) The extractor works with the library mobility, but the control assumption failed.** With the Philips surface terms the sweep has an interior gm peak (window 0.6 to 0.8 V) and Vth_gm - Vth_cc = +0.117 V (informational); Id at 1.1 V is 0.546 of the constant-mobility value. The registered control expected the constant-mobility device to stay AMBIGUOUS over 0 to 2.5 V. It does not: with the wider window it also has an interior peak at 0.95 to 1.15 V (Vth_gm = 0.511 V), so a gm maximum exists without mobility roll-off. One untested hypothesis for this peak is inversion-layer screening in the 10 nm film. The frozen result (AMBIGUOUS on the 41-point grid ending at 1.1 V) stands; this extended-window finding means the d4 expectation was wrong and the peak is not attributable to the mobility model alone. Constant-current Vth is 0.3297 V (Philips) and 0.3295 V (constant), against the frozen 0.3294 V.

Implementation notes disclosed (no registered value changed): the Philips fixture uses a Newton iteration cap of 200 and bias bisection depth 9 because DEVSIM's normal-field projection gives an approximate Jacobian (the relative error criterion 1e-10 is unchanged); the doping expression is rewritten as the exactly equal `(1 - tanh)/2` form only when the gate is long enough for `exp` to overflow (900 nm), so the 300 nm record is unchanged. A first b/c attempt stopped at 900 nm on that overflow; its 450 nm result was identical. The GCA table (Vg 0 to 1.3 V, v 0 to 1.0 V, 0.01 V steps) matches direct `id_gca` to 8.3e-8 relative (gate 5e-3). Exploratory Philips probes (single points at 0.5 to 2.5 V) were run before the registered run while developing the fixture; they are not used as evidence.
