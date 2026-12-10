"""VTrim demo viewer (placeholder).

Reads run artifacts from results/ only. It never computes physics inline and
never shows numbers that lack a manifest. Run with:
    uv sync --extra demo && uv run streamlit run apps/demo/app.py
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from vtrim.execution.artifacts import read_manifest

RESULTS = Path(__file__).resolve().parents[2] / "results"

st.set_page_config(page_title="VTrim demo", layout="wide")
st.title("VTrim: run artifacts")
st.caption("Simulation prototype. Every number below comes from a run manifest.")

manifests = sorted(RESULTS.glob("*/manifest.json"))
if not manifests:
    st.info(
        "No runs yet. Use `uv run vtrim run E01 --purpose demo --profile NAME` "
        "once pipelines are implemented."
    )
for path in manifests:
    m = read_manifest(path)
    with st.expander(f"{m.run_id}: {m.status.value} ({m.model_fidelity.value})"):
        if m.is_fixture:
            st.warning("FIXTURE: not experiment output")
        st.json(m.model_dump(mode="json"))
