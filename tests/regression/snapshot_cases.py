"""Deterministic reference-snapshot cases (ADR 0003 §3 item 1, ADR 0004 §6).

Every input is copied from the fixtures of the existing tests (test_coupling.py,
test_polarization.py, test_ferroelectric.py, test_ngspice_circuit.py). All values are synthetic
(is_fixture: true, classification: assumed): these are fixtures, not results.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.sparse.linalg import LinearOperator, onenormest  # type: ignore[import-untyped]

import vtrim.core.interfaces as _interfaces
from vtrim.circuit import ngspice
from vtrim.circuit.inverter import run_inverter
from vtrim.circuit.netlist import MosSpec, build_dc_sweep_deck, build_inverter_deck
from vtrim.core.interfaces import (
    CircuitConfig,
    FloatArray,
    ModelLevel,
    PolarizationState,
    Pulse,
    Stimulus,
)
from vtrim.core.provenance import Classification
from vtrim.device.geometry import CrossSectionDimensions, Tier, TrimWall
from vtrim.device.mesh import RectilinearMesh, build_cfet_mesh
from vtrim.electrostatics.coupling import extract_coupling
from vtrim.electrostatics.poisson import (
    DirichletGrid,
    factor_dirichlet_grid,
    region_polarization,
    solve_parallel_plates,
)
from vtrim.execution.environment import parse_ngspice_version
from vtrim.experiments.fe_state_io import save_fe_state
from vtrim.ferroelectric.base import NLSKinetics
from vtrim.ferroelectric.preisach import PreisachRelayBackend, RelayMode
from vtrim.ferroelectric.pulses import apply_sequence
from vtrim.ferroelectric.state import PopulationSpec, sample_population

SCHEMA = "vtrim.reference_snapshots/1"
EXACT, SOLVER_FLOAT, NGSPICE = "exact", "solver_float", "ngspice"
# fe_state JSON: structure/ints/strings exact, floats solver_float, hashes reference-env only.
FE_STATE = "fe_state"
THREAD_ENV = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "OPENBLAS_CORETYPE")
TIE_MARGIN_MIN = 1e-9  # ADR 0004 §6: relative margin that platform rounding cannot flip
FE_SEED = 1

# ---- fixtures copied from tests/physics/test_ferroelectric.py -------------------------------
EL = "trim_n"
T_K = 300.0
T_FIX = 10e-9
WIDTH_S = 1e-5
KIN = NLSKinetics(tau_inf_s=1e-7, Ea_V_per_m=2e8, m=4.0, n=2.0, T_ref_K=300.0)
SPEC = PopulationSpec(
    n_domains=200,
    Ps_C_per_m2=0.2,
    Ps_sigma_C_per_m2=0.01,
    eta_lognormal_sigma=0.1,
    E_bias_V_per_m=0.0,
    E_bias_sigma_V_per_m=0.0,
    Ec_V_per_m=1e8,
    Ec_sigma_V_per_m=1.5e7,
    kinetics=KIN,
    classification=Classification.ASSUMED,
    is_fixture=True,
)
GRID = 3e8 * np.arange(-60, 61) / 60.0  # V/m
# Fixed pulse sequence: 0 -> +3e8 -> -3e8 -> 0 (major loop from the all-down state).
FE_FIELDS = np.concatenate([GRID[60:], GRID[::-1][1:], GRID[1:61]])

# ---- fixtures copied from tests/physics/test_polarization.py and test_coupling.py -----------
NM = 1e-9
EPS_BY_MATERIAL = {"si": 7e-11, "hfo2": 5e-11, "sio2": 2e-11, "hzo": 3e-11}
FILM_M = 2e-9
P_C_PER_M2 = 0.2
ZERO_V = {"logic_gate": 0.0, "trim_n": 0.0, "trim_p": 0.0}
T1_M, T2_M = 2e-9, 3e-9
EPS1, EPS2 = 3e-10, 5e-11
X_EDGES = np.array([0.0, 1.0, 2.5, 4.0]) * 1e-9
Y_EDGES = np.array([0.0, 0.5, 1.2, 2.0, 2.4, 3.5, 5.0]) * 1e-9
IN_FILM = 0.5 * (Y_EDGES[1:] + Y_EDGES[:-1]) < T1_M

# ---- fixtures copied from tests/unit/test_ngspice_circuit.py --------------------------------
CFG = CircuitConfig("inverter", 1.0, None, 1e-15, 300.15, {"MN1": "n", "MP1": "p"})
STIM = Stimulus(None, 1e-9, None)


def _n(**kw: float) -> MosSpec:
    return MosSpec("N1", "n", "d", "g", "s", "b", 1e-6, 1e-7, 0.4, **kw)


def _p(**kw: float) -> MosSpec:
    return MosSpec("P1", "p", "d", "g", "s", "b", 2e-6, 1e-7, -0.4, **kw)


@dataclass(frozen=True)
class Artifact:
    name: str  # relative POSIX path inside the snapshot directory
    tier: str
    fidelity: str
    content: str  # LF-only text
    kappa_hat: float | None = None  # 1-norm condition estimate of the solver system, if any


def _plain(v: Any) -> Any:
    """JSON-ready value, recursively: ndarray -> list, numpy scalar -> Python scalar."""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, np.ndarray):
        return _plain(v.tolist())
    if isinstance(v, np.generic):
        return v.item()
    return v


def _json(obj: Any) -> str:
    return json.dumps(_plain(obj), indent=1, sort_keys=True, allow_nan=False) + "\n"


def _lf(text: str) -> str:
    return text.replace("\r\n", "\n")


def _ref(label: str, **extra: Any) -> dict[str, Any]:
    return {"is_fixture": True, "classification": "assumed", "case": label, **extra}


# ---------------------------------------------------------------------------------- exact decks
def deck_cases() -> list[Artifact]:
    dc = build_dc_sweep_deck(_n(), vds_V=0.05, vg_start_V=0, vg_stop_V=1, vg_step_V=0.01)
    dc_shift = build_dc_sweep_deck(
        _n(dvth_mismatch_V=0.01, dvth_trim_V=-0.03),
        vds_V=0.5, vg_start_V=0, vg_stop_V=1, vg_step_V=0.5,
    )  # fmt: skip
    kw: dict[str, Any] = {"vdd_V": 1.0, "load_F": 1e-15}
    vtc = build_inverter_deck(_n(), _p(), mode="vtc", **kw)
    tran = build_inverter_deck(_n(), _p(), mode="tran", clock_period_s=1e-9, **kw)
    vtc_trim = build_inverter_deck(_n(dvth_trim_V=0.05), _p(dvth_trim_V=-0.05), mode="vtc", **kw)
    decks = {
        "dc_sweep_nmos": dc,
        "dc_sweep_nmos_shifted": dc_shift,
        "inverter_vtc": vtc,
        "inverter_tran": tran,
        "inverter_vtc_trimmed": vtc_trim,
    }
    return [Artifact(f"decks/{k}.cir", EXACT, "F0_surrogate", _lf(v)) for k, v in decks.items()]


# ------------------------------------------------------------------------------------ FE cases
def _fe_backend(mode: RelayMode) -> PreisachRelayBackend:
    return PreisachRelayBackend(sample_population(EL, FE_SEED, SPEC), mode)


def _tie_margins(be: PreisachRelayBackend, fields: FloatArray) -> list[float]:
    """Per pulse: min over domains of min(|E_eff - h|, |E_eff + h|) / h (relay tie-zone check)."""
    pop = be.population
    h = be.thresholds_V_per_m(WIDTH_S, T_K)
    out = []
    for e in fields:
        e_eff = pop.eta * e + pop.E_bias_V_per_m
        out.append(float(np.min(np.minimum(np.abs(e_eff - h), np.abs(e_eff + h)) / h)))
    return out


class TieZoneError(RuntimeError):
    """A domain sits within TIE_MARGIN_MIN of a relay threshold: platform rounding could flip it."""


def fe_cases(workdir: Path, strict_tie: bool = True) -> list[Artifact]:
    arts: list[Artifact] = []
    peak = len(GRID[60:]) - 1  # index of +3e8
    trough = peak + len(GRID) - 1  # index of -3e8
    for mode in RelayMode:
        be = _fe_backend(mode)
        margins = _tie_margins(be, FE_FIELDS)
        if strict_tie and min(margins) <= TIE_MARGIN_MIN:
            raise TieZoneError(
                f"{mode}: min relative margin {min(margins):.3e} <= {TIE_MARGIN_MIN:g}; "
                "move the fixture field away from the thresholds"
            )
        pulses = [Pulse(EL, float(e) * T_FIX, WIDTH_S) for e in FE_FIELDS]
        trace: list[PolarizationState] = apply_sequence(
            be, be.initial_state(-1), pulses, list(FE_FIELDS), T_K
        )
        arts.append(
            Artifact(
                f"fe/{mode}_p_trace.json",
                SOLVER_FLOAT,
                "F0_surrogate",
                _json(
                    _ref(
                        f"fe_{mode}",
                        seed=FE_SEED,
                        width_s=WIDTH_S,
                        temperature_K=T_K,
                        fields_V_per_m=FE_FIELDS.tolist(),
                        P_C_per_m2=[s.P_C_per_m2 for s in trace],
                    )
                ),
            )  # fmt: skip
        )
        arts.append(
            Artifact(
                f"fe/{mode}_tie_margin.json",
                SOLVER_FLOAT,
                "F0_surrogate",
                _json(
                    _ref(
                        f"fe_{mode}_tie",
                        min_relative_margin_required=TIE_MARGIN_MIN,
                        min_relative_margin_per_pulse=margins,
                    )
                ),
            )  # fmt: skip
        )
        picks = (("after_peak_pos", peak), ("after_peak_neg", trough), ("final", -1))
        states = {k: trace[i].domain_state.astype(int).tolist() for k, i in picks}
        arts.append(
            Artifact(
                f"fe/{mode}_domain_state.json",
                EXACT,
                "F0_surrogate",
                _json(
                    _ref(
                        f"fe_{mode}_states",
                        seed=FE_SEED,
                        domain_state=states,
                        pulse_count=trace[-1].pulse_count,
                    )
                ),
            )  # fmt: skip
        )
        path = workdir / f"fe_state_{mode}.json"
        save_fe_state(path, be, trace[-1])
        arts.append(
            Artifact(
                f"fe/{mode}_fe_state.json",
                FE_STATE,
                "F0_surrogate",
                _lf(path.read_bytes().decode("utf-8")),
            )
        )
    return arts


# ------------------------------------------------------------------------ electrostatics cases
def _stack(P_y: float) -> Any:
    eps = np.where(IN_FILM, EPS1, EPS2)[:, None] * np.ones((6, 3))
    P = np.zeros((6, 3, 2))
    P[IN_FILM, :, 1] = P_y
    return solve_parallel_plates(
        X_EDGES, Y_EDGES, eps, bottom_V=0.0, top_V=0.0, polarization_C_per_m2=P
    )


def _v1_mesh(subdivisions: int, upper_tier: Tier = "n") -> tuple[RectilinearMesh, FloatArray, Any]:
    dims = CrossSectionDimensions(8 * NM, 2 * NM, NM, NM, 3 * NM, 2 * NM)
    mesh = build_cfet_mesh(
        "V1", dims, upper_tier=upper_tier, wall=TrimWall(NM, FILM_M), subdivisions=subdivisions
    )
    ids = mesh.geometry.region_ids.reshape(mesh.y_edges_m.size - 1, mesh.x_edges_m.size - 1)
    eps = np.vectorize(lambda r: EPS_BY_MATERIAL.get(mesh.geometry.materials[int(r)], 1e-11))(ids)
    return mesh, eps, ids


def kappa_hat(grid: DirichletGrid) -> float | None:
    """1-norm condition estimate of the interior operator, from the grid's existing LU (read-only).

    Returns None when every node is fixed. onenormest draws random columns, so the global
    numpy RNG is seeded and restored to keep the value deterministic. Rounded to 4 digits.
    """
    if grid.factor is None:
        return None
    a = grid.coupling[:, grid.interior].tocsc()
    n = a.shape[0]
    inv = LinearOperator(
        (n, n),
        matvec=lambda v: grid.factor.solve(np.asarray(v, dtype=float).ravel()),
        rmatvec=lambda v: grid.factor.solve(np.asarray(v, dtype=float).ravel(), trans="T"),
        dtype=float,
    )
    state = np.random.get_state()  # noqa: NPY002 - onenormest uses the legacy global RNG
    try:
        np.random.seed(0)  # noqa: NPY002
        k = float(onenormest(a)) * float(onenormest(inv))
    finally:
        np.random.set_state(state)  # noqa: NPY002
    return float(f"{k:.4g}")


def _stack_kappa() -> float | None:
    eps = np.where(IN_FILM, EPS1, EPS2)[:, None] * np.ones((6, 3))
    nx = X_EDGES.size
    top = (Y_EDGES.size - 1) * nx
    terminals = {
        "bottom": np.arange(nx, dtype=np.int64),
        "top": np.arange(top, top + nx, dtype=np.int64),
    }
    return kappa_hat(factor_dirichlet_grid(X_EDGES, Y_EDGES, eps, terminals))


def electrostatics_cases() -> list[Artifact]:
    arts: list[Artifact] = []
    for sign, label in ((1, "plus"), (-1, "minus")):
        r = _stack(sign * P_C_PER_M2)
        arts.append(
            Artifact(
                f"electrostatics/mfim_stack_P_{label}.json",
                SOLVER_FLOAT,
                "F1_electrostatic",
                _json(
                    _ref(
                        f"mfim_stack_P_{label}",
                        P_C_per_m2=sign * P_C_PER_M2,
                        phi_V=r.phi_V.tolist(),
                        bottom_charge_C_per_m=r.bottom_charge_C_per_m,
                        top_charge_C_per_m=r.top_charge_C_per_m,
                    )
                ),
                _stack_kappa(),
            )  # fmt: skip
        )
    for sub in (1, 2):
        mesh, eps, ids = _v1_mesh(sub)
        grid: DirichletGrid = factor_dirichlet_grid(
            mesh.x_edges_m, mesh.y_edges_m, eps, mesh.geometry.terminals
        )
        kappa = kappa_hat(grid)
        for region in ("hzo_n", "hzo_p"):
            regions = {r: (-P_C_PER_M2, 0.0) for r, n in mesh.region_names.items() if n == region}
            sol = grid.solve(ZERO_V, polarization_C_per_m2=region_polarization(ids, regions))
            arts.append(
                Artifact(
                    f"electrostatics/v1_sub{sub}_{region}.json",
                    SOLVER_FLOAT,
                    "F1_electrostatic",
                    _json(
                        _ref(
                            f"v1_sub{sub}_{region}",
                            subdivisions=sub,
                            P_xy_C_per_m2=[-P_C_PER_M2, 0.0],
                            phi_V=sol.phi_V.tolist(),
                            terminal_charge_C_per_m=sol.terminal_charge_C_per_m,
                        )
                    ),
                    kappa,
                )  # fmt: skip
            )
        mesh2, eps2, _ = _v1_mesh(sub)
        c = extract_coupling(mesh2, eps2, subdivisions=sub, is_fixture=True)
        arts.append(
            Artifact(
                f"electrostatics/coupling_sub{sub}.json",
                SOLVER_FLOAT,
                "F1_electrostatic",
                _json(
                    _ref(
                        f"coupling_sub{sub}",
                        subdivisions=sub,
                        rows=list(c.rows),
                        columns=list(c.columns),
                        K_psi_V_m2_per_C=c.K_psi_V_m2_per_C.tolist(),
                        alpha_g=c.alpha_g.tolist(),
                        singular_values_V_m2_per_C=c.singular_values_V_m2_per_C.tolist(),
                        rank=c.rank,
                        condition_number=c.condition_number,
                    )
                ),
                kappa,  # proxy: the V1 grid of the same mesh (extract_coupling's grid is internal)
            )  # fmt: skip
        )
    return arts


# ------------------------------------------------------------------------------ ngspice cases
def ngspice_version() -> str | None:
    exe = shutil.which("ngspice")
    if exe is None:
        return None
    try:
        out = subprocess.run(
            [exe, "-v"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = _lf((out.stdout + out.stderr).decode("utf-8", "replace"))
    return parse_ngspice_version(text) or "unknown"


def ngspice_cases(
    workdir: Path, run: Callable[..., ngspice.NgspiceRun] = ngspice.run_deck
) -> list[Artifact]:
    """Real ngspice only. Callers must check availability first; nothing here is ever faked."""
    arts: list[Artifact] = []
    exe = shutil.which("ngspice")  # tests are not layered; production resolves via the config
    runtime = ngspice.SimulatorRuntime(Path(exe) if exe else None, 60.0)
    variants = {"base": (_n(), _p()), "n_trim_plus50mV": (_n(dvth_trim_V=0.05), _p())}
    for name, (mn, mp) in variants.items():
        recorded: dict[str, Any] = {}

        def runner(
            deck: str, run_dir: Path, _rec: dict[str, Any] = recorded, **kw: Any
        ) -> ngspice.NgspiceRun:
            res = run(deck, run_dir, **kw)
            _rec[run_dir.name] = {
                "status": str(res.status),
                "axis": res.axis_name,
                "vectors": {k: np.asarray(v).tolist() for k, v in sorted(res.vectors.items())},
            }
            return res

        m = run_inverter(
            CFG, mn, mp, STIM, workdir / name, runtime=runtime, runner=runner,
            is_fixture=True, fidelity=ModelLevel.F0,
        )  # fmt: skip
        metrics = {
            k: _plain(v)
            for k, v in dataclasses.asdict(m).items()
            if k not in ("logs", "status", "fidelity")
        }
        arts.append(
            Artifact(
                f"ngspice/inverter_{name}.json",
                NGSPICE,
                "F0_surrogate",
                _json(
                    _ref(
                        f"inverter_{name}",
                        status=str(m.status),
                        metrics=metrics,
                        runs=recorded,
                    )
                ),
            )  # fmt: skip
        )
    return arts


# --------------------------------------------------------------------------- environment, IO
def _blas() -> str | None:
    try:
        cfg = np.show_config(mode="dicts")
        b = cfg["Build Dependencies"]
        return ";".join(f"{k}={b[k].get('name')} {b[k].get('version')}" for k in ("blas", "lapack"))
    except Exception:  # noqa: BLE001 - optional metadata only
        return None


_ISA_FLAGS = ("sse4_2", "avx", "avx2", "fma", "avx512f", "avx512bw", "avx512vl")


def _cpu() -> dict[str, Any]:
    """CPU model and selected ISA flags (/proc/cpuinfo when present, else platform.processor())."""
    model, flags = platform.processor() or None, None
    try:
        text = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"cpu_model": model, "cpu_isa_flags": flags}
    for line in text.splitlines():
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if key == "model name":
            model = val
        elif key == "flags" and flags is None:
            have = set(val.split())
            flags = [f for f in _ISA_FLAGS if f in have]
    return {"cpu_model": model, "cpu_isa_flags": flags}


def _sha256_lf(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        return None


def _numpy_simd() -> list[str] | None:
    """Sorted names of the SIMD features numpy enabled; None if numpy does not expose them."""
    try:
        from numpy._core._multiarray_umath import __cpu_features__ as feats
    except ImportError:
        return None
    return sorted(k for k, v in feats.items() if v)


def environment(repo: Path | None = None) -> dict[str, Any]:
    import numpy
    import pydantic
    import scipy

    repo = repo or Path(__file__).resolve().parents[2]
    return {
        "platform": sys.platform,
        "machine": platform.machine(),
        "python": platform.python_version(),  # full patch version
        "python_implementation": platform.python_implementation(),
        "numpy": numpy.__version__,
        "scipy": scipy.__version__,
        "pydantic": pydantic.__version__,
        "blas_lapack": _blas(),
        "numpy_simd": _numpy_simd(),  # informational only, not compared (not in ENV_KEYS)
        "threads": {k: os.environ.get(k) for k in THREAD_ENV},
        **_cpu(),
        "ngspice": ngspice_version(),
        "uv_lock_sha256": _sha256_lf(repo / "uv.lock"),
        "contract_version": getattr(_interfaces, "CONTRACT_VERSION", None),
    }


def _git(repo: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
        )
    except OSError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def build_artifacts(workdir: Path, with_ngspice: bool, strict_tie: bool = True) -> list[Artifact]:
    arts = deck_cases() + fe_cases(workdir, strict_tie) + electrostatics_cases()
    arts.append(
        Artifact(
            "seeds.json",
            EXACT,
            "F0_surrogate",
            _json(_ref("seeds", fe_population_seed=FE_SEED, rng="numpy SeedSequence/default_rng")),
        )  # fmt: skip
    )
    if with_ngspice:
        arts += ngspice_cases(workdir)
    return sorted(arts, key=lambda a: a.name)


def write_snapshots(
    out: Path,
    command: str,
    repo: Path,
    *,
    ngspice_available: Callable[[], bool] = lambda: shutil.which("ngspice") is not None,
    strict_tie: bool = True,
) -> dict[str, Any]:
    """Write all artifacts plus manifest.json (the only file with git/environment metadata)."""
    commit = _git(repo, "rev-parse", "HEAD")
    dirty = None if commit is None else bool(_git(repo, "status", "--porcelain"))
    have = ngspice_available()
    with tempfile.TemporaryDirectory() as td:
        arts = build_artifacts(Path(td), have, strict_tie)
    out.mkdir(parents=True, exist_ok=True)
    files: dict[str, Any] = {}
    for a in arts:
        data = a.content.encode("utf-8")
        target = out / a.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        files[a.name] = {
            "tier": a.tier,
            "fidelity": a.fidelity,
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
            "kappa_hat": a.kappa_hat,
        }
    manifest = {
        "schema": SCHEMA,
        "is_fixture": True,
        "classification": "assumed",
        "note": "Synthetic test fixtures captured to detect behavior changes; not results.",
        "git": {"commit": commit, "dirty": dirty},
        "environment": environment(repo),
        "seeds": {"fe_population_seed": FE_SEED},
        "ngspice": {"status": "captured" if have else "unavailable"},
        "capture_command": command,
        "tie_margin_min": TIE_MARGIN_MIN,
        "files": files,
    }
    (out / "manifest.json").write_bytes(_json(manifest).encode("utf-8"))
    return manifest
