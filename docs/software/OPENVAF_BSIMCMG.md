# OpenVAF-Reloaded and BSIM-CMG via OSDI (ngspice 45.2)

Status: **F0 plumbing check only. Not a calibrated device, not experimental validation.**
Results below use the model's built-in default parameters; no model card was invented or downloaded.

## Versions and licences

| Item | Version | Source | Licence (as read) |
|---|---|---|---|
| OpenVAF-Reloaded | tag `v24.0.2mob`, commit `fdf2522b70f42793f64b1c72f0195c96dea0cc19`; `openvaf-r` reports `OpenVAF-reloaded unknown` | https://github.com/OpenVAF/OpenVAF-Reloaded | GPL-3.0: `LICENSE` is the GPLv3 text (sha256 `0a6210390a8ad42c031d42c911faf9495873b1dead64fe0edd350d99587850ce`), README "This work is free software and licensed under the GPL-3.0 license". Models in `integration_tests/` carry their own licences. |
| BSIM-CMG Verilog-A | 111.0.0 (header: "released by Harshit Agarwal on 09/12/2019"), CMC release 2019-09-12 | `integration_tests/BSIMCMG/` of the OpenVAF-Reloaded commit above (copy shipped for testing); not fetched from bsim.berkeley.edu | Educational Community License 2.0 (`LICENSE.txt` in that directory, sha256 `b7c08127...f8c`, and the `.va` header). Copyright 2019 University of California. |
| ngspice | 45.2 (source build, OSDI enabled) | see `NGSPICE.md` | not re-assessed here |

Per-file SHA-256 values for BSIM-CMG are pinned in `tcad/compact/fetch_build_bsimcmg_osdi.sh`.
An independent rebuild from a fresh checkout and empty Cargo cache on Ubuntu 22.04.5 WSL2 reproduced
the handed-off `bsimcmg.osdi` byte for byte (733,504 bytes, SHA-256
`5decb4cc23d08b0ec65411957977ee54e6891075f209a0038e3d6fbb18016afa`). The rebuilt
`openvaf-r` binary had its own local SHA-256
`3ee8a09860161f30cb024b3893343dc8db77033084d675b641689f739788051f`.
The Verilog-A and compiled model are local build inputs and outputs. The default output directory
`tcad/compact/build/` is git-ignored.

## Build steps (Ubuntu 22.04 WSL2)

1. The prebuilt release `openvaf-r-v24.0.2mob-linux-x86_64.tar.gz` (sha256
   `b12b7b1726d103e18c2588c3a1f91f8475cf03df8a3bde14d919797d221e3110`) does **not** run on 22.04: it needs
   glibc 2.39 and `libLLVM.so.18.1`. So it was built from source.
2. The script checks `rustc 1.100.1 (20ddd0171 2026-11-25)`, `cargo 1.100.1 (3acc79c0c 2026-11-05)`,
   and LLVM 18.1.8 at `/usr/lib/llvm-18`.
   Prerequisites: rustup (minimal profile), LLVM 18 from apt.llvm.org (`llvm-18 llvm-18-dev libclang-18-dev
   clang-18 lld-18 libpolly-18-dev`, installed as root from the signed apt.llvm.org jammy repo), zlib, zstd.
3. `cargo build --release --locked -p openvaf-driver --features llvm18` with `LLVM_SYS_181_PREFIX=/usr/lib/llvm-18`
   took about one minute.
4. `openvaf-r bsimcmg.va -o bsimcmg.osdi` took about 6 s.

Run the build from the repository root.

```bash
bash tcad/compact/fetch_build_bsimcmg_osdi.sh
```

The script reuses the pinned, clean source checkout in `WORK` (default `$HOME/.cache/vtrim-osdi`).
It preserves a dirty checkout and prints a command using a fresh directory. Each invocation builds
the compiler in a fresh Cargo target directory under `WORK` and publishes the model only after
compilation succeeds. The script removes its temporary target and staging directories on exit.
It preserves the source cache and any previous model when a build fails. The build is manual.

On December 7, 2026, the manual check on Ubuntu 22.04.5 WSL2 ran
`bash tcad/compact/fetch_build_bsimcmg_osdi.sh` with the script now in
`adc72a365403c6f6eb9e9984bc5093f06ce2c7ff`. The check used a new `CARGO_HOME`,
`CARGO_BUILD_JOBS=2`, and paths with spaces for `WORK` and `OUT_DIR`. Cargo built OpenVAF
in 1 minute 43 seconds. OpenVAF reported `Finished building bsimcmg.va in 5.55s` and
reproduced the OSDI SHA-256 above. Cleanup removed only the directories created by that invocation.
An earlier invocation with `CARGO_NET_OFFLINE=true` and the empty Cargo cache failed before
compilation. An `openvaf-target.keepthis` directory was present and survived both invocations. The repository history and the available notes do not record when or why it was created, so this document makes no claim that it predates the cleanup trap or was created deliberately. The failed invocation also preserved the previous model.

## Plumbing check

```bash
uv run --locked python tcad/compact/run_plumbing_check.py --osdi tcad/compact/build/bsimcmg.osdi
```

The check finds ngspice on `PATH` by default. It loads the model with `pre_osdi`,
module `bsimcmg_va` (terminals d g s e t with t tied to ground via 1 kohm), sets only
`TYPE=+1/-1`, and runs Id-Vg at |Vds| = 0.05 V and 0.8 V (|Vg| 0 to 0.8 V, 10 mV steps; the range is a
nominal sweep, not a design value). OSDI 0.5 descriptors, as emitted by this OpenVAF version, loaded in ngspice 45.2.

For the manual WSL check (`$testroot` is an uncommitted local scratch directory; the raw files are not in the repository), `VTRIM_BSIMCMG_OSDI` pointed to the rebuilt `bsimcmg.osdi`,
`testroot` was the validation directory, and the independently built ngspice 45.2 was on
`PATH`. The invocation was

```bash
uv run --locked --offline python tcad/compact/run_plumbing_check.py \
  --osdi "$VTRIM_BSIMCMG_OSDI" --workdir "$testroot/raw evidence"
```

The header below was copied from the 0.05 V NMOS rawfile of a re-run on December 7, 2026, with
the rebuilt `bsimcmg.osdi` and the local ngspice 45.2 (`ngspice -v` creation date Sun Dec  6 03:24:48
UTC 2026). That `out.raw` has 4,431 bytes and SHA-256
`a8831e27d796b4d40891fb2b24d03b03e58c2f7ed3feb4393bfee266b1ab971e`. The digest is specific to that file,
because the header holds the run date, so another run gives a different digest. ngspice writes the deck's
first line (`* F0 plumbing check, ...`, the `LABEL` in `tcad/compact/run_plumbing_check.py`) to the
`Title` in lowercase. The raw file of the earlier validation run was not kept, and its digest is not
recorded. The real-model test checks these variable declarations in all four sweeps.

```text
Title: * f0 plumbing check, default bsim-cmg parameters, not a calibrated device
Date: Mon Dec  7 17:08:51  2026
Command: ngspice-45.2, Build Sun Dec  6 03:24:48 UTC 2026
Plotname: DC transfer characteristic
Flags: real
No. Variables: 2
No. Points: 81
Variables:
	0	v(v-sweep)	voltage
	1	i(vd)	current
Values:
```

| Device | Vds (V) | Id at Vg=0 | Id at 0.8 V gate magnitude | Vth (max-gm extrapolation) |
|---|---|---|---|---|
| NMOS | 0.05 | 6.4e-14 A | +1.01e-5 A | +0.48 V |
| NMOS | 0.8 | 1.1e-13 A | +2.80e-5 A | +0.57 V |
| PMOS | -0.05 | -3.1e-13 A | -1.15e-5 A | -0.44 V |
| PMOS | -0.8 | -1.1e-12 A | -3.38e-5 A | -0.54 V |

All four sweeps (81 points each) converged with no NaN. Conventions: Id is current into the drain, taken as
`-i(Vd)`; NMOS Id > 0 and Vth > 0, PMOS Id < 0 and Vth < 0, as required (Vth_p < 0). These numbers show only
that the toolchain works and signs are right.

Each sweep runs through `vtrim.circuit.ngspice.run_deck` in a unique child of `--workdir`, or in the
system temporary directory when that option is omitted. The runner stages `bsimcmg.osdi` and leaves
existing directories intact. A run passes with exactly 81 finite points, the `v(v-sweep)` and
`i(vd)` vectors, the expected gate voltages, finite nonzero gm, and correctly signed nonzero endpoint
drain current and threshold voltage. Missing inputs, launch errors, timeouts, nonconvergence and
invalid sweep data return `status: failed` with null measurements in strict JSON.

## Limitations

- Default BSIM-CMG parameters are generic placeholders (30 nm gate length, 1 nm EOT class defaults); the
  device is not any real technology. No VTrim trim/ferroelectric physics is included.
- Max-gm Vth is a crude extraction. Self-heating, noise and gate resistance are off (defaults).
- `t` node is tied to ground only because ngspice requires all five nodes to be connected.
- The recorded OSDI byte comparison covers the stated WSL2 toolchain.

## Still needed for real use

A sourced, citable model card (H-10 / mentor), a calibration against measured or TCAD data to move beyond F0,
and a decision on how Vth shifts enter the compact model.

## Doctor probe

`src/vtrim/execution/probes.py` (branch `feat/doctor-functional`) was not edited. Suggested addition: an
optional probe that reports `bsimcmg.osdi` as `[ok]`/`[unavailable]` (file at `VTRIM_BSIMCMG_OSDI` or
`tcad/compact/build/bsimcmg.osdi`, ngspice present), never failing doctor when absent.
