# Trim injection on the ASAP7 BSIM-CMG path: DELVTRAND verification (Q-CIR-01)

Status: **F1 predictive-PDK card, relative only.** ASAP7 is a FinFET predictive PDK (not CFET, R-09), run on the
BSIM-CMG 111.0.0 OSDI build. Nothing here is experimental validation. Tier 2 evidence (assumption A-065), awaiting
the project lead's approval.

## Question and decision

Q-CIR-01: can `DELVTRAND` be set per instance in ngspice, and what are the signs for n and p? Decision (orchestrator
judgement, recorded as A-065): a trim enters the card as a threshold shift through the BSIM-CMG instance parameter
`DELVTRAND` if the OSDI build accepts it as an instance parameter. Fallback: a series gate-voltage offset source,
labelled "DC-equivalent only".

## Method

`tcad/compact/verify_delvtrand.py` (uses `vtrim.circuit.asap7`), run on Ubuntu 22.04 (WSL2), ngspice 45.2, the
`bsimcmg.osdi` of [`OPENVAF_BSIMCMG.md`](OPENVAF_BSIMCMG.md), ASAP7 TT cards at commit
`58d72c9d291e186a77468586ab0c43d8a21eda6a` ([`ASAP7_BSIMCMG.md`](ASAP7_BSIMCMG.md)). Device: RVT, one fin,
source and bulk at 0, |Vds| = 0.05 V, 25 C. Vth: the same constant-current criterion as #69, `k = 100` (|Id| =
100 nA x Weff/L, Weff = 70.5 nm, L = 21 nm), log-linear interpolation, **signed** (Vth_p < 0, ADR 0005). The raw
parameter is swept over -100 mV .. +100 mV in 25 mV steps (9 points) and `dVth_extracted = Vth(param) - Vth(0)`
is fitted linearly. The raw value is written without any sign mapping (`Device.raw_V`). Full output:
[`asap7_delvtrand_report.json`](asap7_delvtrand_report.json).

## Result

`DELVTRAND` is accepted as an instance parameter: the extracted threshold moves, and the only ngspice warnings are the
four known ignored card parameters (`version`, `coremod`, `capmod`, `nseg`), none naming `DELVTRAND`.

| Handle | Device | Vth(0) (V) | Slope dVth_extracted / param (V/V) | Intercept (mV) | Max abs residual of a linear fit (mV) | dVth at param = -100 / -50 / +50 / +100 mV (mV) |
|---|---|---|---|---|---|---|
| `DELVTRAND` | n (nmos_rvt) | +0.3014 | **-1.0000** | 4e-7 | 5e-7 | +100.0 / +50.0 / -50.0 / -100.0 |
| `DELVTRAND` | p (pmos_rvt) | -0.2992 | **+1.0000** | 1e-6 | 2e-6 | -100.0 / -50.0 / +50.0 / +100.0 |
| series gate source | n | +0.3014 | **-1.0000** | 0 | 6e-14 | +100.0 / +50.0 / -50.0 / -100.0 |
| series gate source | p | -0.2992 | **-1.0000** | 0 | 6e-14 | +100.0 / +50.0 / -50.0 / -100.0 |

(Series source: gate seen by the device = Vg + Vs, with Vs the raw value.) Both handles are linear to numerical
precision over the whole range; the residuals are below 3e-6 mV. The exactness is expected: the BSIM-CMG source
adds `DELVTRAND` directly to the gate drive (COMPACT_MODEL.md, `bsimcmg_body.include`), so this shows the plumbing
and the sign, not a device property.

## Sign convention against ADR 0005 (Vth signed, Vth_p < 0)

- **n:** `Vth_new = Vth_old - DELVTRAND`.
- **p:** `Vth_new = Vth_old + DELVTRAND` (signed). A positive `DELVTRAND` moves Vth_p toward zero, so it lowers
  |Vth_p|, as for n it lowers |Vth|.
- Hence the VTrim mapping from the signed shift `dVth` (`Vth_new = Vth_old + dVth` for either polarity) is
  **`DELVTRAND = -polarity * dVth`** (polarity +1 n, -1 p). The sign differs between n and p: a single sign for both
  would flip one device. It is implemented in `vtrim.circuit.asap7.delvtrand_for` and pinned by unit tests.
- Series source: `Vs = -dVth` for both polarities (`series_for`).
- E04 recovers the injected signed shift through this mapping (slope 1.00 for both polarities, Vth_p stays negative).

## Limits

- The p-type result is for ASAP7 `pmos_rvt` on the 111.0.0 model only. `delvto` of BSIM3/BSIM4 is not tested.
- `DELVTRAND` shifts the threshold by adding to the gate drive. Charges and capacitances that depend on the
  effective gate drive follow it. The series source also moves the gate-referenced overlap and fringe capacitances,
  which a real fixed-charge shift would not, so **series_gate is DC-equivalent only**. The size of that difference in
  transients was not compared in this change.
- The shift is exact in this model by construction; it says nothing about whether a real polarization shift acts as a
  pure gate-drive offset (ADR 0003 A7, A-058).
- The verification above is single card, single corner (TT), one bias (|Vds| = 0.05 V), RVT, one fin; FF and SS are checked for slope and for E04/E05 behaviour in the corner section below.

## Smoke results in E04, E05 and E10 (F1 predictive-PDK card, relative only)

All runs: ASAP7 RVT, TT, 25 C, VDD = 0.7 V (Clark 2016), ngspice 45.2 on the shared WSL host. Raw outputs:
[`asap7_e04_smoke.json`](asap7_e04_smoke.json), [`asap7_e05_smoke.json`](asap7_e05_smoke.json),
[`asap7_e10_overhead_smoke.json`](asap7_e10_overhead_smoke.json). Smoke only; no sweep of the assumed inputs. `asap7_e05_smoke.json` is the first run (before A-067) and keeps the failed -50 mV n-only case as nulls with their statuses; the post-fix values are in `asap7_corners_smoke.json` (TT column).
The numbers below are relative to the zero-shift point of the same card. **The capmod caveat applies to every delay and
energy number** (the cards set a 107-only `capmod = 0`; 111 includes the accumulation charge; the size of the effect is
not quantified, [ASAP7_BSIMCMG.md](ASAP7_BSIMCMG.md)).

**E04** (1 fin, signed shift -50..+50 mV, |Vds| = 0.05 V for Vth; Ion at |Vgs| = |Vds| = 0.7 V; Ioff at Vgs = 0, |Vds| = 0.7 V).
Extracted shift vs injected: slope 1.0000 for n and p, residual < 1e-9 V, all metric statuses `ok`. Ioff at zero shift:
n 15.5 pA, p 16.3 pA (per fin; the same as #69).

| signed dVth | n Ion | n Ioff | p Ion | p Ioff |
|---|---|---|---|---|
| -50 mV | x1.141 | x4.24 | x0.839 | x0.147 |
| -25 mV | x1.072 | x1.91 | x0.921 | x0.385 |
| +25 mV | x0.926 | x0.647 | x1.077 | x2.57 |
| +50 mV | x0.850 | x0.493 | x1.150 | x6.71 |

**E05** (2 fins, load 1 fF assumed, offsets -50..+50 mV; re-run after the fix of the next section, TT). Switching point at
zero offset 0.3474 V (unchanged by the fix). Switch-point shift per mV of shift (5-point fit): n only 0.554, p only 0.446,
both devices 1.000 (n up and |p| down push the point the same way, V-E05-3). The earlier smoke fitted n only on 4
points (the -50 mV point was a failure); with it, n only at -50 mV gives a switching point of 0.3196 V (-27.8 mV).
Delay relative to the zero point: +50 mV on Vth_n: tphl x1.158, tplh x1.001; -50 mV on Vth_n: tphl x0.877, tplh x1.000;
+50 mV signed shift of p (|Vth_p| lower): tplh x0.875, tphl unchanged. Absolute delays at zero offset: tphl 8.62 ps,
tplh 9.82 ps. All 15 cases converged (every metric status `ok`).
During development, runs on a heavily loaded host also hit the 180 s timeout on many transients (status `timeout`);
those runs were repeated with a 900 s limit and are not in the results.

### Diagnosis of the E05 n-only -50 mV failure (A-067)

Symptom (kept as a status in the first smoke): non-monotone VTC with Vout up to 0.75 V at Vin = VDD = 0.7 V, and a
`nonconverged` transient. Findings, all on the same ASAP7 TT RVT 2-fin inverter, ngspice 45.2:

| check | result |
|---|---|
| VTC sweep step 5, 2.5, 1 mV (and 12.5 to 100 mV) | same failure at every step; not a step effect |
| ngspice options: `gmin` 1e-9 and 1e-12, `gminsteps=0 srcsteps=0`, `itl1 = itl2 = 500`, `method=gear` | all still fail; only a tighter `reltol`/`abstol`/`vntol` changed the wrong answer (max 0.6 V), still non-physical |
| series-gate injection (`mode=series_gate`) at the same -50 mV | fine (monotone, 0 to 0.7 V) |
| reverse sweep (Vin from VDD to 0) at the same circuit | fine |
| the solution itself | Vout = Vin + 0.05 V at every Vin (also at Vin = 0, Vout = 0.05 V with the PMOS on), and I(Vdd) = -8.6e6 A, a non-physical root of the device equations; the DC operating point of the first point is the culprit and the sweep continues from it |
| nearby shifts | DELVTRAND = 0.0499, 0.0500001, 0.0501, 0.0505, 0.055 V all give the correct VTC; 0.0499999 and 0.05 V fail; so the bad window is narrower than 1e-7 V |
| scan of DELVTRAND on n and p, -0.12 to +0.12 V in 5 mV steps plus 10 mV multiples, 50 mV Vin step, 2 fins | 3 isolated failures out of 98 circuits: n at DELVTRAND = +0.05 V, p at -0.01 V and p at +0.1 V (the two p cases were flagged only on the 50 mV Vin step; at the 5 mV step they give Vout <= 0.7 V and |I(Vdd)| of 3 and 8 uA) |
| other fin counts at the same n shift | 1, 3 and 4 fins fine |
| both devices shifted by the same -50 mV | fine |

Conclusion: **numerical, not physical.** A physical limit would be smooth in the shift (a lower Vth_n only moves the
switching point down by about 28 mV, as the neighbouring 25 mV and 60 mV points show); this failure exists at a single
value, produces an output above the supply and a supply current of 1e7 A, and disappears with the series-gate source,
with a downward sweep and with a Vout start hint. The root cause inside the Verilog-A model (it is isolated in
`DELVTRAND` and hits where the sweep's first operating point lands on a spurious root) is not identified.

Fix (A-067), solver hygiene only, no change to the device model or the circuit:

1. `.nodeset v(out) = VDD` on the DC sweep and the transient (the Vin = 0 state has the PMOS on). A nodeset only seeds
   Newton; at the failing point it gives the physical VTC (0 to 0.7 V, max |I(Vdd)| 5.3 uA) and a converged transient.
   The other 14 cases and every TT number above are unchanged (zero-offset switching point 0.34739 V, tphl 8.62 ps).
2. A sanity guard: a DC solution with Vout outside [-10 mV, VDD + 10 mV], or any solution with |I(Vdd)| above
   1 mA per fin, is returned as status `ambiguous` ("non-physical solution"), never as a number. With the nodeset
   disabled, the same -50 mV case now reports `ambiguous` (DC) and `nonconverged` (transient) instead of a wrong value.

Regression: `test_real_e05_minus_50mV_n_only_regression` (DELVTRAND = +0.05, +-1e-7 V around it: DC and transient
`ok`, rails reached, switching points within 0.1 mV of each other) and `test_nonphysical_dc_solution_is_flagged_not_returned`.
The guard cannot prove that no other spurious root exists; it only turns a recognised one into a status.

## Corner check: TT, FF and SS (development runs, F1 predictive-PDK card, relative only)

Commands: `vtrim run E04 --purpose development --profile asap7-corners --set corner=<TT|FF|SS>` and
`vtrim run E05 --purpose development --profile asap7-corners --set corner=<TT|FF|SS> --set load_F=1e-15`
(the `corner` input is new; default TT). All six runs passed, with every metric status `ok` and no failed case. Raw values:
[`asap7_corners_smoke.json`](asap7_corners_smoke.json). Same assumptions as above (RVT, 25 C, VDD 0.7 V, 1 fF assumed
load, E05 2 fins, E04 1 fin). Ratios are to the TT value of the same quantity. The capmod caveat applies to every delay.

| quantity | TT | FF | SS |
|---|---|---|---|
| E04 extracted dVth vs injected: slope, n and p | 1.00000, 1.00000 | 1.00000, 1.00000 | 1.00000, 1.00000 |
| E04 max residual (n, p) | 0.4 nV, 1.3 nV | 0.2 nV, 0.7 nV | 0.5 nV, 1.6 nV |
| E04 Vth at zero shift, n / p (V; ratio to TT) | +0.3014 / -0.2992 | 0.2884 / -0.2906 (x0.957 / x0.971) | 0.3171 / -0.3096 (x1.052 / x1.034) |
| E04 Ion at zero shift, n / p (ratio to TT) | 35.4 / 31.1 uA | x1.287 / x1.319 | x0.781 / x0.762 |
| E04 Ioff at zero shift, n / p (ratio to TT) | 15.5 / 16.3 pA | x1.500 / x1.308 | x0.647 / x0.727 |
| E04 n Ion at -50 / +50 mV (ratio to own zero) | x1.141 / x0.850 | x1.139 / x0.851 | x1.146 / x0.845 |
| E04 n Ioff at -50 / +50 mV (ratio to own zero) | x4.24 / x0.493 | x4.40 / x0.480 | x3.88 / x0.545 |
| E04 p Ion at -50 / +50 mV (ratio to own zero) | x0.839 / x1.150 | x0.838 / x1.152 | x0.839 / x1.149 |
| E04 p Ioff at -50 / +50 mV (ratio to own zero) | x0.147 / x6.71 | x0.150 / x6.83 | x0.154 / x6.74 |
| E05 switching point at zero offset (V; ratio to TT) | 0.3474 | 0.3447 (x0.992) | 0.3512 (x1.011) |
| E05 switch-point slope vs shift: n only / p only / both | 0.554 / 0.446 / 1.000 | 0.550 / 0.450 / 1.000 | 0.557 / 0.443 / 1.000 |
| E05 n only -50 mV: switching point shift | -27.8 mV | -27.5 mV | -28.1 mV |
| E05 tphl at zero offset (ps; ratio to TT) | 8.62 | 7.33 (x0.850) | 10.26 (x1.191) |
| E05 tplh at zero offset (ps; ratio to TT) | 9.82 | 8.18 (x0.834) | 11.92 (x1.214) |
| E05 tphl at n +50 / -50 mV (ratio to own zero) | x1.158 / x0.877 | x1.153 / x0.877 | x1.164 / x0.875 |
| E05 tplh at p +50 / -50 mV (ratio to own zero) | x0.875 / x1.164 | x0.875 / x1.161 | x0.875 / x1.168 |

Reading, within the F1 limits: the trim injection is exact in every corner (slope 1.0000, residual at the nV level), the
relative effect of a 50 mV shift on Ion, Ioff, switching point and delay changes by at most about 9% of the
effect across corners (Ion, switching point and delay factors by 1% or less; the Ioff factors move most, 3.9 to 4.4 for n at -50 mV, because Ioff is exponential in Vth and
the corner moves the subthreshold slope and the baseline), and the corner itself moves delay by -15% (FF) and +19% to +21% (SS). The
zero-offset values are properties of the card's corner, not of the trim, and are not claims about silicon. Only TT was
run for E10. Not tested: FS/SF skew corners (the cards fetched are TT, FF and SS only), other flavours, temperature,
VDD, the load, and series-gate mode in FF/SS.

**E10** (12 paired samples, seed 42, `inv_load_F = 1 fF`, 9-point table +-120 mV, offset applied to the NMOS only, A-066).
All 12 offsets of every variant fell inside the table. Reference zero-offset inverter: delay (mean of tphl, tplh) 9.22 ps,
energy per period 0.542 fJ, static supply current about 3.1e-11 A.

| variant | mean delay (ps) | mean delay change | p95 \|delay change\| | mean leakage (pA) | mean leakage change | p95 \|leakage change\| |
|---|---|---|---|---|---|---|
| B0 | 9.234 | +0.16% | 4.1% | 35.8 | +14.2% | 68% |
| B1 | 9.234 | +0.16% | 4.2% | 35.8 | +14.4% | 70% |
| B2 | 9.651 | +4.7% | 9.6% | 26.6 | -14.9% | 26% |
| V1 | 9.225 | +0.06% | 0.63% | 31.5 | +0.5% | 6.3% |
| V2 | 9.223 | +0.05% | 0.58% | 31.5 | +0.6% | 6.6% |
| UB | 9.219 | 0 | 0 | 31.3 | 0 | 0 |

Energy per period varies by 0.01% or less across variants (B0 0.5423 fJ, V1 0.5422 fJ). With 12 samples, no confidence
intervals and an assumed NMOS-only offset-to-device map, these are smoke values, not results. Programming energy, area
proxy and the sense-amp delay stay unavailable.
