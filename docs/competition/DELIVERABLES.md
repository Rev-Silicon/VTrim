# Deliverables

> **Status: draft, 5 Dec 2026.** Plan for what the team hands in and when. Requirements come from [SUBMISSION_REQUIREMENTS.md](SUBMISSION_REQUIREMENTS.md); anything unconfirmed there stays unresolved here (H-01 to H-03). Dates are planning targets from the [ROADMAP](../ROADMAP.md) gates. Part of the [knowledge base](../KNOWLEDGE_BASE.md).

| Deliverable | Known requirement | Planned content | Evidence it rests on | Planned by | Owner |
|---|---|---|---|---|---|
| Simulation evidence | Required (briefs/00) | Results with fidelity labels, failures retained, limits next to results | Manifests; [CLAIMS_AND_EVIDENCE.md](../CLAIMS_AND_EVIDENCE.md) | G4 (Jan 13) | unassigned (H-05) |
| Slides | 8 to 12, PDF | Arc: problem, idea, method, evidence, limits, impact; each slide mapped to rubric criteria | Claims ledger `submission/claims.md` (planned) | G6 start (Jan 18–22) | unassigned (H-05) |
| Pitch | Recorded, at most 7 minutes | Script with timings and who presents what, so contributions are balanced | Same slides | G6 start | unassigned (H-05) |
| Documented code | Required | Clean-checkout reproduction from `README.md` and [SETUP.md](../SETUP.md) | `uv run --locked python scripts/check.py`; release tag | G6 (Jan 21–24) | unassigned (H-05) |
| Report (optional, supports evidence) | Not stated as required: unresolved | Figure captions give run id, config hash, fidelity and sample count | Manifests | G5 (Jan 18) | unassigned |
| AI-assistance disclosure | Required form unresolved (H-02) | Plain statement of how AI tools were used; students can explain every slide | `agents/`, git history | before submit | team |
| Submission receipt | Channel unresolved (H-02) | Verify receipt after submitting | n/a | Jan 22–24 | team |

## Readiness checks before submitting

1. Every number on a slide resolves to a manifest, with run id, config hash, fidelity level and sample count.
2. The reviewer has signed off on the claims ledger.
3. No exploratory value (6.1%, 7.3%, 10–50 mV) appears as evidence (A-042).
4. No word "first", "novel", "breakthrough", "patentable" or "proves".
5. Fixtures are labeled; limitations sit next to results.
6. Clean-checkout rerun passes.
7. H-01 to H-04 are resolved or their defaults are stated.
