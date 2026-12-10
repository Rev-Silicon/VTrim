from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.unit._manifest_kw import NEW

from vtrim.core.provenance import Classification, Parameter, UnresolvedParameterError
from vtrim.core.results import RunManifest, RunStatus
from vtrim.core.units import UnitError, from_si, to_si
from vtrim.execution.artifacts import read_manifest, write_manifest

TS = "2000-01-01T00:00:00+00:00"


def test_unit_round_trip() -> None:
    assert to_si(5.0, "nm") == pytest.approx(5e-9)
    assert to_si(20.0, "uC/cm^2") == pytest.approx(0.2)
    assert to_si(1.0, "MV/cm") == pytest.approx(1e8)
    assert from_si(0.025, "mV") == pytest.approx(25.0)


def test_unknown_unit_is_error() -> None:
    with pytest.raises(UnitError):
        to_si(1.0, "furlong")
    with pytest.raises(ValueError):
        Parameter(parameter_id="x.y", unit="furlong", classification=Classification.UNRESOLVED)


def test_unresolved_parameter_refuses_use() -> None:
    p = Parameter(
        parameter_id="hzo.remanent_polarization",
        unit="C/m^2",
        classification=Classification.UNRESOLVED,
    )
    with pytest.raises(UnresolvedParameterError):
        p.si()


def test_assumed_parameter_needs_explicit_opt_in() -> None:
    p = Parameter(
        parameter_id="hzo.thickness_nominal",
        value=10.0,
        unit="nm",
        classification=Classification.ASSUMED,
    )
    with pytest.raises(UnresolvedParameterError):
        p.si()
    assert p.si(allow_assumed=True) == pytest.approx(1e-8)


def test_manifest_round_trip_and_null_metrics(tmp_path: Path) -> None:
    m = RunManifest(
        **NEW,
        created_utc=TS,
        experiment_id="E08",
        run_id="E08-test",
        seed=42,
        sample_count_requested=1000,
        metrics={"baseline_offset_std_V": None, "success_rate": None},
    )
    path = write_manifest(tmp_path / m.run_id, m)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["status"] == "not_run"
    assert raw["metrics"]["success_rate"] is None  # null, never a default number
    assert read_manifest(path) == m
    assert not list(path.parent.glob("*.tmp"))


def test_manifest_matches_json_schema(tmp_path: Path) -> None:
    from vtrim.execution.loading import validate

    m = RunManifest(
        **NEW, created_utc=TS, experiment_id="E01", run_id="E01-x", status=RunStatus.UNAVAILABLE
    )
    validate(m.model_dump(mode="json"), "run_manifest")


def test_manifest_infinity_round_trips_and_nan_is_rejected(tmp_path: Path) -> None:
    from pydantic import ValidationError

    from vtrim.execution.loading import validate

    m = RunManifest(
        **NEW,
        created_utc=TS,
        experiment_id="E01",
        run_id="E01-x",
        metrics={"K_condition_number_1": float("inf"), "neg": float("-inf"), "missing": None},
    )
    dumped = m.model_dump_json()
    assert '"K_condition_number_1":"Infinity"' in dumped and '"neg":"-Infinity"' in dumped
    back = RunManifest.model_validate_json(dumped)
    assert back.metrics["K_condition_number_1"] == float("inf")
    assert back.metrics["neg"] == float("-inf") and back.metrics["missing"] is None
    validate(json.loads(dumped), "run_manifest")
    path = write_manifest(tmp_path, m)  # file on disk is strict JSON and reads back
    text = path.read_text(encoding="utf-8")
    assert '"Infinity"' in text and '"-Infinity"' in text

    def _no_constants(token: str) -> object:
        raise AssertionError(f"non-standard JSON token {token} in manifest")

    json.loads(text, parse_constant=_no_constants)
    assert read_manifest(path).metrics["K_condition_number_1"] == float("inf")
    validate(json.loads(path.read_text(encoding="utf-8")), "run_manifest")
    with pytest.raises(ValidationError, match="NaN"):
        RunManifest(
            **NEW,
            created_utc=TS,
            experiment_id="E01",
            run_id="E01-x",
            metrics={"bad": float("nan")},
        )
