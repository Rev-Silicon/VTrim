"""Pre-registered follow-ups (a)-(d) to the z-y DEVSIM MOSFET: logic tests and small DEVSIM checks.

Fixture parameters only (`is_fixture: true`, `classification: assumed`). The full follow-up run is
`tcad/devsim/mosfet_zy_deviations.py` and is not part of the test suite. Pure tests need no DEVSIM;
DEVSIM tests are marked `needs_devsim`, longer ones also `slow`.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

DEV = Path(__file__).resolve().parents[2] / "tcad" / "devsim"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"{name}_dt", DEV / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def dv() -> ModuleType:
    return _load("mosfet_zy_deviations")


@pytest.fixture(scope="module")
def coarse_table(dv: ModuleType):
    parent, reg = dv.load_configs()
    spec = {**reg["gca_table"], "vg_step_V": 0.05, "v_step_V": 0.05}
    return dv.GcaTable(dv.mz.params_from_config(parent), spec)


def test_parent_config_is_the_frozen_blob_and_registration_is_labeled(dv: ModuleType) -> None:
    parent, reg = dv.load_configs()
    assert dv.git_blob_sha1(DEV / "mosfet_zy_config.json") == dv.PARENT_BLOB
    assert reg["parent_config"]["git_blob"] == dv.PARENT_BLOB
    assert reg["is_fixture"] is True and reg["classification"] == "assumed"
    assert reg["fidelity"] == "F0"
    assert parent["tolerances"]["conservation_rel"] == 1.0e-3


def test_registered_lengths_are_fresh(dv: ModuleType) -> None:
    _, reg = dv.load_configs()
    seen = {3.0e-7, 6.0e-7}
    assert not seen & set(reg["b_length_series"]["lengths_m"])


def test_grid_helper(dv: ModuleType) -> None:
    g = dv.grid({"start": 0.55, "stop": 1.10, "step": 0.05})
    assert len(g) == 12 and g[0] == 0.55 and g[-1] == 1.1
    assert len(dv.grid({"start": 0.0, "stop": 1.0, "n_points": 21})) == 21


def test_series_current_limits_and_monotone(dv: ModuleType, coarse_table) -> None:
    lg = 3.0e-7
    i0 = coarse_table.series_current(0.9, 0.2, 0.0, lg)
    assert i0 == pytest.approx(coarse_table.id_A_per_m(0.9, 0.2, lg))
    assert coarse_table.series_current(0.9, 0.2, 1.0e-5, lg) < i0
    assert coarse_table.series_current(0.9, 0.2, 2.0e-5, lg) < coarse_table.series_current(
        0.9, 0.2, 1.0e-5, lg
    )


def test_fit_recovers_known_resistance_and_enforces_holdout(dv: ModuleType, coarse_table) -> None:
    _, reg = dv.load_configs()
    spec = reg["c_access_resistance"]
    lg, r_true = 3.0e-7, 2.0e-5
    data = [
        {"vg_V": vg, "vds_V": vds, "id": coarse_table.series_current(vg, vds, r_true, lg)}
        for vg in (0.6, 0.8, 1.0)
        for vds in (0.02, 0.05)
    ]
    fit = dv.fit_access_resistance(coarse_table, data, lg, spec)
    assert fit["R_ohm_m"] == pytest.approx(r_true, rel=1e-3) and fit["interior"]
    with pytest.raises(ValueError, match="hold-out"):
        dv.fit_access_resistance(coarse_table, [*data, {**data[0], "vds_V": 0.5}], lg, spec)


def test_row_never_passes_without_a_measurement(dv: ModuleType) -> None:
    assert dv._row("x", None, "c", True)["pass"] is False
    assert dv._row("x", float("nan"), "c", True)["measured"] is None
    assert dv._row("x", 1.0, "c", True)["pass"] is True


@pytest.mark.needs_devsim
def test_quasi_fermi_equals_contact_bias_and_rejects_unknown_mobility(dv: ModuleType) -> None:
    parent, _ = dv.load_configs()
    p = dv.mz.params_from_config(parent)
    with pytest.raises(ValueError):
        dv.mz.MosfetZY(p, mobility="nope")
    dev = dv.mz.MosfetZY(p)
    try:
        assert dev.goto(0.5, 0.2)
        ltot = 2 * p.L_sd_m + p.L_g_m
        assert abs(dev.quasi_fermi_V(0.0)["phi_n_V"]) < 1e-6
        assert abs(dev.quasi_fermi_V(ltot)["phi_n_V"] - 0.2) < 1e-6
        # tighter Newton tolerance re-solves without moving the current appreciably
        before = dev.point()["id_A_per_m"]
        assert dev.resolve(1.0e-12)
        assert dev.point()["id_A_per_m"] == pytest.approx(before, rel=1e-6)
    finally:
        dev.close()


@pytest.mark.needs_devsim
@pytest.mark.slow
def test_philips_surface_mobility_lowers_current_versus_constant(dv: ModuleType) -> None:
    parent, _ = dv.load_configs()
    p = dv.mz.params_from_config(parent)
    cur = {}
    for mob in ("constant", "philips_surface"):
        dev = dv.mz.MosfetZY(p, mobility=mob)
        try:
            assert dev.goto(0.8, 0.05)
            cur[mob] = dev.point()["id_A_per_m"]
        finally:
            dev.close()
    assert 0.0 < cur["philips_surface"] < cur["constant"]


def test_registration_is_valid_json_with_all_items(dv: ModuleType) -> None:
    reg = json.loads((DEV / "mosfet_zy_deviations_config.json").read_text())
    for key in ("a_conservation", "b_length_series", "c_access_resistance", "d_mobility_rolloff"):
        assert key in reg
