# DEVSIM "Uncaught FPE: Invalid" on AVX-512 CPUs

*Status: diagnosed 2026-12-07; CI workaround in `.github/workflows/ci.yml` (tcad job).*

## Symptom

Some runs of the tcad CI job fail with `devsim_py3.error: Uncaught FPE: There was an uncaught floating point exception of type "Invalid"`. Plain DEVSIM commands raise it. The first failure was at `set_parameter` in `tcad/devsim/polarized_stack_1d.py`, followed by later DEVSIM tests such as the MOS capacitor tests. The same commit could pass on one run and fail on the next: main at 5dc064d failed and 6a0019c passed, and docs-only PRs failed too. The physics code was not at fault.

## Evidence

The evidence comes from CI run 47942837228 on branch `fix/devsim-fp-flags`.

- **Runner:** Intel Xeon Platinum 8370C, which supports AVX-512F/VL. OpenBLAS 0.3.32+ds-5 (amd64v3 packages); DEVSIM 2.12.0.
- **OpenBLAS ruled out:** a minimal DEVSIM probe failed the same way with `OPENBLAS_CORETYPE` set to Haswell, Sandybridge or Zen, or unset.
- **AVX-512 implicated:** the same probe passed when glibc's AVX-512 code paths were disabled with `GLIBC_TUNABLES=glibc.cpu.hwcaps=-AVX512F,-AVX512VL,-AVX512BW,-AVX512DQ,-AVX512CD`.
- **Trapping location:** with SIGFPE trapping enabled under gdb, the first invalid operation is in CPython, not in DEVSIM model evaluation. The trap is at `_Py_dg_dtoa+479` (`cvttpd2dq %xmm1,%xmm0`), reached as follows:
  - DEVSIM's argument parsing calls `ObjectHolder::GetString`;
  - that calls `PyObject_Str` on a Python float, which goes through `float_repr` and `PyOS_double_to_string`.

## Interpretation (inferred, not fully proven)

`cvttpd2dq` converts both lanes of `xmm1`, although the code needs only one. If the unused upper lane holds a stale value that does not fit in an int32, such as one left by glibc's AVX-512 string or memory routines, the conversion sets FE_INVALID. That makes the flag depend on the CPU and on what ran before. DEVSIM checks the sticky flag and reports it at its next check.

We did not inspect the upper-lane value itself. The gdb trap location and the tunable result support this account but do not prove it.

## Workaround and scope

- **CI:** the tcad job sets the `GLIBC_TUNABLES` value above and logs the runner CPU model. This changes only which glibc implementation is chosen for each routine, not numerical results. DEVSIM still reports genuine FPEs raised during model evaluation; nothing suppresses them.
- **Development WSL host:** an Intel Core Ultra 9 288V, which has no AVX-512, so it is not affected. On any AVX-512 host used for DEVSIM runs (`grep -w avx512f /proc/cpuinfo`), export the same `GLIBC_TUNABLES` before starting Python.
- **Rejected alternative:** clearing FP flags before each test (the first version of PR #48) does not help, because the flag is raised during the test.

## Follow-ups

- Report this upstream to python-build-standalone or CPython, with the gdb trace, once it has been reproduced outside CI.
- Optional: have `vtrim doctor` warn when the CPU supports AVX-512 and the tunable is not set.
