# Brief 02: HZO ferroelectrics (the trim material)

*Read time: ~3 min. Status as of 3 Dec 2026: literature review only; VTrim has run no simulations. Full model spec and references: [docs/physics/FERROELECTRIC.md](../docs/physics/FERROELECTRIC.md). Candidate values: `research/parameter_registry.csv`.*

## What it is

Hf0.5Zr0.5O2 (**HZO**) is a CMOS-compatible oxide. In films around 10 nm thick it is **ferroelectric**: it keeps an electric polarization pointing "up" or "down" with no power applied, and a strong enough field (the **coercive field**) flips it. A real film is made of many small regions (**domains**, modelled at about 10 nm [Wang 2020]) that flip separately. That makes in-between, **partial** states possible.

## Why it matters for VTrim

The trim wall's retained polarization is the knob that shifts Vth after fabrication. We need enough switchable polarization for **range**, partial states for **fine steps**, and a state that **survives** reads, logic activity and heat.

## Key numbers (sourced ranges)

These are other groups' capacitors, not VTrim results.

- **Remanent polarization:** typically 10–40 µC/cm² [Mulaosmanovic 2021]. 2Pr ≈ 28 µC/cm² for 10 nm TiN/HZO/TiN [Koroleva 2022].
- **Coercive field:** 0.8–2.0 MV/cm [Park 2018]. About 1.5 MV/cm for TiN/HZO/TiN [Koroleva 2022].
- **Permittivity** (non-switching part): about 30 [Koroleva 2022].
- **Speed vs voltage:** one 8 nm film fit gives τ∞ = 236 ns and E_a = 2.42 MV/cm [Alessandri 2018]. Our arithmetic from that fit: about 2.1 MV/cm switches a 1 µs pulse, about 1.4 MV/cm a 1 ms pulse.
- **Endurance:** about 4×10⁸ cycles to breakdown at 3 MV/cm [Koroleva 2022]. That is far more than a trim needs.
- **Heat:** 7 nm HZO becomes antiferroelectric, losing its memory, at about 120 °C. For 11 nm the transition is at about 180 °C [Nam 2026].

## What we will model

A **multi-domain relay model**: P = Σ wᵢ·P_s·sᵢ. Each domain flips when the *local* field acts long enough (nucleation-limited switching). The local field comes from our electrostatics solver, not from voltage ÷ thickness. The model has deterministic and seeded-random modes, exact save/reload, and an optional Landau–Khalatnikov cross-check. Retention, imprint, fatigue, read/logic disturb and temperature are **switchable scenarios** with explicit parameters, never lifetime predictions.

## Biggest risks

1. **Depolarization.** The dielectric between the HZO and the channel creates a field that opposes the stored state. In FeFETs it is comparable to the coercive field [Mulaosmanovic 2021], and it can erase scaled devices one domain at a time [Wang 2020].
2. **Few domains** on a small nanosheet face give coarse, jumpy trim steps.
3. **Thin films may stop being ferroelectric** at operating temperature [Nam 2026].
4. **Wake-up.** Fresh films behave differently from the cycled films behind most published numbers.
5. **Logic-gate swings** may slowly disturb the trim.

## Open questions

- What HZO thickness, electrode metal and anneal will the trim wall use?
- Is the trim terminal grounded or floating during normal operation?
- Will the team accept ADR 0002? Exact retention and disturb modelling needs it.
- Which switching-kinetics data set, and at what fit temperature, do we freeze?

**Sources:** Alessandri 2018, IEEE EDL, 10.1109/LED.2018.2872124 · Koroleva 2022, ACS Omega, 10.1021/acsomega.2c06237 · Mulaosmanovic 2021, Nanotechnology, 10.1088/1361-6528/ac189f · Nam 2026, Nano Lett., 10.1021/acs.nanolett.6c00781 · Park 2018, MRS Commun., 10.1557/mrc.2018.175 · Wang 2020, IEDM, 10.1109/IEDM13553.2020.9372098. Full titles are in FERROELECTRIC.md, Sources.
