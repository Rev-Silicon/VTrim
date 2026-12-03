"""VTrim command line: ``vtrim doctor | list | run | reproduce``."""

from __future__ import annotations

import argparse
import importlib.util
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from vtrim import __version__
from vtrim.core.config import REPO_ROOT, config_sha256
from vtrim.core.results import RunManifest, RunStatus, new_run_id, read_manifest, write_manifest
from vtrim.experiments.registry import EXPERIMENTS


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.CalledProcessError):
        return None


def cmd_doctor(args: argparse.Namespace) -> int:
    print(f"vtrim {__version__} | python {platform.python_version()} | {platform.platform()}")
    required = ["numpy", "scipy", "pydantic", "yaml", "jsonschema", "matplotlib"]
    optional_py = ["devsim", "gmsh", "streamlit"]
    ok = True
    for mod in required:
        found = importlib.util.find_spec(mod) is not None
        ok &= found
        print(f"  [{'ok' if found else 'MISSING'}] {mod} (required)")
    for mod in optional_py:
        found = importlib.util.find_spec(mod) is not None
        print(f"  [{'ok' if found else 'unavailable'}] {mod} (optional)")
    ng = shutil.which("ngspice")
    ng_status = "ok" if ng else ("MISSING" if args.require_ngspice else "unavailable")
    ng_role = "required for circuit work" if args.require_ngspice else "circuit backend"
    print(f"  [{ng_status}] ngspice ({ng_role})" + (f" {ng}" if ng else ""))
    return 0 if ok and (ng or not args.require_ngspice) else 1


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
    run_id = new_run_id(exp.experiment_id)
    manifest = RunManifest(
        experiment_id=exp.experiment_id,
        run_id=run_id,
        status=RunStatus.UNAVAILABLE,
        git_commit=_git_commit(),
        config_sha256=config_sha256(cfg) if cfg.exists() else None,
        seed=args.seed,
        sample_count_requested=args.samples,
        warnings=[f"{exp.experiment_id} pipeline not implemented yet; no results produced"],
    )
    path = write_manifest(REPO_ROOT / "results" / run_id, manifest)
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
    sub = p.add_subparsers(dest="cmd", required=True)
    doctor = sub.add_parser("doctor", help="check toolchain")
    doctor.add_argument(
        "--require-ngspice", action="store_true", help="fail if ngspice is missing from PATH"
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
