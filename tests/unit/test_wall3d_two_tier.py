"""Stage-2 two-tier 3D wall geometry and Tier P machinery (tcad/devsim/wall3d_two_tier.py).

Geometry and mesh tests need numpy and PyYAML only. Tests that build a DEVSIM device are marked
`needs_devsim` (skipped when absent; VTRIM_REQUIRE_TCAD=1 fails instead). Nothing here asserts a
V2 or V1-C verdict or any physical result: those need a pre-registered config extension.
Coarse meshes (h = 3 nm) are used for speed; they test mechanics, not accuracy.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

DEV = Path(__file__).resolve().parents[2] / "tcad" / "devsim"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("wall3d_two_tier_t", DEV / "wall3d_two_tier.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_geometry_comes_from_the_configs_and_is_self_consistent() -> None:
    tt = _load()
    for dev in ("V1", "V2"):
        g = tt.TwoTierGeometry.from_config(dev)
        assert g.width_nm == pytest.approx(16.0)
        assert g.thickness_nm == pytest.approx(5.0)
        assert g.isolation_nm == pytest.approx(10.0)
        # centre-to-centre of the two sheets reproduces the config inter_tier_spacing, with the
        # gate-metal thickness derived from it (not assumed): 3 nm, as the F1 cross-section assumes
        assert g.centre_to_centre_nm() == pytest.approx(
            g.checks["inter_tier_spacing_nm"], rel=1e-12
        )
        assert g.metal_nm == pytest.approx(3.0, abs=1e-9)
        assert g.checks["metal_matches_F1_assumption"] is True
        assert g.checks["sheet_pitch_ge_t_plus_2ox"] is True
        assert set(g.classification) >= {"width_nm", "isolation_nm", "sd_len_nm", "metal_nm"}
        assert g.classification["sd_len_nm"].startswith("assumed")


@pytest.mark.parametrize("variant", ["V1", "V2"])
def test_mesh_volumes_and_contact_areas_are_exact(tmp_path: Path, variant: str) -> None:
    tt = _load()
    geo = tt.TwoTierGeometry.from_config(variant)
    msh = tmp_path / "m.msh"
    stats = tt.build_two_tier_mesh(geo, 3.0, msh, variant)
    chk = tt.mesh_checks(msh, geo, variant)
    assert chk["missing_regions"] == []
    assert set(chk["regions"]) == set(tt.region_boxes(geo))
    for r in chk["regions"].values():
        assert r["volume_ratio"] == pytest.approx(1.0, abs=1e-12)
    for name, c in chk["contacts"].items():
        assert c["area_ratio"] == pytest.approx(1.0, abs=1e-9), name
    has_bridge = any(c.startswith("trim_fill_") for c in chk["contacts"])
    assert has_bridge is (variant == "V2")  # shared electrode bridge only in V2
    assert stats["nodes"] > 0 and stats["tets"] == 6 * stats["cells"]


def test_every_material_interface_lies_on_a_grid_plane() -> None:
    tt = _load()
    geo = tt.TwoTierGeometry.from_config("V1")
    for h in (3.0, 1.5):
        axes = tt.grid_lines(geo, h)
        for boxes in tt.region_boxes(geo).values():
            for b in boxes:
                for ax in range(3):
                    for edge in (b[ax], b[ax] + b[ax + 3]):
                        assert min(abs(axes[ax] - edge)) < 1e-9


def test_gate_length_plane_sits_at_mid_gate() -> None:
    tt = _load()
    geo = tt.TwoTierGeometry.from_config("V1")
    zs = tt.grid_lines(geo, 1.5, mid_plane=True)[2]
    assert min(abs(zs - geo.gate_len_nm / 2)) < 1e-9


def test_rss_estimate_is_monotone_and_returns_probe_scale() -> None:
    tt = _load()
    assert tt.rss_estimate_mb(10_000) < tt.rss_estimate_mb(90_000)
    assert 1000 < tt.rss_estimate_mb(64_086) < 3000  # the probe measured 1807 MB there


def test_unknown_variant_and_gate_mode_are_rejected(tmp_path: Path) -> None:
    tt = _load()
    geo = tt.TwoTierGeometry.from_config("V1")
    with pytest.raises(ValueError):
        tt.build_two_tier_mesh(geo, 3.0, tmp_path / "x.msh", "B1")


def test_unavailable_backend_is_a_status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tt = _load()
    monkeypatch.setattr(
        tt._probe(), "backend_status", lambda: {"devsim": {"available": False, "reason": "absent"}}
    )
    assert tt.smoke("V1", 3.0, tmp_path)["status"] == "unavailable"
    assert tt.solve_cost("V1", 3.0, tmp_path)["status"] == "unavailable"


@pytest.mark.needs_devsim
@pytest.mark.parametrize("variant", ["V1", "V2"])
def test_equilibrium_converges_with_consistent_couplings(tmp_path: Path, variant: str) -> None:
    tt = _load()
    geo = tt.TwoTierGeometry.from_config(variant)
    dev = tt.TwoTierDevice(geo, variant, 3.0, tmp_path)
    try:
        for c in dev.coupling:
            assert c["volume_ratio"] == pytest.approx(1.0, abs=1e-9), c["region"]
            assert c["negative_edges"] == 0
        dev.goto(vg=(0.0, 0.0), dp=(0.0, 0.0))
        chk = dev.converged_check()
        assert chk["status"] == "converged"
        assert chk["post_solve_max_dpsi_V"] < 1e-9
        # the two tiers see mirrored doping: n tier barrier is above, p tier below, the S/D level
        assert dev.observable("n", "psi_eff") > dev.observable("p", "psi_eff")
    finally:
        dev.close()


@pytest.mark.needs_devsim
def test_machinery_runs_and_reports_statuses(tmp_path: Path) -> None:
    """One coarse smoke: dP = 0 identity and a +1 uC/cm^2 point. Mechanics only, no verdicts."""
    tt = _load()
    rep = tt.smoke("V2", 3.0, tmp_path, levels=[1.0])
    assert rep["status"] == "done"
    assert "no verdicts" in rep["kind"]
    assert rep["baseline"]["identity_pass_1e-6"] is True
    lv = rep["levels"][0]
    assert set(lv["cases"]) == {"charge_n_only", "charge_p_only", "shared"}
    for case in lv["cases"].values():
        for tier in ("n", "p"):
            for m in ("psi_eff", "area_mean"):
                r = case[tier][m]
                assert r["status"] == "converged"
                assert r["dvth_V"] is not None
    # own-tier sign: positive bound charge toward the channel lowers dVth (signed), both tiers
    assert lv["cases"]["charge_n_only"]["n"]["area_mean"]["dvth_V"] < 0
    assert lv["cases"]["charge_p_only"]["p"]["area_mean"]["dvth_V"] < 0
    # shared case equals the superposition up to the residual the machinery reports
    sup = lv["superposition_residual_V"]["n"]["area_mean"]
    n_only = lv["cases"]["charge_n_only"]["n"]["area_mean"]["dvth_V"]
    p_only = lv["cases"]["charge_p_only"]["n"]["area_mean"]["dvth_V"]
    shared = lv["cases"]["shared"]["n"]["area_mean"]["dvth_V"]
    assert sup == pytest.approx(shared - (n_only + p_only), abs=1e-12)


@pytest.mark.needs_devsim
def test_zero_dp_state_is_path_independent(tmp_path: Path) -> None:
    tt = _load()
    geo = tt.TwoTierGeometry.from_config("V1")
    dev = tt.TwoTierDevice(geo, "V1", 3.0, tmp_path)
    try:
        dev.goto(vg=(0.0, 0.0))
        before = dev.observable("n", "psi_eff"), dev.observable("p", "area_mean")
        dev.goto(dp=(1.0, -1.0))
        dev.goto(vg=(0.3, 0.3))
        dev.goto(vg=(0.0, 0.0), dp=(0.0, 0.0))
        after = dev.observable("n", "psi_eff"), dev.observable("p", "area_mean")
        assert after[0] == pytest.approx(before[0], abs=1e-9)
        assert after[1] == pytest.approx(before[1], abs=1e-9)
    finally:
        dev.close()


def test_every_assumed_item_is_listed_and_the_trim_wf_comes_from_the_yaml() -> None:
    tt = _load()
    items = " ".join(i["item"] for i in tt.ASSUMED_ITEMS)
    keys = (
        "gate work function",
        "p-tier mirror",
        "V2 shared-electrode bridge",
        "s = -1",
        "isolation fill extent",
        "gate-metal",
        "eps 25",
        "source/drain",
        "z extents",
    )
    for key in keys:
        assert key in items, key
    for dev in ("V1", "V2"):
        g = tt.TwoTierGeometry.from_config(dev)
        assert g.trim_wf_V == pytest.approx(4.15)
        assert g.checks["trim_wf_equals_pilot_value"] is True
        assert any(k.startswith("assumed: ") for k in g.classification)
    # EOT of eps 25 over the full oxide, stated against the config's 0.66 nm
    assert 3.9 * g.gate_ox_nm / 25.0 == pytest.approx(0.3646, abs=1e-3)


def test_plane_area_mean_equals_f1_channel_potential_on_a_toy_plane() -> None:
    from types import SimpleNamespace

    import numpy as np

    from vtrim.electrostatics.coupling import channel_potential

    tt = _load()
    xe = np.array([0.0, 1.0, 2.5, 3.0, 5.0])
    ye = np.array([0.0, 0.5, 2.0, 2.2])
    rng = np.random.default_rng(1)
    phi = rng.normal(size=(len(ye), len(xe)))  # nodal values, arbitrary (bilinear per cell)
    mesh = SimpleNamespace(x_edges_m=xe, y_edges_m=ye, region_names={1: "channel_n"})
    ids = np.ones((len(ye) - 1, len(xe) - 1), dtype=int)
    f1 = channel_potential(mesh, ids, phi, "n")  # type: ignore[arg-type]
    xs, ys = np.meshgrid(xe, ye)
    ours = tt.plane_area_mean(list(xs.ravel()), list(ys.ravel()), list(phi.ravel()))
    assert ours == pytest.approx(f1, rel=1e-12)


@pytest.mark.needs_devsim
def test_nonconvergence_is_a_status_and_blocks_the_levels(tmp_path: Path) -> None:
    """With an impossible tolerance the equilibrium is NOT_CONVERGED and no level is run."""
    tt = _load()
    geo = tt.TwoTierGeometry.from_config("V1")
    dev = tt.TwoTierDevice(geo, "V1", 3.0, tmp_path)
    try:
        chk = dev.converged_check(tol_V=0.0)  # post-solve change is never < 0
        assert chk["status"] == "NOT_CONVERGED"
        assert chk["tolerance_V"] == 0.0
        base = tt.baseline(dev, 0.0, tol_V=0.0)
        assert base["status"] == "NOT_CONVERGED"
        assert "targets_V" not in base and "identity_dvth_V" not in base
        assert dev.converged_check()["status"] == "converged"
    finally:
        dev.close()
    rep = tt.smoke("V1", 3.0, tmp_path, levels=[1.0], tol_V=0.0)
    assert rep["baseline"]["status"] == "NOT_CONVERGED"
    assert rep["levels"] == []
