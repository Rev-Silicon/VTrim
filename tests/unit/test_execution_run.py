"""Phase 3 PR 2: runtime injection, executors, seeds, run directories, `vtrim run`."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from _manifest_kw import NEW

from vtrim.circuit import ngspice
from vtrim.circuit.ngspice import SimulatorRuntime
from vtrim.cli import main
from vtrim.core.interfaces import SimStatus
from vtrim.core.results import RunManifest, RunStatus
from vtrim.execution.artifacts import read_manifest
from vtrim.execution.config import resolve_config
from vtrim.execution.executor import (
    JobSpec,
    JobSpecError,
    JobUnavailable,
    ProcessExecutor,
    SerialExecutor,
    TargetOutput,
    select_executor,
)
from vtrim.execution.loading import validate
from vtrim.execution.rundir import RunDirectory
from vtrim.execution.runtime import simulator_runtime
from vtrim.execution.seeds import sample_seed
from vtrim.experiments.registry import EXPERIMENTS, ExperimentSpec

TS = "2000-01-01T00:00:00+00:00"


# ---- SimulatorRuntime -----------------------------------------------------------------------
def test_runtime_exe_and_timeout_are_used_and_path_is_not_searched(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen: dict[str, Any] = {}

    class P:
        returncode, stdout, stderr = 1, b"", b"syntax error"

    def fake_run(cmd: list[str], **kw: Any) -> P:
        seen["cmd"], seen["timeout"] = cmd, kw["timeout"]
        return P()

    monkeypatch.setattr(ngspice.subprocess, "run", fake_run)
    assert not hasattr(ngspice, "shutil")  # no PATH lookup is even importable here
    exe = tmp_path / "my-ngspice"
    run = ngspice.run_deck("* d\n", tmp_path / "r", SimulatorRuntime(exe, 12.5))
    assert run.status is SimStatus.FAILED
    assert seen["cmd"][0] == str(exe) and seen["timeout"] == 12.5


def test_runtime_none_is_unavailable_and_runs_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def boom(*a: object, **k: object) -> None:
        raise AssertionError("subprocess must not run")

    monkeypatch.setattr(ngspice.subprocess, "run", boom)
    run = ngspice.run_deck("* d\n", tmp_path, SimulatorRuntime(None, 5.0))
    assert run.status is SimStatus.UNAVAILABLE and not run.vectors


def test_l3_builds_runtime_from_config(tmp_path: Path) -> None:
    exe = tmp_path / "ngspice"
    exe.write_text("", encoding="utf-8")
    rc = resolve_config({"ngspice": str(exe), "ngspice_timeout_s": 9}, {}, home=tmp_path)
    assert simulator_runtime(rc) == SimulatorRuntime(exe.resolve(), 9.0)


# ---- seeds ----------------------------------------------------------------------------------
# Pinned from numpy SeedSequence(42, spawn_key=(i,)).generate_state(1, uint64)[0].
PINNED = (16138347438539916964, 3747978530954135749)


def test_sample_seed_is_stable_and_order_independent() -> None:
    forward = [sample_seed(42, i) for i in range(5)]
    backward = [sample_seed(42, i) for i in reversed(range(5))][::-1]
    assert forward == backward == [sample_seed(42, i) for i in range(5)]
    assert len(set(forward)) == 5 and sample_seed(43, 0) != forward[0]
    assert sample_seed(42, 0) == PINNED[0] and sample_seed(42, 3) == PINNED[1]


def test_sample_seed_rejects_bad_input() -> None:
    for bad in ((-1, 0), (1, -1), (True, 0), (1, 1.5)):
        with pytest.raises(ValueError):
            sample_seed(*bad)  # type: ignore[arg-type]


# ---- executor -------------------------------------------------------------------------------
def ok_target(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
    return {"x": inputs["x"] * 2, "seed": seed}


def bad_target(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
    raise RuntimeError("did not converge")


def nonjson_target(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
    return {"v": float("nan")}


M = __name__


def _spec(target: str, sample: int = 0, **inputs: Any) -> JobSpec:
    return JobSpec("E99", sample, f"{M}:{target}", inputs or {"x": 1}, 7, 5.0)


def test_serial_ok() -> None:
    ex = SerialExecutor()
    res = ex.result(ex.submit(_spec("ok_target", x=3)))
    assert res.status is SimStatus.OK and res.outputs == {"x": 6, "seed": 7} and res.error is None
    assert res.job_id == "E99-s000000" and res.elapsed_s >= 0


@pytest.mark.parametrize("target", ["bad_target", "nonjson_target", "missing_fn"])
def test_serial_failure_is_failed_with_error_never_zeros(target: str) -> None:
    ex = SerialExecutor()
    res = ex.result(ex.submit(_spec(target)))
    assert res.status is SimStatus.FAILED and res.outputs is None and res.error
    if target == "bad_target":
        assert res.error == "RuntimeError: did not converge" and "Traceback" in str(res.traceback)


def test_serial_continues_after_failure_and_keeps_results() -> None:
    ex = SerialExecutor()
    h = [ex.submit(_spec(t, i)) for i, t in enumerate(("ok_target", "bad_target", "ok_target"))]
    assert [ex.result(x).status for x in h] == [SimStatus.OK, SimStatus.FAILED, SimStatus.OK]
    with pytest.raises(JobSpecError, match="duplicate"):
        ex.submit(_spec("ok_target", 0))


@pytest.mark.parametrize(
    "kw",
    [
        {"experiment_id": ""},
        {"sample_id": -1},
        {"sample_id": True},
        {"target": "no_colon"},
        {"seed": -1},
        {"timeout_s": 0},
        {"inputs": {"a": object()}},
        {"inputs": {"a": float("nan")}},
    ],
)
def test_jobspec_validation(kw: dict[str, Any]) -> None:
    base: dict[str, Any] = {
        "experiment_id": "E1", "sample_id": 0, "target": "m:f", "inputs": {}, "seed": 1,
        "timeout_s": 1.0,
    }  # fmt: skip
    with pytest.raises(JobSpecError):
        JobSpec(**{**base, **kw})
    s = JobSpec(**base)
    with pytest.raises(AttributeError):
        s.seed = 2  # type: ignore[misc]


def test_executor_selection() -> None:
    assert isinstance(select_executor("serial"), SerialExecutor)
    assert isinstance(select_executor("process", 2), ProcessExecutor)
    with pytest.raises(ValueError):
        ProcessExecutor(0)
    with pytest.raises(ValueError):
        select_executor("slurm")


# ---- run directory --------------------------------------------------------------------------
def _manifest(run_id: str = "E99-test") -> RunManifest:
    return RunManifest(**NEW, created_utc=TS, experiment_id="E99", run_id=run_id, seed=1)


def test_rundir_layout_events_and_checksums(tmp_path: Path) -> None:
    ex = SerialExecutor()
    with RunDirectory.create(tmp_path, _manifest()) as run:
        run.write_config({"a": 1})
        run.write_input("deck.cir", "* deck\n")
        run.write_log("stdout.txt", "hello")
        assert read_manifest(run.path / "manifest.json").status is RunStatus.RUNNING
        for i, t in enumerate(("ok_target", "bad_target")):
            run.log_event("job_submitted", job_id=f"E99-s{i:06d}")
            run.record_job(ex.result(ex.submit(_spec(t, i))))
        m = run.finish(RunStatus.PARTIAL, sample_count_completed=1)
    root = tmp_path / "E99-test"
    for name in ("manifest.json", "config.json", "events.jsonl"):
        assert (root / name).is_file()
    assert all((root / d).is_dir() for d in ("inputs", "outputs", "logs"))
    assert (root / "outputs" / "E99-s000000.json").is_file()
    err = json.loads((root / "outputs" / "E99-s000001.error.json").read_text(encoding="utf-8"))
    assert err["status"] == "failed" and "did not converge" in err["error"]
    lines = (root / "events.jsonl").read_text(encoding="utf-8").splitlines()
    events = [json.loads(x) for x in lines]
    assert all(set(e) == {"ts", "level", "event", "job_id", "status"} for e in events)
    assert [e["event"] for e in events][0] == "run_started"
    assert events[-1]["event"] == "run_finished" and events[-1]["status"] == "partial"
    assert any(e["level"] == "error" and e["job_id"] == "E99-s000001" for e in events)
    on_disk = read_manifest(root / "manifest.json")
    assert on_disk.status is RunStatus.PARTIAL and on_disk.sample_count_completed == 1
    expected = {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file() and p.name != "manifest.json"
    }
    assert on_disk.artifacts == expected == m.artifacts
    assert {"config.json", "events.jsonl", "inputs/deck.cir", "logs/stdout.txt"} <= set(expected)
    validate(json.loads((root / "manifest.json").read_text(encoding="utf-8")), "run_manifest")


def test_crash_writes_failed_manifest_and_keeps_partial_outputs(tmp_path: Path) -> None:
    run_ctx = RunDirectory.create(tmp_path, _manifest())
    with pytest.raises(RuntimeError, match="boom"), run_ctx as run:
        run.write_output("partial.json", {"k": 1})
        raise RuntimeError("boom")
    root = tmp_path / "E99-test"
    m = read_manifest(root / "manifest.json")
    assert m.status is RunStatus.FAILED and any("RuntimeError: boom" in w for w in m.warnings)
    assert "outputs/partial.json" in m.artifacts and (root / "outputs" / "partial.json").exists()
    assert "logs/crash.txt" in m.artifacts
    last = json.loads((root / "events.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert last["event"] == "run_finished" and last["status"] == "failed"


def test_rundir_never_reuses_and_rejects_escapes(tmp_path: Path) -> None:
    RunDirectory.create(tmp_path, _manifest())
    with pytest.raises(FileExistsError):
        RunDirectory.create(tmp_path, _manifest())
    run = RunDirectory.create(tmp_path, _manifest("E99-other"))
    with pytest.raises(ValueError, match="escapes"):
        run.write_input("../evil", "x")


# ---- vtrim run ------------------------------------------------------------------------------
def _patch_exp(monkeypatch: pytest.MonkeyPatch, target: str | None) -> None:
    exp = ExperimentSpec("E99", "t", "e", "X", f"{M}:{target}" if target else None)
    monkeypatch.setitem(EXPERIMENTS, "E99", exp)
    monkeypatch.setattr("vtrim.cli.capture_environment", lambda *a, **k: None)


def _run(tmp_path: Path, *extra: str) -> tuple[int, RunManifest, Path]:
    rc = main(
        [
            "--results-dir",
            str(tmp_path / "out"),
            "run",
            "E99",
            "--purpose",
            "development",
            "--profile",
            "test",
            *extra,
        ]
    )
    (path,) = (tmp_path / "out").glob("*/manifest.json")
    return rc, read_manifest(path), path.parent


def test_run_unimplemented_is_unavailable_with_events(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_exp(monkeypatch, None)
    rc, m, root = _run(tmp_path)
    assert rc == 3 and m.status is RunStatus.UNAVAILABLE
    assert any("pipeline not implemented" in w for w in m.warnings)
    assert (root / "events.jsonl").is_file() and "config.json" in m.artifacts


def test_run_samples_use_per_sample_seeds(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_exp(monkeypatch, "ok_target")
    monkeypatch.setattr(f"{M}.ok_target", lambda i, s, runtime=None: {"seed": s, "x": 0})
    rc, m, root = _run(tmp_path, "--samples", "3", "--seed", "42")
    assert rc == 0 and m.status is RunStatus.PASSED and m.sample_count_completed == 3
    seeds = [
        json.loads((root / "outputs" / f"E99-s{i:06d}.json").read_text(encoding="utf-8"))["seed"]
        for i in range(3)
    ]
    assert seeds == [sample_seed(42, i) for i in range(3)]


def test_run_partial_hint_rolls_up_to_partial_with_notes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_exp(monkeypatch, "ok_target")

    def hinted(i: dict[str, Any], s: int, runtime: Any = None) -> TargetOutput:
        return TargetOutput(
            {"v": 1.0},
            {},
            (),
            {"run_status_hint": "partial", "partial_reason": "2 checks vacuous"},
        )

    monkeypatch.setattr(f"{M}.ok_target", hinted)
    rc, m, _ = _run(tmp_path)
    assert m.status is RunStatus.PARTIAL and rc == 1
    assert m.metrics == {"v": 1.0} and m.sample_count_completed == 1
    assert m.warnings == ["E99-s000000: partial: 2 checks vacuous"]


def test_run_without_hint_or_with_other_hint_stays_passed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_exp(monkeypatch, "ok_target")
    monkeypatch.setattr(
        f"{M}.ok_target",
        lambda i, s, runtime=None: TargetOutput({"v": 1.0}, {}, (), {"run_status_hint": "other"}),
    )
    rc, m, _ = _run(tmp_path)
    assert m.status is RunStatus.PASSED and rc == 0 and not m.warnings


def test_run_failed_job_is_partial_and_retained(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_exp(monkeypatch, "ok_target")

    def flaky(i: dict[str, Any], s: int, runtime: Any = None) -> dict[str, Any]:
        if s == sample_seed(1, 1):
            raise ValueError("bad sample")
        return {"s": s}

    monkeypatch.setattr(f"{M}.ok_target", flaky)
    rc, m, root = _run(tmp_path, "--samples", "3", "--seed", "1")
    assert rc == 1 and m.status is RunStatus.PARTIAL and m.sample_count_completed == 2
    assert any("E99-s000001" in w and "bad sample" in w for w in m.warnings)
    assert (root / "outputs" / "E99-s000001.error.json").exists()


def test_run_all_failed_and_runner_crash(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_exp(monkeypatch, "bad_target")
    rc, m, _ = _run(tmp_path, "--samples", "2")
    assert rc == 1 and m.status is RunStatus.FAILED and m.sample_count_completed == 0
    # a crash in the runner itself still leaves a failed manifest
    monkeypatch.setattr("vtrim.cli.sample_seed", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    _patch_exp(monkeypatch, "ok_target")
    rc2 = main(
        [
            "--results-dir",
            str(tmp_path / "out2"),
            "run",
            "E99",
            "--purpose",
            "development",
            "--profile",
            "test",
        ]
    )
    (p2,) = (tmp_path / "out2").glob("*/manifest.json")
    m2 = read_manifest(p2)
    assert rc2 == 1 and m2.status is RunStatus.FAILED and any("disk" in w for w in m2.warnings)
    assert "run crashed" in capsys.readouterr().err


# ---- redaction, atomic writes, unavailable roll-up --------------------------------------------
def test_home_paths_are_redacted_in_error_json_crash_log_and_warnings(tmp_path: Path) -> None:
    home = Path.home()
    secret = home / "secret_proj" / "x.py"

    def leaky(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
        raise FileNotFoundError(f"no file {secret}")

    globals()["leaky"] = leaky
    ex = SerialExecutor()
    res = ex.result(ex.submit(_spec("leaky")))
    assert str(secret) in str(res.error)
    ctx = RunDirectory.create(tmp_path, _manifest())
    with pytest.raises(RuntimeError), ctx as run:
        run.record_job(res)
        run.finish(RunStatus.FAILED, warnings=[f"bad {secret}"])
        raise RuntimeError(f"late {secret}")
    # finish() ran first, so exercise the crash log via a fresh run
    ctx2 = RunDirectory.create(tmp_path, _manifest("E99-crash"))
    with pytest.raises(RuntimeError), ctx2:
        raise RuntimeError(f"late {secret}")
    texts = [
        (tmp_path / "E99-test" / "outputs" / "E99-s000000.error.json").read_text(encoding="utf-8"),
        (tmp_path / "E99-crash" / "logs" / "crash.txt").read_text(encoding="utf-8"),
        (tmp_path / "E99-test" / "manifest.json").read_text(encoding="utf-8"),
        (tmp_path / "E99-crash" / "manifest.json").read_text(encoding="utf-8"),
    ]
    for t in texts:
        for h in (str(home), str(home).replace(chr(92), chr(92) * 2), home.as_posix()):
            assert h not in t
        assert "~" in t


def test_writes_are_atomic(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[Path] = []
    import vtrim.execution.rundir as rd

    real = rd.write_bytes_atomic
    monkeypatch.setattr(rd, "write_bytes_atomic", lambda p, d: (calls.append(p), real(p, d))[1])
    run = RunDirectory.create(tmp_path, _manifest())
    run.write_input("a.cir", "x")
    run.write_log("b.txt", b"y")
    assert [c.name for c in calls] == ["a.cir", "b.txt"]
    assert not list(run.path.rglob("*.tmp"))


def unavail_target(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
    raise JobUnavailable("devsim not installed")


def test_unavailable_job_has_status_and_no_outputs() -> None:
    ex = SerialExecutor()
    res = ex.result(ex.submit(_spec("unavail_target")))
    assert res.status is SimStatus.UNAVAILABLE and res.outputs is None
    assert res.error == "devsim not installed"


def test_run_all_unavailable_exits_3(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_exp(monkeypatch, "unavail_target")
    rc, m, _ = _run(tmp_path, "--samples", "2")
    assert rc == 3 and m.status is RunStatus.UNAVAILABLE and m.sample_count_completed == 0
    assert m.sample_count_requested == 2


def test_run_unavailable_mixed_with_ok_is_partial(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_exp(monkeypatch, "ok_target")

    def mixed(i: dict[str, Any], s: int, runtime: Any = None) -> dict[str, Any]:
        if s == sample_seed(1, 1):
            raise JobUnavailable("no tool")
        return {"s": s}

    monkeypatch.setattr(f"{M}.ok_target", mixed)
    rc, m, _ = _run(tmp_path, "--samples", "2", "--seed", "1")
    assert rc == 1 and m.status is RunStatus.PARTIAL and m.sample_count_completed == 1


def test_run_failed_plus_unavailable_is_failed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_exp(monkeypatch, "ok_target")

    def mixed(i: dict[str, Any], s: int, runtime: Any = None) -> dict[str, Any]:
        if s == sample_seed(1, 0):
            raise JobUnavailable("no tool")
        raise ValueError("bad")

    monkeypatch.setattr(f"{M}.ok_target", mixed)
    rc, m, _ = _run(tmp_path, "--samples", "2", "--seed", "1")
    assert rc == 1 and m.status is RunStatus.FAILED


def test_run_requested_count_defaults_to_one_and_inputs_hold_no_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_exp(monkeypatch, "ok_target")
    seen: list[Any] = []

    def spy(i: dict[str, Any], s: int, runtime: Any = None) -> dict[str, Any]:
        seen.append((i, runtime))
        return {"s": s}

    monkeypatch.setattr(f"{M}.ok_target", spy)
    rc, m, _ = _run(tmp_path)
    assert rc == 0 and m.sample_count_requested == 1
    assert seen[0][0] == {} and isinstance(seen[0][1], SimulatorRuntime)
