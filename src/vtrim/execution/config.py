"""Execution settings: CLI flag > environment (``VTRIM_*``) > machine TOML > default (ADR 0004 s2).

Only L3 reads ``VTRIM_*`` variables. Each resolved value records its source. Recorded paths are
repo-relative or ``~``-prefixed so usernames do not leak into artifacts; hostnames are never
recorded (``machine_label`` is user-chosen).
"""

from __future__ import annotations

import os
import re
import shutil
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Any, Literal

from vtrim.core.config import REPO_ROOT
from vtrim.core.results import ConfigSetting

Source = Literal["cli", "env", "file", "default"]
EXECUTORS = frozenset({"serial", "process"})
DEFAULT_NGSPICE_TIMEOUT_S = 60
DEFAULT_EXECUTOR = "serial"
DEFAULT_MAX_WORKERS = 1

# setting name -> environment variable
ENV_VARS = {
    "results_dir": "VTRIM_RESULTS_DIR",
    "ngspice": "VTRIM_NGSPICE",
    "ngspice_timeout_s": "VTRIM_NGSPICE_TIMEOUT_S",
    "executor": "VTRIM_EXECUTOR",
    "max_workers": "VTRIM_MAX_WORKERS",
    "config_path": "VTRIM_CONFIG",
    "machine_label": "VTRIM_MACHINE_LABEL",
}
# keys allowed in the machine TOML (the config path itself cannot be set from the file)
FILE_KEYS = frozenset(ENV_VARS) - {"config_path"}
_PATH_SETTINGS = {"results_dir", "ngspice", "config_path"}


class ExecutionConfigError(ValueError):
    """Invalid execution configuration (bad value, unknown key, unreadable machine file)."""


@dataclass(frozen=True)
class Resolved:
    value: str | int | Path | None
    source: Source


@dataclass(frozen=True)
class ResolvedConfig:
    results_dir: Resolved
    ngspice: Resolved  # absolute path, or None when not found
    ngspice_timeout_s: Resolved
    executor: Resolved
    max_workers: Resolved
    config_path: Resolved  # machine file; value is the path searched, present or not
    machine_label: Resolved
    config_file_found: bool
    repo_root: Path
    home: Path

    @property
    def ngspice_path(self) -> Path | None:
        v = self.ngspice.value
        return v if isinstance(v, Path) else None

    def as_settings(self) -> dict[str, ConfigSetting]:
        """Manifest form: paths redacted, sources attached."""
        out: dict[str, ConfigSetting] = {}
        for name in ENV_VARS:
            r: Resolved = getattr(self, name)
            v = r.value
            if isinstance(v, Path):
                v = redact_path(v, self.repo_root, self.home)
            out[name] = ConfigSetting(value=v, source=r.source)
        return out


def redact_path(
    path: Path,
    repo_root: Path = REPO_ROOT,
    home: Path | None = None,
    *,
    case_insensitive: bool | None = None,
) -> str:
    """Repo-relative, else ``~``-prefixed, else absolute with username and UNC host masked.

    Matching is case-insensitive on Windows.
    """
    home = home if home is not None else Path.home()
    ci = (os.name == "nt") if case_insensitive is None else case_insensitive

    def norm(x: Path | str) -> list[str]:
        parts = list(PurePath(os.path.normpath(x)).parts)
        return [q.lower() for q in parts] if ci else parts

    p_parts = list(PurePath(os.path.normpath(path)).parts)
    for base, prefix in ((repo_root, ""), (home, "~")):
        b = norm(base)
        if norm(path)[: len(b)] == b:
            rest = "/".join(p_parts[len(b) :])
            if prefix:
                return f"{prefix}/{rest}" if rest else prefix
            return rest or "."
    flat = str(path).replace("\\", "/")
    unc = re.match(r"^//([^/]+)(/[^/]+)?(/.*)?$", flat)
    if unc and not flat.startswith("///"):  # //host/share/... -> //<host>/share/...
        return f"//<host>{unc.group(2) or ''}{unc.group(3) or ''}"
    user = home.name.lower() if ci else home.name
    masked = [("<user>" if user and (q.lower() if ci else q) == user else q) for q in p_parts]
    return PurePath(*masked).as_posix() if masked else flat


_ABS_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|/(?:Users|home|root)/)[^\s\"'<>|*?]+")


def redact_text(
    text: str,
    repo_root: Path = REPO_ROOT,
    home: Path | None = None,
    *,
    case_insensitive: bool | None = None,
) -> str:
    """Apply ``redact_path`` to every absolute path found in free text (errors, tracebacks)."""

    def one(m: re.Match[str]) -> str:
        raw = m.group(0)
        core = raw.rstrip(".,:;)]}")
        tail = raw[len(core) :]
        red = redact_path(Path(core), repo_root, home, case_insensitive=case_insensitive)
        return red + tail

    return _ABS_PATH.sub(one, text)


def default_config_path(env: Mapping[str, str], home: Path, *, windows: bool | None = None) -> Path:
    windows = (os.name == "nt") if windows is None else windows
    if windows:
        appdata = env.get("APPDATA")
        base = Path(appdata) if appdata else home / "AppData" / "Roaming"
        return base / "vtrim" / "machine.toml"
    return home / ".config" / "vtrim" / "machine.toml"


def _int(name: str, raw: object, origin: str, *, minimum: int) -> int:
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        raise ExecutionConfigError(f"{name} ({origin}): expected an integer, got {raw!r}")
    try:
        v = int(raw)
    except ValueError:
        raise ExecutionConfigError(f"{name} ({origin}): expected an integer, got {raw!r}") from None
    if v < minimum:
        raise ExecutionConfigError(f"{name} ({origin}): must be >= {minimum}, got {v}")
    return v


def _validate(name: str, raw: object, origin: str, base: Path) -> str | int | Path:
    if name == "ngspice_timeout_s":
        return _int(name, raw, origin, minimum=1)
    if name == "max_workers":
        return _int(name, raw, origin, minimum=1)
    if not isinstance(raw, str) or not raw.strip():
        raise ExecutionConfigError(f"{name} ({origin}): expected a non-empty string, got {raw!r}")
    if name == "executor":
        if raw not in EXECUTORS:
            raise ExecutionConfigError(f"executor ({origin}): {raw!r} not in {sorted(EXECUTORS)}")
        return raw
    if name in _PATH_SETTINGS:
        if name == "ngspice" and not any(sep in raw for sep in ("/", "\\")):
            return raw  # bare command name: resolved on PATH below
        p = Path(raw).expanduser()
        return p if p.is_absolute() else (base / p)
    return raw  # machine_label


def load_machine_file(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except (OSError, UnicodeDecodeError) as exc:
        raise ExecutionConfigError(f"machine file {path.name}: unreadable: {exc}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ExecutionConfigError(f"machine file {path.name}: invalid TOML: {exc}") from exc
    unknown = sorted(set(data) - FILE_KEYS)
    if unknown:
        raise ExecutionConfigError(
            f"machine file {path.name}: unknown keys {unknown}; allowed {sorted(FILE_KEYS)}"
        )
    return data


def _resolve_ngspice(value: str | Path | None, source: Source) -> Path | None:
    """Absolute path of ngspice. Only the default may resolve to None; explicit settings raise."""
    if value is None:
        found = shutil.which("ngspice")
    elif isinstance(value, Path):
        found = str(value) if value.exists() else None
    else:
        found = shutil.which(value)
    if found is None and source != "default":
        raise ExecutionConfigError(f"ngspice ({source}): {str(value)!r} not found")
    return Path(found).resolve() if found else None


def resolve_config(
    cli: Mapping[str, object] | None = None,
    env: Mapping[str, str] | None = None,
    *,
    repo_root: Path = REPO_ROOT,
    home: Path | None = None,
    windows: bool | None = None,
) -> ResolvedConfig:
    """Resolve all settings. ``cli`` maps setting names to values, with None meaning unset."""
    cli = {k: v for k, v in (cli or {}).items() if v is not None}
    unknown_cli = sorted(set(cli) - set(ENV_VARS))
    if unknown_cli:
        raise ExecutionConfigError(f"unknown CLI settings {unknown_cli}")
    env = os.environ if env is None else env
    home = home if home is not None else Path.home()
    cwd = Path.cwd()

    # 1. locate the machine file (cli > env > default)
    if "config_path" in cli:
        cfg_path = _validate("config_path", cli["config_path"], "cli", cwd)
        cfg_src: Source = "cli"
    elif env.get(ENV_VARS["config_path"]):
        cfg_path = _validate("config_path", env[ENV_VARS["config_path"]], "env", cwd)
        cfg_src = "env"
    else:
        cfg_path, cfg_src = default_config_path(env, home, windows=windows), "default"
    assert isinstance(cfg_path, Path)
    file_found = cfg_path.is_file()
    if cfg_src != "default" and not file_found:
        raise ExecutionConfigError(f"machine file {cfg_path.name} ({cfg_src}) does not exist")
    file_data = load_machine_file(cfg_path) if file_found else {}

    defaults: dict[str, str | int | Path | None] = {
        "results_dir": repo_root / "results",
        "ngspice": None,
        "ngspice_timeout_s": DEFAULT_NGSPICE_TIMEOUT_S,
        "executor": DEFAULT_EXECUTOR,
        "max_workers": DEFAULT_MAX_WORKERS,
        "machine_label": None,
    }
    resolved: dict[str, Resolved] = {}
    for name, default in defaults.items():
        if name in cli:
            resolved[name] = Resolved(_validate(name, cli[name], "cli", cwd), "cli")
        elif env.get(ENV_VARS[name]):
            resolved[name] = Resolved(_validate(name, env[ENV_VARS[name]], "env", cwd), "env")
        elif name in file_data:
            raw = _validate(name, file_data[name], "file", cfg_path.parent)
            resolved[name] = Resolved(raw, "file")
        else:
            resolved[name] = Resolved(default, "default")

    ng = resolved["ngspice"]
    ng_val = ng.value
    assert ng_val is None or isinstance(ng_val, (str, Path))
    resolved["ngspice"] = Resolved(_resolve_ngspice(ng_val, ng.source), ng.source)
    return ResolvedConfig(
        results_dir=resolved["results_dir"],
        ngspice=resolved["ngspice"],
        ngspice_timeout_s=resolved["ngspice_timeout_s"],
        executor=resolved["executor"],
        max_workers=resolved["max_workers"],
        config_path=Resolved(cfg_path, cfg_src),
        machine_label=resolved["machine_label"],
        config_file_found=file_found,
        repo_root=repo_root,
        home=home,
    )
