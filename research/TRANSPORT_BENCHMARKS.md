# Independent transport benchmarks

These analytical fixtures verify solver equations and extraction. All
numerical inputs in the accompanying script are assumed. Use the existing
[validation matrix](../docs/VALIDATION.md) for project-level checks.

```powershell
python research/notebooks/transport_reference.py
uv run --locked pytest -q tests/physics/test_transport_reference.py
uv run --locked python research/notebooks/plot_transport_reference.py
```

![Analytical reference curves for MOS gate charge, transfer and output current, and slab screening](notebooks/transport_reference.png)

## Reference equations and SI values

**F1 MOS capacitor.** Use a semi-infinite neutral p-type substrate with
$p_0=10^{23}$ and $n_0=10^9$ m⁻³, 300 K, fully ionized acceptors,
Si relative permittivity 11.7, and 4 nm of $k=3.9$ oxide. Set fixed charge
and interface traps to zero. With $u=\psi_s/U_T$, integrate
Poisson–Boltzmann from neutral bulk ($E=\psi=0$):
$Q_s=-\operatorname{sgn}(u)
\sqrt{2\epsilon_s q U_T[p_0(e^{-u}+u-1)+n_0(e^u-u-1)]}$.
Then $V_G-V_{FB}=\psi_s-Q_s/C_{ox}$,
$C_{ox}=8.6328\times10^{-3}$ F/m² and the quasi-static capacitance
is $d(-Q_s)/dV_G$. At flat band its value is
$(C_{ox}^{-1}+\lambda_D/\epsilon_s)^{-1}$. Expect accumulation at
$\psi_s=-0.1$ V, depletion at +0.2 V, and the $n_s=p_0$ criterion at
$\psi_s=0.83337$ V, $V_G-V_{FB}=1.02604$ V. In quasistatic inversion
majority and minority charge follow the sweep. A high-frequency reference
uses the incremental depletion response with the inversion charge held
fixed. Use a thick enough substrate to approximate the neutral boundary,
and compare C–V from differential terminal charge with appropriate small
signal and frequency. [Pao and Sah](https://doi.org/10.1016/0038-1101(66)90068-2).

**F0 long-channel MOSFET.** In strong inversion use the gradual-channel
integral with $s=+1$ for n, $s=-1$ for p,
$u_g=\max[0,s(V_{GS}-V_T)]$, and $v=\min(sV_{DS},u_g)$.
$I_D=s\mu C_{ox}(W/L)(u_gv-v^2/2)$ for $sV_{DS}\ge0$.
The fixture uses $W/L=2$ and constant mobility (0.05 n and 0.02 p m²/(V·s)).
Check the linear slope, square-law saturation, both current signs, and
$I_D=0$ at $V_{DS}=0$. Compare the strong-inversion points well above
threshold. Separately, the weak-inversion fixture uses
$|I_D|\propto\exp[s(V_{GS}-V_T)/(1.2U_T)]$, about 71.43 mV/dec at 300 K.
It tests gate-sweep extraction without joining the weak and strong
approximations into a single transport model. The constant-current
criterion is an assumed 10 nA and the signed roots are +0.35 and −0.37 V.
Log interpolation is exact for this synthetic exponential. The test suite
also checks convergence on a curved transfer curve.
Keep sweep direction, width/perimeter normalization, $T$, $V_{DS}$ and
$V_{BS}$ explicit. Compare fixed-drain thresholds across polarization at
a common current target. Comparing targets at different drain biases for
DIBL needs a stated method. [Pao and Sah](https://doi.org/10.1016/0038-1101(66)90068-2) ·
[Bazigos et al.](https://doi.org/10.1109/TED.2011.2164080).

**F1 mobile screening and mesh.** For equal small face potentials on a
slab of length $L=6\lambda_D$, the linearized Boltzmann solution gives
center/face potential $1/\cosh(3)=0.09932793$. With the capacitor fixture's
bulk densities, $\lambda_D=12.9288$ nm. Use $\pm0.1$ mV face excitation
and halve it to check linearization. A fixed-charge control gives unity.
For $N$ uniform intervals, the centered discrete operator substitutes
$\theta=\mathrm{acosh}[1+(L/N\lambda_D)^2/2]$, so its center ratio is
$1/\cosh(N\theta/2)$. The 8/16/32 sequence yields observed order 1.963
and fine GCI 0.558%. This verifies the arithmetic on a known stencil.
A simulator can have a different convergence order with other elements
or interfaces. [Roache](https://doi.org/10.1115/1.2910291).

**F1 FE bound charge.** A 10 nm FE film ($k=30$) in series with 2 nm passive
oxide ($k=3.9$) between clamped zero-volt electrodes has $D=0.00393939$
C/m² for $P=+0.01$ C/m². The FE field is $-2.282\times10^7$ V/m and
the oxide field is $+1.141\times10^8$ V/m. The two signed free terminal
charges per area are $+D$ and $-D$. Integrate the fields across the
stack to recover zero net voltage. Reverse $P$, then set $P=0$. Check
continuity of $D$, the jump in $\epsilon E$ and the two surface signs.
Use a grounded reference and separately check a floating electrode at
specified net charge. Use per-unit-length quantities for a 2D transverse slice.

## Proposed simulator gates

Tolerances below are initial **assumed verification tolerances**. Freeze
solver, floor and geometry with the fixture before recording a result.
Tighten them when the smallest effect or budget to be evaluated requires it.

| Benchmark | Acceptance criterion |
| --- | --- |
| MOS capacitor | Across accumulation, depletion and quasi-static inversion, surface potential within 2 mV of the analytical point; charge and differential capacitance within 2% of the reference (scale by max reference magnitude near zero). $C$ approaches $C_{ox}$ in strong accumulation and quasi-static inversion. Gate and semiconductor charge balance, including any back conductor flux. |
| Long-channel MOSFET | Double $L$ at fixed cross-section until $|I_D| L$ and $V_T$ approach stable values. In a constant-mobility charge-sheet-compatible fixture, compare linear conductance and strong-inversion saturation current within 5% outside the near-threshold crossover. Confirm Ohmic slope as drain bias tends to zero. Preserve asymmetric n/p mobilities. |
| Id–Vg and Id–Vd | Check both polarities and several low/high signed biases against the corresponding fixture. Report Id, $g_m$, and $g_{ds}$ in the declared fitted region. At fixed gate overdrive in the ideal strong-inversion fixture, $|I_D|$ increases up to saturation. Include linear plots and log-magnitude plots with a recorded current floor. |
| Threshold | Recover the synthetic reference roots within 0.1 mV. Halving gate step and changing the bracket endpoints should alter a converged real-device extraction by at most a proposed 1 mV. Reject missed brackets, wrong current sign and ambiguous crossings. Parameterize a separate extraction tolerance for paired shifts. |
| Screening | Center ratio within 2% of the analytical mobile-charge slab and unscreened response within 2% of unity. Flip sign and sweep $L/\lambda_D$. Compare both gate leverage and polarization leverage at the same bias. |
| FE charge | Fix $P$ in the field solve. Check both field values, displacement continuity and terminal charges within 2% against the stack. At symmetric zero voltages the changes are odd in $P$. Check the jump in $\epsilon E$ and enforce one charge representation. |
| Mesh | Use at least three interface-aligned levels and actual spacing ratios. For the uniform screening fixture target observed order 1.8–2.2 and fine GCI ≤2%. For device metrics, apply the repo's monotone/asymptotic GCI gate to $K_\psi$, gate leverage and transport thresholds/shifts. Normalize each quantity by its own signal scale and use a declared absolute floor for near-zero shifts. Keep numerical tolerance smaller than physical mapping tolerance. |
| DC current | Check equilibrium drift/diffusion cancellation and current in a uniform n-type slab with $n=10^{23}$ m⁻³, $\mu=0.05$ m²/(V·s), $L=1$ μm and 25 mV. The Ohmic magnitude is $2.0027\times10^7$ A/m². Require 2% agreement and a signed terminal residual $|\sum I_t|$ within $10^{-4}$ of max conducting $|I_t|$ plus a solver-derived absolute floor. Also compare plane-integrated longitudinal total current at multiple positions. |
| Charge and transient conservation | Check $\sum Q_\mathrm{metal}+\int\rho_f\,dV=0$ for a closed or zero-external-flux volume, including interface free charge. Use outward displacement flux for open faces. Require normalized residual ≤$10^{-4}$ using total absolute free charge as scale plus a documented floor. For transients include displacement consistently. For conduction-only, outward-positive flux obeys $\sum I_\mathrm{cond,out}=-dQ_\mathrm{volume}/dt$. With total current at the same closed surface, test signed sum zero and compare integrated current when halving the time step. |

For a nonlinear FE device, separate gate-step, mesh, time and solver
errors from model discrepancy. A successful analytic fixture result is
F0/F1 verification evidence. Each backend comparison should record mesh,
contact definitions, signal normalization, model fidelity and failure status.
[DEVSIM contact charge and current](https://devsim.net/CommandReference.html).
