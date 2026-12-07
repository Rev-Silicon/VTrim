"""Small picklable job targets for the ProcessExecutor tests (imported by spawned workers)."""

from __future__ import annotations

import os
import time
from typing import Any

import numpy as np

from vtrim.execution.executor import JobUnavailable, TargetOutput


def draw(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    return {"seed": seed, "x": float(rng.normal()), "pid_differs": os.getpid() > 0}


def typed(inputs: dict[str, Any], seed: int, runtime: Any = None) -> TargetOutput:
    v = float(np.random.default_rng(seed).uniform())
    return TargetOutput({"v": v}, {"a.txt": "hi"}, (), {})


def boom(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
    raise RuntimeError("boom")


def unavailable(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
    raise JobUnavailable("tool missing")


def hang(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
    time.sleep(30)
    return {}


def die(inputs: dict[str, Any], seed: int, runtime: Any = None) -> dict[str, Any]:
    os._exit(3)
