"""Build the injected simulator runtime from the resolved config (L3; ADR 0004 sections 1-2)."""

from __future__ import annotations

from vtrim.circuit.ngspice import SimulatorRuntime
from vtrim.execution.config import ResolvedConfig


def simulator_runtime(rc: ResolvedConfig) -> SimulatorRuntime:
    """``ngspice`` and ``ngspice_timeout_s`` from the resolved config; no path -> unavailable."""
    t = rc.ngspice_timeout_s.value
    if not isinstance(t, int | float) or isinstance(t, bool) or t <= 0:
        raise ValueError(f"ngspice_timeout_s must be a positive number, got {t!r}")
    return SimulatorRuntime(executable=rc.ngspice_path, timeout_s=float(t))
