"""Two-layer logic gate stack (SiO2 interlayer + HfO2) read from configs (F1 fixture inputs).

The device configs give the logic dielectric as an EOT (``<id>.logic_dielectric_eot``) and a
derived physical thickness (``<id>.logic_dielectric_physical_thickness``) that is the sum of an
*assumed* SiO2 interlayer (IL) and the HfO2 thickness computed from the EOT. This module rebuilds
that two-layer stack from the files, so the geometry keeps the same physical thickness and the
same EOT as the config:

    t_il   : SiO2 interlayer thickness, parsed from the ``applicability`` text of the physical
             thickness parameter ("assumed 0.35 nm SiO2 ...") -- the only place the config
             records it (classification assumed; ASSUMPTIONS A-064);
    t_hf   = t_phys - t_il;
    EOT    = t_il * (3.9 / eps_sio2) + t_hf * (3.9 / eps_hfo2),  reference eps 3.9 (SiO2).

``gate_stack`` raises if the recomputed EOT differs from the config EOT by more than
``EOT_RTOL`` (a changed eps, EOT or IL that breaks the config's own derivation is never hidden).
Units SI (m); permittivities relative. Fidelity: F1 electrostatic geometry input, no transport.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
SIO2_REFERENCE_EPS = 3.9  # definition of the equivalent oxide thickness
EOT_RTOL = 1e-6
_IL_RE = re.compile(r"assumed\s+([0-9.]+)\s*nm\s+SiO2", re.IGNORECASE)


@dataclass(frozen=True)
class GateStack:
    """IL + HfO2 gate dielectric (metres, relative permittivities)."""

    il_thickness_m: float
    il_eps_r: float
    hfo2_thickness_m: float
    hfo2_eps_r: float
    config_eot_m: float
    source: str

    @property
    def physical_thickness_m(self) -> float:
        return self.il_thickness_m + self.hfo2_thickness_m

    @property
    def eot_m(self) -> float:
        return (
            self.il_thickness_m * SIO2_REFERENCE_EPS / self.il_eps_r
            + self.hfo2_thickness_m * SIO2_REFERENCE_EPS / self.hfo2_eps_r
        )


def _params(path: Path) -> dict[str, dict[str, Any]]:
    raw = yaml.safe_load(path.read_text("utf-8"))
    return {p["parameter_id"]: p for p in raw["parameters"]}


def material_eps(material: str, repo: Path = REPO_ROOT) -> float:
    """Relative permittivity of ``configs/materials/<material>.yaml``."""
    p = _params(repo / "configs" / "materials" / f"{material}.yaml")
    return float(p[f"{material}.relative_permittivity"]["value"])


def gate_stack(
    device_id: str = "V1", repo: Path = REPO_ROOT, *, eps_overrides: dict[str, float] | None = None
) -> GateStack:
    """Build the stack for ``device_id`` from configs; ``eps_overrides`` (keys ``hfo2``/``sio2``)
    replace the material permittivities after the config EOT check (sensitivity sweeps)."""
    par = _params(repo / "configs" / "devices" / f"{device_id}.yaml")
    pre = device_id.lower() + "."
    phys = par[pre + "logic_dielectric_physical_thickness"]
    eot = float(par[pre + "logic_dielectric_eot"]["value"])
    match = _IL_RE.search(str(phys.get("applicability", "")))
    if match is None:
        raise ValueError(f"{device_id}: no 'assumed <x> nm SiO2' interlayer in the config text")
    t_il = float(match.group(1)) * 1e-9
    t_phys = float(phys["value"])
    stack = GateStack(
        t_il,
        material_eps("sio2", repo),
        t_phys - t_il,
        material_eps("hfo2", repo),
        eot,
        f"configs/devices/{device_id}.yaml ({pre}logic_dielectric_*), configs/materials/"
        "{sio2,hfo2}.yaml; IL thickness assumed (A-064)",
    )
    if stack.hfo2_thickness_m <= 0:
        raise ValueError(f"{device_id}: interlayer {t_il} m >= physical thickness {t_phys} m")
    if abs(stack.eot_m - eot) > EOT_RTOL * eot:
        raise ValueError(
            f"{device_id}: stack EOT {stack.eot_m:.6e} m differs from config EOT {eot:.6e} m"
        )
    if eps_overrides:
        stack = GateStack(
            stack.il_thickness_m,
            eps_overrides.get("sio2", stack.il_eps_r),
            stack.hfo2_thickness_m,
            eps_overrides.get("hfo2", stack.hfo2_eps_r),
            eot,
            stack.source + "; permittivity override",
        )
    return stack
