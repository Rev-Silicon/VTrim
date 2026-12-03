# Brief 04: Sense-amplifier offset

*Read time: ~4 min. Status as of 3 Dec 2026: method only; no circuit has been simulated. Full detail: [docs/METHODOLOGY.md](../docs/METHODOLOGY.md), Part A.*

## What it is

A **clocked sense amplifier** compares two voltages. On each clock edge it snaps to a full-swing 1 or 0. Its two input transistors are meant to be identical. When they aren't, the circuit has an **input-referred offset**: the input difference at which it outputs 1 and 0 equally often. A signal smaller than the offset can be read wrong.

Our circuit is the **StrongARM latch**: 11 devices, no static power, rail-to-rail outputs, and widely used as a sense amplifier and comparator.

## Why it matters for VTrim

Hypothesis H2 asks whether trimming Vth reduces this offset. In the StrongARM, offset comes mostly from the input pair, so the trim electrode must reach those two transistors. Offset is also our yardstick: we measure it before and after calibration, on the same mismatch samples.

## Key facts (sourced)

- StrongARM offset "arises from primarily one differential pair." In a typical design, mismatch in the latch pairs is divided by about 4 (NMOS) and about 10 (PMOS) when referred to the input [Razavi 2015, IEEE SSC Magazine, DOI 10.1109/MSSC.2015.2418155].
- Vth mismatch variance scales as one over gate area [Pelgrom 1989, IEEE JSSC, DOI 10.1109/JSSC.1989.572629]. Small devices give larger offset, and big devices cost area and power [Kinget 2005, IEEE JSSC, DOI 10.1109/JSSC.2005.848021].
- A double-tail sense amp measured an offset σ of 8 mV (20 samples, 90 nm). Its noise was found by fitting the fraction of "1" decisions to a Gaussian curve. We copy that method for noisy runs [Schinkel 2007, ISSCC, DOI 10.1109/ISSCC.2007.373420].
- Offset trimming already exists. Examples include programmable capacitors [Razavi 2015], a charge-pump loop that cut offset from 13.7 to 1.69 mV (1σ) [Miyahara 2008, A-SSCC], and hot-carrier stress that cut it by 76 mV [Kawasumi 2010, IEEE JSSC, DOI 10.1109/JSSC.2010.2065750]. These are our baselines and prior art.

## What we will build

1. Netlists built step by step (transistor sweep → inverter → latch → StrongARM), each gated by a pass/fail check.
2. **Offset search:** find a + and a − decision, then halve the gap until it is within tolerance, resetting between trials. Every answer carries a status: ok, ambiguous, timeout, no_bracket or nonconverged. A failure is never reported as zero offset.
3. A noisy variant that fits the 50% point.
4. Known-answer tests. For example, raising one input transistor's Vth by δ should shift the offset by about δ.
5. Delay, energy per decision and leakage, measured identically for every variant.
6. A map of which transistor sits in which CFET stack, with trim on the input pair first.

## Open questions

- Can a CFET stack hold an input transistor over an unused or separately gated p-tier? (A + mentor)
- What voltage does the trim electrode see during reads? (B)
- Tolerance, sample time and noise level: freeze these with the mentor.
- Which model cards may we use? The ASAP7 FinFET cards are BSD-licensed; the PTM terms are unclear.
