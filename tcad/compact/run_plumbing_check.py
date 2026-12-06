"""F0 plumbing check, default BSIM-CMG parameters, not a calibrated device.

Expects a prebuilt .osdi (see fetch_build_bsimcmg_osdi.sh). Runs NMOS and PMOS
Id-Vg sweeps at low and high |Vds| through ``vtrim.circuit.ngspice.run_deck``, each in
its own fresh child run directory (cwd = that directory, fixed file names, the .osdi
staged there as ``bsimcmg.osdi``). Any launch error, timeout, nonconvergence, malformed
or non-finite data gives ``status: failed`` with null values. Output is strict JSON.

Usage: python run_plumbing_check.py --osdi PATH [--ngspice PATH] [--workdir DIR]
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Literal, TypedDict

import numpy as np

from vtrim.circuit.ngspice import SimulatorRuntime, run_deck
from vtrim.core.interfaces import FloatArray, SimStatus

LABEL = "F0 plumbing check, default BSIM-CMG parameters, not a calibrated device"
VG_MAX = 0.8  # nominal sweep range for the check, not a design value
VG_STEP = 0.01
N_POINTS = 81
VDS_LOW, VDS_HIGH = 0.05, 0.8
TIMEOUT_S = 120.0
OSDI_NAME = "bsimcmg.osdi"
SWEEP_VECTOR = "v(v-sweep)"
DRAIN_VECTOR = "i(vd)"

DECK = """* {label}
.model m bsimcmg_va TYPE={mtype}
Vd d 0 {vds:.6g}
Vg g 0 0
N1 d g 0 0 t m
Rt t 0 1k
.control
pre_osdi {osdi}
set filetype=ascii
dc Vg 0 {vgend:.6g} {vgstep:.6g}
write out.raw i(Vd)
quit
.endc
.end
"""


class SweepResult(TypedDict):
    status: Literal["failed", "passed"]
    tag: str
    reason: str | None
    n_points: int | None
    vgs_V: list[float] | None
    id_A_at_vg_start: float | None
    id_A_at_vg_end: float | None
    id_sign_at_vg_end: int | None
    vth_gmmax_V: float | None


class PlumbingResult(TypedDict):
    label: str
    is_fixture: bool
    fidelity: Literal["F0"]
    runs: list[SweepResult]


def _failed(tag: str, reason: str) -> SweepResult:
    return {
        "status": "failed",
        "tag": tag,
        "reason": reason,
        "n_points": None,
        "vgs_V": None,
        "id_A_at_vg_start": None,
        "id_A_at_vg_end": None,
        "id_sign_at_vg_end": None,
        "vth_gmmax_V": None,
    }


def analyze(tag: str, polarity: int, vg: FloatArray, id_into_vd_plus: FloatArray) -> SweepResult:
    """Validate strictly and extract summary values; any violation -> failed."""
    if vg.shape != (N_POINTS,) or id_into_vd_plus.shape != (N_POINTS,):
        return _failed(tag, f"expected {N_POINTS} points, got {vg.size}/{id_into_vd_plus.size}")
    if not (np.isfinite(vg).all() and np.isfinite(id_into_vd_plus).all()):
        return _failed(tag, "non-finite values in sweep")
    expected = polarity * VG_STEP * np.arange(N_POINTS)
    if not np.allclose(vg, expected, rtol=0.0, atol=1e-9):
        return _failed(tag, "gate vector differs from the expected signed sweep")
    idrain = -id_into_vd_plus  # i(Vd) enters the + terminal; drain current is its negative
    gm = np.diff(idrain) / np.diff(vg)
    if not np.isfinite(gm).all() or not np.any(gm != 0.0):
        return _failed(tag, "gm not finite or identically zero")
    if polarity * idrain[-1] <= 0.0:
        return _failed(tag, "drain endpoint current must be nonzero and match the device polarity")
    k = int(np.argmax(np.abs(gm)))
    vg_mid = 0.5 * (vg[k] + vg[k + 1])
    id_mid = 0.5 * (idrain[k] + idrain[k + 1])
    vth = float(vg_mid - id_mid / gm[k])  # linear extrapolation at max gm
    if not math.isfinite(vth) or polarity * vth <= 0.0:
        return _failed(tag, "Vth must be finite, nonzero and match the device polarity")
    return {
        "status": "passed",
        "tag": tag,
        "reason": None,
        "n_points": int(vg.size),
        "vgs_V": [float(vg[0]), float(vg[-1])],
        "id_A_at_vg_start": float(idrain[0]),
        "id_A_at_vg_end": float(idrain[-1]),
        "id_sign_at_vg_end": polarity,
        "vth_gmmax_V": vth,
    }


def run_one(
    runtime: SimulatorRuntime, osdi: Path, work: Path | None, polarity: int, vds_mag: float
) -> SweepResult:
    tag = f"{'n' if polarity > 0 else 'p'}_{vds_mag}"
    try:
        if work is not None:
            work.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix=f"bsimcmg_{tag}_", dir=work))
    except OSError as exc:
        return _failed(tag, f"cannot create run directory: {exc}")
    try:
        shutil.copyfile(osdi, run_dir / OSDI_NAME)
    except OSError as exc:
        return _failed(tag, f"cannot stage osdi: {exc}")
    deck = DECK.format(
        label=LABEL,
        mtype=polarity,
        vds=polarity * vds_mag,
        osdi=OSDI_NAME,
        vgend=polarity * VG_MAX,
        vgstep=polarity * VG_STEP,
    )
    try:
        res = run_deck(deck, run_dir, runtime)
    except OSError as exc:
        return _failed(tag, f"cannot access sweep files: {exc}")
    if res.status is not SimStatus.OK:
        return _failed(tag, f"ngspice status {res.status.value}: {res.logs.get('error', '')}")
    if res.axis_name != SWEEP_VECTOR or set(res.vectors) != {SWEEP_VECTOR, DRAIN_VECTOR}:
        return _failed(tag, f"expected rawfile axis {SWEEP_VECTOR} and current {DRAIN_VECTOR}")
    return analyze(tag, polarity, res.vectors[SWEEP_VECTOR], res.vectors[DRAIN_VECTOR])


def run_all(runtime: SimulatorRuntime, osdi: Path, work: Path | None) -> PlumbingResult:
    runs = [
        run_one(runtime, osdi, work, pol, vds) for pol in (+1, -1) for vds in (VDS_LOW, VDS_HIGH)
    ]
    return {"label": LABEL, "is_fixture": True, "fidelity": "F0", "runs": runs}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--osdi", type=Path, required=True)
    ap.add_argument("--ngspice", default="ngspice")
    ap.add_argument("--workdir", type=Path, default=None)
    a = ap.parse_args()
    exe = shutil.which(a.ngspice)
    runtime = SimulatorRuntime(Path(exe).absolute() if exe else None, TIMEOUT_S)
    res = run_all(runtime, a.osdi, a.workdir)
    print(json.dumps(res, indent=2, allow_nan=False))
    return 0 if all(r["status"] == "passed" for r in res["runs"]) else 1


if __name__ == "__main__":
    sys.exit(main())
