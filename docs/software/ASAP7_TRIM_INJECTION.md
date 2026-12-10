# Trim injection on the ASAP7 BSIM-CMG path: DELVTRAND verification (Q-CIR-01)

Status: **F1 predictive-PDK card, relative only.** ASAP7 is a FinFET predictive PDK (not CFET, R-09), run on the
BSIM-CMG 111.0.0 OSDI build. Nothing here is experimental validation. Tier 2 evidence (assumption A-063), awaiting
the project lead's approval.

## Question and decision

Q-CIR-01: can `DELVTRAND` be set per instance in ngspice, and what are the signs for n and p? Decision (orchestrator
judgement, recorded as A-063): a trim enters the card as a threshold shift through the BSIM-CMG instance parameter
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
- Single card, single corner (TT), one bias (|Vds| = 0.05 V), RVT, one fin.

## Smoke results in E04, E05 and E10 (F1 predictive-PDK card, relative only)

All runs: ASAP7 RVT, TT, 25 C, VDD = 0.7 V (Clark 2016), ngspice 45.2 on the shared WSL host. Raw outputs:
[`asap7_e04_smoke.json`](asap7_e04_smoke.json), [`asap7_e05_smoke.json`](asap7_e05_smoke.json),
[`asap7_e10_overhead_smoke.json`](asap7_e10_overhead_smoke.json). Smoke only; no sweep of the assumed inputs.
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

**E05** (2 fins, load 1 fF assumed, offsets -50..+50 mV). Switching point at zero offset 0.3474 V. Switch-point shift per
mV of shift: n only 0.554 (the -50 mV point failed, below), p only 0.446, both devices 1.000 (n up and |p| down push the
point the same way, V-E05-3). Delay relative to the zero point at +50 mV on Vth_n: tphl x1.158, tplh x1.001; at +50 mV
signed shift of p (|Vth_p| lower): tplh x0.875, tphl unchanged. Absolute delays at zero offset: tphl 8.62 ps, tplh 9.82 ps.
**One failure kept as a status:** n only at -50 mV (Vth_n = 0.25 V) gives a non-monotone VTC (output 0.75 V at Vin = VDD,
above the supply) and a nonconverged transient. Not diagnosed: it is either a solver artefact of this OSDI/card
combination or a real limit; the other 14 cases converged. No value was substituted.
During development, runs on a heavily loaded host also hit the 180 s timeout on many transients (status `timeout`);
those runs were repeated with a 900 s limit and are not in the results.

**E10** (12 paired samples, seed 42, `inv_load_F = 1 fF`, 9-point table +-120 mV, offset applied to the NMOS only, A-064).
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

Energy per period is flat to 0.01% across variants (B0 0.5423 fJ, V1 0.5422 fJ). Read: the residual offsets of the
trimmed variants cost no measurable delay or energy in this inverter; the untrimmed B0 residual (about 23 mV rms) moves
delay by up to a few percent and leakage by tens of percent, and the mean leakage is above nominal because leakage is
exponential in the shift. With 12 samples, no confidence intervals and an assumed offset-to-device map, these are
smoke values, not results. Programming energy, area proxy and the sense-amp delay stay unavailable.
