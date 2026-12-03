# Brief 05: Calibration loop

*Read time: ~4 min. Status as of 3 Dec 2026: algorithm design only; nothing has run. Full detail: [docs/METHODOLOGY.md](../docs/METHODOLOGY.md), Part B.*

## What it is

A **program-and-verify loop**. Measure the sense amplifier's offset. If it is too large, send one bounded voltage pulse to a trim electrode, then measure again. Repeat until the offset is within tolerance or a limit is reached. It is like tuning a guitar: pluck, listen, turn the peg a little, listen again.

## Why it matters for VTrim

Hypothesis H2 says the trim must work "under a bounded pulse budget", and the controller decides how that budget is spent. The spec also sets an integrity rule: the controller may use only **measured offsets** and its own past pulses. It never sees the hidden simulated mismatch, the true K matrix or the true polarization. Anything that peeks is an "oracle", allowed only as a clearly labeled upper bound.

## Key facts (sourced)

- NAND flash uses **incremental step pulse programming (ISPP)**: each pulse is a fixed step higher than the last, with a verify after each one. The average Vth shift per pulse is almost equal to the step, so the last step sets the final error [Paolucci 2015, IEEE TED, DOI 10.1109/TED.2015.2414711]. The original scheme is [Suh 1995, IEEE JSSC, DOI 10.1109/4.475701].
- An industrial sense-amp trim loop steps a body-bias code upward until a "done" check passes, and flags amplifiers that never pass [US 9,384,791 B1, Altera].
- A comparator can calibrate itself from its own 1/0 decisions, with its inputs shorted, by driving a charge pump [Miyahara 2008, A-SSCC].
- **Closest prior art:** a 2026 preprint uses a FeFET's programmed multilevel state as a nonvolatile offset trim in a voltage-to-time converter, reaching offset within 10 mV across corners *in simulation* [Mattar et al. 2026, arXiv:2610.05016]. It is not a sense amp and has no separate trim electrode, but we must cite it and not claim to be first.

## What we will build

1. **Coarse-to-fine ISPP controller.** Ramp the pulse amplitude in the correcting direction. If the offset overshoots (changes sign), reverse direction and shrink the step. Stop on success, pulse limit, saturation (trim range used up), no improvement, or simulator failure.
2. **Coordinate search** for two electrodes (V1): use one until it stalls, then switch to the next.
3. **Budgets** on pulse count, amplitude, duration and total exposure, all enforced in code.
4. **Verify** with no pulse active and at the read bias, using a fresh, independent measurement.
5. **Oracle bounds**, labeled non-physical, that split the leftover error into "controller could do better" and "trim physics limit".
6. **Tests**, including a leak test: two samples with identical measurements must receive identical pulses.

## Open questions

- After a failed verify, retry or stop? (needs an ADR)
- Is K well-conditioned enough for separate n/p trimming? (E03)
- Interface v0.1 ([ADR 0002](../docs/decisions/0002-interface-v0.1-freeze.md)) is still proposed. Our extra stop reasons (`exposure_limit`, `measurement_invalid`, `verify_failed`) need approval.
- Should we also test decision-only calibration, which is closer to how a real chip would do it?
