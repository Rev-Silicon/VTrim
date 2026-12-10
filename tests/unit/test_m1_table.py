"""M1 lookup table (G3 downstream use): reader, integrity and the E07/E08 mapping selection.

Tolerances fixed before the runs: grid points reproduce exactly (==); the n/p mirror holds to the
G3A7 limit (1 mV, a fixture symmetry); off-grid PCHIP values at +-0.5 uC/cm^2 (not grid points)
match the independent G3 solves (docs/software/g3_single_film_report.json) within 0.01 mV.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any

import pytest

from vtrim.cli import main
from vtrim.electrostatics import m1_table as m1t
from vtrim.electrostatics.m1_table import LoadStatus, LookupStatus, M1Table, parse_table
from vtrim.execution.seeds import sample_seed
from vtrim.experiments import e07, e08
from vtrim.experiments.registry import EXPERIMENTS

UC = 1e-2
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def table() -> M1Table:
    ld = e07.load_m1_table()
    assert ld.status is LoadStatus.OK, ld.detail
    assert ld.table is not None
    return ld.table


def test_grid_points_reproduced_exactly(table: M1Table) -> None:
    for gid in table.geometries:
        lo, hi = table.grid_range_C_per_m2(gid) or (0.0, 0.0)
        n = 0
        for i in range(len(table.data["geometries"][gid]["dP_C_per_m2"])):
            x, y = table.grid_point(gid, i)
            r = table.lookup(gid, x)
            assert r.status is LookupStatus.OK and r.dVth_V == y, (gid, i)
            n += 1
        assert n >= 11 and lo < 0 < hi


def test_table_size_and_geometries(table: M1Table) -> None:
    assert set(table.geometries) == {"n_top", "n_bottom", "p_top", "p_bottom", "n_both"}
    assert table.n_points() == 4 * 21 + 11
    assert table.lookup("n_top", 0.0).dVth_V == 0.0  # identity at dP = 0


def test_out_of_range_is_null_never_extrapolated(table: M1Table) -> None:
    for gid, half in (("n_top", 0.02), ("p_bottom", 0.02), ("n_both", 0.01)):
        for dp in (half * 1.001, -half * 1.001, 1.0, -1.0):
            r = table.lookup(gid, dp)
            assert r.status is LookupStatus.OUT_OF_RANGE and r.dVth_V is None, (gid, dp)
        assert table.lookup(gid, half).dVth_V is not None  # the end point itself is in range
    assert table.lookup("n_top", math.nan).status is LookupStatus.INVALID_INPUT
    assert table.lookup("n_top", math.inf).dVth_V is None
    assert table.lookup("x_top", 0.0).status is LookupStatus.UNKNOWN_GEOMETRY


def test_np_mirror_and_top_bottom_symmetry(table: M1Table) -> None:
    for side in ("top", "bottom"):
        for dp in (-0.0173, -0.01, -0.005, 0.0031, 0.012, 0.02):
            p = table.lookup(f"p_{side}", dp).dVth_V
            n = table.lookup(f"n_{side}", -dp).dVth_V
            assert p is not None and n is not None and abs(p + n) <= 1e-3, (side, dp)
    for dp in (-0.015, 0.007):
        a, b = table.lookup("n_top", dp).dVth_V, table.lookup("n_bottom", dp).dVth_V
        assert a is not None and b is not None and abs(a - b) <= 1e-3


def test_sign_and_monotone(table: M1Table) -> None:
    xs = [i * 0.0004 - 0.02 for i in range(101)]
    v = [table.lookup("n_top", x).dVth_V for x in xs]
    assert all(a is not None for a in v)
    vals = [a for a in v if a is not None]
    assert all(b < a for a, b in zip(vals, vals[1:], strict=False))  # dVth_n falls with dP


def test_offgrid_matches_independent_g3_solves(table: M1Table) -> None:
    rep = json.loads((ROOT / "docs/software/g3_single_film_report.json").read_text())
    for row in rep["tables"]["n_top"]:
        if row["dP"] in (-0.5, 0.5):
            got = table.lookup("n_top", row["dP"] * UC).dVth_V
            assert got is not None and abs(got - row["M1_V"]) <= 1e-5


def test_provenance_fields_present(table: M1Table) -> None:
    d = table.data
    assert d["label"] == "F1-informed F0, DEVSIM-derived, unvalidated for walls"
    assert d["is_fixture"] is True and d["classification"] == "assumed"
    for k in m1t.REQUIRED_PROVENANCE:
        assert d["provenance"][k] not in (None, ""), k
    assert len(d["provenance"]["git_commit"]) == 40
    assert d["units"]["dP"] == "C/m^2" and d["interpolation"].startswith("monotone PCHIP")
    assert d["assumed_parameters"]["stack"]
    assert d["content_sha256"] == m1t.M1_TABLE_SHA256


def _write(tmp: Path, data: dict[str, Any]) -> Path:
    p = tmp / "t.json"
    p.write_text(json.dumps(data))
    return p


def test_tamper_and_pin_detection(tmp_path: Path, table: M1Table) -> None:
    bad = copy.deepcopy(dict(table.data))
    bad["geometries"]["n_top"]["dVth_V"][3] += 1e-3  # edited value, stale content hash
    r = e07.load_m1_table(_write(tmp_path, bad))
    assert r.status is LoadStatus.INVALID and r.table is None
    body = {k: v for k, v in bad.items() if k != "content_sha256"}
    bad["content_sha256"] = m1t.canonical_sha256(body)  # self-consistent but not the pinned table
    r = e07.load_m1_table(_write(tmp_path, bad))
    assert r.status is LoadStatus.HASH_MISMATCH and r.table is None
    assert e07.load_m1_table(tmp_path / "absent.json").status is LoadStatus.MISSING
    assert e07.load_m1_table(None, "0" * 64).status is LoadStatus.HASH_MISMATCH
    assert parse_table("{not json").status is LoadStatus.INVALID
    unlabeled = {k: v for k, v in table.data.items() if k != "label"}
    assert e07.load_m1_table(_write(tmp_path, unlabeled)).status is LoadStatus.INVALID


def test_null_point_blocks_interpolation_across_the_gap(table: M1Table) -> None:
    d = copy.deepcopy(dict(table.data))
    d["geometries"]["n_top"]["dVth_V"][12] = None  # grid point dP = +0.4 uC/cm^2
    t = M1Table(d)
    x = d["geometries"]["n_top"]["dP_C_per_m2"]
    assert t.lookup("n_top", x[12]).status is LookupStatus.POINT_UNAVAILABLE
    assert t.lookup("n_top", 0.5 * (x[11] + x[12])).dVth_V is None
    assert t.lookup("n_top", x[3]).status is LookupStatus.OK  # far from the gap


# ------------------------------------------------------------------- E07 / E08 selection


def test_configs_say_variants_are_walls() -> None:
    for v in ("V1", "V2", "B2"):
        text = (ROOT / "configs" / "devices" / f"{v}.yaml").read_text().lower()
        assert "wall" in text, v  # V1 title, V1/V2/B2 hzo_thickness note ("same wall footprint")
        assert e07.VARIANT_GEOMETRY[v] == "wall"


def test_auto_keeps_k_map_for_walls_and_uses_m1_for_gate_stack() -> None:
    assert e07.resolve_mapping("auto", "V1").used == "k_map"
    assert e07.resolve_mapping("k_map", "V1").mapping_status == "unvalidated_mapping"
    gs = e07.resolve_mapping("auto", "GS")  # unknown id is treated as wall
    assert gs.used == "k_map"
    e07.VARIANT_GEOMETRY["GS"] = "gate_stack"
    try:
        c = e07.resolve_mapping("auto", "GS")
        assert c.used == "m1_table" and c.mapping_status == "m1_table_gate_stack"
    finally:
        del e07.VARIANT_GEOMETRY["GS"]
    forced = e07.resolve_mapping("m1_table", "V1")
    assert forced.used == "m1_table" and "wall" in forced.mapping_status
    assert e07.resolve_mapping("bogus", "V1").used == "refused"


def test_e07_refuses_when_table_hash_mismatches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(m1t, "M1_TABLE_SHA256", "0" * 64)
    out = e07.run({"mapping": "m1_table"}, sample_seed(42, 0))
    assert all(v is None for v in out.metrics.values())
    assert out.failed_cases and "hash_mismatch" in out.failed_cases[0]
    assert out.data["labels"]["mapping_used"] == "refused"
    out8 = e08.run({"mapping": "m1_table"}, sample_seed(42, 0))
    assert all(v is None for v in out8.metrics.values()) and "hash_mismatch" in out8.failed_cases[0]
    # auto does not need the table for wall variants: it still runs with the K-map
    ok = e07.run({"mapping": "auto"}, sample_seed(42, 0))
    assert ok.data["labels"]["mapping_used"] == "k_map" and ok.metrics["pulses"] is not None


def test_e07_m1_run_labels_and_plant() -> None:
    out = e07.run({"mapping": "m1_table"}, sample_seed(42, 1))
    lab = out.data["labels"]
    assert lab["mapping_used"] == "m1_table" and lab["mapping_status"].endswith("unvalidated")
    assert out.data["mapping_choice"]["m1_table_sha256"] == m1t.M1_TABLE_SHA256
    assert out.metrics["final_offset_V"] is not None
    ld = e07.load_m1_table()
    assert ld.table is not None
    model = e07.m1_model(ld.table)
    assert model.p_max_C_per_m2 == pytest.approx(0.02)  # clamped to the table grid
    r_pos, r_neg = (abs(model.dvth_fn(s * 0.02)) for s in (1, -1)) if model.dvth_fn else (0, 0)
    assert model.reach_V == min(r_pos, r_neg) and r_pos != r_neg  # asymmetric, R = smaller side


def test_e07_default_is_unchanged_k_map() -> None:
    d = e07.run({}, sample_seed(42, 2))
    k = e07.run({"mapping": "k_map"}, sample_seed(42, 2))
    assert d.metrics == k.metrics and d.data["labels"]["mapping_status"] == "unvalidated_mapping"


def test_e08_m1_run_labels_and_v2_scaling() -> None:
    out = e08.run({"mapping": "m1_table"}, sample_seed(42, 1))
    lab = out.data["labels"]
    assert lab["mapping_used"] == "m1_table"
    assert lab["mapping_by_variant"] == {"V1": "m1_table", "B2": "m1_table", "V2": "k_map"}
    assert out.data["sample"]["trim_range_V"] > 0
    d = e08.run({}, sample_seed(42, 1))
    assert d.data["labels"]["mapping_by_variant"]["V1"] == "k_map"


# ------------------------------------------------------------------- CLI (--set mapping=...)


def _cli_runs(out: Path) -> list[dict[str, Any]]:
    return [json.loads(p.read_text()) for p in sorted(out.glob("*/config.json"))]


def test_cli_set_mapping_reaches_e07_and_is_recorded(tmp_path: Path) -> None:
    out = tmp_path / "out"
    rc = main(["--results-dir", str(out), "run", "E07", "--purpose", "development",
               "--profile", "test",
               "--seed", "42", "--samples", "2", "--set", "mapping=m1_table"])  # fmt: skip
    assert rc in (0, 1)
    (cfg,) = _cli_runs(out)
    assert cfg["experiment_config"]["overrides"] == {
        "mapping": {"value": "m1_table", "unit": "enum:auto|k_map|m1_table"}
    }
    jobs = sorted(out.glob("*/outputs/E07-s*.json"))
    assert jobs
    for j in jobs:
        d = json.loads(j.read_text())
        data = d["data"] if "data" in d else d["partial"]["data"]
        assert data["labels"]["mapping_used"] == "m1_table"
        assert data["labels"]["mapping_status"] == "m1_table_applied_to_wall_unvalidated"
    # default run: auto keeps the K-map and says so
    out2 = tmp_path / "out2"
    main(
        [
            "--results-dir",
            str(out2),
            "run",
            "E07",
            "--purpose",
            "development",
            "--profile",
            "test",
            "--seed",
            "42",
            "--samples",
            "1",
        ]
    )
    (cfg2,) = _cli_runs(out2)
    assert "overrides" not in cfg2["experiment_config"]
    d2 = json.loads(next(out2.glob("*/outputs/E07-s*.json")).read_text())
    data2 = d2["data"] if "data" in d2 else d2["partial"]["data"]
    assert data2["labels"]["mapping_status"] == "unvalidated_mapping"
    assert data2["labels"]["mapping_option"] == "auto"


@pytest.mark.parametrize("exp", ["E07", "E08"])
def test_cli_rejects_invalid_mapping_value(tmp_path: Path, exp: str) -> None:
    out = tmp_path / "out"
    assert (
        main(
            [
                "--results-dir",
                str(out),
                "run",
                exp,
                "--purpose",
                "development",
                "--profile",
                "test",
                "--set",
                "mapping=bogus",
            ]
        )
        == 2
    )
    assert (
        main(
            [
                "--results-dir",
                str(out),
                "run",
                exp,
                "--purpose",
                "development",
                "--profile",
                "test",
                "--sweep",
                "mapping=0:1:2",
            ]
        )
        == 2
    )
    assert (
        main(
            [
                "--results-dir",
                str(out),
                "run",
                exp,
                "--purpose",
                "development",
                "--profile",
                "test",
                "--set",
                "mapping=1",
            ]
        )
        == 2
    )
    assert not out.exists() or not list(out.glob("*/manifest.json"))
    assert EXPERIMENTS[exp].sweepable["mapping"] == "enum:auto|k_map|m1_table"


def test_e08_v2_actual_reach_equals_R_under_m1() -> None:
    out = e08.run({"mapping": "m1_table"}, sample_seed(42, 1))
    smp = out.data["sample"]
    ratio = smp["v2_actual_reach_V"] / smp["trim_range_V"]
    assert ratio == pytest.approx(1.0, abs=0.01)  # V2 keeps the K-map ratio k_shared/k_n (~1.004)
    labs = out.data["labels"]["mapping_status_by_variant"]
    assert labs["V1"].startswith("m1_table") and labs["V2"].startswith("m1_scaled_k_map")
    k = e08.run({}, sample_seed(42, 1)).data["sample"]
    assert k["v2_actual_reach_V"] / k["trim_range_V"] == pytest.approx(1.0, abs=0.01)


@pytest.mark.parametrize("mod", [e07, e08])
def test_p_max_clamp_is_recorded_not_silent(mod: Any) -> None:
    out = mod.run({"mapping": "m1_table"}, sample_seed(42, 1))
    pl = out.data["mapping_choice"]["plant"]
    assert pl["p_max_clamped"] is True
    assert pl["p_max_requested_C_per_m2"] == pytest.approx(0.14)
    assert pl["p_max_effective_C_per_m2"] == pytest.approx(0.02)
    assert pl["R_V"] == min(pl["R_plus_V"], pl["R_minus_V"]) and pl["R_plus_V"] != pl["R_minus_V"]
    assert "clamped" in pl["note"] and "p_max_clamp" in out.data["labels"]
    kmap = mod.run({"mapping": "k_map"}, sample_seed(42, 1)).data["mapping_choice"]["plant"]
    assert kmap["p_max_clamped"] is False and "note" not in kmap
    assert kmap["R_plus_V"] == kmap["R_minus_V"] == kmap["R_V"]


def test_normalized_metrics_present() -> None:
    o7 = e07.run({"mapping": "m1_table"}, sample_seed(42, 1))
    R = o7.data["sample"]["trim_range_V"]
    assert o7.metrics["final_offset_over_R"] == pytest.approx(o7.metrics["final_offset_V"] / R)
    assert o7.data["sample"]["tolerance_over_R"] == pytest.approx(e07.TOL_FRAC)
    o8 = e08.run({}, sample_seed(42, 1))
    R8 = o8.data["sample"]["trim_range_V"]
    assert o8.metrics["V1.post_offset_over_R"] == pytest.approx(o8.metrics["V1.post_offset_V"] / R8)
