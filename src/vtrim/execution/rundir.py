"""Run directory: manifest, resolved config, events.jsonl, inputs, outputs, logs, checksums.

Layout (ADR 0004 section 5)::

    <results_dir>/<run_id>/
        manifest.json  config.json  events.jsonl
        inputs/  outputs/  logs/

Lifecycle: ``started`` (manifest status ``running``, written immediately) then ``finish`` to
``passed | partial | failed | unavailable``. A crash inside the ``with`` block writes a ``failed``
manifest with the error and keeps whatever outputs exist. Every artifact except ``manifest.json``
(which holds the hashes) gets a SHA-256 in ``manifest.artifacts``.
"""

from __future__ import annotations

import json
import traceback
from collections.abc import Iterable, Mapping
from pathlib import Path
from types import TracebackType
from typing import Any

from vtrim.core.interfaces import SimStatus
from vtrim.core.results import RunManifest, RunStatus
from vtrim.execution.artifacts import (
    sha256_file,
    utc_now_iso,
    write_bytes_atomic,
    write_json_atomic,
    write_manifest,
)
from vtrim.execution.config import redact_text
from vtrim.execution.executor import JobResult

SUBDIRS = ("inputs", "outputs", "logs")
_EVENT_KEYS = ("ts", "level", "event", "job_id", "status")


class RunDirectory:
    def __init__(self, path: Path, manifest: RunManifest) -> None:
        self.path = path
        self.manifest = manifest
        self._finished = False

    @classmethod
    def create(cls, results_dir: Path, manifest: RunManifest) -> RunDirectory:
        """Create ``<results_dir>/<run_id>/`` (never reuse one) and write the running manifest."""
        path = results_dir / manifest.run_id
        path.mkdir(parents=True, exist_ok=False)
        for sub in SUBDIRS:
            (path / sub).mkdir()
        run = cls(path, manifest.model_copy(update={"status": RunStatus.RUNNING}))
        (path / "events.jsonl").touch()
        run.log_event("run_started", status=RunStatus.RUNNING.value)
        write_manifest(path, run.manifest)
        return run

    # -- writing ---------------------------------------------------------------------------
    def write_config(self, resolved: Mapping[str, Any]) -> Path:
        out = self.path / "config.json"
        write_json_atomic(out, dict(resolved))
        return out

    def write_input(self, name: str, content: str | bytes) -> Path:
        return self._write("inputs", name, content)

    def write_log(self, name: str, content: str | bytes) -> Path:
        return self._write("logs", name, content)

    def write_text_output(self, name: str, content: str) -> Path:
        if not name or any(c in name for c in "/\\:") or ".." in name:
            raise ValueError(f"{name!r} is not a plain file name")
        return self._write("outputs", name, content)

    def write_output(self, name: str, data: Any) -> Path:
        out = self._target("outputs", name)
        write_json_atomic(out, data)
        return out

    def _target(self, sub: str, name: str) -> Path:
        out = (self.path / sub / name).resolve()
        if not out.is_relative_to((self.path / sub).resolve()):
            raise ValueError(f"{name!r} escapes {sub}/")
        out.parent.mkdir(parents=True, exist_ok=True)
        return out

    def _write(self, sub: str, name: str, content: str | bytes) -> Path:
        out = self._target(sub, name)
        write_bytes_atomic(out, content if isinstance(content, bytes) else content.encode("utf-8"))
        return out

    def log_event(
        self,
        event: str,
        *,
        level: str = "info",
        job_id: str | None = None,
        status: str | None = None,
    ) -> None:
        rec = dict(zip(_EVENT_KEYS, (utc_now_iso(), level, event, job_id, status), strict=True))
        with (self.path / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, allow_nan=False) + "\n")

    def record_job(self, result: JobResult) -> None:
        """Persist one job outcome. Failures keep their error text; nothing is zero-filled."""
        if result.target_output is not None:
            for name, text in result.target_output.text_artifacts.items():
                self.write_text_output(f"{result.job_id}_{name}", text)
        if result.status is SimStatus.OK:
            self.write_output(f"{result.job_id}.json", result.outputs)
            self.log_event("job_finished", job_id=result.job_id, status=result.status.value)
            return
        self.write_output(
            f"{result.job_id}.error.json",
            {
                "status": result.status.value,
                "error": redact_text(result.error) if result.error else None,
                "traceback": redact_text(result.traceback) if result.traceback else None,
                "partial": result.target_output.as_json() if result.target_output else None,
            },
        )
        level = "warning" if result.status is SimStatus.UNAVAILABLE else "error"
        self.log_event(
            "job_finished", level=level, job_id=result.job_id, status=result.status.value
        )

    # -- lifecycle -------------------------------------------------------------------------
    def finish(
        self,
        status: RunStatus,
        *,
        metrics: Mapping[str, float | None] | None = None,
        warnings: Iterable[str] = (),
        sample_count_completed: int | None = None,
    ) -> RunManifest:
        update: dict[str, Any] = {
            "status": status,
            "warnings": [*self.manifest.warnings, *(redact_text(w) for w in warnings)],
        }
        if metrics is not None:
            update["metrics"] = dict(metrics)
        if sample_count_completed is not None:
            update["sample_count_completed"] = sample_count_completed
        self.log_event(
            "run_finished", level="error" if status is RunStatus.FAILED else "info",
            status=status.value,
        )  # fmt: skip
        update["artifacts"] = self.checksums()
        self.manifest = RunManifest.model_validate(
            {**self.manifest.model_dump(mode="python"), **update}
        )
        write_manifest(self.path, self.manifest)
        self._finished = True
        return self.manifest

    def fail(self, error: str) -> RunManifest:
        return self.finish(RunStatus.FAILED, warnings=[f"run failed: {error}"])

    def checksums(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for p in sorted(self.path.rglob("*")):
            rel = p.relative_to(self.path).as_posix()
            if p.is_file() and rel != "manifest.json" and not p.name.endswith(".tmp"):
                out[rel] = sha256_file(p)
        return out

    def __enter__(self) -> RunDirectory:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc is None or self._finished:
            return
        try:
            crash = "".join(traceback.format_exception(exc_type, exc, tb))
            self.write_log("crash.txt", redact_text(crash))
            self.fail(f"{exc_type.__name__ if exc_type else 'Error'}: {exc}")
        except Exception:  # never mask the original error with a bookkeeping failure
            pass
