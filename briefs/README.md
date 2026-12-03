# Briefs

Short, plain-language explainers: one page each, readable in under five minutes. They summarise what the project is, what the research says, and what we plan to do. They are written for team members, mentors and anyone onboarding.

**Briefs are summaries, not sources.** Every number in a brief should point to a citation or a doc in [`docs/`](../docs/). When a brief and a doc disagree, the doc wins and the brief gets fixed.

| # | Brief | Covers |
|---|---|---|
| 00 | [Project overview & phases](00_project_overview.md) | The idea, hypotheses, pipeline, device variants, 52-day plan, open decisions |
| 01 | [CFETs & mismatch](01_cfet_and_mismatch.md) | What a CFET is, where Vth mismatch comes from |
| 02 | [HZO ferroelectrics](02_hzo_ferroelectrics.md) | The trim material: polarization, switching, retention, risks |
| 03 | [Electrostatics & coupling](03_electrostatics_and_coupling.md) | How polarization reaches the channel; the K matrix |
| 04 | [Sense-amp offset](04_sense_amp_offset.md) | The target circuit and how offset is measured |
| 05 | [Calibration loop](05_calibration_loop.md) | Measure → pulse → verify control algorithm |
| 06 | [Prior art & novelty](06_prior_art_and_novelty.md) | What already exists, how VTrim is positioned, what not to claim |
| 07 | [Validation & statistics](07_validation_and_statistics.md) | How we know results are trustworthy |
| 08 | [Industry relevance](08_industry_relevance.md) | Where offset matters in real chips, today's fixes and their cost |
| 09 | [Process feasibility](09_process_feasibility.md) | How a trim wall might fit a CFET flow; thermal budget, routing, risks |
| 10 | [Workflow & tools](10_workflow_and_tools.md) | How we build, check and run VTrim; toolchain in plain language |

## Writing a new brief

Name it `NN_topic.md` and keep it to about one page. Use these headings: **What it is · Why it matters for VTrim · Key facts (sourced) · What we will do · Open questions.** Add it to the table above.
