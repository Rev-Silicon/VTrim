# DEVSIM 1D MOS capacitor: numerical verification against analytic theory

**Fidelity: F0 numerics check.** This verifies that DEVSIM 2.12.0 solves 1D Poisson-Boltzmann for a MOS capacitor in agreement with closed-form theory. It is **not device evidence**: every parameter is a synthetic, assumed fixture (`is_fixture: true`, `classification: assumed`) and no result here characterises a real or CFET device.

`tcad/devsim/moscap_1d.py` solves the fixture and releases its DEVSIM device and mesh on success or failure. `tcad/devsim/moscap_analytic.py` evaluates the analytic reference in SI. In WSL, run `uv sync --locked --extra tcad` followed by `VTRIM_REQUIRE_TCAD=1 uv run --locked --extra tcad pytest -q tests/unit/test_devsim_moscap.py tests/unit/test_moscap_analytic.py`.

## Setup
Gate metal at x = 0, SiO2 (5 nm, eps_r 3.9), p-type Si (1 um, eps_r 11.7, Na = 5e22 m^-3 = 5e16 cm^-3, ni = 1e16 m^-3 assumed), ohmic body contact; T = 300 K; phi_m = 4.6 V, phi_i = chi + Eg/2 = 4.05 + 0.56 = 4.61 V (assumed). Unknown is psi, the potential relative to the intrinsic level and the body Fermi level: n = ni exp(psi/Ut), p = ni exp(-psi/Ut) (Boltzmann), Poisson `d/dx(eps dpsi/dx) = -q(p - n + Nd - Na)`, no oxide charge or traps. BCs: body psi = psi_bulk (exact neutral value), gate psi = Vg - (phi_m - phi_i). Graded 1D mesh (0.1 nm at the interface, 274 nodes). Parameters are SI in `MosParams` and cross into DEVSIM's cm system only inside `MosCap1D`. Sign convention: Vg is gate-to-body; n-channel (p substrate) Vth > 0; the mirrored n-substrate device (Nd = +5e22, phi_m = 2 phi_i - phi_m = 4.62 V) has Vth < 0 (signed). Charge: Qg = -Qs.

## Analytic references (derived in `moscap_analytic.py`)
The derivation follows Sze and Ng, *Physics of Semiconductor Devices*, 3rd ed., ch. 4, and Taur and Ning, *Fundamentals of Modern VLSI Devices*, 2nd ed., sec. 2.2. The analytic fixtures in `research/notebooks/transport_reference.py` and `research/TRANSPORT_BENCHMARKS.md` provide a separate comparison. [Reviewed revision of #31](https://github.com/Rev-Silicon/VTrim/tree/ecf7d7ed358251009fba999590a058f88607413c/research)
- Exact PB first integral: `Qs(ps) = -sgn(ps) sqrt(2 eps q Ut [p0(e^-u + u - 1) + n0(e^u - u - 1)])`, u = ps/Ut. The closed form is cross-checked by direct ODE integration (`test_qs_closed_form_matches_ode_integration`).
- `Vg = Vfb + ps - Qs/Cox`, `Vfb = phi_m - phi_i + psi_bulk` (= phi_m - phi_s). Threshold at ps = 2 phi_F: `Vth = Vfb + 2 phi_F - Qs(2 phi_F)/Cox` (exact), plus the depletion approximation for comparison.
- Low-frequency capacitance `C = (1/Cox + 1/Cs)^-1`, `Cs = -dQs/dps`; Cs(0) = eps/lambda_D. High-frequency depletion-approximation Cmin uses Wmax = sqrt(4 eps phi_F/(q Na)).

## Results (measured; tolerances were fixed before the first full run, see the test docstring)
36 gate voltages from -1.5 to 2.0 V (step 0.1 V); DEVSIM C is a central difference of the gate charge (+-1 mV). Extraction of Vfb (zero gate charge) and Vth (ps = 2 phi_F) uses only DEVSIM solves, bisected to 1e-5 V.

| Quantity | Max deviation from analytic | Tolerance | Result |
|---|---|---|---|
| ps(Vg), p-sub | 0.35 mV | 2 mV | pass |
| Qs(Vg) relative | 2.5e-4 | 2% (+ floor) | pass |
| Low-frequency C relative, all points | 4.8e-4 | 2% | pass |
| Vfb | 0.002 mV | 2 mV | pass (-0.40877 V) |
| Vth (ps = 2 phi_F) | 0.005 mV | 2 mV | pass (0.55536 V; depletion approximation 0.55536 V) |
| Cmin: DEVSIM sweep minimum vs exact LF analytic minimum | 1.2% | 2% | pass (see note) |
| Cmin trend: LF min / HF depletion Cmin | 1.11 | >= 0.98 | pass |
| n-substrate mirror: Vth, Vfb sum | < 1e-4 mV | 1 mV | pass (Vth_p = -0.55536 V) |
| n-substrate ps, Q, C vs flipped p | 0 within print precision | 1 mV, 1% | pass |
| Mesh 274 -> 547 nodes: ps, Q, Vth change | 0.26 mV, 1.8e-4, 0.007 mV | 1 mV, 1%, 1 mV | pass |
| Body contact psi minus its imposed psi_bulk | 0 | 0.1 mV | pass |

C/Cox is 0.947 at Vg = -1.5 V and 0.965 at +2.0 V (it approaches but stays below Cox, matching the analytic curve). The Cmin deviation is dominated by the 0.1 V sweep spacing (the minimum falls between grid points); the analytic curve evaluated on the same grid agrees to the pointwise error above. No result failed. The mesh test has two levels only, so it demonstrates stability, not an observed convergence order.

## Limitations
- 1D, equilibrium (quasi-static) only: no source/drain, so no Id, subthreshold swing or DIBL; no high-frequency or transient response (the HF Cmin is the analytic depletion value, not simulated).
- Boltzmann statistics, no Fermi-Dirac degeneracy; full ionisation; no bandgap narrowing.
- No quantum confinement or inversion-layer charge centroid shift (classical charge sits at the interface), which is significant for thin 5 nm class bodies; no polysilicon depletion; no interface traps or oxide charge; semi-infinite-like 1 um body.
- Work function, ni, affinity, gap, doping and thicknesses are assumed values, not measured or literature results, so Vfb and Vth here are numerical test numbers only.
- Agreement with analytic theory verifies the solver, equations and boundary conditions in this limit; it does not validate any VTrim device model.
