"""Environment capture for run manifests (ADR 0004 section 5). Pure capture, no judgement."""

from __future__ import annotations

import hashlib
import importlib
import os
import platform
import re
import subprocess
import sys
from collections.abc import Mapping
from importlib.metadata import version as dist_version
from pathlib import Path

from vtrim import __version__
from vtrim.core.config import REPO_ROOT
from vtrim.core.interfaces import CONTRACT_VERSION
from vtrim.core.results import EnvironmentInfo

_ISA_FLAGS = ("sse4_2", "avx", "avx2", "fma", "avx512f", "avx512bw", "avx512vl")
_NGSPICE_RE = re.compile(r"ngspice-(\d+(?:\.\d+)*)")


def parse_ngspice_version(text: str) -> str | None:
    m = _NGSPICE_RE.search(text)
    return m.group(1) if m else None


def ngspice_version(path: Path | str | None, timeout_s: float = 15.0) -> str | None:
    """Version of the ngspice at ``path`` (the RESOLVED executable), or None."""
    if path is None:
        return None
    try:
        proc = subprocess.run(
            [str(path), "-v"],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_ngspice_version(proc.stdout + proc.stderr)


def blas_lapack() -> str | None:
    import numpy

    try:
        b = numpy.show_config(mode="dicts")["Build Dependencies"]
        return ";".join(f"{k}={b[k].get('name')} {b[k].get('version')}" for k in ("blas", "lapack"))
    except Exception:  # noqa: BLE001 - optional metadata only
        return None


def numpy_simd() -> list[str] | None:
    try:
        feats = importlib.import_module("numpy._core._multiarray_umath").__cpu_features__
    except (ImportError, AttributeError):
        return None
    return sorted(k for k, v in feats.items() if v)


def cpu_info(cpuinfo: Path = Path("/proc/cpuinfo")) -> tuple[str | None, list[str] | None]:
    """CPU model and selected ISA flags (/proc/cpuinfo when present, else platform.processor())."""
    model, flags = platform.processor() or None, None
    try:
        text = cpuinfo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return model, flags
    for line in text.splitlines():
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if key == "model name":
            model = val
        elif key == "flags" and flags is None:
            have = set(val.split())
            flags = [f for f in _ISA_FLAGS if f in have]
    return model, flags


def uv_lock_sha256(repo_root: Path = REPO_ROOT) -> str | None:
    """SHA-256 of uv.lock with LF line endings, so Windows checkouts match Linux."""
    try:
        data = (repo_root / "uv.lock").read_bytes()
    except OSError:
        return None
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def capture_environment(
    ngspice_path: Path | str | None = None,
    machine_label: str | None = None,
    *,
    repo_root: Path = REPO_ROOT,
    env: Mapping[str, str] | None = None,
) -> EnvironmentInfo:
    import numpy

    env = os.environ if env is None else env
    model, flags = cpu_info()
    return EnvironmentInfo(
        os=platform.platform(),
        machine=platform.machine(),
        cpu_model=model,
        cpu_isa_flags=flags,
        python=platform.python_version(),
        python_implementation=platform.python_implementation(),
        numpy=numpy.__version__,
        scipy=dist_version("scipy"),
        pydantic=dist_version("pydantic"),
        vtrim=__version__,
        contract_version=CONTRACT_VERSION,
        uv_lock_sha256=uv_lock_sha256(repo_root),
        blas_lapack=blas_lapack(),
        openblas_num_threads=env.get("OPENBLAS_NUM_THREADS"),
        omp_num_threads=env.get("OMP_NUM_THREADS"),
        openblas_coretype=env.get("OPENBLAS_CORETYPE"),
        numpy_simd=numpy_simd(),
        ngspice=ngspice_version(ngspice_path),
        machine_label=machine_label,
    )


def python_ok(minimum: tuple[int, int] = (3, 12)) -> bool:
    return sys.version_info[:2] >= minimum
