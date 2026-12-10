"""ASAP7 v107 cards on the BSIM-CMG 111 OSDI model, with a trim shift injected per device.

Label for every number from this module: "F1 predictive-PDK card, relative only" (FinFET, not
CFET; not calibrated; R-09). The cards and the OSDI binary are never committed: they are found
through ``find_assets`` (defaults under ``tcad/compact/build``; the experiment layer maps
``VTRIM_ASAP7_CARDS`` and ``VTRIM_BSIMCMG_OSDI`` onto it),
and every entry point reports ``None``/UNAVAILABLE when they are missing.

Trim injection (assumption A-065). ``mode="delvtrand"`` writes BSIM-CMG's instance parameter
``DELVTRAND`` on the device line; ``mode="series_gate"`` puts a DC source in series with the gate
("DC-equivalent only": it also offsets the gate-referenced parasitic capacitances, which a real
fixed-charge shift does not). Both are driven by the SIGNED threshold shift ``dvth_V``
(ADR 0005: ``Vth_p < 0``; ``Vth_new = Vth_old + dvth_V`` for either polarity). The numerical
mapping from ``dvth_V`` to the parameter is :func:`delvtrand_for` / :func:`series_for`; its
sign was fixed by the verification in ``docs/software/ASAP7_TRIM_INJECTION.md``.
"""

from __future__ import annotations

import math
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np

from vtrim.circuit.ngspice import NgspiceRun, SimulatorRuntime, run_deck
from vtrim.core.interfaces import FloatArray, SimStatus

LABEL = "F1 predictive-PDK card, relative only"
OSDI_NAME = "bsimcmg.osdi"
VDD_V = 0.7  # ASAP7 paper (Clark 2016) Fig. 9/10 captions; not stated inside the cards
TEMP_C = 25.0  # the cards set tnom = 25
VDS_LIN_V = 0.05
HFIN_M, TFIN_M, LG_M = 32e-9, 6.5e-9, 21e-9  # card values, identical in the eight TT models
ICRIT_NA_PER_SQ = 100.0  # default Vt criterion of docs/software/ASAP7_BSIMCMG.md (k = 100)
FLAVOURS = ("slvt", "lvt", "rvt", "sram")
CORNERS = ("TT", "FF", "SS")
TIMEOUT_S = 180.0
# Numerical sanity bounds (A-067): a solution outside these is a solver artefact, reported as a
# status, never as a number. A 7 nm fin carries tens of microamps, so 1 mA per fin is a loose cap;
# a CMOS inverter output sits between the rails up to a capacitive overshoot (DC: within 10 mV).
I_SANE_PER_FIN_A = 1e-3
V_RAIL_TOL_V = 0.01

Mode = Literal["delvtrand", "series_gate"]
MODES: tuple[Mode, ...] = ("delvtrand", "series_gate")

_MODEL = re.compile(
    r"^\.model\s+(\w+)\s+(nmos|pmos)\s+level\s*=\s*72\b", re.IGNORECASE | re.MULTILINE
)
_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Assets:
    osdi: Path
    cards_dir: Path


def find_assets(
    corner: str = "TT", *, osdi: Path | None = None, cards_dir: Path | None = None
) -> Assets | None:
    """Locate the OSDI binary and the corner card; None when either is missing.

    Defaults are the git-ignored build directory of ``tcad/compact``. Callers that honour
    ``VTRIM_BSIMCMG_OSDI`` / ``VTRIM_ASAP7_CARDS`` (the experiment layer) pass them explicitly:
    the circuit layer reads no environment (ADR 0004).
    """
    osdi = osdi or _ROOT / "tcad" / "compact" / "build" / OSDI_NAME
    cards = cards_dir or _ROOT / "tcad" / "compact" / "build" / "asap7"
    if (
        corner not in CORNERS
        or not osdi.is_file()
        or not (cards / f"7nm_{corner}_160803.pm").is_file()
    ):
        return None
    return Assets(osdi, cards)


def to_osdi_card(text: str) -> str:
    """Rewrite only the ``.model ... level = 72`` headers (binds the models to the OSDI device)."""
    out, n = _MODEL.subn(
        lambda m: (
            f".model {m.group(1)} bsimcmg_va type={1 if m.group(2).lower() == 'nmos' else -1}"
        ),
        text,
    )
    if n == 0:
        raise ValueError("no '.model NAME nmos|pmos level = 72' lines found")
    return out


def stage(run_dir: Path, assets: Assets, corner: str = "TT") -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(assets.osdi, run_dir / OSDI_NAME)
    card = (assets.cards_dir / f"7nm_{corner}_160803.pm").read_text(encoding="utf-8")
    (run_dir / "card.pm").write_text(to_osdi_card(card), encoding="utf-8")


# --- sign mapping -------------------------------------------------------------------------
# Established numerically (tcad/compact/verify_delvtrand.py, ASAP7_TRIM_INJECTION.md): slope of the
# extracted signed dVth vs DELVTRAND is -1.000 for n and +1.000 for p. A positive DELVTRAND lowers
# |Vth| in the device's own polarity frame, so DELVTRAND = -polarity * dvth_V. A series gate source
# Vs (gate seen by the device = Vg + Vs) gives Vth_signed_new = Vth_old - Vs for BOTH polarities.
def delvtrand_for(dvth_V: float, polarity: int) -> float:
    return -polarity * dvth_V


def series_for(dvth_V: float, polarity: int) -> float:
    del polarity
    return -dvth_V


@dataclass(frozen=True)
class Device:
    """One transistor: SIGNED trim shift ``dvth_V`` (ADR 0005), flavour and fin count."""

    polarity: int  # +1 n, -1 p
    dvth_V: float = 0.0
    flavour: str = "rvt"
    nfin: int = 2
    # Verification only: write this raw DELVTRAND / series-source value instead of mapping dvth_V.
    raw_V: float | None = None


def device_lines(name: str, d: str, g: str, s: str, dev: Device, mode: Mode) -> list[str]:
    """Netlist lines for one device. ``series_gate`` inserts a source between ``g`` and the gate."""
    model = f"{'n' if dev.polarity > 0 else 'p'}mos_{dev.flavour}"
    if not math.isfinite(dev.dvth_V):
        raise ValueError(f"non-finite dvth_V for {name}")
    gate, extra = g, ""
    lines: list[str] = []
    if mode == "delvtrand":
        raw = dev.raw_V if dev.raw_V is not None else delvtrand_for(dev.dvth_V, dev.polarity)
        if raw != 0.0:
            extra = f" DELVTRAND={raw:.9g}"
    else:
        raw = dev.raw_V if dev.raw_V is not None else series_for(dev.dvth_V, dev.polarity)
        if raw != 0.0:
            gate = f"{name}_gi"
            lines.append(f"V{name}_off {gate} {g} {raw:.9g}")
    bulk = s  # source tied bulk; the fifth node is the thermal node, tied to ground by 1 kohm
    lines.append(f"N{name} {d} {gate} {s} {bulk} t_{name} {model} NFIN={dev.nfin}{extra}")
    lines.append(f"Rt_{name} t_{name} 0 1k")
    return lines


HEADER = f"* {LABEL}\n.include card.pm\n.options temp={TEMP_C:g} tnom={TEMP_C:g}\n"
CTRL = f".control\npre_osdi {OSDI_NAME}\nset filetype=ascii\n"


def weff_m(nfin: int) -> float:
    return nfin * (2 * HFIN_M + TFIN_M)


def icrit_A(nfin: int, na_per_sq: float = ICRIT_NA_PER_SQ) -> float:
    return na_per_sq * 1e-9 * weff_m(nfin) / LG_M


def vth_const_current(vg: FloatArray, idr: FloatArray, icrit: float) -> float | None:
    """|Vg| where |Id| first reaches ``icrit`` (log-linear); None if never reached."""
    above = np.nonzero(idr >= icrit)[0]
    if above.size == 0 or above[0] == 0 or not np.all(idr[above[0] - 1 : above[0] + 1] > 0):
        return None
    k = int(above[0])
    la, lb, lc = np.log10(idr[k - 1]), np.log10(idr[k]), math.log10(icrit)
    return float(vg[k - 1] + (vg[k] - vg[k - 1]) * (lc - la) / (lb - la))


_UNRECOGNIZED = re.compile(r"unrecognized parameter \((\w+)\)", re.IGNORECASE)


def unrecognized_params(res: NgspiceRun) -> tuple[str, ...]:
    text = "\n".join(res.logs.get(k, "") for k in ("stdout", "stderr", "log"))
    return tuple(sorted({m.group(1).lower() for m in _UNRECOGNIZED.finditer(text)}))


@dataclass(frozen=True)
class IdVg:
    status: SimStatus
    vg_V: FloatArray | None  # |Vg|
    id_A: FloatArray | None  # |Id|
    reason: str = ""
    unrecognized: tuple[str, ...] = ()  # ngspice "unrecognized parameter (X)" names, lower case


def id_vg(
    runtime: SimulatorRuntime,
    assets: Assets,
    work: Path,
    dev: Device,
    mode: Mode,
    *,
    vds_V: float,
    corner: str = "TT",
    stop_V: float = VDD_V,
    step_V: float = 0.005,
) -> IdVg:
    """|Id| vs |Vg| of one device at fixed |Vds|; failure gives a status and no data."""
    pol = dev.polarity
    deck = (
        HEADER
        + f"Vd d 0 {pol * vds_V:.6g}\nVg g 0 0\n"
        + "\n".join(device_lines("1", "d", "g", "0", dev, mode))
        + f"\n{CTRL}dc Vg 0 {pol * stop_V:.6g} {pol * step_V:.6g}\n"
        + "write out.raw i(Vd)\nquit\n.endc\n.end\n"
    )
    run_dir = Path(tempfile.mkdtemp(prefix="idvg_", dir=work))
    stage(run_dir, assets, corner)
    res: NgspiceRun = run_deck(deck, run_dir, runtime)
    warn = unrecognized_params(res)
    if res.status is not SimStatus.OK or res.axis is None or "i(vd)" not in res.vectors:
        return IdVg(res.status, None, None, res.logs.get("error", ""), warn)
    v, i = np.abs(res.axis), np.abs(res.vectors["i(vd)"])
    if not (np.isfinite(v).all() and np.isfinite(i).all()):
        return IdVg(SimStatus.FAILED, None, None, "non-finite values")
    return IdVg(SimStatus.OK, v, i, unrecognized=warn)


def signed_vth(c: IdVg, dev: Device, na_per_sq: float = ICRIT_NA_PER_SQ) -> float | None:
    """Signed constant-current Vth (p negative) of a curve; None if not bracketed."""
    if c.vg_V is None or c.id_A is None:
        return None
    v = vth_const_current(c.vg_V, c.id_A, icrit_A(dev.nfin, na_per_sq))
    return None if v is None else dev.polarity * v


# --- inverter reference circuit -----------------------------------------------------------
@dataclass(frozen=True)
class InverterResult:
    status: SimStatus
    reason: str = ""
    vm_V: float | None = None  # switching point: Vin where Vout = VDD/2
    tphl_s: float | None = None
    tplh_s: float | None = None
    energy_J: float | None = None  # supply energy over one full input period (rise + fall)
    leakage_A: float | None = None  # mean |I_VDD| of the two static states (Vin = 0, Vin = VDD)
    vout_low_V: float | None = None
    vout_high_V: float | None = None


def _inverter_deck_body(n: Device, p: Device, mode: Mode) -> str:
    return "\n".join(
        device_lines("p", "out", "in", "vdd", p, mode)
        + device_lines("n", "out", "in", "0", n, mode)
    )


def _nodeset(vdd_V: float) -> str:
    """Start hint ``v(out) = VDD`` for the Vin = 0 operating point (the physical state: PMOS on).

    A ``.nodeset`` only seeds Newton; it does not constrain the converged solution. Without it,
    ngspice's DC operating point could land on a non-physical root of the BSIM-CMG equations
    (isolated DELVTRAND values, see ASAP7_TRIM_INJECTION.md, A-067).
    """
    return f"\n.nodeset v(out)={vdd_V:.6g}"


def _nonphysical(vout: FloatArray, idd: FloatArray, vdd_V: float, nfin: int) -> str:
    """Reason string if a DC solution is outside the sanity bounds, else ``""`` (A-067)."""
    if vout.max() > vdd_V + V_RAIL_TOL_V or vout.min() < -V_RAIL_TOL_V:
        return f"non-physical solution: Vout in [{vout.min():.4g}, {vout.max():.4g}] V"
    if np.abs(idd).max() > I_SANE_PER_FIN_A * nfin:
        return f"non-physical solution: |I(Vdd)| = {np.abs(idd).max():.3g} A"
    return ""


def _cross(t: FloatArray, y: FloatArray, level: float, rising: bool, after: float) -> float | None:
    for k in range(len(t) - 1):
        if t[k] < after:
            continue
        a, b = y[k] - level, y[k + 1] - level
        if (a < 0 <= b) if rising else (a > 0 >= b):
            return float(t[k] + (t[k + 1] - t[k]) * (-a) / (b - a))
    return None


def _run(
    deck: str, work: Path, runtime: SimulatorRuntime, assets: Assets, corner: str, tag: str
) -> NgspiceRun:
    run_dir = Path(tempfile.mkdtemp(prefix=f"{tag}_", dir=work))
    stage(run_dir, assets, corner)
    return run_deck(deck, run_dir, runtime)


def inverter_dc(
    runtime: SimulatorRuntime,
    assets: Assets,
    work: Path,
    n: Device,
    p: Device,
    mode: Mode,
    *,
    vdd_V: float = VDD_V,
    corner: str = "TT",
    step_V: float = 0.005,
) -> InverterResult:
    """VTC (switching point, rails) and the two static supply currents."""
    deck = (
        HEADER
        + f"Vdd vdd 0 {vdd_V:.6g}\nVin in 0 0\n"
        + _inverter_deck_body(n, p, mode)
        + _nodeset(vdd_V)
        + f"\n{CTRL}dc Vin 0 {vdd_V:.6g} {step_V:.6g}\n"
        + "write out.raw v(out) i(Vdd)\nquit\n.endc\n.end\n"
    )
    res = _run(deck, work, runtime, assets, corner, "invdc")
    if res.status is not SimStatus.OK or res.axis is None or "v(out)" not in res.vectors:
        return InverterResult(res.status, res.logs.get("error", ""))
    vin, vout, idd = res.axis, res.vectors["v(out)"], res.vectors.get("i(vdd)")
    if idd is None or not (np.isfinite(vout).all() and np.isfinite(idd).all()):
        return InverterResult(SimStatus.FAILED, "missing or non-finite vectors")
    why = _nonphysical(vout, idd, vdd_V, n.nfin + p.nfin)
    if why:
        return InverterResult(SimStatus.AMBIGUOUS, why)
    if not np.all(np.diff(vout) <= 1e-6):
        return InverterResult(SimStatus.AMBIGUOUS, "VTC not monotone", vout_low_V=float(vout[-1]))
    vm = _cross(vin, vout, vdd_V / 2, False, 0.0)
    if vm is None:
        return InverterResult(SimStatus.NO_BRACKET, "VTC never crosses VDD/2")
    return InverterResult(
        SimStatus.OK,
        vm_V=vm,
        leakage_A=float((abs(idd[0]) + abs(idd[-1])) / 2),
        vout_high_V=float(vout[0]),
        vout_low_V=float(vout[-1]),
    )


def inverter_tran(
    runtime: SimulatorRuntime,
    assets: Assets,
    work: Path,
    n: Device,
    p: Device,
    mode: Mode,
    *,
    load_F: float,
    vdd_V: float = VDD_V,
    corner: str = "TT",
    edge_s: float = 10e-12,
) -> InverterResult:
    """Delays (50% to 50%) and supply energy over one full period at a fixed load."""
    if not (math.isfinite(load_F) and load_F > 0):
        raise ValueError("load_F must be a positive finite number")
    per, t0 = 400e-12, 50e-12
    pulse = f"PULSE(0 {vdd_V:.6g} {t0:g} {edge_s:g} {edge_s:g} 150p {per:g})"
    deck = (
        HEADER
        + f"Vdd vdd 0 {vdd_V:.6g}\nVin in 0 {pulse}\n"
        + _inverter_deck_body(n, p, mode)
        + _nodeset(vdd_V)
        + f"\nCl out 0 {load_F:g}\n{CTRL}tran 0.5p {t0 + 2 * per:g}\n"
        + "write out.raw v(in) v(out) i(Vdd)\nquit\n.endc\n.end\n"
    )
    res = _run(deck, work, runtime, assets, corner, "invtr")
    if res.status is not SimStatus.OK or res.axis is None:
        return InverterResult(res.status, res.logs.get("error", ""))
    t = res.axis
    vi, vo, idd = (res.vectors.get(k) for k in ("v(in)", "v(out)", "i(vdd)"))
    if vi is None or vo is None or idd is None or not np.isfinite(vo).all():
        return InverterResult(SimStatus.FAILED, "missing or non-finite vectors")
    if np.abs(idd).max() > I_SANE_PER_FIN_A * (n.nfin + p.nfin):
        return InverterResult(
            SimStatus.AMBIGUOUS, f"non-physical solution: |I(Vdd)| = {np.abs(idd).max():.3g} A"
        )
    half = vdd_V / 2
    t_ir = _cross(t, vi, half, True, 0.0)
    t_if = _cross(t, vi, half, False, 0.0)
    t_of = None if t_ir is None else _cross(t, vo, half, False, t_ir)
    t_or = None if t_if is None else _cross(t, vo, half, True, t_if)
    if t_ir is None or t_if is None or t_of is None or t_or is None:
        return InverterResult(SimStatus.NO_BRACKET, "output did not cross VDD/2 on both edges")
    w = (t >= t0) & (t <= t0 + per)  # one full period, from a static state to the same state
    energy = float(np.trapezoid(vdd_V * -idd[w], t[w]))  # i(Vdd) is the current INTO the + node
    return InverterResult(SimStatus.OK, tphl_s=t_of - t_ir, tplh_s=t_or - t_if, energy_J=energy)
