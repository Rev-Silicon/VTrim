"""Summarise the F1 K-map and the latest E07/E08 development runs of one profile (F1 fixture).

Usage: ``uv run python scripts/gate_stack_compare.py LABEL E07_RUN_ID E08_RUN_ID OUT.json``.
Reads the K-map from ``vtrim.experiments.e07.build_mapping`` (current code) and the aggregate
metrics from the manifests of the two given run ids. Missing
values are null. Development evidence only; F1-informed F0 fixture, unvalidated mapping.
"""

from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np

from vtrim.experiments import e07

UC_PER_CM2 = 1e-2  # C/m^2 per uC/cm^2


def _manifest(prefix: str, run_id: str) -> dict | None:  # type: ignore[type-arg]
    """Manifest of one explicit run id (never picked by profile name)."""
    path = Path("results") / run_id / "manifest.json"
    if not run_id.startswith(prefix + "-") or not path.exists():
        return None
    m = json.loads(path.read_text("utf-8"))
    return m if isinstance(m, dict) else None


def main(label: str, p7: str, p8: str, out: str) -> None:
    b = e07.build_mapping()
    m = b.mapping
    res: dict = {  # type: ignore[type-arg]
        "label": label,
        "mapping_status": m.mapping_status,
        "downstream_use_allowed": m.downstream_use_allowed,
        "gci_fine_max": b.gci_fine_max,
        "rows": list(m.rows),
        "columns": list(m.columns),
        "is_fixture": True,
        "fidelity": "F1-informed F0",
    }
    if m.K_psi_V_m2_per_C is not None and m.K_Vth_V_m2_per_C is not None:
        k = np.asarray(m.K_Vth_V_m2_per_C, float)[0]
        res["K_psi_V_m2_per_C"] = np.asarray(m.K_psi_V_m2_per_C).tolist()
        res["alpha_g"] = np.asarray(m.alpha_g).tolist()
        res["K_Vth_n_row_V_m2_per_C"] = k.tolist()
        # dVth per uC/cm^2 (signed, V): V1 and B2 act through trim_n; V2 through both
        # electrodes at one P (row sum); B1 has no trim electrode (null).
        res["dVth_per_uC_cm2_V"] = {
            "V1": float(k[0]) * UC_PER_CM2,
            "B2": float(k[0]) * UC_PER_CM2,
            "V2": float(k.sum()) * UC_PER_CM2,
            "B1": None,
        }
    for exp, prof in (("E07", p7), ("E08", p8)):
        man = _manifest(exp, prof)
        if man is None:
            res[exp] = None
            continue
        mt = man["metrics"]
        agg = {k: v for k, v in mt.items() if k.startswith("agg.")}
        if exp == "E07":
            conv = [v for k, v in mt.items() if k.endswith(".converged")]
            fin = [
                abs(v)
                for k, v in mt.items()
                if k.endswith(".final_offset_over_R") and v is not None
            ]
            pul = [v for k, v in mt.items() if k.endswith(".pulses") and v is not None]
            agg = {
                "n_samples": len(conv),
                "converged_fraction": float(np.mean(conv)) if conv else None,
                "mean_pulses": float(np.mean(pul)) if pul else None,
                "median_abs_final_offset_over_R": float(np.median(fin)) if fin else None,
            }
        res[exp] = {
            "run_id": man["run_id"],
            "status": man["status"],
            "git_commit": man["git_commit"],
            "agg": agg,
        }
    Path(out).write_text(json.dumps(res, indent=1), "utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("E07", "E08")}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:5])
