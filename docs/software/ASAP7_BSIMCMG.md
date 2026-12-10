# ASAP7 v107 model cards on BSIM-CMG 111.0.0 via OSDI (Q-CIR-03)

Status: **F1 predictive-PDK card, not a CFET or calibrated device.** ASAP7 is a FinFET predictive PDK.
Nothing here is experimental validation. The trim wiring into E04, E05 and E10 (`DELVTRAND`, A-065) is in [`ASAP7_TRIM_INJECTION.md`](ASAP7_TRIM_INJECTION.md).
Everything was run on Ubuntu 22.04.5 (WSL2) with ngspice 45.2 and the OSDI build from
[`OPENVAF_BSIMCMG.md`](OPENVAF_BSIMCMG.md).

## Verdict

**Runs with listed caveats.** All 24 model cards (8 models x TT, FF, SS corners) load and give finite DC
results. ngspice ignores exactly four card parameters, `version`, `coremod`, `capmod` and `nseg`, with
`unrecognized parameter (...) - ignored` on every model. The BSIM-CMG manuals explain each of the four (below).
Beyond those four, the cards were written for BSIM-CMG 107.0.0, so a 111.0.0 run is not
the model the card author tuned against; see "Caveats".

One mechanical edit is needed, because the shipped cards are HSPICE `level = 72`, which ngspice does not
have (`Only MOS device levels 1-6,8-10,14,49,54-58,60,68,73 are supported in this binary`; run as shipped, it fails
with `Unknown device type for model nmos_rvt`). The runner rewrites only the header, for example
`.model nmos_rvt nmos level = 72` to `.model nmos_rvt bsimcmg_va type=1` (`type=-1` for pmos). It passes
every `+` parameter line through untouched. The devices use five terminals (`N1 d g s e t model NFIN=..`),
with `t` tied to ground through 1 kohm because ngspice requires all five nodes to be connected, as in the plumbing check.

## Source, pinned

| Item | Value |
|---|---|
| Repository | https://github.com/The-OpenROAD-Project/asap7_pdk_r1p7 (git submodule `asap7_pdk_r1p7` of https://github.com/The-OpenROAD-Project/asap7, whose `main` d24f8b857ff74cf5b21ab18a7e1b11a3954c449b pins this same commit) |
| Commit | `58d72c9d291e186a77468586ab0c43d8a21eda6a` (2024-07-18, "add README.md") |
| Card files | `models/hspice/7nm_TT_160803.pm`, `7nm_FF_160803.pm`, `7nm_SS_160803.pm`. The unsuffixed `7nm_TT.pm` etc. are symlinks to them. |
| sha256 TT | `684708eec0f7d5960be1df6a045de811c8dd2d6b0e1ed7d0f805a3f697f262fc` (41,629 bytes) |
| sha256 FF | `cdb1f67e81cbfb49cd9f570c276dcdbab860cd1f06deb1878d0e1137911c5b56` (41,657 bytes) |
| sha256 SS | `ae06193a1a31e72d759a852dabda5b4c02b631068a34a02731e7285fa7e7b302` (41,631 bytes) |
| sha256 LICENSE | `df0c04b7633a00c037310e9b7ee66d77edeb9c5be23879a3bad449f5bec140f6` (1,531 bytes) |
| Card header | "ASAP TT models v1.0 8/3/16" and "Hspice modelcard"; each of the 8 models per file (`nmos`/`pmos` x `lvt`, `rvt`, `slvt`, `sram`) is `level = 72`, `version = 107` |
| BSIM-CMG version targeted | **107.0.0** (`version = 107` in every model; the paper says "BSIM-CMG models are used", Clark et al. 2016, Sec. 7, without a version). |

Licence, as read from `LICENSE` and from the identical header of each card file: **BSD 3-Clause License**,
"Copyright 2020 Lawrence T. Clark, Vinay Vashishtha, or Arizona State University", with the three standard
clauses (source redistributions keep the notice, binary redistributions reproduce it, no endorsement
by the names of the holders) and the standard "AS IS" disclaimer. This matches the expectation.
The repository README asks that published work cite Clark et al., Microelectronics Journal 53 (2016) 105-115,
doi:10.1016/j.mejo.2016.04.006. Even under BSD-3-Clause the cards are **not committed** (task rule); the fetch script stages them
in a git-ignored directory. If they are ever redistributed the notice must travel with them.

Fetch and verify (needs only git and coreutils; fails loudly on a commit or hash mismatch):

```bash
bash tcad/compact/fetch_asap7_cards.sh      # default output tcad/compact/build/asap7 (git-ignored)
```

Environment: `ASAP7_CACHE` (default `~/.cache/vtrim-asap7`) and `OUT_DIR`.

## Compatibility details

The BSIM-CMG 111.0.0 Verilog-A and the manuals were read from the official release archives
`BSIM-CMG_111.0.0_09122019.tar.gz` (sha256 `ab86447a...c994ea5`) and `BSIMCMG107.0.0_20130712.tar.gz`
(sha256 `315fa1cf...b7759d`) on https://bsim.berkeley.edu/models/bsimcmg/. They were downloaded to scratch only. The 111
`bsimcmg.va` and `bsimcmg_parameters.include` in that archive have the same sha256 as the files pinned in `fetch_build_bsimcmg_osdi.sh`.

### Warnings seen (complete list)

ngspice printed, for each of the 24 models that was instantiated, the same four lines and no other warning
(stdout, stderr and `ngspice.log` of all 50 runs were searched for `warn|error|unrecog|clamp|limit`):

| Ignored parameter | Card value | What the manuals and sources say | Effect for these cards |
|---|---|---|---|
| `version` | 107 | Not declared as a parameter in the 107.0.0 or the 111.0.0 Verilog-A (grep over all `.va` and `.include` files finds none). It is an HSPICE-style card version flag; this reading is an inference, not a manual statement. | Presumably none. |
| `coremod` | 0 | 107 only (`bsimcmg_body.include:146`): "0: Default surface potential algorithm, 1: Simplified (efficient) surface potential algorithm". No such switch exists in 111 (not in the 111 parameter list or manual). | The card selects the default algorithm. I did not verify that 111's single algorithm is numerically identical to 107's default; **unknown**. |
| `capmod` | 0 | 107 only (`:178`, manual 107 Sec. 3.14 "Accumulation Charge"): for BULKMOD = 1, 0 = no accumulation capacitance, 1 = included. In 111 the accumulation charge is computed whenever `BULKMOD = 1` (manual 111 Sec. 3.14.4: "performed if BULKMOD is set to 1"). The cards use `bulkmod = 1`. | **Real difference:** 107 with this card has no accumulation capacitance, 111 includes it. This affects C-V in accumulation (and so possibly transients), not the strong-inversion DC current. Size of the effect: **not quantified**. |
| `nseg` | 5 | 107 only (`:608`): "Number of segments for NQSMOD=3". Cards set `nqsmod = 0`. 111's NQSMOD range is 0 to 1, with no segment model. | None (NQS is off). |

### Other 107.x to 111.x points

- Parameters that exist in both versions but are not set by the card take the **111** defaults, not 107's. A mechanical comparison of the
  declared defaults of the 107 source against the 111 `bsimcmg_parameters.include` (regex-based, heuristic, run for
  `nmos_rvt`) found only 12 shared, card-absent parameters whose default text differs. Those are `K1` (0 vs 1e-6) and
  formatting or expression-form differences (`D`, `HEPI`, `LSP`, `TGATE`, `TMASK`, `TOXREF`, `TSILI`, and the `CGIDL`/`CGISL`/`PGIDL`/`PGISL` defaulting direction,
  which 111 update item 2017bug5 aligned). The 111 source declares about 1,060 names (including binning) against about 440 in 107. The roughly 600 111-only
  names, including new options, run at their 111 defaults. **Only the default text was compared, not behaviour.**
- 111 removed `DEVTYPE` and uses `TYPE` = 1/-1 (111 updates document, item 2016enh10), which is why the converted header sets `type=`.
- The 110.0.0 to 111.0.0 notes list bug fixes (noise, gamma, GIDL/GISL master/slave, mobility in accumulation, DITS kink, units of N/P binning
  parameters, among others). The 107.0.0 to 109/110 differences are not described in any document that I could read: only 111's own
  "from 110.0.0" notes and the 107 "from 106.1.0" notes exist. So the full list of 107 to 111 equation changes is **unknown**.
- The 107 package's own benchmark decks and result `.lis` files (HSPICE) were not run; they are the obvious next check if a 107
  reference is wanted.

## Sanity results (TT, 25 C, F1)

Command (repository root, WSL; `$scratch` is any local scratch directory):

```bash
bash tcad/compact/fetch_asap7_cards.sh
uv run --locked python tcad/compact/run_asap7_check.py \
  --osdi tcad/compact/build/bsimcmg.osdi --cards tcad/compact/build/asap7 --workdir "$scratch"
```

Setup: one fin (`NFIN=1`, to compare with the per-fin paper tables), source and bulk at 0 V, signed voltages (pFET negative),
`.options temp=25 tnom=25` (the cards have `tnom = 25`), gate length 21 nm, `HFIN` 32 nm, `TFIN` 6.5 nm (card values).
**Nominal VDD is not stated in the cards.** 0.7 V is taken from the ASAP7 paper (Clark et al. 2016, captions of Figs. 9 and 10,
"nominal VDD = 0.7 V"). Id-Vg sweeps were done at |Vds| = 0.05 V and 0.7 V, with |Vg| from 0 to 0.7 V in 10 mV steps.

Definitions (mine; the paper text I read does not define its extraction):
`Idsat` = |Id| at |Vgs| = |Vds| = 0.7 V. `Ioff` = |Id| at Vgs = 0, |Vds| = 0.7 V.
`Vt` = constant current, |Vg| where |Id| reaches `Icrit = k * 1 nA * Weff / L` with `Weff = NFIN (2 HFIN + TFIN)` = 70.5 nm and L = 21 nm (so `Icrit` = 3.36 nA for k = 1). Log-linear interpolation. `Vtsat` at |Vds| = 0.7 V, `Vtlin` at 0.05 V,
`DIBL = (|Vtlin| - |Vtsat|) / 0.65 V`. `SS` from Icrit/100 to Icrit/10 on the 0.7 V curve with k = 100 (mV/decade).
Vth_p is signed negative. The extraction criterion in the paper is not stated, so I report Vt for k = 1, 10, 100, 1000.

| Model (per fin) | Idsat (uA) | Ioff (nA) | Ion/Ioff | Vtsat k=1 (V) (post-hoc criterion, not evidence) | Vtsat k=10 (V) | Vtlin k=10 (V) | DIBL k=10 (mV/V) | SS (mV/dec) |
|---|---|---|---|---|---|---|---|---|
| nmos_slvt | 48.59 | 1.23 | 3.9e4 | 0.027 | 0.089 | 0.105 | 24.7 | 61.8 |
| nmos_lvt | 42.84 | 0.124 | 3.5e5 | 0.089 | 0.151 | 0.167 | 24.4 | 61.7 |
| nmos_rvt | 35.39 | 0.0155 | 2.3e6 | 0.157 | 0.219 | 0.234 | 23.7 | 61.7 |
| nmos_sram | 26.13 | 0.0050 | 5.2e6 | 0.240 | 0.301 | 0.315 | 21.6 | 61.2 |
| pmos_slvt | 43.83 | 1.72 | 2.5e4 | -0.018 | -0.080 | -0.103 | 35.8 | 62.5 |
| pmos_lvt | 38.05 | 0.163 | 2.3e5 | -0.079 | -0.142 | -0.165 | 35.4 | 62.4 |
| pmos_rvt | 31.06 | 0.0163 | 1.9e6 | -0.140 | -0.202 | -0.225 | 34.6 | 62.3 |
| pmos_sram | 25.36 | 0.0032 | 8.0e6 | -0.180 | -0.242 | -0.260 | 28.0 | 61.9 |

(The runner's JSON keeps SI units; the table shows Idsat in uA and Ioff in nA. DIBL at k = 1000 is not meaningful, because that current is above threshold.)

Id-Vd, RVT (|Id| per fin, |Vds| = 0.1 / 0.35 / 0.7 V), monotone non-decreasing in every case:

| Device | Vgs = 0.3 V | 0.5 V | 0.7 V |
|---|---|---|---|
| nmos_rvt | 0.39 / 0.47 / 0.55 uA | 8.4 / 12.7 / 13.8 uA | 15.2 / 31.5 / 35.4 uA |
| pmos_rvt | 0.43 / 0.54 / 0.67 uA | 5.6 / 9.6 / 11.2 uA | 11.0 / 24.7 / 31.1 uA |

### Comparison with the published ASAP7 numbers

Source: Clark et al., "ASAP7: A 7-nm finFET predictive process design kit", Microelectronics Journal 53 (2016) 105-115,
doi:10.1016/j.mejo.2016.04.006, **Table 3 (NMOS) and Table 4 (PMOS), p. 113**: "typical corner parameters (per fin) at 25 C", VDD = 0.7 V.
The PDF (`docs/mej_paper_asap7.pdf` in the pinned repository, CC BY-NC-ND, not copied here) lost the unit symbol in text extraction. I read Idsat as uA and Ioff as nA, which is
consistent with the simulated magnitudes. The paper gives no Vt current or Idsat/Ieff definition in the text I read, so the Vt comparison is indicative only.

| Quantity | Paper (SRAM / RVT / LVT / SLVT) | This run (same order) | Ratio run/paper |
|---|---|---|---|
| NMOS Idsat (uA) | 28.57 / 37.85 / 45.19 / 50.79 | 26.13 / 35.39 / 42.84 / 48.59 | 0.915 / 0.935 / 0.948 / 0.957 |
| PMOS \|Idsat\| (uA) | 26.90 / 32.88 / 39.88 / 45.60 | 25.36 / 31.06 / 38.05 / 43.83 | 0.943 / 0.945 / 0.954 / 0.961 |
| NMOS Ioff (nA) | 0.001 / 0.019 / 0.242 / 2.444 | 0.0050 / 0.0155 / 0.124 / 1.23 | 5.0 / 0.81 / 0.51 / 0.50 |
| PMOS \|Ioff\| (nA) | 0.004 / 0.023 / 0.230 / 2.410 | 0.0032 / 0.0163 / 0.163 / 1.72 | 0.80 / 0.71 / 0.71 / 0.71 |
| NMOS Vtsat (V) | 0.25 / 0.17 / 0.10 / 0.04 | 0.240 / 0.157 / 0.089 / 0.027 (k = 1) | 10 mV to 13 mV lower |
| PMOS Vtsat (V) | -0.20 / -0.16 / -0.10 / -0.04 | -0.180 / -0.140 / -0.079 / -0.018 (k = 1) | 20 mV to 22 mV smaller in magnitude |
| NMOS DIBL, RVT (mV/V) | 21.31 | 23.7 (k = 10), 24.7 (k = 1) | |
| PMOS DIBL, RVT (mV/V) | 30.36 | 34.6 (k = 10), 34.8 (k = 1) | |
| NMOS / PMOS SS, RVT (mV/dec) | 63.03 / 64.48 | 61.7 / 62.3 (my window) | |

Reading: Idsat is about 4 to 9 percent below the paper's, uniformly. Ioff agrees within a factor of about 2 for all flavours except NMOS SRAM (5x above the paper's 0.001 nA).
The k = 1 current is the closest of my four criteria to the paper's Vt, but I chose it after seeing the results. It is **not** evidence that the paper used it.
The ~5 percent Idsat deficit and the Ioff differences are consistent with, but not shown to be caused by, running 107 cards on 111.0.0 (or by differing extraction definitions). No attribution is made.

### Inverter (RVT, 2 fins each, VDD = 0.7 V, F1)

- DC transfer, Vin 0 to 0.7 V in 5 mV steps: **monotone non-increasing**, Vout = 0.700 V at Vin = 0 and 9.4e-8 V at Vin = 0.7 V.
  Switching point (Vout = VDD/2) at Vin = 0.347 V, peak |gain| 34.0. The switching point is below VDD/2 because the equal-fin pFET is weaker (Idsat ratio about 0.88 in Table above).
- Transient, input 0 to 0.7 V, 10 ps edges, 1 fF load on the output, 400 ps period: tpHL = 8.6 ps, tpLH = 9.8 ps (50 percent to 50 percent). Output swings from -17 mV to 719 mV (gate-drain coupling overshoot).
  **All delay and energy numbers from these cards are F1, uncertain by an unquantified C-V difference (`capmod` in 107 vs 111's always-on accumulation charge), and for relative use only.**
  This only shows the circuit works; no parasitic wiring is modelled, so the delays are not a performance claim.

## Caveats

1. 111.0.0 is not 107.0.0. The four ignored parameters are explained above; the accumulation-capacitance difference (`capmod = 0` in the card)
   is real and unquantified. Parameters the card leaves unset take 111 defaults.
2. Vt, SS and DIBL use my constant-current definition; the paper's is unknown.
3. VDD = 0.7 V comes from the paper, not the cards.
4. No variability, self-heating (`shmod = 0`), or noise were exercised. Only TT was used for the sanity numbers. FF and SS cards were loaded (24 models, same four warnings) but not characterised.
5. Open-source only: ngspice 45.2, OpenVAF-Reloaded OSDI, BSD-3-Clause cards, ECL-2.0 BSIM-CMG.

## What this means for VTrim

- ASAP7 gives a free, documented FinFET card set that runs in the existing OSDI path (Q-CIR-03 answered). It is a **FinFET predictive PDK, not CFET**:
  R-09 stands. Use it only for relative, scenario-level circuit comparisons, with the label above.
- Wired since (A-065, A-066): E04, E05 and E10 use these cards; the trim enters as `DELVTRAND` per instance
  (Q-CIR-01 answered, [ASAP7_TRIM_INJECTION.md](ASAP7_TRIM_INJECTION.md)). Still open: whether to run the 107 reference decks to quantify 107 vs 111.

## Tests

`tests/unit/test_asap7_bsimcmg.py`: synthetic-text tests always run (header transform only, failure statuses, Vt extraction). The real test
skips unless ngspice, `bsimcmg.osdi` (`VTRIM_BSIMCMG_OSDI`) and the fetched cards (`VTRIM_ASAP7_CARDS`, default `tcad/compact/build/asap7`)
are present. It checks that all 8 TT models load, that exactly the four parameters above are ignored, and that the inverter DC sweep is
monotone and reaches both rails. It passed (6 passed) in WSL with the real OSDI and cards, and skipped on Windows (no ngspice).
