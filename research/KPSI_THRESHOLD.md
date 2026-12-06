# From polarization to signed threshold voltage

Research proposal for E03 and F2 verification. Numerical examples are assumed
fixtures. The transverse [repository metric](../src/vtrim/electrostatics/coupling.py)
is F1.

## Electrostatics and the threshold derivative

Let $q>0$, $U_T=k_BT/q$, and $V_{GS}=V_G-V_S$ for both polarities. Positive
$P_j$ points from the film toward the channel. Hold source, drain, body,
temperature and the read-terminal condition fixed. Specify the spatial
polarization profile multiplied by each $P_j$.

$$
\mathbf E=-\nabla\phi,\quad \mathbf D=-\epsilon\nabla\phi+\mathbf P,\quad
-\nabla\cdot(\epsilon\nabla\phi)=\rho_f-\nabla\cdot\mathbf P .
$$

The bound sheet charge on a film face adjoining an unpolarized material is
$\mathbf P\cdot\hat n_{\mathrm{out}}$. Uniform polarization gives opposing face
charges and zero volume bound charge. Implement displacement divergence or the
explicit bound charges once. The jump in normal displacement is the free
interface charge.

Define $F_i=\ln(|I_{D,i}|/I_{*,i})$ for a fixed $I_{*,i}>0$. At an isolated,
bracketed root with a nonzero gate derivative, implicit differentiation gives

$$
\frac{\partial V_{th,i}}{\partial P_j}
=-\frac{(\partial_{P_j}\ln|I_{D,i}|)_{V_{GS,i}}}
        {(\partial_{V_{GS,i}}\ln|I_{D,i}|)_P}.
$$

If $\ln|I_{D,i}|=f_i(\psi_i)$ locally, with $f_i'\ne0$ and the same scalar
potential metric $\psi_i$ for both derivatives, the common factor cancels.
Define $K_{\psi,ij}=\partial_{P_j}\psi_i$ in V·m²/C and
$\alpha_{g,i}=\partial_{V_{GS,i}}\psi_i$ in V/V. With a smooth response,

$$
\Delta\mathbf V_{th}=-\operatorname{diag}(\boldsymbol\alpha_g)^{-1}
\mathbf K_\psi\Delta\mathbf P+O(\|\Delta\mathbf P\|^2).
$$

Each row refers to a specified gate sweep. For simultaneous current
constraints with independent gates, solve $d\mathbf V_g=-J_g^{-1}J_Pd\mathbf P$
using the full current-to-gate Jacobian $J_g$, if invertible. A shared logic
gate provides one voltage control. The two V1 polarization columns may be
near-collinear. The V2 column can control at most one first-order combination
of thresholds. Evaluate singular values of the signed threshold map against
numerical uncertainty and the reachable pulse steps.

In thermionic weak inversion, $\ln |I_D|=\ln A+s\psi/U_T$ for a
barrier-equivalent voltage referred to source, where $s=+1$ for electrons
and $s=-1$ for holes. Band edges shift by $-q\,d\phi$. For constant $A$,
the two derivatives have the same polarity factor. A rigid positive potential
change with positive gate leverage decreases signed thresholds for both
polarities. It makes the PMOS threshold more negative and increases its
magnitude. Reverse that reported shift when converting to $V_{SG}$ or
$|V_{th,p}|$. If $A$ varies with gate bias or state, use the full current
derivatives. Mobility, contact/access resistance, leakage paths and changes
in slope can move a constant-current root.

For a scalar step $a$ along a chosen polarization vector, let $F(V,a)=0$
define the threshold. The next term is governed by
$V''=-(F_{aa}+2F_{Va}V'+F_{VV}(V')^2)/F_V$. A centered second
difference $[V(h)-2V(0)+V(-h)]/h^2$ estimates curvature locally.
Test both single-segment and mixed perturbations because screening and
read-bias-dependent state can give mixed derivatives. If a pulse changes the
domain profile or moves the injection bottleneck, extract the roots for the
actual initial and final states. A single linear Jacobian has a validity
window even when the net sheet polarization is known.

```mermaid
flowchart LR
    P["Frozen polarization"] --> Q["Bound charge at film faces"]
    Q --> E["Potential under stated terminal conditions"]
    E --> B["Source barrier and carrier distribution"]
    B --> I["Drain current versus signed VGS"]
    I --> T["Constant-current threshold"]
    E --> M["Transverse area-averaged potential"]
    M --> G["Gate-equivalent shift from Kψ and αg"]
    G -. "Compare independently" .-> T
```

## Screening and the potential metric

For Boltzmann carriers at fixed quasi-Fermi levels,
$\partial_\phi\rho_f=-q(n+p)/U_T$. The linearized Poisson operator gains a
positive reaction term $q(n+p)/U_T$, giving the local Debye length
$\lambda_D=\sqrt{\epsilon U_T/[q(n+p)]}$. Under finite drain bias the quasi-Fermi
levels also respond. Degenerate response requires the differential density of
states. F1 prescribed charge omits this feedback. Screening can reduce both
$K_\psi$ and $\alpha_g$. Their ratio depends on their spatial response.

For parallel thermionic paths with fixed positive prefactor weights $w_k$
summing to one, a candidate metric is
$\psi_\mathrm{eff}=sU_T\ln\sum_k w_k\exp(s\psi_k/U_T)$.
Its derivative weights each path by its fraction of thermionic flux. Use the
along-path injection barrier, including the longitudinal bottleneck.
An area mean gives equal geometric weight to inactive material. It is
plausible if the current-carrying paths respond uniformly or if gate and
polarization perturbations are proportional on those paths. Check faces,
corners, sheets and the source barrier. A shifting bottleneck or slope change
calls for direct extraction.

**F0 manufactured example.** At 300 K, two equal-prefactor paths start at
injection potentials +15 and −15 mV. Polarization adds +12 and −12 mV.
The area-mean shift is zero. For electrons, the log-sum-exp change is
$U_T\ln[\cosh(27\,\mathrm{mV}/U_T)/\cosh(15\,\mathrm{mV}/U_T)]\simeq8.0$ mV.
A spatially uniform gate lever of 0.70 gives a constant-current shift of
about −11.4 mV. The other path dominates for holes and the same log-cosh
increase of current magnitude gives +11.4 mV for PMOS in this fixture.
The two paths move in opposite directions. A rigid positive shift of
both paths would increase electron current and decrease hole current,
and gate compensation would be negative for both signed thresholds.

**F1 linear fixture.** For $\alpha_g=(0.70,0.60)$ and
$K_\psi=\begin{bmatrix}0.40&0.06\\0.08&0.30\end{bmatrix}$ V·m²/C,
$\Delta\mathbf P=(0.02,-0.01)$ C/m² gives (+7.4, −1.4) mV in channel
potential and (−10.57, +2.33) mV in signed gate-equivalent shift.
The n-side input alone gives a −2.67 mV p-side shift.

## Trim read condition

- **Grounded or biased.** Specify the absolute trim voltage and source
  reference. A finite clamp changes screening, logic gain, local HZO field and
  potentially the retained state. Document duration and prior bias. The
  [dual-port FDSOI experiment](https://doi.org/10.1021/acsami.3c07827) provides
  evidence for separate read and program electrodes in a different stack.
- **Floating.** Enforce an equipotential and conserved total free conductor
  charge $Q_f$ across all metal faces, including parasitics. Initialize $Q_f$
  at disconnection. The steady-state condition of zero current leaves the
  charge unspecified. At fixed other biases,
  $0=dQ_f=C_{ff}dV_f+C_{fg}dV_g+Q_{fP}dP$. Eliminate $dV_f$ using
  $C_{ff}^{-1}$ from both the gate and polarization derivatives.
  Leakage can invalidate the isolated-charge condition on long timescales.
- **Series limit.** Set the positive axis from trim to Si. A FE film with
  background capacitance per area $c_f=\epsilon_f/t_f$ and a passive dielectric
  $c_i$ have uniform displacement when the internal free sheet charge is zero.
  Then $V_t-\psi=(D-P)/c_f+D/c_i$, so $D=c_t(V_t-\psi+P/c_f)$ with
  $c_t^{-1}=c_f^{-1}+c_i^{-1}$. At fixed target $\psi$, the gate-equivalent
  shift is $-\Delta D/c_g$. With a fixed $V_t$, $\Delta D=c_t\Delta P/c_f$.
  For a lone isolated plate with no external coupling, fixed face charge
  implies fixed $D$ and zero shift. With an outer-face capacitance $c_x$ to a
  fixed reference, $\Delta D=[c_x/(c_t+c_x)]c_t\Delta P/c_f$.
  In the clamped one-node circuit, the differential screening capacitance
  $c_s=-dQ_s/d\psi$ enters the common denominator $c_g+c_t+c_s$ of both
  derivatives and cancels in their ratio.

```text
               outer-face c_x to fixed reference
                           |
 trim V_t --- [FE, c_f, P →] --- [passive c_i] --- Si ψ --- [logic c_g] --- V_G
                                                    |
                                                 c_s to source
```

**F1 linear fixture.** Given $c_g=0.04$, $c_f=0.03$ and $c_i=0.06$ F/m²
and $\Delta P=0.0012$ C/m², $c_t=0.020$ F/m². The clamped shift is −20 mV.
Floating with $c_x=0$ gives 0 mV and floating with $c_x=0.01$ F/m² gives
−6.67 mV. The results hold for a frozen state. Evaluate the local
depolarization field $(D-P)/\epsilon_f$ and the FE kinetics separately.

## Independent transport verification

1. Reproduce the series limit, both bound-charge signs and integrated charge
   balance. Use the [DEVSIM equations](https://devsim.net/models.html) and
   [terminal commands](https://devsim.net/CommandReference.html).
   For floating trim, solve a bracketed contact-charge root or enforce the
   charge constraint algebraically.
2. With mobile charge at the same threshold read point, extract derivatives
   of the area mean and barrier- or flux-weighted metrics with centered steps.
   Repeat at half step, with reversed states and over gate bias. If
   $\alpha_g$ is comparable to its uncertainty, record a null shift with status.
3. Impose FE charges independently in a source-to-drain transport geometry.
   A transport deck given only the predicted shift tests how the offset
   propagates through the model. A longitudinal cut can supply an independent
   test if it contains the relevant charged interfaces and source/drain
   access. A lateral wall outside that cut calls for a 3D pilot or separately
   verified cross-sectional-to-transport coupling. See
   [ADR 0006, transport dimensionality](../docs/decisions/0006-transport-dimensionality.md)
   for the longitudinal and explicit-charge routes.
4. Extract the signed constant-current threshold with the same reference
   perimeter and fixed target for all variants. Compare the direct shift with
   each metric at low and operating drain bias, with body bias and temperature
   recorded. Use $P=0$, individual segments, mixed signs, and larger steps to
   probe curvature. Repeat across mesh and gate steps. Report the residual,
   uncertainty, slope and current at equal overdrive. Freeze an absolute plus
   relative mapping tolerance before making a downstream claim. Thresholds
   without a converged bracket remain null with a status. See
   [compact-model extraction](../docs/physics/COMPACT_MODEL.md) and
   [Bazigos et al.](https://doi.org/10.1109/TED.2011.2164080).
