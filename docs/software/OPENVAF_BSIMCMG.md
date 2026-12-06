# OpenVAF-Reloaded and BSIM-CMG via OSDI (ngspice 45.2)

Status: **F0 plumbing check only. Not a calibrated device, not experimental validation.**
Results below use the model's built-in default parameters; no model card was invented or downloaded.

## Versions and licences

| Item | Version | Source | Licence (as read) |
|---|---|---|---|
| OpenVAF-Reloaded | tag `v24.0.2mob`, commit `fdf2522b70f42793f64b1c72f0195c96dea0cc19`; `openvaf-r` reports `OpenVAF-reloaded unknown` | https://github.com/OpenVAF/OpenVAF-Reloaded | GPL-3.0: `LICENSE` is the GPLv3 text (sha256 `0a6210390a8ad42c031d42c911faf9495873b1dead64fe0edd350d99587850ce`), README "This work is free software and licensed under the GPL-3.0 license". Models in `integration_tests/` carry their own licences. |
| BSIM-CMG Verilog-A | 111.0.0 (header: "released by Harshit Agarwal on 09/12/2019"), CMC release 2019-09-12 | `integration_tests/BSIMCMG/` of the OpenVAF-Reloaded commit above (copy shipped for testing); not fetched from bsim.berkeley.edu | Educational Community License 2.0 (`LICENSE.txt` in that directory, sha256 `b7c08127...f8c`, and the `.va` header). Copyright 2019 University of California. |
| ngspice | 45.2 (source build, OSDI enabled) | see `NGSPICE.md` | not re-assessed here |

Per-file sha256 of the BSIM-CMG sources are pinned in `tcad/compact/fetch_build_bsimcmg_osdi.sh`.
Compiled output on this machine: `bsimcmg.osdi` sha256
`5decb4cc23d08b0ec65411957977ee54e6891075f209a0038e3d6fbb18016afa` (733504 bytes; not reproducible-build
verified, rebuild may differ). ECL-2.0 allows redistribution, but the repo does not carry the Verilog-A
or the `.osdi`; they are fetched by script and `tcad/compact/build/` is git-ignored.

## Build steps (Ubuntu 22.04 WSL2)

1. The prebuilt release `openvaf-r-v24.0.2mob-linux-x86_64.tar.gz` (sha256
   `b12b7b1726d103e18c2588c3a1f91f8475cf03df8a3bde14d919797d221e3110`) does **not** run on 22.04: it needs
   glibc 2.39 and `libLLVM.so.18.1`. So it was built from source.
2. Pinned toolchain (checked by the script, which refuses to build on any other version): `rustc 1.100.1 (20ddd0171 2026-11-25)`, `cargo 1.100.1 (3acc79c0c 2026-11-05)`, LLVM 18.1.8 at `/usr/lib/llvm-18`. The `openvaf-r` binary built here has sha256 `8e624b24ba43a8401da4684d86a345362ef05ecbc4ed8c264c2adab941a41d2a`; a re-run of the script reproduced the same `bsimcmg.osdi` hash. The script re-clones a cache that is dirty or not at the pinned commit, and rebuilds when the build stamp (commit + toolchain) differs.
   Prerequisites: rustup (minimal profile), LLVM 18 from apt.llvm.org (`llvm-18 llvm-18-dev libclang-18-dev
   clang-18 lld-18 libpolly-18-dev`, installed as root from the signed apt.llvm.org jammy repo), zlib, zstd.
3. `cargo build --release --locked -p openvaf-driver --features llvm18` with `LLVM_SYS_181_PREFIX=/usr/lib/llvm-18`
   took about one minute.
4. `openvaf-r bsimcmg.va -o bsimcmg.osdi` took about 6 s.

All of this is scripted in `tcad/compact/fetch_build_bsimcmg_osdi.sh` (manual use only; not run in CI).

## Plumbing check

`python tcad/compact/run_plumbing_check.py --osdi tcad/compact/build/bsimcmg.osdi --ngspice $(which ngspice)`
loads the model with `pre_osdi`, module `bsimcmg_va` (terminals d g s e t; t tied to ground via 1 kohm), sets only
`TYPE=+1/-1`, and runs Id-Vg at |Vds| = 0.05 V and 0.8 V (|Vg| 0 to 0.8 V, 10 mV steps; the range is a
nominal sweep, not a design value). OSDI 0.5 descriptors, as emitted by this OpenVAF version, loaded in ngspice 45.2.

| Device | Vds (V) | Id at Vg=0 | Id at |Vg|=0.8 V | Vth (max-gm extrapolation) |
|---|---|---|---|---|
| NMOS | 0.05 | 6.4e-14 A | +1.01e-5 A | +0.48 V |
| NMOS | 0.8 | 1.1e-13 A | +2.80e-5 A | +0.57 V |
| PMOS | -0.05 | -3.1e-13 A | -1.15e-5 A | -0.44 V |
| PMOS | -0.8 | -1.1e-12 A | -3.38e-5 A | -0.54 V |

All four sweeps (81 points each) converged with no NaN. Conventions: Id is current into the drain, taken as
`-i(Vd)`; NMOS Id > 0 and Vth > 0, PMOS Id < 0 and Vth < 0, as required (Vth_p < 0). These numbers show only
that the toolchain works and signs are right.

Each sweep runs through `vtrim.circuit.ngspice.run_deck` in a fresh child run directory (cwd set, fixed
file names, the `.osdi` staged as `bsimcmg.osdi`). A run passes only with exactly 81 finite points, the
expected signed gate vector and finite non-zero gm. Launch errors, timeouts, nonconvergence, truncated or
non-finite data give `status: failed` with null values; the JSON is strict (no NaN). Mock regression tests
cover stale output, truncation, non-finite values, a launch error and a timeout. Scope: default parameters only.

## Limitations

- Default BSIM-CMG parameters are generic placeholders (30 nm gate length, 1 nm EOT class defaults); the
  device is not any real technology. No VTrim trim/ferroelectric physics is included.
- Max-gm Vth is a crude extraction. Self-heating, noise and gate resistance are off (defaults).
- `t` node is tied to ground only because ngspice requires all five nodes to be connected.
- The `.osdi` is built with a GPL-3.0 compiler from source; the .osdi hash is machine-specific.

## Still needed for real use

A sourced, citable model card (H-10 / mentor), a calibration against measured or TCAD data to move beyond F0,
and a decision on how Vth shifts enter the compact model.

## Doctor probe

`src/vtrim/execution/probes.py` (branch `feat/doctor-functional`) was not edited. Suggested addition: an
optional probe that reports `bsimcmg.osdi` as `[ok]`/`[unavailable]` (file at `VTRIM_BSIMCMG_OSDI` or
`tcad/compact/build/bsimcmg.osdi`, ngspice present), never failing doctor when absent.
