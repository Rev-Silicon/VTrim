"""Executor interface and the serial executor (L3; ADR 0004 section 3).

A job that raises is a FAILED ``JobResult`` carrying the error text; it never becomes zeros and
never stops the run. ``timeout_s`` is recorded in the spec; the serial executor runs in-process
and cannot interrupt a target, while ``ProcessExecutor`` enforces it per job by killing
the job's process tree (status TIMEOUT).
"""

from __future__ import annotations

import contextlib
import importlib
import json
import math
import multiprocessing
import os
import re
import signal
import subprocess
import sys
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from multiprocessing.connection import Connection
from multiprocessing.connection import wait as mp_wait
from multiprocessing.process import BaseProcess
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
            or not math.isfinite(self.timeout_s)
            or not self.timeout_s > 0
        ):
            raise JobSpecError(f"timeout_s must be finite and > 0, got {self.timeout_s!r}")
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
class TargetOutput:
    """Typed, validated result of a target that reports metrics and files.

    ``metrics`` values are finite floats or None (a missing value is None, never zero).
    ``text_artifacts`` maps a plain file name (no separators, ``..`` or drive/absolute form) to
    text written under ``outputs/``. A non-empty ``failed_cases`` makes the job FAILED while
    keeping the partial metrics. ``data`` must be strict-JSON serializable. Validation happens at
    construction, before anything is written.
    """

    metrics: dict[str, float | None]
    text_artifacts: dict[str, str]
    failed_cases: tuple[str, ...]
    data: dict[str, Any]

    def __post_init__(self) -> None:
        for k, v in self.metrics.items():
            if not isinstance(k, str) or not k:
                raise TypeError(f"metric name must be a non-empty str, got {k!r}")
            if v is None:
                continue
            if isinstance(v, bool) or not isinstance(v, int | float):
                raise TypeError(f"metric {k!r} must be a float or None, got {type(v).__name__}")
            if not math.isfinite(v):
                raise ValueError(f"metric {k!r} is not finite ({v!r}); use None with a status")
        for name, text in self.text_artifacts.items():
            if (
                not isinstance(name, str)
                or not name
                or any(c in name for c in "/\\:")
                or ".." in name
            ):
                raise ValueError(f"unsafe artifact name {name!r}")
            if not isinstance(text, str):
                raise TypeError(f"artifact {name!r} must be text")
        if not (
            isinstance(self.failed_cases, tuple)
            and all(isinstance(c, str) for c in self.failed_cases)
        ):
            raise TypeError("failed_cases must be a tuple of str")
        if not isinstance(self.data, dict):
            raise TypeError("data must be a dict")
        json.dumps(self.as_json(), allow_nan=False)

    def as_json(self) -> dict[str, Any]:
        return {
            "data": self.data,
            "metrics": self.metrics,
            "failed_cases": list(self.failed_cases),
        }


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
    target_output: TargetOutput | None = None  # kept for FAILED jobs with partial results


class Executor(Protocol):
    def submit(self, spec: JobSpec) -> JobHandle: ...

    def result(self, handle: JobHandle) -> JobResult: ...


def _resolve_target(target: str) -> Callable[..., Any]:
    module, _, name = target.partition(":")
    fn = getattr(importlib.import_module(module), name)
    if not callable(fn):
        raise TypeError(f"{target} is not callable")
    return fn  # type: ignore[no-any-return]


def execute_job(spec: JobSpec, runtime: SimulatorRuntime | None) -> JobResult:
    """Run one job in the current process. Pure in (spec, runtime); never raises for job errors."""
    job_id = spec.job_id
    t0 = time.perf_counter()
    try:
        out = _resolve_target(spec.target)(dict(spec.inputs), spec.seed, runtime=runtime)
        if isinstance(out, TargetOutput):
            dt = time.perf_counter() - t0
            if out.failed_cases:
                err = "failed cases: " + ", ".join(out.failed_cases)
                return JobResult(job_id, SimStatus.FAILED, None, err, dt, None, out)
            return JobResult(job_id, SimStatus.OK, out.as_json(), None, dt, None, out)
        if not isinstance(out, dict):
            raise TypeError(f"target must return a dict, got {type(out).__name__}")
        json.dumps(out, allow_nan=False)  # outputs must be recordable as strict JSON
        return JobResult(job_id, SimStatus.OK, out, None, time.perf_counter() - t0)
    except JobUnavailable as exc:
        return JobResult(job_id, SimStatus.UNAVAILABLE, None, exc.reason, time.perf_counter() - t0)
    except Exception as exc:  # any failure is a retained FAILED result, not a crash
        return JobResult(
            job_id,
            SimStatus.FAILED,
            None,
            f"{type(exc).__name__}: {exc}",
            time.perf_counter() - t0,
            traceback.format_exc(),
        )


class SerialExecutor:
    """Runs each job in-process at submit time; ``result`` returns the stored outcome."""

    def __init__(self, runtime: SimulatorRuntime | None = None) -> None:
        self._runtime = runtime  # handed to targets as ``runtime=``; never persisted in inputs
        self._results: dict[str, JobResult] = {}

    def submit(self, spec: JobSpec) -> JobHandle:
        job_id = spec.job_id
        if job_id in self._results:
            raise JobSpecError(f"duplicate job id {job_id!r}")
        self._results[job_id] = execute_job(spec, self._runtime)
        return JobHandle(job_id)

    def result(self, handle: JobHandle) -> JobResult:
        try:
            return self._results[handle.job_id]
        except KeyError:
            raise KeyError(f"unknown job {handle.job_id!r}") from None


def _child_main(conn: Connection, spec: JobSpec, runtime: SimulatorRuntime | None) -> None:
    """Entry point of one job's process: run the job, send the JobResult, exit."""
    if hasattr(os, "setsid"):
        os.setsid()  # own process group, so the parent can kill solver children too
    res = execute_job(spec, runtime)
    try:
        conn.send(res)
    except Exception as exc:  # unpicklable result: report it as a failure, never hang the parent
        conn.send(
            JobResult(
                spec.job_id, SimStatus.FAILED, None, f"{type(exc).__name__}: {exc}", res.elapsed_s
            )
        )
    conn.close()


def _kill_tree(proc: BaseProcess) -> None:
    """Kill a job process and everything it spawned (e.g. ngspice), then reap it.

    Safe to call after the job process has exited: a surviving grandchild keeps the process
    group alive, so the group kill still reaches it. If the group does not exist yet (the child
    has not reached ``setsid``, so it has spawned nothing), only the child itself is killed.
    """
    pid = proc.pid
    if pid is not None:
        if sys.platform == "win32":
            if proc.is_alive():
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                    timeout=30,
                )
        else:
            with contextlib.suppress(OSError):  # ProcessLookupError: no such group
                os.killpg(pid, signal.SIGKILL)  # the child called setsid, so pgid == pid
    if proc.is_alive():
        proc.kill()
    proc.join(10)


@dataclass
class _Running:
    spec: JobSpec
    proc: BaseProcess
    conn: Any
    deadline: float  # time.monotonic() value


class ProcessExecutor:
    """Local multiprocessing executor: one ``spawn`` process per job, at most ``max_workers`` live.

    Results equal ``SerialExecutor``'s because a job depends only on its ``JobSpec`` (seed
    included) and the runtime; the caller collects by handle, so order is the caller's.

    Timeout ownership: ``JobSpec.timeout_s`` is enforced here at the process boundary. A job
    that exceeds it has its whole process tree killed and reaped (status TIMEOUT), so nothing
    keeps running into the next job and no solver child is orphaned. Backends keep their own
    subprocess timeouts (``SimulatorRuntime.timeout_s`` for ngspice), which fire first and
    are reported by the backend. A job error or a dead worker becomes that job's FAILED status.
    """

    def __init__(self, max_workers: int = 1, runtime: SimulatorRuntime | None = None) -> None:
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError(f"max_workers must be an int >= 1, got {max_workers!r}")
        self.max_workers = max_workers
        self._runtime = runtime
        self._ctx = multiprocessing.get_context("spawn")
        self._pending: list[JobSpec] = []
        self._running: dict[str, _Running] = {}
        self._results: dict[str, JobResult] = {}
        self._known: set[str] = set()

    def submit(self, spec: JobSpec) -> JobHandle:
        if spec.job_id in self._known:
            raise JobSpecError(f"duplicate job id {spec.job_id!r}")
        self._known.add(spec.job_id)
        self._pending.append(spec)
        self._pump()
        return JobHandle(spec.job_id)

    def _start(self, spec: JobSpec) -> None:
        try:
            recv, send = self._ctx.Pipe(duplex=False)
            proc = self._ctx.Process(target=_child_main, args=(send, spec, self._runtime))
            proc.start()
            send.close()
        except Exception as exc:  # e.g. unpicklable runtime
            self._results[spec.job_id] = JobResult(
                spec.job_id,
                SimStatus.FAILED,
                None,
                f"start failed: {type(exc).__name__}: {exc}",
                0.0,
            )
            return
        self._running[spec.job_id] = _Running(spec, proc, recv, time.monotonic() + spec.timeout_s)

    def _finish(self, job_id: str, res: JobResult) -> None:
        r = self._running.pop(job_id)
        r.conn.close()
        self._results[job_id] = res

    def _pump(self) -> None:
        """Collect finished/expired jobs, then start pending ones while slots are free."""
        for job_id, r in list(self._running.items()):
            try:
                ready = r.conn.poll()
                res = r.conn.recv() if ready else None
            except (EOFError, OSError):  # peer gone (Windows raises BrokenPipeError on poll)
                ready, res = True, self._died(r)
            if ready:
                assert res is not None
                r.proc.join(1)
                _kill_tree(r.proc)  # also reaps solver children the job left behind
                self._finish(job_id, res)
            elif not r.proc.is_alive():
                self._finish(job_id, self._died(r))
            elif time.monotonic() >= r.deadline:
                _kill_tree(r.proc)
                self._finish(
                    job_id,
                    JobResult(
                        job_id,
                        SimStatus.TIMEOUT,
                        None,
                        f"timeout after {r.spec.timeout_s} s; worker process tree killed",
                        r.spec.timeout_s,
                    ),
                )
        while self._pending and len(self._running) < self.max_workers:
            self._start(self._pending.pop(0))

    @staticmethod
    def _died(r: _Running) -> JobResult:
        r.proc.join(10)
        return JobResult(
            r.spec.job_id,
            SimStatus.FAILED,
            None,
            f"worker process died (exit code {r.proc.exitcode}) without a result",
            0.0,
        )

    def result(self, handle: JobHandle) -> JobResult:
        job_id = handle.job_id
        if job_id not in self._known:
            raise KeyError(f"unknown job {job_id!r}")
        while job_id not in self._results:
            self._pump()
            if job_id in self._results:
                break
            waits: list[Any] = [x.conn for x in self._running.values()]
            waits += [x.proc.sentinel for x in self._running.values()]
            soonest = min((x.deadline for x in self._running.values()), default=None)
            wait_s = 0.05 if soonest is None else max(0.0, min(soonest - time.monotonic(), 1.0))
            if waits:
                mp_wait(waits, wait_s)
        return self._results[job_id]

    def close(self) -> None:
        """Kill any still-running job trees and drop queued jobs. Safe to call twice."""
        for spec in self._pending:
            self._results[spec.job_id] = JobResult(
                spec.job_id, SimStatus.FAILED, None, "executor closed before the job started", 0.0
            )
        self._pending.clear()
        for job_id in list(self._running):
            r = self._running[job_id]
            _kill_tree(r.proc)
            self._results[job_id] = JobResult(
                job_id, SimStatus.FAILED, None, "executor closed before the job finished", 0.0
            )
            r.conn.close()
            del self._running[job_id]

    def __enter__(self) -> ProcessExecutor:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def select_executor(
    name: str, max_workers: int = 1, runtime: SimulatorRuntime | None = None
) -> Executor:
    """Exactly one executor, chosen by the config ``executor`` setting."""
    if name == "serial":
        return SerialExecutor(runtime)
    if name == "process":
        return ProcessExecutor(max_workers, runtime)
    raise ValueError(f"unknown executor {name!r}")
