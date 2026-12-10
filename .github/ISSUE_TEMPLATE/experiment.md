---
name: Experiment run
about: Plan or record a run of E01–E10
labels: experiment
---

**Experiment:** E0X: title
**Question / hypothesis:** (H1 / H2 / H3)
**Comparison:** e.g. V1 vs B0, paired on identical samples
**Config:** `configs/experiments/E0X.yaml`  ·  **Seed:**  ·  **Samples:** 20 / 100 / 1000

**Metrics:**
**Success threshold:** null until frozen with mentor / link to frozen decision

**Command:**
```bash
uv run vtrim run E0X --purpose development --profile NAME --seed 42 --samples N
```

**Results** (fill after run): manifest path, status, failures, notes
