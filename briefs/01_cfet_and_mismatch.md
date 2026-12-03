# Brief 01: CFETs and mismatch

*Read time: ~3 min. Status 3 Dec 2026: literature only; VTrim has no mismatch results yet. Detail: [COMPACT_MODEL.md](../docs/physics/COMPACT_MODEL.md).*

## What it is
A **CFET** (complementary FET) stacks an n-type transistor on a p-type one, so a CMOS pair fits in one footprint.

* Each device uses **nanosheets**: thin silicon ribbons wrapped by the gate (**gate-all-around**, GAA).
* A **middle dielectric isolation** (MDI) layer separates the two tiers.

**Mismatch** is the random difference between two transistors drawn identically. It shows up mostly in **threshold voltage** (Vth), the gate voltage at which a transistor turns on.

## Why it matters for VTrim
A sense amplifier compares two inputs using a matched transistor pair. Their Vth mismatch becomes an input **offset**, a built-in bias toward one decision. CFET tiers can have separate gate and Vt-setting steps, which adds variation specific to each tier. VTrim asks whether a trim applied after fabrication can cancel the offset.

## Key facts (sourced)
- imec expects monolithic CFET to follow the outer-wall forksheet at the A7 node. MDI isolates the top and bottom gates, so each tier can have its own Vth [imec 2026, "Performance boosters scale monolithic CFET", https://www.imec-int.com/en/articles/performance-boosters-scale-monolithic-cfet-across-multiple-logic-technology-nodes].
- TSMC built nFET-on-pFET CFETs at 48 nm gate pitch with Lg ≈ 15 nm and over 90% survival. The n and p wafers were processed separately with simplified Vt tuning, and a multi-Vt flow is "under development" [Liao et al. 2023, "CFET Demonstration at 48nm Gate Pitch", IEDM, https://mys.mapyourshow.com/mys_shared/iedm23/handouts/29-6_Wed_29111.pdf].
- CFET channels are about 11–25 nm wide and "only a few nanometers thick" [Peters 2026, "CFETs Forge Better Connections", https://semiengineering.com/cfets-forge-better-connections/].
- Forksheet dielectric walls are 8–10 nm (inner) or about 15 nm (outer) thick. The wall replaces one gate side, as in our B1/V1 geometry [imec 2025, "Outer wall forksheet", https://www.imec-int.com/en/articles/outer-wall-forksheet-bridge-nanosheet-and-cfet-device-architectures-logic-technology].
- A TCAD *simulation* of a GAA nanosheet CFET (W 16 nm, T 5 nm, Lg 16 nm, with an assumed 10% geometry sigma) gave Vth spreads of 4.9% (n) and 6.1% (p). Work-function fluctuation dominated in n and sheet thickness in p [Kola & Li 2025, Nanomaterials, DOI 10.3390/nano15171306].
- "Dopant-free channel and low-variability work-function metals would reduce the variations in the threshold voltage" [IRDS 2023, More Moore, https://irds.ieee.org/images/files/pdf/2023/2023IRDS_MM.pdf].
- Mismatch sigma scales as 1/√(gate area), so small devices match worst [Pelgrom et al. 1989, "Matching properties of MOS transistors", DOI 10.1109/JSSC.1989.572629].

## What we will do
- Sweep sheet dimensions instead of picking a fabrication node.
- Compare B0 (gate on four sides) with B1 (gate on three sides plus a passive wall) to isolate the cost of the wall.
- Inject mismatch per transistor with an explicit covariance, reusing the same samples across variants (E08, the paired Monte Carlo experiment).
- Report n and p shifts separately, with signed Vth (Vth,p < 0).

## Open questions
- Which mismatch sources apply, and with what sigmas? None are sourced for CFET pairs yet.
- Should n sit over p, or p over n? Should the gate be shared or split?
- Is the systematic offset between tiers large compared with random mismatch?
- The IRDS ground-rule tables are images, so their dimensions have not been extracted.
