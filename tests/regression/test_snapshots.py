"""Compare regenerated behavior with tests/snapshots/ per ADR 0004 §6 (synthetic fixtures)."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))

import snapshot_cases as sc  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SNAP = REPO / "tests" / "snapshots"
ENV_KEYS = ("platform", "machine", "python", "numpy", "scipy", "blas_lapack")


def _load_ref() -> dict[str, Any]:
    return json.loads((SNAP / "manifest.json").read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _flat(x: Any) -> list[float]:
    if isinstance(x, dict):
        return [v for k in sorted(x) for v in _flat(x[k])]
    if isinstance(x, list):
        return [v for i in x for v in _flat(i)]
    if isinstance(x, bool) or x is None or isinstance(x, str):
        return []
    return [float(x)]


def _skeleton(x: Any) -> Any:
    """Structure with numbers blanked, so keys/shapes/strings must match exactly."""
    if isinstance(x, dict):
        return {k: _skeleton(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_skeleton(v) for v in x]
    return 0 if isinstance(x, (int, float)) and not isinstance(x, bool) else x


@pytest.fixture(scope="module")
def fresh(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if not (SNAP / "manifest.json").exists():
        pytest.skip("tests/snapshots/manifest.json not committed yet")
    out = tmp_path_factory.mktemp("snap")
    sc.write_snapshots(out, "pytest", REPO)
    return out


def test_manifest_is_labelled_fixture() -> None:
    if not (SNAP / "manifest.json").exists():
        pytest.skip("tests/snapshots/manifest.json not committed yet")
    ref = _load_ref()
    assert ref["is_fixture"] is True and ref["schema"] == sc.SCHEMA
    assert all(f["fidelity"] and f["tier"] for f in ref["files"].values())


def test_exact_artifacts_are_byte_identical(fresh: Path) -> None:
    ref = _load_ref()
    names = [n for n, f in ref["files"].items() if f["tier"] == sc.EXACT]
    assert names
    for n in names:
        assert (fresh / n).read_bytes() == (SNAP / n).read_bytes(), n


def test_solver_float_artifacts(fresh: Path) -> None:
    ref = _load_ref()
    here = sc.environment()
    same_env = all(ref["environment"][k] == here[k] for k in ENV_KEYS)
    names = [n for n, f in ref["files"].items() if f["tier"] == sc.SOLVER_FLOAT]
    assert names
    for n in names:
        a, b = (fresh / n).read_bytes(), (SNAP / n).read_bytes()
        if same_env:
            assert a == b, f"{n}: not bitwise equal on the reference environment"
            continue
        ja, jb = json.loads(a), json.loads(b)
        assert _skeleton(ja) == _skeleton(jb), n
        x, y = np.array(_flat(ja)), np.array(_flat(jb))
        np.testing.assert_allclose(x, y, rtol=1e-10, atol=1e-12 * float(np.abs(y).max()), err_msg=n)


@pytest.mark.needs_ngspice
def test_ngspice_artifacts_within_tolerance() -> None:
    if not (SNAP / "manifest.json").exists():
        pytest.skip("tests/snapshots/manifest.json not committed yet")
    ref = _load_ref()
    names = [n for n, f in ref["files"].items() if f["tier"] == sc.NGSPICE]
    if not names:
        pytest.skip("reference snapshots carry no ngspice artifacts (status unavailable)")
    version = sc.ngspice_version()
    if version != ref["environment"]["ngspice"]:
        pytest.skip(
            f"not comparable: ngspice {version!r} != reference {ref['environment']['ngspice']!r}"
        )
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        arts = {a.name: a for a in sc.ngspice_cases(Path(td))}
    for n in names:
        ja, jb = json.loads(arts[n].content), json.loads((SNAP / n).read_text(encoding="utf-8"))
        assert _skeleton(ja) == _skeleton(jb), n
        x, y = np.array(_flat(ja)), np.array(_flat(jb))
        np.testing.assert_allclose(x, y, rtol=1e-6, atol=1e-9, err_msg=n)


def test_tie_zone_margin(fresh: Path) -> None:
    files = sorted((fresh / "fe").glob("*_tie_margin.json"))
    assert len(files) == len(sc.RelayMode)
    for f in files:
        margins = json.loads(f.read_text(encoding="utf-8"))["min_relative_margin_per_pulse"]
        assert len(margins) == len(sc.FE_FIELDS)
        assert min(margins) > sc.TIE_MARGIN_MIN, (
            f"{f.name}: tie-zone domain, move the fixture field"
        )


def test_capture_twice_is_byte_identical(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        sc.write_snapshots(d, "pytest", REPO)
    fa = sorted(p.relative_to(a).as_posix() for p in a.rglob("*") if p.is_file())
    assert fa == sorted(p.relative_to(b).as_posix() for p in b.rglob("*") if p.is_file())
    assert fa and "manifest.json" in fa
    for n in fa:
        assert (a / n).read_bytes() == (b / n).read_bytes(), n
    assert shutil.which("ngspice") or json.loads((a / "manifest.json").read_text())["ngspice"] == {
        "status": "unavailable"
    }
