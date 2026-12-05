"""Executor interface and the serial executor (L3; ADR 0004 section 3).

A job that raises is a FAILED ``JobResult`` carrying the error text; it never becomes zeros and
never stops the run. ``timeout_s`` is recorded in the spec; the serial executor runs in-process
and cannot interrupt a target (a process executor will enforce it).
"""

from __future__ import annotations

import importlib
import json
import re
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from vtrim.circuit.ngspice import SimulatorRuntime
from vtrim.core.interfaces import SimStatus

_TARGET = re.compile(r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$")


class JobSpecError(ValueError):
    pass


class JobUnavailable(Exception):  # noqa: N818 - reads as a status, like SimStatus.UNAVAILABLE
    """Raised by a target whose backend or tool is missing: the job is UNAVAILABLE, not FAILED."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class JobSpec:
    """A serializable job; target ``"module:function"`` is called ``fn(inputs, seed, runtime=)``."""

    experiment_id: str
    sample_id: int
    target: str
    inputs: dict[str, Any]
    seed: int
    timeout_s: float

    def __post_init__(self) -> None:
        if not isinstance(self.experiment_id, str) or not self.experiment_id:
            raise JobSpecError("experiment_id must be a non-empty string")
        if isinstance(self.sample_id, bool) or not isinstance(self.sample_id, int):
            raise JobSpecError(f"sample_id must be an int, got {self.sample_id!r}")
        if self.sample_id < 0:
            raise JobSpecError(f"sample_id must be >= 0, got {self.sample_id}")
        if not isinstance(self.target, str) or not _TARGET.match(self.target):
            raise JobSpecError(f"target must look like 'module:function', got {self.target!r}")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise JobSpecError(f"seed must be a non-negative int, got {self.seed!r}")
        if (
            isinstance(self.timeout_s, bool)
            or not isinstance(self.timeout_s, int | float)
            or not self.timeout_s > 0
        ):
            raise JobSpecError(f"timeout_s must be > 0, got {self.timeout_s!r}")
        try:
            json.dumps(self.inputs, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise JobSpecError(f"inputs must be JSON-serializable: {exc}") from exc
        if not isinstance(self.inputs, dict):
            raise JobSpecError("inputs must be a JSON object (dict)")

    @property
    def job_id(self) -> str:
        return f"{self.experiment_id}-s{self.sample_id:06d}"


@dataclass(frozen=True)
class JobHandle:
    job_id: str


@dataclass(frozen=True)
class JobResult:
    job_id: str
    status: SimStatus
    outputs: dict[str, Any] | None  # None unless status is OK; never zeros
    error: str | None
    elapsed_s: float
    traceback: str | None = None


class Executor(Protocol):
    def submit(self, spec: JobSpec) -> JobHandle: ...

    def result(self, handle: JobHandle) -> JobResult: ...


def _resolve_target(target: str) -> Callable[..., Any]:
    module, _, name = target.partition(":")
    fn = getattr(importlib.import_module(module), name)
    if not callable(fn):
        raise TypeError(f"{target} is not callable")
    return fn  # type: ignore[no-any-return]


class SerialExecutor:
    """Runs each job in-process at submit time; ``result`` returns the stored outcome."""

    def __init__(self, runtime: SimulatorRuntime | None = None) -> None:
        self._runtime = runtime  # handed to targets as ``runtime=``; never persisted in inputs
        self._results: dict[str, JobResult] = {}

    def submit(self, spec: JobSpec) -> JobHandle:
        job_id = spec.job_id
        if job_id in self._results:
            raise JobSpecError(f"duplicate job id {job_id!r}")
        t0 = time.perf_counter()
        try:
            out = _resolve_target(spec.target)(dict(spec.inputs), spec.seed, runtime=self._runtime)
            if not isinstance(out, dict):
                raise TypeError(f"target must return a dict, got {type(out).__name__}")
            json.dumps(out, allow_nan=False)  # outputs must be recordable as strict JSON
            res = JobResult(job_id, SimStatus.OK, out, None, time.perf_counter() - t0)
        except JobUnavailable as exc:
            res = JobResult(
                job_id, SimStatus.UNAVAILABLE, None, exc.reason, time.perf_counter() - t0
            )
        except Exception as exc:  # any failure is a retained FAILED result, not a crash
            res = JobResult(
                job_id,
                SimStatus.FAILED,
                None,
                f"{type(exc).__name__}: {exc}",
                time.perf_counter() - t0,
                traceback.format_exc(),
            )
        self._results[job_id] = res
        return JobHandle(job_id)

    def result(self, handle: JobHandle) -> JobResult:
        try:
            return self._results[handle.job_id]
        except KeyError:
            raise KeyError(f"unknown job {handle.job_id!r}") from None


class ProcessExecutor:
    """Local multiprocessing executor: interface only in v0.1 (ADR 0004 section 3)."""

    def __init__(self, max_workers: int = 1) -> None:
        raise NotImplementedError(
            "ProcessExecutor is not implemented yet; it arrives when E08 needs it "
            "(docs/decisions/0004-execution-environment.md section 3)"
        )

    def submit(self, spec: JobSpec) -> JobHandle:  # pragma: no cover
        raise NotImplementedError

    def result(self, handle: JobHandle) -> JobResult:  # pragma: no cover
        raise NotImplementedError


def select_executor(
    name: str, max_workers: int = 1, runtime: SimulatorRuntime | None = None
) -> Executor:
    """Exactly one executor, chosen by the config ``executor`` setting."""
    if name == "serial":
        return SerialExecutor(runtime)
    if name == "process":
        return ProcessExecutor(max_workers)
    raise ValueError(f"unknown executor {name!r}")
