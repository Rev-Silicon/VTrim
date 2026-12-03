# Brief 08: Industry relevance

*Read time: ~3 min. Status 3 Dec 2026: research only; VTrim has no results. Full detail: [docs/INDUSTRY_RELEVANCE.md](../docs/INDUSTRY_RELEVANCE.md).*

## What it is
The case that sense-amp offset is a real, costly problem, and what VTrim must show to be taken seriously by industry. Counts for 15% of the score.

## Why it matters for VTrim
Judges want a mismatch-sensitive circuit use case and an honest overhead. If VTrim cannot beat the standard fixes (bigger transistors, auto-zero, trim DAC, redundancy) on cost, the idea is only a curiosity.

## Key facts (sourced)
- Offset must be covered by input signal before a sense amp can decide. In SRAM it raises the needed bitline swing; one 28 nm paper is quoted as 1 mV more offset sigma needing about 10 mV more swing (second-hand quote, check original) [Toronto HYSA paper, Abu Rahma quote, snippet].
- Standard fixes: upsizing by Pelgrom's law [Pelgrom 1989, IEEE JSSC, DOI 10.1109/JSSC.1989.572629], per-read offset sampling (extra phase each read), trim devices (MRAM patent US10726897), redundancy (MIT/ISSCC 2007 deck: sense-amp redundancy gave 5x sensing yield).
- Body bias: patents say the body effect is "virtually absent" in FinFETs. Nanosheet body bias is unverified.
- SRAM share of die: a hypothetical-chip model gives 17.6% (N16) to 28.6% (N3); a worst case of 40% was reported [Tom's Hardware, snippet; not measured data].
- CFET timing: imec says mass production is feasible only from A7 [imec 2025 outer-wall forksheet article]; trade press says about 2033 and possibly not adopted at A7 [Tom's Hardware, 29 Jun 2026]. Intel, Samsung and TSMC showed CFET at IEDM 2023; experts said 7 to 10 years to rollout [IEEE Spectrum].
- Stacked devices have extra variability sources: etch-induced length differences between tiers, thin middle dielectric, CMP control [Semiconductor Engineering, 22 Feb 2024].

## What we will do
- Rank use cases: SRAM sense amps first, ADC/SerDes comparators second, DRAM third; compute-in-memory not yet sourced.
- Report paired offset sigma/p95 before and after trim against B0, B1, B2, V2 and UB, with failures counted.
- Report iso-offset area against an upsized baseline, delay and energy overhead, programming time per die, and retention under explicit drift scenarios.
- Add a group-level trim study to answer "millions of sense amps cannot all be trimmed".

## Open questions
- Which exact sense-amp topology and trim granularity will the demo use?
- Do analog/SerDes blocks even use leading-edge CFET logic? (unverified)
- Is there a measured n-versus-p Vth sigma for a CFET? None found.
- What numerical success thresholds will the mentor freeze?
- Compute-in-memory relevance: no source read yet.
