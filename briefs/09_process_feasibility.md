# Brief 09: Process feasibility

*Read time: ~3 min. Status 3 Dec 2026: a plausible flow with explicit unknowns, not a validated process. Full detail: [docs/PROCESS_INTEGRATION.md](../docs/PROCESS_INTEGRATION.md).*

## What it is
A discussion of where the HZO trim wall could enter a CFET process, whether the temperatures fit, how the trim electrode would be wired, and what could go wrong. Counts toward the 20% feasibility score.

## Why it matters for VTrim
Reviewers will ask "could this be built?" We cannot say yes. We can show we know the constraints, the unknowns and what we would check first.

## Key facts (sourced)
- imec's outer-wall forksheet forms its SiO2 dielectric wall late (after source/drain epitaxy, finished by the replacement metal gate step), about 15 nm wide [imec, 11 Jun 2025, VLSI 2025]. This is our closest analogy for a late "wall" step.
- Thermal budget: sequential CFET top tier and layer transfer must stay about 500 C or below, while a normal top-tier gate stack wants about 900 C [imec, 16 Jun 2022]. Monolithic CFET keeps the standard CMOS flow, so added materials must fit it [Semiconductor Engineering, 22 Feb 2024].
- Low-temperature HZO: a 400 C furnace treatment gave ferroelectric 5 to 20 nm films in one study [Fraunhofer, snippet]. A 2025 conference abstract reports about 30 uC/cm2 after 300 to 400 C anneals (snippet; check unit). Sub-5 nm HZO with an interface layer targets the 400 C BEOL limit [Yu et al., IEEE TED 2023, DOI 10.1109/TED.2023.3270397].
- Programming voltage versus reliability: the interface layer under HZO sees a large field when polarization flips. One preprint with 8 nm HZO and 1 nm SiO2 used plus/minus 3.5 V pulses and found trap generation at the first switch [Ravikumar et al., arXiv:2601.21107, not peer-reviewed as checked].
- Routing is already tight in CFET: Intel reported that wiring the stacked devices uses up much of the area gain, and bottom devices are contacted from the backside [IEEE Spectrum, IEDM 2023].
- In V1 the ferroelectric is not in the logic gate stack, so the logic gate sees normal voltages.

## What we will do
- Present the flow as a hypothesis: wall-last, HZO after all high-temperature steps, crystallized at 400 C or below.
- Compare four trim-contact options (dedicated, shared, backside, test-only) with a terminal-count proxy, not extracted area.
- Sweep isolation thickness against programming voltage (E01) to bound the dielectric stress.
- Keep wake-up, trapping, retention and read disturb as labeled scenarios, with no lifetime claim.
- Consider write-once trim and group-level trim as extensions (not yet adopted).

## Open questions
- Can ALD HZO and an electrode be deposited in a narrow, tall wall trench? Unverified.
- Does later top-tier heating (sequential flow) change retained polarization? Unverified.
- Can programming use logic supplies, or is a charge pump needed?
- Does a trim terminal fit the backside network?
- A mentor with process experience must review the flow before we state it in slides.
