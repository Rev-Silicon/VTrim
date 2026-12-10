"""Collect the post-hoc wall diagnostics into one summary (no solves; reads the report JSONs).

Post-hoc exploratory diagnostic; does not change the pre-registered verdict. Writes
docs/software/wall3d_diag_summary.json: the ingredient ladder (D1a, D1, D2) and the D3 mesh study
with a Roache GCI (r = 1.5 on h_min; indicative, because h_max is fixed).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

SW = Path(__file__).resolve().parents[2] / "docs" / "software"
D3_H = ["0.9", "0.6", "0.4", "0.2667", "0.1778", "0.1185", "0.079"]
PROVENANCE = {
    "runner_commit_recorded": "421222b",
    "runner_commit_is_byte_identical_to_code_that_ran": False,
    "runner_difference": "later lazy import of `resource` inside a function; no behaviour change",
    "git_dirty": None,
    "git_dirty_status": "not_measurable_from_WSL",
    "run_timestamps_in_reports": False,
    "plan_before_run_basis": "inferred from commit order, not from report timestamps",
    "commit_order": {
        "plan_5a9ccae": "2026-12-08 01:54",
        "amendment_3977a79": "2026-12-09 17:30:29",
        "runner_421222b": "2026-12-09 17:31:59",
        "results": "2026-12-09 17:43:03",
    },
}  # fmt: skip


def _mv(x: float | None) -> float | None:
    return None if x is None else x * 1e3


def gci(v: list[float], r: float = 1.5) -> dict[str, object]:
    c, m, f = v
    e1, e2 = m - c, f - m
    if e1 * e2 <= 0 or abs(e2) >= abs(e1):
        return {"status": "nonconverged", "differences_mV": [_mv(e1), _mv(e2)]}
    p = math.log(abs(e1 / e2)) / math.log(r)
    rich = f + e2 / (r**p - 1.0)
    return {
        "status": "asymptotic", "order": p, "richardson_mV": _mv(rich),
        "gci_fine_mV": _mv(1.25 * abs(e2) / (r**p - 1.0)), "differences_mV": [_mv(e1), _mv(e2)],
    }  # fmt: skip


def main() -> int:
    d1 = json.loads((SW / "wall3d_diag_d1.json").read_text())
    d2 = json.loads((SW / "wall3d_diag_d2.json").read_text())
    lv = [-1.0, -0.5, 0.5, 1.0]

    def row(case: dict, obs: str) -> dict[str, float | None]:
        out = {}
        for entry in case["levels"]:
            if entry["level_uC_cm2"] in lv:
                out[str(entry["level_uC_cm2"])] = _mv(entry[obs]["dvth_V"])
        return out

    ref = {str(x): _mv(d1["e07_K_Vth_V_m2_per_C"] * x * 1e-2) for x in lv}
    c = d1["cases"]
    ladder = [
        ("0 dielectric Si, 0 V terminals, F1 section, h=1.0", c["step0_dielectric_F1xs_h1.0"], "area_mean"),  # noqa: E501
        ("0 same, h=0.5", c["step0_dielectric_F1xs_h0.5"], "area_mean"),
        ("1 + work-function offsets", c["step1_wf_F1xs_h1.0"], "area_mean"),
        ("2 + fixed body doping", c["step2_fixed_doping_F1xs_h1.0"], "area_mean"),
        ("3 + Boltzmann carriers (area-mean)", c["step3_4_boltzmann_F1xs_h1.0"], "area_mean"),
        ("4 observable -> exp-weighted psi_eff", c["step3_4_boltzmann_F1xs_h1.0"], "exp_weighted"),
        ("5 pilot section, extruded, area-mean", c["step5_boltzmann_pilotxs_h1.0"], "area_mean"),
        ("5 pilot section, extruded, exp-weighted", c["step5_boltzmann_pilotxs_h1.0"], "exp_weighted"),  # noqa: E501
        ("6 finite z + S/D (pilot geometry, h=1.0), area-mean", d2["case"], "area_mean"),
        ("6 finite z + S/D (pilot geometry, h=1.0), exp-weighted", d2["case"], "exp_weighted"),
    ]  # fmt: skip
    out: dict = {
        "label": "post-hoc exploratory diagnostic; does not change the pre-registered verdict",
        "fidelity": "F0 numerics, frozen-QF proxy, not transport", "is_fixture": True,
        "classification": "assumed", "e07_map_dvth_mV": ref,
        "provenance": PROVENANCE,
        "ladder_dvth_mV": [{"step": n, **row(cs, o)} for n, cs, o in ladder],
        "step0_vs_F1": {},
    }  # fmt: skip
    f16 = d1["f1_reference"]["levels"][-1]
    for h in ("1.0", "0.5"):
        k = c[f"step0_dielectric_F1xs_h{h}"]["linear_K_alpha"]
        out["step0_vs_F1"][h] = {
            "K_psi_3d": k["K_psi_V_m2_per_C"]["area_mean"], "K_psi_F1_level16": f16["K_psi_n_trim_n_V_m2_per_C"],  # noqa: E501
            "K_rel_diff": k["K_psi_V_m2_per_C"]["area_mean"] / f16["K_psi_n_trim_n_V_m2_per_C"] - 1,
            "alpha_3d": k["alpha_g"]["area_mean"], "alpha_F1_level16": f16["alpha_g_n"],
            "alpha_rel_diff": k["alpha_g"]["area_mean"] / f16["alpha_g_n"] - 1,
        }  # fmt: skip
    rows = []
    for h in D3_H:
        r = json.loads((SW / f"wall3d_diag_d3_h{h}.json").read_text())
        case = r["case"]
        e = case["levels"][0]
        rows.append({
            "hmin_nm": float(h), "nodes": case["nodes"], "peak_rss_GB": case["peak_rss_GB_so_far"],
            "area_mean_mV": _mv(e["area_mean"]["dvth_V"]),
            "exp_weighted_mV": _mv(e["exp_weighted"]["dvth_V"]),
        })  # fmt: skip
    out["d3_levels_dP_plus1"] = rows
    out["d3_gci"] = {}
    for key in ("area_mean_mV", "exp_weighted_mV"):
        v = [r[key] * 1e-3 for r in rows]
        out["d3_gci"][key] = {
            "last3_0.2667_0.1778_0.1185": gci(v[3:6]),
            "last3_0.1778_0.1185_0.079": gci(v[4:7]),
        }
    out["pilot_uniform_dvth_mV_dP_plus1"] = {"h1.5": -96.30, "h1.0": -77.60, "h0.667": -62.89}
    text = json.dumps(out, indent=2)
    (SW / "wall3d_diag_summary.json").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
