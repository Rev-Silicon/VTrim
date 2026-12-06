"""F0 plumbing check, default BSIM-CMG parameters, not a calibrated device.

Compiles nothing; expects a prebuilt .osdi (see fetch_build_bsimcmg_osdi.sh).
Runs NMOS and PMOS Id-Vg sweeps at low and high |Vds| with ngspice and the
Verilog-A default parameters (only TYPE is set). Prints a JSON summary.

Usage: python run_plumbing_check.py --osdi PATH [--ngspice PATH] [--workdir DIR]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

LABEL = "F0 plumbing check, default BSIM-CMG parameters, not a calibrated device"
VG_MAX = 0.8  # nominal sweep range for the check, not a design value
VDS_LOW, VDS_HIGH = 0.05, 0.8

DECK = """* {label}
.model m bsimcmg_va TYPE={mtype}
Vd d 0 {vds}
Vg g 0 0
N1 d g 0 0 t m
Rt t 0 1k
.control
pre_osdi {osdi}
set filetype=ascii
dc Vg 0 {vgend} {vgstep}
wrdata {out} i(Vd)
quit
.endc
.end
"""


def run_one(
    ngspice: str, osdi: Path, work: Path, polarity: int, vds_mag: float
) -> dict[str, object]:
    sign = float(polarity)  # +1 NMOS, -1 PMOS
    tag = f"{'n' if polarity > 0 else 'p'}_{vds_mag}"
    out = work / f"{tag}.dat"
    deck = work / f"{tag}.cir"
    deck.write_text(
        DECK.format(
            label=LABEL,
            mtype=polarity,
            vds=sign * vds_mag,
            osdi=osdi,
            vgend=sign * VG_MAX,
            vgstep=sign * 0.01,
            out=out,
        )
    )
    proc = subprocess.run([ngspice, "-b", str(deck)], capture_output=True, text=True, timeout=120)
    (work / f"{tag}.log").write_text(proc.stdout + proc.stderr)
    if proc.returncode != 0 or not out.exists():
        return {"status": "failed", "returncode": proc.returncode, "tag": tag}
    vg: list[float] = []
    # i(Vd) flows into the + terminal of Vd; drain current into the device is its negative.
    idrain: list[float] = []
    for line in out.read_text().splitlines():
        cols = line.split()
        if len(cols) >= 2:
            vg.append(float(cols[0]))
            idrain.append(-float(cols[1]))
    gm = [(idrain[i + 1] - idrain[i]) / (vg[i + 1] - vg[i]) for i in range(len(vg) - 1)]
    k = max(range(len(gm)), key=lambda i: abs(gm[i]))
    vg_mid = 0.5 * (vg[k] + vg[k + 1])
    id_mid = 0.5 * (idrain[k] + idrain[k + 1])
    vth_gmmax = vg_mid - id_mid / gm[k]  # linear extrapolation at max gm
    return {
        "status": "passed",
        "tag": tag,
        "n_points": len(vg),
        "vgs_V": [vg[0], vg[-1]],
        "id_A_at_vg_start": idrain[0],
        "id_A_at_vg_end": idrain[-1],
        "id_sign_at_vg_end": 1 if idrain[-1] > 0 else -1,
        "vth_gmmax_V": vth_gmmax,
        "has_nan": any(v != v for v in idrain),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--osdi", type=Path, required=True)
    ap.add_argument("--ngspice", default="ngspice")
    ap.add_argument("--workdir", type=Path, default=None)
    a = ap.parse_args()
    work = a.workdir or Path(tempfile.mkdtemp(prefix="bsimcmg_plumbing_"))
    work.mkdir(parents=True, exist_ok=True)
    res = {
        "label": LABEL,
        "is_fixture": True,
        "fidelity": "F0",
        "runs": [
            run_one(a.ngspice, a.osdi.resolve(), work, pol, vds)
            for pol in (+1, -1)
            for vds in (VDS_LOW, VDS_HIGH)
        ],
    }
    print(json.dumps(res, indent=2))
    return 0 if all(r["status"] == "passed" for r in res["runs"]) else 1  # type: ignore[index]


if __name__ == "__main__":
    sys.exit(main())
