# Brief 03: Electrostatics and coupling

*Read time: ~3 min. Status 3 Dec 2026: an F1 (fixed-charge) solver runs on synthetic inputs. Polarization and K are not implemented. Detail: [ELECTROSTATICS.md](../docs/physics/ELECTROSTATICS.md).*

## What it is
We solve Poisson's equation (charge → potential) on a 2D cross-section of the CFET.

A ferroelectric with polarization P (C/m²) acts as **bound charge**: +P on one face and −P on the other. The sheet facing the channel shifts the channel potential. Nearby metals (trim electrode, logic gate) **screen** it, i.e. partly cancel it.

The **coupling matrix K** (2×2) gives each tier's threshold shift per unit polarization of each trim segment. The diagonal is the intended trim; the off-diagonal is cross-talk. 1 V·m²/C = 10 mV per µC/cm².

## Why it matters for VTrim
Hypothesis H1 (retained polarization gives a useful, controllable Vth shift) depends on K: small K means no useful trim; a large off-diagonal means n and p cannot be set independently. The **condition number** (largest gain of K divided by its smallest) measures that independence. A large value amplifies errors when K is inverted [Wikipedia, "Condition number", https://en.wikipedia.org/wiki/Condition_number].

## Key facts (sourced)
- Bound charge is −∇·P in the bulk and P·n̂ on surfaces, and D = ε0E + P [Wikipedia, "Polarization density", https://en.wikipedia.org/wiki/Polarization_density].
- The FeFET memory window saturates near 2 × coercive field × thickness at large P [Toprasertpong et al. 2022, IEEE TED, DOI 10.1109/TED.2022.3215667]. Our untested derivation gives a similar trim cap.
- The depolarization field and gate leakage cause short FeFET retention [Ma & Han 2002, IEEE EDL, DOI 10.1109/LED.2002.1015207].
- Harmonic averaging does not converge when the flux is discontinuous [Pan, Xu & Li 2025, arXiv:2502.09413]. The ε∇φ flux jumps at a polarized face, so P goes inside the face flux and D stays continuous.
- Mesh convergence will use Roache's GCI (safety factor 1.25 for three grids) [NASA Glenn, "Examining Spatial (Grid) Convergence", https://www.grc.nasa.gov/WWW/wind/valid/tutorial/spatconv.html].
- DEVSIM, our F2 (carrier transport) candidate, is an Apache-2.0 finite-volume solver [Sanchez 2022, JOSS, DOI 10.21105/joss.03898].

## What we will do
**Runs today** (synthetic dimensions and ε, output tagged `is_fixture: true`):
- *Parallel plate:* potential matches the analytic profile to 1e-12 V. Field and capacitance are within 2% at 1, 2 and 4 subdivisions.
- *Two-layer dielectric:* normal D is continuous within 2%.
- *V1 field fixture:* B0, B1 and V1 meshes build, and V1 is solved with uniform ε. Equal voltages give exactly zero field, the trim_n and trim_p cases mirror each other, and charges sum to zero (1e-10 relative). Run `scripts/e01_fixture.py`.

There are no polarization, K or convergence results yet.

**Next:**
- Add P to the flux; check exact 1D stack formulas and that P = 0 gives no shift.
- Extract K by finite differences, converged to < 2% over two refinements, with singular values, condition number and uncertainty.
- Compare grounded and floating trim (our 1D derivation: floating gives zero effect).
- Label F1 output "gate-equivalent shift", not Vth, because Vth needs F2.

## Open questions
- At read time, is the trim terminal grounded, biased or floating?
- What are the HZO thickness and permittivity, and the interlayer thickness?
- How sensitive is the off-diagonal of K to domain padding?
- When does inversion charge in the channel reduce K?
