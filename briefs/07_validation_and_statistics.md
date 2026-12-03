# Brief 07: Validation and statistics

*Read time: ~3 min. Status 3 Dec 2026: no experiment has run. Fixture-level solver checks pass on synthetic inputs; everything else is planned. Detail: [VALIDATION.md](../docs/VALIDATION.md), [ASSUMPTIONS.md](../docs/ASSUMPTIONS.md), [LIMITATIONS.md](../docs/LIMITATIONS.md).*

## What it is
Three separate questions:
- **Code verification:** does the code solve its equations correctly? We test on problems with known answers, including *manufactured solutions*: pick an answer, derive the input that produces it, and check that the error shrinks at the expected rate as the mesh is refined [Roy 2005, DOI 10.1016/j.jcp.2004.10.036].
- **Solution verification:** is this mesh fine enough? We compare three meshes using the Grid Convergence Index (GCI) [Celik et al. 2008, DOI 10.1115/1.2960953].
- **Statistics:** is a difference between devices real, or luck of the random samples?

True *validation* needs measurements of a real device. VTrim has none, so we say "verified simulation", never "validated design".

## Why it matters for VTrim
The judges reward traceable evidence, and a null result counts (spec §09). An unnoticed mesh error or a hand-picked seed could fake an improvement. So every claim must trace to a run manifest (config hash, seeds, code version) and state its fidelity level. Fixture output is never evidence.

## Key facts (sourced)
- GCI applies a safety factor of 1.25 to three-grid studies [Celik et al. 2008].
- Bounding the 95th percentile with 95% confidence from the sample maximum needs ≥ 59 samples; the 99th percentile needs ≥ 299 [Wilks 1941, DOI 10.1214/aoms/1177731788].
- Zero failures in *n* runs still allows a failure rate of up to about 3/*n* [Hanley & Lippman-Hand 1983, DOI 10.1001/jama.1983.03330370053031].
- Giving every variant the same random samples reduces noise in their difference when outputs are positively correlated [Glasserman & Yao 1992, DOI 10.1287/mnsc.38.6.884].
- Wilson intervals suit success rates better than the textbook "±" formula [Brown, Cai & DasGupta 2001, DOI 10.1214/ss/1009213286].

## What we will do
**Runs today** (synthetic inputs, `is_fixture: true`; 79 tests pass and 5 placeholders are marked as expected failures):
- **Parallel plates:** potential exact to 1e-12 V; field and capacitance within 2%.
- **Two-layer dielectric:** normal D continuous within 2%.
- **V1 field fixture** (no polarization, one permittivity): equal voltages give zero field, trim_n and trim_p fields mirror each other, and charges balance.
- **Meshes:** region areas and terminals are correct, and the E01 preview is labelled as a fixture.

These are not results. VALIDATION.md §2.2 flags tests that are weaker than they look.

**Next:**
- manufactured-solution order tests
- GCI on the coupling matrix K (≤ 2%, spec)
- ferroelectric, inverter and latch sanity checks
- paired Monte Carlo with bootstrap and Wilson intervals, where every failed run is counted, never dropped

## Open questions
- Which "proposed" tolerances will the mentor freeze?
- Who owns the interface freeze (ADR 0002)?
- What mismatch size and global/local split should we assume?
- What primary endpoint and "useful improvement" threshold will we fix before the final runs?
- Can circuit runtimes afford ≥ 299 samples per variant for p99 claims?
