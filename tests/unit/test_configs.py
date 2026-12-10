"""Every committed config must validate against its schema."""

from __future__ import annotations

from pathlib import Path

import pytest

from vtrim.core.config import REPO_ROOT, ConfigError
from vtrim.core.provenance import Parameter
from vtrim.execution.loading import load_yaml, validate

CASES = [
    *[(p, "device") for p in sorted((REPO_ROOT / "configs/devices").glob("*.yaml"))],
    *[(p, "material") for p in sorted((REPO_ROOT / "configs/materials").glob("*.yaml"))],
    *[(p, "experiment") for p in sorted((REPO_ROOT / "configs/experiments").glob("*.yaml"))],
]


@pytest.mark.parametrize(("path", "schema"), CASES, ids=[f"{s}:{p.stem}" for p, s in CASES])
def test_config_validates(path: Path, schema: str) -> None:
    data = load_yaml(path, schema)
    for raw in data.get("parameters", []):
        Parameter.model_validate(raw)  # units must be known


def test_all_device_variants_present() -> None:
    ids = {p.stem for p in (REPO_ROOT / "configs/devices").glob("*.yaml")}
    assert ids == {"B0", "B1", "B2", "V1", "V2", "UB"}


def test_literature_parameter_requires_source() -> None:
    bad = {
        "parameter_id": "hzo.remanent_polarization",
        "value": 0.2,
        "unit": "C/m^2",
        "classification": "literature",
        "source": None,
        "uncertainty": None,
    }
    with pytest.raises(ConfigError):
        validate(bad, "parameter")


def _hzo_params() -> dict[str, dict]:
    data = load_yaml(REPO_ROOT / "configs/materials/hzo.yaml", "material")
    return {p["parameter_id"]: p for p in data["parameters"]}


def test_switching_kinetics_sets_are_separate_and_si() -> None:
    params = _hzo_params()
    a = "hzo.switching_kinetics.alessandri2018_merz."
    b = "hzo.switching_kinetics.kondratyuk2022_lorentzian_nls."
    set_a = {k[len(a) :]: v for k, v in params.items() if k.startswith(a)}
    set_b = {k[len(b) :]: v for k, v in params.items() if k.startswith(b)}
    assert set(set_a) == {"tau_inf", "activation_field", "field_exponent", "stretch_exponent"}
    assert set(set_b) == {"t_inf", "field_scale"}
    for p in [*set_a.values(), *set_b.values()]:
        assert p["classification"] == "assumed"
        assert p["value"] is not None
        assert "doi:" in p["source"]
        assert (
            "W electrodes" in p["applicability"] or "W bottom electrode" in p["applicability"]
        )  # stack mismatch is stated
    assert set_a["tau_inf"]["unit"] == "s" and set_a["tau_inf"]["value"] == pytest.approx(2.36e-7)
    assert set_a["activation_field"]["unit"] == "V/m"
    assert set_a["activation_field"]["value"] == pytest.approx(2.42e8)
    assert set_a["field_exponent"]["value"] == pytest.approx(3.73)
    assert set_a["stretch_exponent"]["value"] == pytest.approx(2.06)
    assert set_b["t_inf"]["unit"] == "s" and set_b["t_inf"]["value"] == pytest.approx(1e-10)
    assert set_b["field_scale"]["unit"] == "V/m"
    assert set_b["field_scale"]["value"] == pytest.approx(1.3e9)
    # The two sets are not interchangeable: never one merged value.
    assert set_a["tau_inf"]["value"] != set_b["t_inf"]["value"]


def test_no_standalone_switching_tau() -> None:
    p = _hzo_params()["hzo.switching_time_constant"]
    assert p["value"] is None
    assert p["classification"] == "unresolved"
    assert "switching_kinetics" in p["applicability"]


def test_pitch_and_work_function_wired() -> None:
    for v in ("B0", "B1", "B2", "V1", "V2"):
        data = load_yaml(REPO_ROOT / f"configs/devices/{v}.yaml", "device")
        by_id = {p["parameter_id"]: p for p in data["parameters"]}
        pitch = by_id[f"{v.lower()}.sheet_pitch"]
        assert pitch["value"] == pytest.approx(1.5e-8)
        assert pitch["classification"] == "assumed"
    b2 = load_yaml(REPO_ROOT / "configs/devices/B2.yaml", "device")
    wf = next(p for p in b2["parameters"] if p["parameter_id"] == "b2.trim_electrode_work_function")
    assert wf["value"] == pytest.approx(4.5) and wf["classification"] == "assumed"


def _all_params() -> list[dict]:
    out: list[dict] = []
    for path, schema in CASES:
        if schema in {"device", "material"}:
            out.extend(load_yaml(path, schema)["parameters"])
    return out


def test_parameter_counts_pinned() -> None:
    from collections import Counter

    params = _all_params()
    counts = Counter(p["classification"] for p in params)
    assert len(params) == 75
    assert counts["assumed"] == 62 and counts["derived"] == 10 and counts["literature"] == 2
    assert counts["unresolved"] == 1  # the stand-alone hzo.switching_time_constant


def test_b2_work_function_cases_and_sweeps() -> None:
    by_id = {p["parameter_id"]: p for p in _all_params()}
    wf = by_id["b2.trim_electrode_work_function"]["applicability"]
    assert "4.15 V" in wf and "sweep 4.15 to 4.85 V" in wf
    for v in ("b0", "b1", "b2", "v1", "v2"):
        assert "sweep 1.2e-8 to 2.0e-8 m" in by_id[f"{v}.sheet_pitch"]["applicability"]


def test_registry_ids_cited_in_configs_exist() -> None:
    import csv
    import re

    with (REPO_ROOT / "research/parameter_registry.csv").open(encoding="utf8", newline="") as fh:
        ids = {row["parameter_id"] for row in csv.DictReader(fh)}
    pat = re.compile(r"([a-z0-9_]+(?:\.[a-z0-9_]+)+)(?= \(doi:)")
    missing = []
    for p in _all_params():
        src = p["source"] or ""
        if not src.startswith("registry:"):
            continue
        cited = pat.findall(src) or [src.split()[1]]
        missing += [c for c in cited if c not in ids]
    assert not missing
