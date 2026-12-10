"""Addendum to the Tier P pilot: tight-tolerance re-check (baseline and V1 dP = +1, h = 1.0).

Informational, run after the pilot reports were committed (see the deviation log); it changes no
verdict. Uses the frozen config's `solver.tight_recheck` Newton settings and the unchanged runner.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("wall3d_pilot_tt", HERE / "wall3d_pilot.py")
assert spec is not None and spec.loader is not None
pl = importlib.util.module_from_spec(spec)
sys.modules["wall3d_pilot_tt"] = pl
spec.loader.exec_module(pl)


def main() -> int:
    cfg, sha = pl.load_config()
    tight = {
        k: v
        for k, v in cfg["solver"]["tight_recheck"].items()
        if k in ("absolute_error", "relative_error")
    }
    out: dict[str, object] = {
        "label": "informational addendum; does not change a verdict",
        "config_sha256": sha,
        "preregistered_hash_ok": sha == pl.FROZEN_SHA256,
        "tight_newton": tight,
    }
    res = {}
    for name, nw in (
        ("loose", dict(cfg["solver"]["newton"])),
        ("tight", {**cfg["solver"]["newton"], **tight}),
    ):
        dev = pl.PilotDevice(cfg, "V1", 1.0, Path(tempfile.mkdtemp()))
        dev.newton = nw
        try:
            try:
                dev.goto(0.0)
                target = dev.psi_eff()
                r = dev.find_vg(target, 0.0, 1.0, 0.0)
                res[name] = {
                    "psi_eff_baseline_V": target,
                    "dvth_dP_plus1_V": r.get("dvth_V"),
                    "status": r["status"],
                }
            except Exception as exc:
                res[name] = {"status": f"nonconverged: {type(exc).__name__}: {str(exc)[:120]}"}
        finally:
            dev.close()
    out["results"] = res
    if all(res[k].get("dvth_dP_plus1_V") is not None for k in res):
        out["diff_dvth_V"] = res["tight"]["dvth_dP_plus1_V"] - res["loose"]["dvth_dP_plus1_V"]
        out["diff_psi_eff_V"] = (
            res["tight"]["psi_eff_baseline_V"] - res["loose"]["psi_eff_baseline_V"]
        )
    print(json.dumps(out, indent=2))
    Path(sys.argv[1]).write_text(json.dumps(out, indent=2), encoding="utf-8") if len(
        sys.argv
    ) > 1 else None
    return 0


if __name__ == "__main__":
    sys.exit(main())
