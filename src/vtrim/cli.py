"""VTrim command line: ``vtrim doctor | list | run | reproduce``."""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import subprocess
import sys
from pathlib import Path

from vtrim import __version__
from vtrim.core.config import REPO_ROOT, config_sha256
from vtrim.core.results import RunManifest, RunStatus
from vtrim.execution.artifacts import new_run_id, read_manifest, write_manifest
from vtrim.execution.config import ENV_VARS, ExecutionConfigError, ResolvedConfig, resolve_config
from vtrim.execution.environment import capture_environment, python_ok
from vtrim.experiments.registry import EXPERIMENTS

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


def _unused_setting_warnings(rc: ResolvedConfig) -> list[str]:
    """Settings recorded but not yet consumed by the runner (until Phase 3 PR 2)."""
    out = []
    for name in ("ngspice", "ngspice_timeout_s"):
        if getattr(rc, name).source != "default":
            out.append(
                f"{name} is recorded but not yet used by the runner (Phase 3 PR 2); "
                "it has no effect on this run"
            )
    return out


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
    return 0 if ok else 1


def _label(cfg: ResolvedConfig) -> str | None:
    v = cfg.machine_label.value
    return v if isinstance(v, str) and v != "unknown" else None


def cmd_list(_: argparse.Namespace) -> int:
    for e in EXPERIMENTS.values():
        print(f"{e.experiment_id}  [{e.owner:>3}]  {e.title}: {e.required_evidence}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    exp = EXPERIMENTS.get(args.experiment)
    if exp is None:
        print(f"unknown experiment {args.experiment!r}; see `vtrim list`", file=sys.stderr)
        return 2
    cfg = (
        Path(args.config)
        if args.config
        else REPO_ROOT / f"configs/experiments/{exp.experiment_id}.yaml"
    )
    try:
        rc = _resolve(args)
    except ExecutionConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    run_id = new_run_id(exp.experiment_id)
    manifest = RunManifest(
        experiment_id=exp.experiment_id,
        run_id=run_id,
        status=RunStatus.UNAVAILABLE,
        git_commit=_git_commit(),
        git_dirty=_git_dirty(),
        config_sha256=config_sha256(cfg) if cfg.exists() else None,
        seed=args.seed,
        sample_count_requested=args.samples,
        warnings=[
            f"{exp.experiment_id} pipeline not implemented yet; no results produced",
            *_unused_setting_warnings(rc),
        ],
        environment=capture_environment(rc.ngspice_path, _label(rc)),
        config=rc.as_settings(),
    )
    results_dir = rc.results_dir.value
    assert isinstance(results_dir, Path)
    path = write_manifest(results_dir / run_id, manifest)
    print(f"{exp.experiment_id}: status={manifest.status.value} manifest={path}")
    return 3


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
    doctor.set_defaults(fn=cmd_doctor)
    sub.add_parser("list", help="list experiments").set_defaults(fn=cmd_list)
    r = sub.add_parser("run", help="run an experiment")
    r.add_argument("experiment")
    r.add_argument("--config")
    r.add_argument("--seed", type=int, default=42)
    r.add_argument("--samples", type=int)
    r.set_defaults(fn=cmd_run)
    rp = sub.add_parser("reproduce", help="reproduce a run from its manifest")
    rp.add_argument("--manifest", required=True)
    rp.set_defaults(fn=cmd_reproduce)
    args = p.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
