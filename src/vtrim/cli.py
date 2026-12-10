"""VTrim command line: ``vtrim doctor | list | run | reproduce``."""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from vtrim import __version__
from vtrim.circuit.ngspice import SimulatorRuntime
from vtrim.core.config import REPO_ROOT
from vtrim.core.interfaces import RunPurpose, SimStatus
from vtrim.core.results import RunManifest, RunProfile, RunStatus
from vtrim.execution.artifacts import new_run_id, profile_sha256, read_manifest, utc_now_iso
from vtrim.execution.config import ENV_VARS, ExecutionConfigError, ResolvedConfig, resolve_config
from vtrim.execution.environment import capture_environment, python_ok
from vtrim.execution.executor import JobSpec, ProcessExecutor, resolve_target, select_executor
from vtrim.execution.loading import config_sha256
from vtrim.execution.probes import ProbeResult, run_probes
from vtrim.execution.rundir import RunDirectory
from vtrim.execution.runtime import simulator_runtime
from vtrim.execution.seeds import sample_seed
from vtrim.experiments.registry import EXPERIMENTS, ExperimentSpec
from vtrim.experiments.sweep import SweepError, grid, parse_axes

PROFILE_NAME_RE = r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"
SNAPSHOT_MANIFEST = REPO_ROOT / "tests" / "snapshots" / "manifest.json"
_CLI_FLAGS = {
    "results_dir": "--results-dir",
    "ngspice": "--ngspice",
    "ngspice_timeout_s": "--ngspice-timeout-s",
    "executor": "--executor",
    "max_workers": "--max-workers",
    "config_path": "--machine-config",
    "machine_label": "--machine-label",
}


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.CalledProcessError):
        return None


def _git_dirty() -> bool | None:
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return bool(out.stdout.strip())


def _resolve(args: argparse.Namespace) -> ResolvedConfig:
    return resolve_config({name: getattr(args, name, None) for name in ENV_VARS})


def _reference_ngspice(path: Path = SNAPSHOT_MANIFEST) -> str | None:
    """ngspice version of the reference snapshots (ADR 0004 section 6), or None."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        v = doc["environment"]["ngspice"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return v if isinstance(v, str) and v != "unknown" else None


def functional_ok(found: Sequence[ProbeResult], *, require_ngspice: bool) -> bool:
    """Exit status of `doctor --functional`: any broken probe fails the command.

    With --require-ngspice, the ngspice probe must also be ``ok``: a configured binary that
    cannot start reports ``unavailable`` and must not pass.
    """
    if any(p.status == "broken" for p in found):
        return False
    if require_ngspice:
        return any(p.name == "ngspice" and p.status == "ok" for p in found)
    return True


def cmd_doctor(args: argparse.Namespace) -> int:
    try:
        cfg = _resolve(args)
    except ExecutionConfigError as exc:
        print(f"  [FAIL] config: {exc}")
        return 1
    env = capture_environment(cfg.ngspice_path, _label(cfg))
    print(f"vtrim {__version__} | python {platform.python_version()} | {platform.platform()}")
    print("environment:")
    for key, val in env.model_dump().items():
        print(f"  {key}: {val}")
    print("config (value, source):")
    for key, setting in cfg.as_settings().items():
        print(f"  {key}: {setting.value} [{setting.source}]")
    print(f"  machine file present: {cfg.config_file_found}")

    print("checks:")
    ok = True
    py_ok = python_ok()
    ok &= py_ok
    print(f"  [{'ok' if py_ok else 'FAIL'}] python >= 3.12 (found {env.python})")
    required = ["numpy", "scipy", "pydantic", "yaml", "jsonschema", "matplotlib"]
    optional_py = ["devsim", "gmsh", "streamlit"]
    for mod in required:
        found = importlib.util.find_spec(mod) is not None
        ok &= found
        print(f"  [{'ok' if found else 'MISSING'}] {mod} (required)")
    for mod in optional_py:
        found = importlib.util.find_spec(mod) is not None
        print(f"  [{'ok' if found else 'unavailable'}] {mod} (optional)")
    for d in ("schemas", "netlists"):
        present = (REPO_ROOT / d).is_dir()
        ok &= present
        print(f"  [{'ok' if present else 'MISSING'}] {d}/ (v0.1 runs from a source checkout only)")
    ng = cfg.ngspice.value
    ng_status = "ok" if ng else ("MISSING" if args.require_ngspice else "unavailable")
    ng_role = "required for circuit work" if args.require_ngspice else "circuit backend"
    print(f"  [{ng_status}] ngspice ({ng_role})" + (f" {ng}" if ng else ""))
    if ng and env.ngspice is None:
        print("  [WARNING] ngspice version could not be determined")
    ref = _reference_ngspice()
    if env.ngspice and ref and env.ngspice != ref:
        print(
            f"  [WARNING] ngspice {env.ngspice} differs from the reference {ref} "
            "(tests/snapshots/manifest.json); circuit snapshot comparisons are not comparable"
        )
    elif env.ngspice and ref:
        print(f"  [ok] ngspice version matches reference {ref}")
    if args.require_ngspice and not ng:
        ok = False
    if args.functional:
        print("functional probes (tiny real jobs in subprocesses):")
        probe_results = run_probes(cfg.ngspice_path)
        for probe in probe_results:
            print(probe.line())
        ok &= functional_ok(probe_results, require_ngspice=args.require_ngspice)
    return 0 if ok else 1


def _label(cfg: ResolvedConfig) -> str | None:
    v = cfg.machine_label.value
    return v if isinstance(v, str) and v != "unknown" else None


def cmd_list(_: argparse.Namespace) -> int:
    for e in EXPERIMENTS.values():
        print(f"{e.experiment_id}  [{e.owner:>3}]  {e.title}: {e.required_evidence}")
    return 0


def _check_purpose(args: argparse.Namespace) -> None:
    """Purpose and profile are required; production needs an explicit lead approval reference."""
    if not re.fullmatch(PROFILE_NAME_RE, args.profile or ""):
        raise ValueError(f"--profile {args.profile!r} must match {PROFILE_NAME_RE}")
    approval = (args.production_approval or "").strip()
    if args.purpose == RunPurpose.PRODUCTION.value:
        if not approval:
            raise ValueError(
                "--purpose production is refused (exit 2, nothing written) without "
                "--production-approval REF (the project lead's recorded go-ahead; "
                "see docs/PRODUCTION_READINESS.md)"
            )
    elif args.production_approval is not None:
        raise ValueError("--production-approval is only valid with --purpose production")


def cmd_run(args: argparse.Namespace) -> int:
    exp = EXPERIMENTS.get(args.experiment)
    if exp is None:
        print(f"unknown experiment {args.experiment!r}; see `vtrim list`", file=sys.stderr)
        return 2
    try:
        _check_purpose(args)
        axes = parse_axes(args.set or [], args.sweep or [], exp.sweepable, exp.experiment_id)
        rc = _resolve(args)
        runtime = simulator_runtime(rc)
    except (SweepError, ExecutionConfigError, ValueError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    points = grid(axes)  # one empty point for a plain run
    sweep = (
        {"axes": axes, "n_points": len(points), "design": "one run per grid point"}
        if len(points) > 1 or args.sweep
        else None
    )
    codes = []
    for i, point in enumerate(points):
        info = None if sweep is None else {**sweep, "point_index": i}
        codes.append(_run_point(args, exp, rc, runtime, point, info))
    return max(codes, key=lambda c: (c != 0, c))


def _run_point(
    args: argparse.Namespace,
    exp: ExperimentSpec,
    rc: ResolvedConfig,
    runtime: SimulatorRuntime,
    overrides: dict[str, float | str],
    sweep: dict[str, Any] | None,
) -> int:
    cfg = (
        Path(args.config)
        if args.config
        else REPO_ROOT / f"configs/experiments/{exp.experiment_id}.yaml"
    )
    n_samples = args.samples if args.samples is not None else 1
    manifest = RunManifest(
        experiment_id=exp.experiment_id,
        parameter_sources=list(exp.parameter_sources),
        run_id=new_run_id(exp.experiment_id),
        git_commit=_git_commit(),
        git_dirty=_git_dirty(),
        config_sha256=config_sha256(cfg) if cfg.exists() else None,
        seed=args.seed,
        sample_count_requested=n_samples,
        model_fidelity=exp.model_fidelity,
        is_fixture=exp.is_fixture,
        warnings=list(exp.notes),
        environment=capture_environment(rc.ngspice_path, _label(rc)),
        config=rc.as_settings(),
        run_purpose=RunPurpose(args.purpose),
        profile=RunProfile(
            name=args.profile,
            sha256=profile_sha256(
                exp.experiment_id,
                config_sha256(cfg) if cfg.exists() else None,
                {k: {"value": v, "unit": exp.sweepable[k]} for k, v in overrides.items()},
            ),
        ),
        production_approval=(args.production_approval or "").strip() or None,
        created_utc=utc_now_iso(),
    )
    results_dir = rc.results_dir.value
    assert isinstance(results_dir, Path)
    try:
        with RunDirectory.create(results_dir, manifest) as run:
            experiment_config: dict[str, Any] = {"name": cfg.name, "sha256": manifest.config_sha256}
            if overrides:
                experiment_config["overrides"] = {
                    k: {"value": v, "unit": exp.sweepable[k]} for k, v in overrides.items()
                }
            if sweep is not None:
                experiment_config["sweep"] = sweep
            run.write_config(
                {
                    "execution": {
                        k: v.model_dump(mode="json") for k, v in rc.as_settings().items()
                    },
                    "experiment_config": experiment_config,
                    "seed": args.seed,
                    "samples": n_samples,
                }
            )
            final = _run_jobs(
                run, exp.experiment_id, exp.target, exp.aggregate, n_samples, args.seed, rc,
                runtime, dict(overrides),
            )  # fmt: skip
    except Exception as exc:  # RunDirectory already wrote a failed manifest with the error
        print(f"{exp.experiment_id}: run crashed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(f"{exp.experiment_id}: status={final.status.value} manifest={run.path / 'manifest.json'}")
    return {RunStatus.PASSED: 0, RunStatus.UNAVAILABLE: 3}.get(final.status, 1)


def _roll_up(ok: int, unavailable: int, total: int) -> RunStatus:
    """Run status from job outcomes; a status is never upgraded.

    all OK -> passed; all UNAVAILABLE -> unavailable; at least one OK mixed with failed or
    unavailable jobs -> partial; otherwise (no OK job) -> failed. Zero jobs is not a pass.
    """
    if total > 0 and ok == total:
        return RunStatus.PASSED
    if total > 0 and unavailable == total:
        return RunStatus.UNAVAILABLE
    return RunStatus.PARTIAL if ok > 0 else RunStatus.FAILED


def _run_jobs(
    run: RunDirectory,
    experiment_id: str,
    target: str | None,
    aggregate: str | None,
    n_samples: int,
    master_seed: int,
    rc: ResolvedConfig,
    runtime: SimulatorRuntime,
    inputs: dict[str, Any] | None = None,
) -> RunManifest:
    if target is None:
        return run.finish(
            RunStatus.UNAVAILABLE,
            warnings=[f"{experiment_id} pipeline not implemented yet; no results produced"],
        )
    executor_name = rc.executor.value
    workers = rc.max_workers.value
    assert isinstance(executor_name, str) and isinstance(workers, int)
    executor = select_executor(executor_name, workers, runtime)
    failed: list[str] = []
    metrics: dict[str, float | None] = {}
    records: list[dict[str, Any] | None] = []  # per-sample records for an optional reducer
    unavailable = 0
    try:
        handles = []
        for i in range(n_samples):
            spec = JobSpec(
                experiment_id,
                i,
                target,
                dict(inputs or {}),
                sample_seed(master_seed, i),
                runtime.timeout_s,
            )
            run.log_event("job_submitted", job_id=spec.job_id)
            handles.append(executor.submit(spec))
        # Collected in sample order, so parallel runs record like serial ones.
        for handle in handles:
            result = executor.result(handle)
            run.record_job(result)
            if result.status is SimStatus.UNAVAILABLE:
                unavailable += 1
            if result.status is not SimStatus.OK:
                failed.append(f"{result.job_id}: {result.status.value}: {result.error}")
            if result.target_output is not None:  # partial metrics are kept for FAILED jobs too
                tag = f"{result.job_id}." if n_samples > 1 else ""
                metrics.update({f"{tag}{k}": v for k, v in result.target_output.metrics.items()})
            out = result.target_output
            records.append(
                None if out is None else {"metrics": out.metrics, **out.data.get("sample", {})}
            )
    finally:
        if isinstance(executor, ProcessExecutor):
            executor.close()  # also on errors and KeyboardInterrupt
    if aggregate is not None:
        reducer = resolve_target(aggregate)
        metrics.update({f"agg.{k}": v for k, v in reducer(records).items()})
    done = n_samples - len(failed)
    status = _roll_up(done, unavailable, n_samples)
    return run.finish(status, metrics=metrics or None, warnings=failed, sample_count_completed=done)


def cmd_reproduce(args: argparse.Namespace) -> int:
    m = read_manifest(Path(args.manifest))
    print(
        f"manifest {m.run_id}: experiment={m.experiment_id} status={m.status.value} "
        f"commit={m.git_commit} seed={m.seed}"
    )
    print("reproduce: not implemented yet", file=sys.stderr)
    return 3


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vtrim", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    for name, flag in _CLI_FLAGS.items():
        p.add_argument(flag, dest=name, default=None, help=f"overrides ${ENV_VARS[name]}")
    sub = p.add_subparsers(dest="cmd", required=True)
    doctor = sub.add_parser("doctor", help="check toolchain")
    doctor.add_argument(
        "--require-ngspice", action="store_true", help="fail if ngspice cannot be resolved"
    )
    doctor.add_argument(
        "--functional",
        action="store_true",
        help="run tiny real jobs for devsim, gmsh and ngspice (ok / unavailable / broken)",
    )
    doctor.set_defaults(fn=cmd_doctor)
    sub.add_parser("list", help="list experiments").set_defaults(fn=cmd_list)
    r = sub.add_parser("run", help="run an experiment")
    r.add_argument("experiment")
    r.add_argument("--config")
    r.add_argument(
        "--purpose", required=True, choices=[p.value for p in RunPurpose],
        help="why this run is made (recorded in the manifest; no default)",
    )  # fmt: skip
    r.add_argument(
        "--profile", required=True, metavar="NAME",
        help="run profile name (recorded with a hash of the experiment inputs; no default)",
    )  # fmt: skip
    r.add_argument(
        "--production-approval", metavar="REF",
        help="reference to the project lead's go-ahead; required for --purpose production",
    )  # fmt: skip
    r.add_argument("--seed", type=int, default=42)
    r.add_argument("--samples", type=int)
    r.add_argument(
        "--set", action="append", metavar="KEY=VALUE",
        help="override a sweepable parameter (SI value); repeatable",
    )  # fmt: skip
    r.add_argument(
        "--sweep", action="append", metavar="KEY=START:STOP:N",
        help="sweep over N points: one run per grid point, seeds paired across points; repeatable",
    )  # fmt: skip
    r.set_defaults(fn=cmd_run)
    rp = sub.add_parser("reproduce", help="reproduce a run from its manifest")
    rp.add_argument("--manifest", required=True)
    rp.set_defaults(fn=cmd_reproduce)
    args = p.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
