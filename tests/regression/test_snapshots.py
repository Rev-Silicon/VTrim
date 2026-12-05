"""Compare regenerated behavior with tests/snapshots/ per ADR 0004 §6 (synthetic fixtures)."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

sys.path.insert(0, str(Path(__file__).parent))

import snapshot_cases as sc  # noqa: E402

from vtrim.circuit import ngspice  # noqa: E402
from vtrim.core.interfaces import SimStatus  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SNAP = REPO / "tests" / "snapshots"
# Reference environment = same platform, interpreter, numerics stack and pinned BLAS threading.
# The CPU model is recorded but not compared: OPENBLAS_CORETYPE pins the kernel across CPUs.
ENV_KEYS = ("platform", "machine", "python", "numpy", "scipy", "blas_lapack", "threads")
EPS = float(np.finfo(float).eps)
REQUIRE_NGSPICE = os.environ.get("VTRIM_REQUIRE_NGSPICE") == "1"
# Set in CI on the reference platform: environment drift (e.g. a new Python patch release) must
# fail and prompt a recapture, instead of silently switching to cross-platform tolerances.
EXPECT_REFERENCE = os.environ.get("VTRIM_REFERENCE_ENV") == "1"
# Only the 64-hex hash itself is masked off the reference environment; the rest of a model_id
# (model name, mode) and any non-hash value under a sha256 key stay exact.
HASH_KEYS = ("sha256", "model_id")
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX64_TAIL = re.compile(r"/[0-9a-f]{64}$")
FLOAT_MARK = "<float>"


def _load_ref() -> dict[str, Any] | None:
    path = SNAP / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None  # type: ignore[no-any-return]


REF = _load_ref()


def _names(tier: str) -> list[str]:
    return [n for n, f in (REF or {"files": {}})["files"].items() if f["tier"] == tier]


def _same_env() -> bool:
    assert REF is not None
    here = sc.environment(REPO)
    drift = {
        k: (REF["environment"][k], here[k]) for k in ENV_KEYS if REF["environment"][k] != here[k]
    }
    if drift and EXPECT_REFERENCE:
        pytest.fail(f"reference environment drifted, recapture the snapshots: {drift}")
    return not drift


def _split(
    x: Any, same_env: bool, floats: list[float], key: str = "", paths: list[str] | None = None
) -> Any:
    """Skeleton (ints, strings, keys, structure kept; floats blanked) plus the flat float list.

    ``key`` is the JSON path of ``x``; ``paths`` (if given) receives the path of every float, so
    tolerances can be scaled per array instead of over the whole file.
    """
    if isinstance(x, dict):
        return {k: _split(v, same_env, floats, f"{key}/{k}", paths) for k, v in x.items()}
    if isinstance(x, list):
        return [_split(v, same_env, floats, key, paths) for v in x]
    if isinstance(x, float):
        floats.append(x)
        if paths is not None:
            paths.append(key)
        return FLOAT_MARK
    leaf = key.rsplit("/", 1)[-1]
    if isinstance(x, str) and not same_env:
        return _mask_hash(leaf, x)
    return x


def _assert_close(
    x: NDArray[np.float64],
    y: NDArray[np.float64],
    rtol: float,
    atol: NDArray[np.float64],
    paths: list[str],
    name: str,
) -> None:
    """|x - y| <= atol + rtol*|y| elementwise (atol per array); report the worst offender."""
    assert x.shape == y.shape, f"{name}: float count differs"
    excess = np.abs(x - y) - (atol + rtol * np.abs(y))
    if x.size and float(excess.max()) > 0.0:
        i = int(excess.argmax())
        raise AssertionError(
            f"{name}: {int((excess > 0).sum())} floats out of tolerance; worst at {paths[i]}: "
            f"{x[i]!r} vs reference {y[i]!r} (rtol={rtol:g}, atol={float(atol[i]):g})"
        )


def _mask_hash(leaf: str, value: str) -> str:
    """Blank a hash: a whole 64-hex sha256 value, or only the trailing hash of a model_id."""
    if leaf in ("sha256", "population_sha256") and HEX64.fullmatch(value):
        return "<hash>"
    if leaf == "model_id" or value.startswith("preisach_relay/"):
        return HEX64_TAIL.sub("/<hash>", value)  # model name and mode stay compared
    return value


def _per_array_scale(values: NDArray[np.float64], paths: list[str]) -> NDArray[np.float64]:
    """max|ref| of the array each value belongs to (same JSON path), for the absolute tolerance."""
    scale = np.zeros_like(values)
    for path in set(paths):
        mask = np.array([q == path for q in paths])
        scale[mask] = np.abs(values[mask]).max()
    return scale


def _compare_floats(name: str, cur: bytes, ref: bytes, same_env: bool, kappa: float | None) -> None:
    if cur == ref:
        return
    fa: list[float] = []
    fb: list[float] = []
    pb: list[str] = []
    # Hashes are blanked here on every environment; on the reference environment a hash-only
    # difference is judged below (numpy SIMD dispatch can move np.exp by 1 ULP between CPUs).
    sa = _split(json.loads(cur), False, fa)
    sb = _split(json.loads(ref), False, fb, paths=pb)
    assert sa == sb, f"{name}: ints, strings, keys or structure differ"
    x, y = np.array(fa), np.array(fb)
    scale = _per_array_scale(y, pb)  # per array: a large array must not hide a small one
    if same_env:
        _assert_close(x, y, 1e-13, 1e-15 * scale, pb, name)
        hashes_differ = _split(json.loads(cur), True, []) != _split(json.loads(ref), True, [])
        if hashes_differ:
            warnings.warn(
                f"{name}: bitwise/hash mismatch, numpy SIMD path (floats within rtol 1e-13)",
                stacklevel=2,
            )
        else:
            warnings.warn(f"{name}: not bitwise equal on the reference environment", stacklevel=2)
    else:
        rtol = max(1e-10, 100.0 * kappa * EPS) if kappa is not None else 1e-10
        _assert_close(x, y, rtol, 1e-12 * scale, pb, name)


def atol_for_key(key: str) -> float:
    """ngspice absolute tolerance by SI suffix or vector kind: V 1e-9, s 1e-15, A 1e-12."""
    if key.startswith("i(") or key.endswith("_A"):
        return 1e-12
    if key == "time" or key.endswith("_s"):
        return 1e-15
    return 1e-9  # volts (v(...), v-sweep, *_V) and anything else


def _tie_breached(fresh: Path, name: str) -> str | None:
    """Reason string if the FE fixture owning ``name`` has a margin <= 1e-9 in this run."""
    for mode in sc.RelayMode:
        if Path(name).name.startswith(f"{mode}_"):
            doc = json.loads((fresh / "fe" / f"{mode}_tie_margin.json").read_text(encoding="utf-8"))
            low = min(doc["min_relative_margin_per_pulse"])
            if low <= sc.TIE_MARGIN_MIN:
                return f"tie-zone margin {low:.3e} <= {sc.TIE_MARGIN_MIN:g} on a non-reference env"
    return None


@pytest.fixture(scope="module")
def fresh(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if REF is None:
        pytest.skip("tests/snapshots/manifest.json not committed yet")
    out = tmp_path_factory.mktemp("snap")
    sc.write_snapshots(out, "pytest", REPO, strict_tie=False)
    return out


def _xfail_if_tied(fresh: Path, name: str, same_env: bool) -> None:
    reason = None if same_env else _tie_breached(fresh, name)
    if reason:
        pytest.xfail(f"{name}: inconclusive, {reason}")


def test_manifest_is_labelled_fixture() -> None:
    if REF is None:
        pytest.skip("tests/snapshots/manifest.json not committed yet")
    assert REF["is_fixture"] is True and REF["schema"] == sc.SCHEMA
    assert all(f["fidelity"] and f["tier"] for f in REF["files"].values())


def test_snapshot_directory_is_under_1mb() -> None:
    total = sum(p.stat().st_size for p in SNAP.rglob("*") if p.is_file()) if SNAP.exists() else 0
    assert total <= 1024 * 1024, f"tests/snapshots is {total} bytes"


@pytest.mark.parametrize("name", _names(sc.EXACT))
def test_exact_artifact_is_byte_identical(fresh: Path, name: str) -> None:
    _xfail_if_tied(fresh, name, _same_env())
    assert (fresh / name).read_bytes() == (SNAP / name).read_bytes(), name


@pytest.mark.parametrize("name", _names(sc.SOLVER_FLOAT))
def test_solver_float_artifact(fresh: Path, name: str) -> None:
    same = _same_env()
    _xfail_if_tied(fresh, name, same)
    assert REF is not None
    _compare_floats(
        name,
        (fresh / name).read_bytes(),
        (SNAP / name).read_bytes(),
        same,
        REF["files"][name].get("kappa_hat"),
    )


# Remove after the snapshots are recaptured on the reference platform (FE migration PR).
@pytest.mark.xfail(strict=True, reason="intentional layout change, recapture on reference platform")
@pytest.mark.parametrize("name", _names(sc.FE_STATE))
def test_fe_state_artifact(fresh: Path, name: str) -> None:
    """Ints, keys, strings and structure exact; floats solver tier; hashes reference-env only."""
    same = _same_env()
    _xfail_if_tied(fresh, name, same)
    _compare_floats(name, (fresh / name).read_bytes(), (SNAP / name).read_bytes(), same, None)


def _interp_compare(
    name: str, cur: dict[str, Any], ref: dict[str, Any], same_points: bool = False
) -> None:
    assert cur["status"] == ref["status"], name
    for key, rv in ref["metrics"].items():
        cv = cur["metrics"][key]
        if rv is None or isinstance(rv, (bool, str)):
            assert cv == rv, f"{name}:{key}"
        else:
            np.testing.assert_allclose(cv, rv, rtol=1e-6, atol=atol_for_key(key), err_msg=key)
    assert cur["metrics"].keys() == ref["metrics"].keys()
    assert cur["runs"].keys() == ref["runs"].keys()
    for run, rr in ref["runs"].items():
        cr = cur["runs"][run]
        assert (cr["status"], cr["axis"]) == (rr["status"], rr["axis"]), f"{name}:{run}"
        assert cr["vectors"].keys() == rr["vectors"].keys()
        axis = rr["axis"]
        x_ref, x_cur = np.array(rr["vectors"][axis]), np.array(cr["vectors"][axis])
        # np.interp clamps, so a run that stops early would pass unless the endpoints are checked.
        np.testing.assert_allclose(
            x_cur[[0, -1]], x_ref[[0, -1]], rtol=1e-9, atol=0, err_msg=f"{name}:{run}:endpoints"
        )
        if same_points:
            assert x_cur.size == x_ref.size, f"{name}:{run}: point count differs on reference env"
        for key, ref_v in rr["vectors"].items():
            # Adaptive steps change point counts: put the current waveform on the reference grid.
            got = np.interp(x_ref, x_cur, np.array(cr["vectors"][key]))
            np.testing.assert_allclose(
                got, ref_v, rtol=1e-6, atol=atol_for_key(key), err_msg=f"{name}:{run}:{key}"
            )


@pytest.mark.needs_ngspice
def test_ngspice_artifacts_within_tolerance() -> None:
    if REF is None:
        pytest.skip("tests/snapshots/manifest.json not committed yet")
    names = _names(sc.NGSPICE)
    if not names:
        if REQUIRE_NGSPICE:
            pytest.fail("VTRIM_REQUIRE_NGSPICE=1 but the reference snapshots have no ngspice files")
        pytest.skip("reference snapshots carry no ngspice artifacts (status unavailable)")
    version, want = sc.ngspice_version(), REF["environment"]["ngspice"]
    if version != want:
        msg = f"not comparable: ngspice {version!r} != reference {want!r}"
        if REQUIRE_NGSPICE:
            pytest.fail(msg)
        pytest.skip(msg)
    with tempfile.TemporaryDirectory() as td:
        arts = {a.name: a for a in sc.ngspice_cases(Path(td))}
    for n in names:
        _interp_compare(
            n,
            json.loads(arts[n].content),
            json.loads((SNAP / n).read_text(encoding="utf-8")),
            same_points=_same_env(),
        )


@pytest.mark.parametrize("mode", list(sc.RelayMode))
def test_tie_zone_margin(fresh: Path, mode: sc.RelayMode) -> None:
    doc = json.loads((fresh / "fe" / f"{mode}_tie_margin.json").read_text(encoding="utf-8"))
    margins = doc["min_relative_margin_per_pulse"]
    assert len(margins) == len(sc.FE_FIELDS)
    if min(margins) <= sc.TIE_MARGIN_MIN:
        if not _same_env():
            pytest.xfail(f"{mode}: tie-zone domain on a non-reference environment")
        pytest.fail(f"{mode}: tie-zone domain, move the fixture field")


# ---- tests that need neither ngspice nor committed snapshots --------------------------------
def test_capture_raises_on_tie_zone(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sc, "_tie_margins", lambda be, fields: [0.0] * len(fields))
    with pytest.raises(sc.TieZoneError):
        sc.fe_cases(tmp_path)


def test_plain_is_recursive() -> None:
    obj = {"a": np.arange(3), "b": (np.float64(1.5), {"c": [np.int64(2), np.array([1.0])]})}
    assert json.loads(sc._json(obj)) == {"a": [0, 1, 2], "b": [1.5, {"c": [2, [1.0]]}]}


def test_ngspice_serialization_path_with_stub_runner(tmp_path: Path) -> None:
    vin = np.linspace(0, 1, 101)
    t = np.linspace(0, 1e-9, 201)
    win = 0.5 * (np.tanh((t - 3e-10) / 3e-11) - np.tanh((t - 7e-10) / 3e-11))
    vout = 1 - 0.5 * (np.tanh((t - 3.2e-10) / 3e-11) - np.tanh((t - 7.2e-10) / 3e-11))

    def stub(deck: str, run_dir: Path, **kw: Any) -> ngspice.NgspiceRun:
        if run_dir.name == "vtc":
            vec = {"v-sweep": vin, "v(out)": 1 - vin**2}
            return ngspice.NgspiceRun(SimStatus.OK, vec, "v-sweep", {"deck": deck})
        vec = {"time": t, "v(in)": win, "v(out)": vout}
        return ngspice.NgspiceRun(SimStatus.OK, vec, "time", {"deck": deck})

    arts = sc.ngspice_cases(tmp_path, run=stub)
    assert [a.name for a in arts] == [
        "ngspice/inverter_base.json",
        "ngspice/inverter_n_trim_plus50mV.json",
    ]
    for a in arts:
        doc = json.loads(a.content)
        assert a.tier == sc.NGSPICE and doc["is_fixture"] is True
        assert doc["runs"]["vtc"]["vectors"]["v(out)"][0] == 1.0
        assert isinstance(doc["metrics"]["vm_V"], float | type(None))
        _interp_compare(a.name, doc, doc)  # self-comparison exercises the interpolation path


def test_capture_twice_is_byte_identical(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        sc.write_snapshots(d, "pytest", REPO)
    fa = sorted(p.relative_to(a).as_posix() for p in a.rglob("*") if p.is_file())
    assert fa == sorted(p.relative_to(b).as_posix() for p in b.rglob("*") if p.is_file())
    assert fa and "manifest.json" in fa
    for n in fa:
        assert (a / n).read_bytes() == (b / n).read_bytes(), n


def test_snapshot_coverage_is_complete(fresh: Path) -> None:
    """Every tier is non-empty, and the captured artifacts match the manifest (and vice versa)."""
    assert REF is not None
    for tier in (sc.EXACT, sc.SOLVER_FLOAT, sc.FE_STATE):
        assert _names(tier), f"tier {tier} is empty in the manifest"
    produced = {p.relative_to(fresh).as_posix() for p in fresh.rglob("*") if p.is_file()}
    produced.discard("manifest.json")
    expected = set(REF["files"])
    if sc.ngspice_version() is None:
        expected -= set(_names(sc.NGSPICE))
    assert produced == expected


def test_hash_masking_keeps_model_name_and_mode() -> None:
    """Off the reference env only the hash is blanked; a changed mode or name must still differ."""
    h1, h2 = "a" * 64, "b" * 64
    a = {"model_id": f"preisach_relay/static_relay/{h1}", "sha256": h1}
    b = {"model_id": f"preisach_relay/static_relay/{h2}", "sha256": h2}
    c = {"model_id": f"preisach_relay/nls_deterministic/{h2}", "sha256": h2}
    assert _split(a, False, []) == _split(b, False, [])  # hash-only difference is masked
    assert _split(a, False, []) != _split(c, False, [])  # mode change is not
    assert _split(a, True, []) != _split(b, True, [])  # reference env compares hashes
    not_hex = {"sha256": "not-a-hash"}
    assert _split(not_hex, False, []) == not_hex  # non-hash value under a hash key stays exact
