"""Q-CIR-01: verify DELVTRAND as a per-instance Vth handle on the ASAP7 cards (BSIM-CMG 111 OSDI).

For n and p RVT, 1 fin, TT, at |Vds| = 0.05 V and the same constant-current criterion as #69
(k = 100 nA * Weff/L): sweep the injected parameter over +-100 mV, extract the SIGNED Vth, and
fit dVth_extracted = slope * param + intercept. Also runs the series-gate-source fallback.
Label: "F1 predictive-PDK card, relative only". Prints JSON; failures are statuses, not numbers.

Usage: python verify_delvtrand.py [--ngspice ngspice] [--workdir DIR]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from vtrim.circuit import asap7
from vtrim.circuit.ngspice import SimulatorRuntime

PARAMS_V = tuple(round(x, 4) for x in np.linspace(-0.1, 0.1, 9))


def sweep(
    rt: SimulatorRuntime, assets: asap7.Assets, work: Path, pol: int, mode: str
) -> dict[str, Any]:
    """Inject the RAW value p (DELVTRAND=p, or series source=p), bypassing the dvth mapping."""
    base = asap7.Device(pol, nfin=1)
    v0 = asap7.signed_vth(asap7.id_vg(rt, assets, work, base, "delvtrand", vds_V=0.05), base)
    rows, xs, ys = [], [], []
    warned: set[str] = set()
    for p in PARAMS_V:
        dev = asap7.Device(
            pol, raw_V=p, nfin=1
        )  # raw DELVTRAND (or series source) value, no mapping
        c = asap7.id_vg(rt, assets, work, dev, mode, vds_V=0.05)  # type: ignore[arg-type]
        v = asap7.signed_vth(c, dev)
        warned |= set(c.unrecognized)
        rows.append(
            {
                "param_V": p,
                "status": c.status.value,
                "vth_signed_V": v,
                "dvth_extracted_mV": None if v is None or v0 is None else 1e3 * (v - v0),
            }
        )
        if v is not None and v0 is not None:
            xs.append(p)
            ys.append(v - v0)
    out: dict[str, Any] = {
        "vth0_signed_V": v0,
        "ngspice_unrecognized_parameters": sorted(warned),
        "rows": rows,
    }
    if len(xs) >= 3:
        x, y = np.array(xs), np.array(ys)
        slope, icpt = np.polyfit(x, y, 1)
        res = y - (slope * x + icpt)
        ss = float(np.sum((y - y.mean()) ** 2))
        out |= {
            "n_points": len(xs),
            "slope": float(slope),
            "intercept_mV": 1e3 * float(icpt),
            "max_abs_residual_mV": 1e3 * float(np.max(np.abs(res))),
            "r2": None if ss == 0 else 1.0 - float(np.sum(res**2)) / ss,
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ngspice", default="ngspice")
    ap.add_argument("--workdir", type=Path, default=None)
    a = ap.parse_args()
    exe = shutil.which(a.ngspice)
    rt = SimulatorRuntime(Path(exe).absolute() if exe else None, asap7.TIMEOUT_S)
    assets = asap7.find_assets("TT")
    if assets is None:
        print(json.dumps({"status": "unavailable", "reason": "OSDI binary or ASAP7 cards missing"}))
        return 1
    work = Path(tempfile.mkdtemp(prefix="delvt_", dir=a.workdir))
    res: dict[str, Any] = {"label": asap7.LABEL, "criterion_nA_per_sq": asap7.ICRIT_NA_PER_SQ}
    for mode in asap7.MODES:
        res[mode] = {
            "n": sweep(rt, assets, work, 1, mode),
            "p": sweep(rt, assets, work, -1, mode),
        }
    print(json.dumps(res, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
