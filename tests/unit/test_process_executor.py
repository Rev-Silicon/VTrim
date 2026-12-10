"""ProcessExecutor: serial-identical results, per-job statuses, spawn safety (ADR 0004 s3-4)."""

from __future__ import annotations

import json
import multiprocessing
import os
import time
from pathlib import Path

import pytest

from vtrim.core.interfaces import SimStatus
from vtrim.execution.executor import (
    JobResult,
    JobSpec,
    JobSpecError,
    ProcessExecutor,
    SerialExecutor,
)
from vtrim.execution.seeds import sample_seed

T = "_exec_targets:"


def _specs(target: str, n: int = 6, master: int = 7, timeout: float = 60.0) -> list[JobSpec]:
    return [JobSpec("EX", i, T + target, {}, sample_seed(master, i), timeout) for i in range(n)]


def _run(ex: SerialExecutor | ProcessExecutor, specs: list[JobSpec]) -> list[JobResult]:
    handles = [ex.submit(s) for s in specs]
    return [ex.result(h) for h in handles]


def _core(r: JobResult) -> tuple[object, ...]:
    return (r.job_id, r.status, r.outputs, r.error, r.target_output)


@pytest.mark.parametrize("target", ["draw", "typed"])
def test_parallel_equals_serial_in_order(target: str) -> None:
    specs = _specs(target)
    serial = _run(SerialExecutor(), specs)
    with ProcessExecutor(2) as ex:
        parallel = _run(ex, specs)
    assert [_core(r) for r in parallel] == [_core(r) for r in serial]
    assert [r.job_id for r in parallel] == [s.job_id for s in specs]
    assert all(r.status is SimStatus.OK for r in parallel)


def test_seed_equality_and_worker_count_independence() -> None:
    specs = _specs("draw", n=4)
    with ProcessExecutor(1) as a, ProcessExecutor(3) as b:
        ra, rb = _run(a, specs), _run(b, specs)
    assert [_core(r) for r in ra] == [_core(r) for r in rb]
    for s, r in zip(specs, ra, strict=True):
        out = r.outputs
        assert out is not None
        assert out["seed"] == s.seed == sample_seed(7, s.sample_id)


def test_one_crash_does_not_stop_others() -> None:
    with ProcessExecutor(2) as ex:
        h = [
            ex.submit(JobSpec("EX", 0, T + "draw", {}, 1, 60.0)),
            ex.submit(JobSpec("EX", 1, T + "boom", {}, 2, 60.0)),
            ex.submit(JobSpec("EX", 2, T + "draw", {}, 3, 60.0)),
        ]
        r = [ex.result(x) for x in h]
    assert [x.status for x in r] == [SimStatus.OK, SimStatus.FAILED, SimStatus.OK]
    assert r[1].outputs is None and r[1].error is not None and "boom" in r[1].error
    assert r[1].traceback is not None


def test_job_unavailable_status() -> None:
    with ProcessExecutor(1) as ex:
        r = ex.result(ex.submit(JobSpec("EX", 0, T + "unavailable", {}, 1, 60.0)))
    assert r.status is SimStatus.UNAVAILABLE and r.error == "tool missing" and r.outputs is None


def test_per_job_timeout_leaves_other_jobs_ok() -> None:
    with ProcessExecutor(2) as ex:
        slow = ex.submit(JobSpec("EX", 0, T + "hang", {}, 1, 0.5))
        fast = ex.submit(JobSpec("EX", 1, T + "draw", {}, 2, 60.0))
        rs, rf = ex.result(slow), ex.result(fast)
    assert rs.status is SimStatus.TIMEOUT and rs.outputs is None and rs.error is not None
    assert rf.status is SimStatus.OK


def test_worker_death_is_a_failed_status_and_pool_recovers() -> None:
    with ProcessExecutor(1) as ex:
        dead = ex.result(ex.submit(JobSpec("EX", 0, T + "die", {}, 1, 60.0)))
        assert dead.status is SimStatus.FAILED and dead.error is not None
        again = ex.result(ex.submit(JobSpec("EX", 1, T + "draw", {}, 2, 60.0)))
    assert again.status is SimStatus.OK


def test_unresolvable_target_is_failed_not_crash() -> None:
    with ProcessExecutor(1) as ex:
        r = ex.result(ex.submit(JobSpec("EX", 0, "no_such_module_xyz:f", {}, 1, 60.0)))
    assert r.status is SimStatus.FAILED and r.error is not None


def test_duplicate_and_unknown_ids() -> None:
    with ProcessExecutor(1) as ex:
        s = JobSpec("EX", 0, T + "draw", {}, 1, 60.0)
        h = ex.submit(s)
        with pytest.raises(JobSpecError):
            ex.submit(s)
        ex.result(h)
        assert ex.result(h).status is SimStatus.OK  # idempotent
        with pytest.raises(KeyError):
            ex.result(type(h)("nope"))


def test_spawn_context_and_picklable_spec() -> None:
    import pickle

    s = _specs("draw", n=1)[0]
    assert pickle.loads(pickle.dumps(s)) == s
    ex = ProcessExecutor(1)
    assert multiprocessing.get_context("spawn").get_start_method() == "spawn"
    ex.close()


def test_invalid_worker_count() -> None:
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            ProcessExecutor(bad)  # type: ignore[arg-type]


def test_timed_out_job_stops_running(tmp_path: Path) -> None:
    marker = tmp_path / "late.txt"
    spec = JobSpec("EX", 0, T + "sleep_then_write", {"delay": 3.0, "marker": str(marker)}, 1, 1.0)
    nxt = JobSpec("EX", 1, T + "draw", {}, 2, 60.0)
    with ProcessExecutor(1) as ex:
        h0, h1 = ex.submit(spec), ex.submit(nxt)
        assert ex.result(h0).status is SimStatus.TIMEOUT
        assert ex.result(h1).status is SimStatus.OK
    time.sleep(4.0)
    assert not marker.exists()  # the callable did not continue after the timeout


def test_timeout_kills_solver_child_processes(tmp_path: Path) -> None:
    marker = tmp_path / "orphan.txt"
    spec = JobSpec(
        "EX", 0, T + "spawn_child_then_hang", {"delay": 4.0, "marker": str(marker)}, 1, 2.0
    )
    with ProcessExecutor(1) as ex:
        assert ex.result(ex.submit(spec)).status is SimStatus.TIMEOUT
    time.sleep(5.0)
    assert not marker.exists()  # the grandchild was killed with the job


def test_close_kills_running_and_is_idempotent() -> None:
    ex = ProcessExecutor(1)
    h = ex.submit(JobSpec("EX", 0, T + "hang", {}, 1, 60.0))
    q = ex.submit(JobSpec("EX", 1, T + "draw", {}, 2, 60.0))
    ex.close()
    ex.close()
    assert ex.result(h).status is SimStatus.FAILED
    assert ex.result(q).status is SimStatus.FAILED  # queued, never started


def test_timeout_must_be_finite_and_positive() -> None:
    for bad in (float("inf"), float("nan"), 0, -1.0):
        with pytest.raises(JobSpecError):
            JobSpec("EX", 0, T + "draw", {}, 1, bad)


@pytest.mark.skipif(os.name != "posix", reason="process groups are POSIX-only")
def test_grandchild_left_by_exited_job_is_killed(tmp_path: Path) -> None:
    marker = tmp_path / "leftover.txt"
    spec = JobSpec(
        "EX", 0, T + "leave_grandchild_and_return", {"delay": 4.0, "marker": str(marker)}, 1, 60.0
    )
    with ProcessExecutor(1) as ex:
        assert ex.result(ex.submit(spec)).status is SimStatus.OK
    time.sleep(5.0)
    assert not marker.exists()


def test_cli_process_executor_matches_serial(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`vtrim --executor process` is reachable from the CLI and records what serial records."""
    from vtrim.cli import main
    from vtrim.execution.artifacts import read_manifest
    from vtrim.experiments.registry import EXPERIMENTS, ExperimentSpec

    monkeypatch.setitem(EXPERIMENTS, "E99", ExperimentSpec("E99", "t", "e", "X", T + "typed"))
    monkeypatch.setattr("vtrim.cli.capture_environment", lambda *a, **k: None)
    metrics = {}
    for name, extra in (
        ("serial", []),
        ("process", ["--executor", "process", "--max-workers", "2"]),
    ):
        out = tmp_path / name
        rc = main(
            [
                *extra,
                "--results-dir",
                str(out),
                "run",
                "E99",
                "--purpose",
                "development",
                "--profile",
                "test",
                "--samples",
                "4",
                "--seed",
                "5",
            ]
        )
        (path,) = out.glob("*/manifest.json")
        m = read_manifest(path)
        assert rc == 0, m.warnings
        assert m.sample_count_completed == 4
        execution = json.loads((path.parent / "config.json").read_text())["execution"]
        assert execution["executor"]["value"] == name  # no silent fallback to serial
        metrics[name] = m.metrics
    assert metrics["serial"] and metrics["process"] == metrics["serial"]
