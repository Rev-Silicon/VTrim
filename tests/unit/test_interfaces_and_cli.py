from __future__ import annotations

from pathlib import Path

import pytest

from vtrim.cli import main
from vtrim.core.interfaces import (
    Controller,
    MeasurementHistory,
    ProgrammingAction,
    PulseBudget,
    StopReason,
)
from vtrim.experiments.registry import EXPERIMENTS


class _StopController:
    """FIXTURE: trivial controller used only to exercise the Protocol."""

    def choose(self, history: MeasurementHistory, budget: PulseBudget) -> ProgrammingAction:
        return ProgrammingAction(pulse=None, stop_reason=StopReason.PULSE_LIMIT)


def test_controller_protocol_conformance() -> None:
    c = _StopController()
    assert isinstance(c, Controller)
    budget = PulseBudget(
        max_pulses=0, max_abs_voltage_V=3.0, max_duration_s=1e-6, max_total_exposure_s=1e-5
    )
    assert c.choose(MeasurementHistory(), budget).stop_reason == "pulse_limit"


def test_registry_complete() -> None:
    assert list(EXPERIMENTS) == [f"E{i:02d}" for i in range(1, 11)]


def test_cli_list_and_doctor(capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["list"]) == 0
    assert "E08" in capsys.readouterr().out
    assert main(["doctor"]) == 0


def test_doctor_requires_ngspice_only_when_requested(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    # hermetic: a developer machine.toml that sets ngspice must not leak into this test
    empty = tmp_path / "machine.toml"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("VTRIM_CONFIG", str(empty))
    monkeypatch.delenv("VTRIM_NGSPICE", raising=False)
    monkeypatch.setattr("vtrim.execution.config.shutil.which", lambda _: None)
    assert main(["doctor"]) == 0
    assert "[unavailable] ngspice" in capsys.readouterr().out
    assert main(["doctor", "--require-ngspice"]) == 1
    assert "[MISSING] ngspice" in capsys.readouterr().out

    monkeypatch.setattr("vtrim.execution.config.shutil.which", lambda _: "ngspice-path")
    monkeypatch.setattr("vtrim.cli.capture_environment", _fake_env)
    assert main(["doctor", "--require-ngspice"]) == 0
    assert "[ok] ngspice" in capsys.readouterr().out


def _fake_env(ngspice_path: object = None, machine_label: object = None) -> object:
    from vtrim.execution.environment import capture_environment

    return capture_environment(None, None).model_copy(update={"ngspice": "45.2"})
