# Brief 06: Prior art and positioning

*Read time: ~3 min. Status as of 3 Dec 2026: literature and patent search done (limited web search, not a patent opinion). Full detail: [docs/PRIOR_ART.md](../docs/PRIOR_ART.md); sources: [docs/REFERENCES.md](../docs/REFERENCES.md).*

## Bottom line

Every building block of VTrim already exists. What we did not find is the **combination**: a ferroelectric trim electrode, separate from the logic gate, on one face of each tier of a stacked CFET, used to cancel sense-amp offset. VTrim's value is testing whether that combination works and what it costs. We must not claim to have invented it.

## What already exists

- **CFET** is on industrial roadmaps (imec, Intel, TSMC). Vth is set *at fabrication* (`imec2026mcfet`).
- **FeFETs** shift Vth with retained polarization; this is their basic principle (`mulaosmanovic2021review`).
- **Dual-port FeFETs** already separate a ferroelectric write gate from the read gate, for "tunable analog electronics" (`zhao2023dualport`; Intel patent `sharma2024doublegate`). This is our closest *structure*.
- **A FeFET state used as an offset trim** appeared in an Oct 2026 preprint on a 28 nm voltage-to-time converter (`mattar2026vtc`). This is our closest *function*. The trim sits in the signal gate, the circuit is not a sense amp, and the 10 mV corner result is post-layout simulation.
- **Sense-amp offset trim after fabrication** was shown in 2010 using hot-carrier stress (`kawasumi2010hci`). Industry also trims with body bias (`chan2016bodybias`) and charge-trap transistors (`zeinali2026ctt`).

## Where VTrim fits

> Ferroelectric second gates, ferroelectric offset trims and sense-amp trimming all exist. VTrim asks whether they still work, and what they cost, inside a stacked CFET.

Three questions only VTrim's setting raises:
1. With no buried oxide, can a trim electrode on **one sheet face** still shift Vth enough?
2. Can the n and p tiers be trimmed **independently**, or do they couple (the K matrix)?
3. Does giving up one gate face cost more than the trim gains?

## Do not claim

- "first", "novel", "unique", "patentable", or "nobody has done this";
- "first ferroelectric offset trim" (`mattar2026vtc` exists);
- "better than HCI, CTT or digital calibration" unless shown on the same mismatch samples;
- "permanent", "validated" or "fabrication-ready". This is simulation, and retention is a scenario.

## How we show distinctiveness

- **Lineage slide**: dual-port FeFET + FeFET offset trim + HCI sense-amp trim + CFET → VTrim, with what changes at each step.
- **DX1**: all methods on identical mismatch samples, including labelled surrogates of hot-carrier and digital trim.
- **DX2**: re-trim after drift in both directions, which one-way hot-carrier trim cannot do.
- **DX3**: the tier-coupling K matrix. This is the CFET-specific result.
- **DX4**: the gate-coverage vs trim-range Pareto. This is the honesty figure.
- **DX5** if time allows: trim electrode vs ferroelectric in the signal gate, our main difference from `mattar2026vtc`.

A null result, such as "the penalty outweighs the trim", is valid evidence and should be shown.

## IP note

This is not a patentability search. The guide lets SEMI feature submissions publicly and warns against disclosing material under a pending patent application (p. 7). If patents matter, ask the tech-transfer office **before 24 Jan 2027**.
