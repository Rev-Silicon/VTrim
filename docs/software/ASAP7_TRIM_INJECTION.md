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
