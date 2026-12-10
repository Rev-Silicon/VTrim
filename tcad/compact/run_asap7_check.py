"""ASAP7 v107 cards on the BSIM-CMG 111.0.0 OSDI model. F1 predictive-PDK card.

Label for every number: "F1 predictive-PDK card, not a CFET or calibrated device".

Reads the cards fetched by ``fetch_asap7_cards.sh`` (never committed). The only edit made to a
card is mechanical: ``.model NAME nmos|pmos level = 72`` becomes
``.model NAME bsimcmg_va type=1|-1`` so ngspice binds the model to the OSDI device. All parameter
lines are passed through untouched. Every ngspice "unrecognized parameter" warning is recorded.
Runs go through ``vtrim.circuit.ngspice.run_deck``; failures give a status and null data.

Usage: python run_asap7_check.py --osdi PATH --cards DIR [--ngspice PATH] [--workdir DIR]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from vtrim.circuit.ngspice import NgspiceRun, SimulatorRuntime, run_deck
from vtrim.core.interfaces import FloatArray, SimStatus

LABEL = "F1 predictive-PDK card, not a CFET or calibrated device"
OSDI_NAME = "bsimcmg.osdi"
CORNERS = ("TT", "FF", "SS")
FLAVOURS = ("slvt", "lvt", "rvt", "sram")
VDD = 0.7  # V; ASAP7 paper (Clark 2016) Fig. 9/10 captions, not stated inside the cards
VDS_LIN = 0.05
TEMP_C = 25.0  # the cards set tnom = 25
TIMEOUT_S = 180.0
NFIN = 1  # paper Tables 3-4 are per fin
# Constant-current Vth: I_crit = ICRIT_NA_PER_SQ * (W_eff / L), W_eff = NFIN (2 HFIN + TFIN).
ICRIT_NA_PER_SQ = (1.0, 10.0, 100.0, 1000.0)
ICRIT_DEFAULT = 100.0
HFIN, TFIN, L_G = 32e-9, 6.5e-9, 21e-9  # from the cards (identical in all eight TT models)

_MODEL = re.compile(
    r"^\.model\s+(\w+)\s+(nmos|pmos)\s+level\s*=\s*72\b", re.IGNORECASE | re.MULTILINE
)
_UNRECOGNIZED = re.compile(r"unrecognized parameter \((\w+)\)", re.IGNORECASE)


def to_osdi_card(text: str) -> tuple[str, list[str]]:
    """Rewrite only the ``.model`` header lines; return (new text, model names)."""
    names: list[str] = []

    def repl(m: re.Match[str]) -> str:
        names.append(m.group(1).lower())
        return f".model {m.group(1)} bsimcmg_va type={1 if m.group(2).lower() == 'nmos' else -1}"

    out = _MODEL.sub(repl, text)
    if not names:
        raise ValueError("no '.model NAME nmos|pmos level = 72' lines found")
    return out, names


def _all_text(res: NgspiceRun) -> str:
    """ngspice -o sends its messages to the log file; keep every stream."""
    return "\n".join(res.logs.get(k, "") for k in ("stdout", "stderr", "log"))


def unrecognized_params(stdout: str) -> list[str]:
    return sorted({m.group(1).lower() for m in _UNRECOGNIZED.finditer(stdout)})


def _stage(run_dir: Path, osdi: Path, card_text: str) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(osdi, run_dir / OSDI_NAME)
    (run_dir / "card.pm").write_text(card_text, encoding="utf-8")


def _failed(reason: str) -> dict[str, Any]:
    return {"status": "failed", "reason": reason}


def _run(
    deck: str, base: Path, tag: str, runtime: SimulatorRuntime, osdi: Path, card: str
) -> NgspiceRun:
    run_dir = Path(tempfile.mkdtemp(prefix=f"asap7_{tag}_", dir=base))
    _stage(run_dir, osdi, card)
    return run_deck(deck, run_dir, runtime)


HEADER = f"* {LABEL}\n.include card.pm\n.options temp={TEMP_C:g} tnom={TEMP_C:g}\n"
CTRL = "set filetype=ascii\n"


def load_check(
    runtime: SimulatorRuntime, osdi: Path, card_text: str, models: list[str], base: Path
) -> dict[str, Any]:
    """Instantiate every model once (single operating-point-like sweep); collect warnings."""
    out: dict[str, Any] = {}
    for name in models:
        deck = (
            HEADER + f"Vd d 0 0.05\nVg g 0 0.3\nN1 d g 0 0 t {name} NFIN={NFIN}\nRt t 0 1k\n"
            f".control\npre_osdi {OSDI_NAME}\n{CTRL}dc Vg 0 0.3 0.1\n"
            "write out.raw i(Vd)\nquit\n.endc\n.end\n"
        )
        res = _run(deck, base, f"load_{name}", runtime, osdi, card_text)
        ok = res.status is SimStatus.OK and "i(vd)" in res.vectors
        out[name] = {
            "status": "passed" if ok else "failed",
            "sim_status": res.status.value,
            "unrecognized": unrecognized_params(_all_text(res)),
            "finite": bool(ok and np.isfinite(res.vectors["i(vd)"]).all()),
        }
    return out


def dc_curve(
    runtime: SimulatorRuntime,
    osdi: Path,
    card: str,
    base: Path,
    model: str,
    pol: int,
    *,
    sweep: str,
    fixed: float,
    stop: float = VDD,
    step: float = 0.01,
) -> tuple[FloatArray, FloatArray] | str:
    """Return (|swept V|, |Id|) or a failure reason. ``sweep`` is 'Vg' (fixed |Vds|) or 'Vd'."""
    vd0, vg0 = (fixed, 0.0) if sweep == "Vg" else (0.0, fixed)
    deck = (
        HEADER
        + f"Vd d 0 {pol * vd0:.6g}\nVg g 0 {pol * vg0:.6g}\n"
        + f"N1 d g 0 0 t {model} NFIN={NFIN}\nRt t 0 1k\n"
        + f".control\npre_osdi {OSDI_NAME}\n{CTRL}dc {sweep} 0 {pol * stop:.6g} {pol * step:.6g}\n"
        + "write out.raw i(Vd)\nquit\n.endc\n.end\n"
    )
    res = _run(deck, base, f"{model}_{sweep}_{fixed:g}", runtime, osdi, card)
    if res.status is not SimStatus.OK or res.axis is None or "i(vd)" not in res.vectors:
        return f"ngspice status {res.status.value}: {res.logs.get('error', '')}"
    v = np.abs(res.axis)
    i = np.abs(res.vectors["i(vd)"])
    if not (np.isfinite(v).all() and np.isfinite(i).all()):
        return "non-finite values in sweep"
    return v, i


def vth_const_current(vg: FloatArray, idr: FloatArray, icrit: float) -> float | None:
    """|Vg| where |Id| first reaches ``icrit`` (log-linear); None if never reached."""
    above = np.nonzero(idr >= icrit)[0]
    if above.size == 0 or above[0] == 0 or not np.all(idr[above[0] - 1 : above[0] + 1] > 0):
        return None
    k = int(above[0])
    la, lb, lc = np.log10(idr[k - 1]), np.log10(idr[k]), math.log10(icrit)
    return float(vg[k - 1] + (vg[k] - vg[k - 1]) * (lc - la) / (lb - la))


def _at(v: FloatArray, i: FloatArray, x: float) -> float:
    return float(np.interp(x, v, i))


def device_metrics(
    runtime: SimulatorRuntime, osdi: Path, card: str, base: Path, model: str, pol: int
) -> dict[str, Any]:
    lin = dc_curve(runtime, osdi, card, base, model, pol, sweep="Vg", fixed=VDS_LIN)
    sat = dc_curve(runtime, osdi, card, base, model, pol, sweep="Vg", fixed=VDD)
    if isinstance(lin, str) or isinstance(sat, str):
        return _failed(lin if isinstance(lin, str) else str(sat))
    weff = NFIN * (2 * HFIN + TFIN)
    out: dict[str, Any] = {
        "status": "passed",
        "model": model,
        "nfin": NFIN,
        "icrit_default_nA_per_sq": ICRIT_DEFAULT,
    }
    ion = _at(*sat, VDD)
    ioff = _at(*sat, 0.0)
    out |= {
        "idsat_A_per_fin": ion,
        "ioff_A_per_fin": ioff,
        "ion_over_ioff": ion / ioff if ioff > 0 else None,
        "id_lin_at_vdd_A": _at(*lin, VDD),
    }
    vt: dict[str, dict[str, float | None]] = {}
    for c in ICRIT_NA_PER_SQ:
        icrit = c * 1e-9 * weff / L_G
        vl, vs = vth_const_current(*lin, icrit), vth_const_current(*sat, icrit)
        vt[f"{c:g}"] = {
            "icrit_A": icrit,
            "vt_lin_V": None if vl is None else pol * vl,
            "vt_sat_V": None if vs is None else pol * vs,
            "dibl_mV_per_V": None
            if vl is None or vs is None
            else 1e3 * (vl - vs) / (VDD - VDS_LIN),
        }
    out["vth_constant_current"] = vt
    # SS between I_crit/100 and I_crit/10 on the |Vds| = VDD curve (default criterion), mV/decade.
    ic = ICRIT_DEFAULT * 1e-9 * weff / L_G
    v1, v2 = vth_const_current(*sat, ic / 100), vth_const_current(*sat, ic / 10)
    out["ss_mV_per_dec"] = None if v1 is None or v2 is None else 1e3 * (v2 - v1)
    return out


def id_vd_curves(
    runtime: SimulatorRuntime, osdi: Path, card: str, base: Path, model: str, pol: int
) -> dict[str, Any]:
    res: dict[str, Any] = {}
    for vg in (0.3, 0.5, 0.7):
        c = dc_curve(runtime, osdi, card, base, model, pol, sweep="Vd", fixed=vg)
        if isinstance(c, str):
            res[f"{vg:g}"] = _failed(c)
            continue
        v, i = c
        res[f"{vg:g}"] = {
            "status": "passed",
            "id_A_at_vds_0.1": _at(v, i, 0.1),
            "id_A_at_vds_0.35": _at(v, i, 0.35),
            "id_A_at_vds_0.7": _at(v, i, 0.7),
            "monotone_nondecreasing": bool(np.all(np.diff(i) >= -1e-3 * float(i.max()))),
        }
    return res


INV_NETLIST = (
    "Vdd vdd 0 {vdd}\nVin in 0 {vin}\n"
    "Np out in vdd vdd tp pmos_{fl} NFIN={nf}\nRtp tp 0 1k\n"
    "Nn out in 0 0 tn nmos_{fl} NFIN={nf}\nRtn tn 0 1k\n"
)


def inverter_dc(
    runtime: SimulatorRuntime, osdi: Path, card: str, base: Path, fl: str, nf: int
) -> dict[str, Any]:
    deck = (
        HEADER
        + INV_NETLIST.format(vdd=VDD, vin=0, fl=fl, nf=nf)
        + f".control\npre_osdi {OSDI_NAME}\n{CTRL}dc Vin 0 {VDD} 0.005\n"
        + "write out.raw v(out)\nquit\n.endc\n.end\n"
    )
    res = _run(deck, base, f"invdc_{fl}", runtime, osdi, card)
    if res.status is not SimStatus.OK or res.axis is None or "v(out)" not in res.vectors:
        return _failed(f"ngspice status {res.status.value}: {res.logs.get('error', '')}")
    vin, vout = res.axis, res.vectors["v(out)"]
    if not np.isfinite(vout).all():
        return _failed("non-finite values")
    gain = np.gradient(vout, vin)
    k = int(np.argmin(np.abs(vout - VDD / 2)))
    return {
        "status": "passed",
        "monotone_nonincreasing": bool(np.all(np.diff(vout) <= 1e-6)),
        "vout_at_vin_0_V": float(vout[0]),
        "vout_at_vin_vdd_V": float(vout[-1]),
        "vm_V": float(np.interp(VDD / 2, vout[::-1], vin[::-1])),
        "max_gain": float(-gain.min()),
        "vm_gain_index": k,
    }


def _cross(t: FloatArray, y: FloatArray, level: float, rising: bool, after: float) -> float | None:
    for k in range(len(t) - 1):
        if t[k] < after:
            continue
        a, b = y[k] - level, y[k + 1] - level
        if (a < 0 <= b) if rising else (a > 0 >= b):
            return float(t[k] + (t[k + 1] - t[k]) * (-a) / (b - a))
    return None


def inverter_tran(
    runtime: SimulatorRuntime, osdi: Path, card: str, base: Path, fl: str, nf: int, cload: float
) -> dict[str, Any]:
    tr = 10e-12
    per = 400e-12
    pulse = f"PULSE(0 {VDD} 50p {tr:g} {tr:g} 150p {per:g})"
    deck = (
        HEADER
        + INV_NETLIST.format(vdd=VDD, vin=pulse, fl=fl, nf=nf)
        + f"Cl out 0 {cload:g}\n"
        + ".control\npre_osdi "
        + f"{OSDI_NAME}\n{CTRL}tran 0.5p 800p\nwrite out.raw v(in) v(out)\nquit\n.endc\n.end\n"
    )
    res = _run(deck, base, f"invtran_{fl}", runtime, osdi, card)
    if res.status is not SimStatus.OK or res.axis is None:
        return _failed(f"ngspice status {res.status.value}: {res.logs.get('error', '')}")
    t, vi, vo = res.axis, res.vectors.get("v(in)"), res.vectors.get("v(out)")
    if vi is None or vo is None or not np.isfinite(vo).all():
        return _failed("missing or non-finite vectors")
    half = VDD / 2
    t_in_r = _cross(t, vi, half, True, 0.0)
    t_in_f = _cross(t, vi, half, False, 0.0)
    t_out_f = None if t_in_r is None else _cross(t, vo, half, False, t_in_r)
    t_out_r = None if t_in_f is None else _cross(t, vo, half, True, t_in_f)
    if None in (t_in_r, t_in_f, t_out_f, t_out_r):
        return _failed("output did not cross VDD/2 for both edges")
    assert t_in_r is not None and t_in_f is not None
    assert t_out_f is not None and t_out_r is not None
    return {
        "status": "passed",
        "cload_F": cload,
        "input_edge_s": tr,
        "tphl_s": t_out_f - t_in_r,
        "tplh_s": t_out_r - t_in_f,
        "vout_min_V": float(vo.min()),
        "vout_max_V": float(vo.max()),
    }


def run_all(
    runtime: SimulatorRuntime, osdi: Path, cards: Path, work: Path | None, corner: str = "TT"
) -> dict[str, Any]:
    if work is not None:
        work.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix="asap7_", dir=work))
    result: dict[str, Any] = {
        "label": LABEL,
        "fidelity": "F1",
        "is_fixture": False,
        "vdd_V": VDD,
        "temp_C": TEMP_C,
        "corner": corner,
    }
    loads: dict[str, Any] = {}
    texts: dict[str, str] = {}
    for c in CORNERS:
        path = cards / f"7nm_{c}_160803.pm"
        if not path.exists():
            loads[c] = _failed(f"card missing: {path.name}")
            continue
        text, models = to_osdi_card(path.read_text(encoding="utf-8"))
        texts[c] = text
        loads[c] = load_check(runtime, osdi, text, models, base)
    result["load"] = loads
    if corner not in texts:
        return result
    card = texts[corner]
    result["devices"] = {
        f"{p}mos_{fl}": device_metrics(runtime, osdi, card, base, f"{p}mos_{fl}", pol)
        for fl in FLAVOURS
        for p, pol in (("n", 1), ("p", -1))
    }
    result["id_vd_rvt"] = {
        f"{p}mos_rvt": id_vd_curves(runtime, osdi, card, base, f"{p}mos_rvt", pol)
        for p, pol in (("n", 1), ("p", -1))
    }
    result["inverter_dc_rvt"] = inverter_dc(runtime, osdi, card, base, "rvt", 2)
    result["inverter_tran_rvt"] = inverter_tran(runtime, osdi, card, base, "rvt", 2, 1e-15)
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--osdi", type=Path, required=True)
    ap.add_argument("--cards", type=Path, required=True)
    ap.add_argument("--ngspice", default="ngspice")
    ap.add_argument("--workdir", type=Path, default=None)
    ap.add_argument("--corner", default="TT", choices=CORNERS)
    a = ap.parse_args()
    exe = shutil.which(a.ngspice)
    runtime = SimulatorRuntime(Path(exe).absolute() if exe else None, TIMEOUT_S)
    res = run_all(runtime, a.osdi, a.cards, a.workdir, a.corner)
    print(json.dumps(res, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
