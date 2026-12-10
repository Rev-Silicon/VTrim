"""`vtrim reproduce`: read what a run recorded, and compare a re-run with the original (L3).

Uses only what RunManifest (0.2.0 and 0.3.0) and ``config.json`` already record. Nothing missing is
substituted by a default: a run that lacks something essential raises ``CannotReproduce``
with the reason (exit code 2). The re-run itself is done by ``vtrim.cli`` through the normal
run path, so a reproduction is an ordinary run directory.

Known gaps (not fixable without a contract change): the experiment config is recorded by file
name and hash only, not by path, so it is looked up in ``configs/experiments/``; the new run
does not record which run it reproduces; the manifest does not record the ``--sweep`` axes of
the sweep a point came from (a point is replayed as a single run from its recorded overrides).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from vtrim.core.config import REPO_ROOT
from vtrim.core.results import RunManifest, RunStatus
from vtrim.execution.artifacts import read_manifest, sha256_file
from vtrim.execution.loading import config_sha256

# execution settings whose recorded value the re-run must reuse (they shape the job results)
REPLAYED_SETTINGS = ("executor", "max_workers", "ngspice_timeout_s")
# files whose content is time- or host-dependent by design and are not compared
NOT_COMPARED = {"events.jsonl", "config.json", "manifest.json"}


class CannotReproduce(Exception):
    """The run cannot be re-run faithfully; the message is the reason."""


@dataclass(frozen=True)
class Original:
    run_dir: Path
    manifest: RunManifest
    seed: int
    samples: int
    replayed: dict[str, str | int]
    config_name: str
    config_path: Path | None  # None when the original ran without an experiment config file
    config_sha: str | None
    overrides: dict[str, str]  # key -> "value" text for the --set parser
    sweep_point: int | None = None
    integrity: list[str] = field(default_factory=list)


def _json(path: Path, what: str) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise CannotReproduce(f"{what} unreadable: {exc}") from exc
    except ValueError as exc:
        raise CannotReproduce(f"{what} is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise CannotReproduce(f"{what}: top level must be an object")
    return doc


def run_dir_of(arg: Path) -> Path:
    """Accept a run directory or its manifest.json."""
    return arg.parent if arg.name == "manifest.json" else arg


def load_original(run_dir: Path, *, config_dir: Path | None = None) -> Original:
    """Read and cross-check a finished run; raise CannotReproduce on anything missing."""
    config_dir = config_dir or REPO_ROOT / "configs" / "experiments"
    if not run_dir.is_dir():
        raise CannotReproduce(f"{run_dir} is not a run directory")
    mpath = run_dir / "manifest.json"
    if not mpath.is_file():
        raise CannotReproduce("manifest.json is missing")
    try:
        m = read_manifest(mpath)
    except (ValidationError, ValueError, OSError) as exc:
        raise CannotReproduce(f"manifest.json does not load as a RunManifest: {exc}") from exc
    if m.status in (RunStatus.RUNNING, RunStatus.NOT_RUN):
        raise CannotReproduce(f"original run is {m.status.value}, not finished")
    cpath = run_dir / "config.json"
    if not cpath.is_file():
        raise CannotReproduce("config.json is missing")
    cfg = _json(cpath, "config.json")

    if m.seed is None:
        raise CannotReproduce("manifest records no seed")
    if cfg.get("seed") != m.seed:
        raise CannotReproduce(f"seed differs: manifest {m.seed}, config.json {cfg.get('seed')}")
    samples = cfg.get("samples")
    if not isinstance(samples, int) or isinstance(samples, bool) or samples < 1:
        raise CannotReproduce(f"config.json records no valid sample count ({samples!r})")
    if m.sample_count_requested != samples:
        raise CannotReproduce(
            f"sample count differs: manifest {m.sample_count_requested}, config.json {samples}"
        )

    execution = cfg.get("execution")
    if not isinstance(execution, dict):
        raise CannotReproduce("config.json has no execution settings")
    replayed: dict[str, str | int] = {}
    for name in REPLAYED_SETTINGS:
        entry = execution.get(name)
        value = entry.get("value") if isinstance(entry, dict) else None
        if value is None:
            raise CannotReproduce(f"config.json records no execution.{name}")
        replayed[name] = value

    ec = cfg.get("experiment_config")
    if not isinstance(ec, dict) or not isinstance(ec.get("name"), str):
        raise CannotReproduce("config.json has no experiment_config.name")
    recorded_sha = m.config_sha256
    if ec.get("sha256") != recorded_sha:
        raise CannotReproduce("config hash differs between manifest.json and config.json")
    name = ec["name"]
    if "/" in name or "\\" in name or name.startswith("."):
        raise CannotReproduce(f"recorded config name {name!r} is not a plain file name")
    path = config_dir / name
    if recorded_sha is None:
        if path.exists():
            raise CannotReproduce(f"original ran without config file {name}, but {path} exists now")
        used: Path | None = None
    else:
        if not path.is_file():
            raise CannotReproduce(
                f"config file {name} (sha256 {recorded_sha[:12]}) not found in {config_dir}; "
                "the manifest records the file name only, not its path"
            )
        now = config_sha256(path)
        if now != recorded_sha:
            raise CannotReproduce(
                f"config hash mismatch for {name}: recorded {recorded_sha[:12]}, "
                f"current {now[:12]}; check out the original commit"
            )
        used = path

    overrides: dict[str, str] = {}
    raw = ec.get("overrides", {})
    if not isinstance(raw, dict):
        raise CannotReproduce("experiment_config.overrides is not an object")
    for key, item in raw.items():
        if not isinstance(item, dict) or "value" not in item or "unit" not in item:
            raise CannotReproduce(f"override {key!r} lacks value or unit")
        overrides[key] = (
            repr(item["value"]) if isinstance(item["value"], float) else str(item["value"])
        )
    sweep = ec.get("sweep")
    point = sweep.get("point_index") if isinstance(sweep, dict) else None

    return Original(
        run_dir, m, m.seed, samples, replayed, name, used, recorded_sha, overrides,
        point if isinstance(point, int) else None,
        check_artifacts(run_dir, m),
    )  # fmt: skip


def check_artifacts(run_dir: Path, m: RunManifest) -> list[str]:
    """Missing recorded file -> CannotReproduce; checksum mismatch -> integrity findings."""
    for rel in m.artifacts:
        parts = rel.replace("\\", "/").split("/")
        if rel.startswith(("/", "\\")) or ".." in parts or (len(rel) > 1 and rel[1] == ":"):
            raise CannotReproduce(f"recorded artifact {rel!r} is outside the run directory")
    missing = [rel for rel in m.artifacts if not (run_dir / rel).is_file()]
    if missing:
        raise CannotReproduce(f"recorded artifacts missing: {', '.join(sorted(missing))}")
    return [
        f"{rel}: sha256 differs from the manifest (file modified after the run)"
        for rel, digest in sorted(m.artifacts.items())
        if sha256_file(run_dir / rel) != digest
    ]


@dataclass(frozen=True)
class Comparison:
    diffs: list[str]  # one line per difference, in a stable order
    keys: list[str]  # the differing top-level keys ("status", "metric:x", "outputs/y.json")

    @property
    def identical(self) -> bool:
        return not self.diffs


def diff_values(a: Any, b: Any, where: str, rtol: float = 0.0, atol: float = 0.0) -> list[str]:
    """Recursive structural diff; floats equal when exactly equal or within rtol/atol."""
    if isinstance(a, dict) and isinstance(b, dict):
        out: list[str] = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a:
                out.append(f"{where}.{k}: only in re-run")
            elif k not in b:
                out.append(f"{where}.{k}: only in original")
            else:
                out += diff_values(a[k], b[k], f"{where}.{k}", rtol, atol)
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{where}: length {len(a)} (original) vs {len(b)} (re-run)"]
        return [d for i, (x, y) in enumerate(zip(a, b, strict=True))
                for d in diff_values(x, y, f"{where}[{i}]", rtol, atol)]  # fmt: skip
    if _isclose_pair(a, b, rtol, atol):
        return []
    return [f"{where}: {a!r} (original) vs {b!r} (re-run)"]


def _isclose_pair(a: Any, b: Any, rtol: float, atol: float) -> bool:
    num = (int, float)
    if (
        isinstance(a, bool)
        or isinstance(b, bool)
        or not (isinstance(a, num) and isinstance(b, num))
    ):
        return bool(type(a) is type(b) and a == b)
    if a == b:
        return True
    if rtol == 0 and atol == 0:
        return False
    return math.isclose(a, b, rel_tol=rtol, abs_tol=atol)


def _output_files(run_dir: Path) -> dict[str, Path]:
    root = run_dir / "outputs"
    return {p.relative_to(run_dir).as_posix(): p for p in sorted(root.rglob("*")) if p.is_file()}


def compare_runs(original: Path, rerun: Path, rtol: float = 0.0, atol: float = 0.0) -> Comparison:
    """Compare status, sample counts, metrics, warnings and every outputs/ file."""
    mo, mn = read_manifest(original / "manifest.json"), read_manifest(rerun / "manifest.json")
    diffs: list[str] = []
    keys: list[str] = []

    def add(key: str, lines: list[str]) -> None:
        if lines:
            keys.append(key)
            diffs.extend(lines)

    add("status", diff_values(mo.status.value, mn.status.value, "status"))
    add(
        "sample_count_completed",
        diff_values(mo.sample_count_completed, mn.sample_count_completed, "sample_count_completed"),
    )
    for k in sorted(set(mo.metrics) | set(mn.metrics)):
        if k not in mo.metrics or k not in mn.metrics:
            side = "re-run" if k not in mo.metrics else "original"
            add(f"metric:{k}", [f"metrics.{k}: only in {side}"])
        else:
            add(
                f"metric:{k}", diff_values(mo.metrics[k], mn.metrics[k], f"metrics.{k}", rtol, atol)
            )
    add("warnings", diff_values(mo.warnings, mn.warnings, "warnings"))

    fo, fn = _output_files(original), _output_files(rerun)
    for rel in sorted(set(fo) | set(fn)):
        if rel not in fo or rel not in fn:
            add(rel, [f"{rel}: only in {'re-run' if rel not in fo else 'original'}"])
        elif rel.endswith(".json"):
            try:
                a = json.loads(fo[rel].read_text(encoding="utf-8"))
                b = json.loads(fn[rel].read_text(encoding="utf-8"))
            except ValueError:
                add(rel, [f"{rel}: not valid JSON in one of the runs"])
                continue
            add(rel, diff_values(a, b, rel, rtol, atol))
        elif fo[rel].read_bytes() != fn[rel].read_bytes():
            add(rel, [f"{rel}: bytes differ"])
    return Comparison(diffs, keys)


def environment_drift(
    original: RunManifest,
    rerun: RunManifest,
    current_commit: str | None,
    current_dirty: bool | None,
) -> list[str]:
    """What changed between the original run and now (code, packages, platform)."""
    out: list[str] = []
    if original.schema_version != rerun.schema_version:
        out.append(f"schema_version: {original.schema_version} -> {rerun.schema_version}")
    if original.git_commit != current_commit:
        out.append(f"git_commit: {original.git_commit} -> {current_commit}")
    if original.git_dirty != current_dirty:
        out.append(f"git_dirty: {original.git_dirty} -> {current_dirty}")
    po = original.profile.sha256 if original.profile else None
    pn = rerun.profile.sha256 if rerun.profile else None
    if original.run_purpose != rerun.run_purpose:
        out.append(f"run_purpose: {original.run_purpose} -> {rerun.run_purpose}")
    if po != pn:
        out.append(f"profile.sha256: {po} -> {pn} (the inputs the profile stands for changed)")
    eo, en = original.environment, rerun.environment
    if eo is None or en is None:
        out.append("environment: not captured in one of the runs; package drift unknown")
        return out
    do, dn = eo.model_dump(), en.model_dump()
    out += [
        f"environment.{k}: {do[k]} -> {dn[k]}"
        for k in do
        if do[k] != dn[k] and k != "machine_label"
    ]
    return out
