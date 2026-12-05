# Reference snapshots

Snapshots of VTrim's current behavior, taken before the interface-migration PRs (ADR 0003 §3).
They are **synthetic fixtures** (`is_fixture: true`, fidelity F0/F1), captured on the reference
platform (GitHub Actions `ubuntu-26.04`). They detect behavior changes. They are not results.

## Regenerate
1. Dispatch `.github/workflows/smoke.yml` (job `capture-snapshots`).
2. Download the `reference-snapshots` artifact.
3. Replace the contents of this directory with it (keep this README) and commit.

Locally: `uv run --locked python scripts/capture_snapshots.py --out <dir>` (ngspice artifacts
are omitted, with status `unavailable`, when ngspice is not on PATH).

## Tiers (ADR 0004 §6; `manifest.json` records the tier per file)
- `exact`: decks, FE domain states, seeds. Byte-equal everywhere.
- `fe_state`: parsed JSON. Ints, keys, strings and structure are exact; floats follow the
  `solver_float` rule; `sha256` and `model_id` are compared only on the reference environment.
- `solver_float`: phi, charges, K_psi, alpha_g, FE P traces, tie margins. Same environment
  (platform, Python, numpy, scipy, BLAS, thread/core-type env): `rtol=1e-13`; a bitwise mismatch
  only warns. Otherwise `rtol=max(1e-10, 100*kappa_hat*eps)` (kappa_hat per file in the manifest;
  null falls back to 1e-10) and `atol=1e-12*max|ref|`.
- `ngspice`: inverter metrics and waveforms, `rtol=1e-6`, atol by suffix (`_V` 1e-9, `_s` 1e-15,
  `_A` 1e-12, else 1e-9); waveforms are interpolated onto the reference grid. Comparable only
  with the same ngspice version. The `ngspice` CI job sets `VTRIM_REQUIRE_NGSPICE=1`, so a
  missing ngspice or a version mismatch fails there.

Capture fails if any FE domain is within 1e-9 (relative) of a relay threshold. The reference
platform runs with `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell`.
A test caps this directory at 1 MB, and a coverage test checks that no tier is empty and that
every captured artifact is listed in the manifest.

CI sets `VTRIM_REFERENCE_ENV=1`: if the environment drifts from the manifest (for example a new
Python patch release), the tests fail and the snapshots must be recaptured, instead of silently
falling back to cross-platform tolerances. On the reference environment, if every `fe_state` float is within `rtol=1e-13` but `sha256` or
`model_id` differ, the test only warns ("bitwise/hash mismatch, numpy SIMD path"): numpy picks
SIMD kernels per CPU (AVX-512 versus AVX2), so `np.exp` can differ by 1 ULP and change the hash
(`OPENBLAS_CORETYPE` does not control this). Ints, strings, keys, structure and floats beyond
`1e-13` still fail. The enabled SIMD features are recorded as `environment.numpy_simd` for
information; they are not compared.

`kappa_hat` is a 1-norm lower-bound estimate. For the coupling files it is a proxy taken from the
V1 grid of the same mesh, because `extract_coupling` does not expose its own system. With
kappa_hat <= 1218 the `1e-10` floor dominates; the proxy would matter only above about 4.5e3.

Tests: `tests/regression/test_snapshots.py` (artifact comparisons skip until `manifest.json` exists).
