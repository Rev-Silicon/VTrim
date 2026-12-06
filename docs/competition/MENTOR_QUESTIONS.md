# Questions for mentors

> **Status: draft, 5 Dec 2026.** Questions only. **No mentor has answered any of them, and no mentor approval is recorded anywhere in this repository.** Record an answer only after a person actually gives it, with name and date, in [OPEN_QUESTIONS.md](../../research/OPEN_QUESTIONS.md). Part of the [knowledge base](../KNOWLEDGE_BASE.md).

Each question states what we will do if there is no answer, so that silence never blocks the work.

| # | Question | Why it matters | Linked ids | Default if unanswered |
|---|---|---|---|---|
| M-01 | **Topology, stacking order and trim segmentation.** Which tier is on the bottom (n or p)? Is the trim electrode segmented per tier (V1) or shared (V2)? Is the StrongARM topology acceptable? | Decides the netlist, the variants and K's structure; blocks G2 | H-08, A-059 | Keep StrongARM as assumed, run both V1 and V2, label topology `assumed` |
| M-02 | **Reference CFET geometry source.** Is there a preferred published or IRDS source for sheet width, thickness, pitch, gate length and inter-tier isolation? | All geometry values are unresolved; results scale with them | Q-DEV-02, Q-DEV-05, H-10 | Use a stated dimension sweep; no node claim |
| M-03 | **Read condition.** At read, is the trim electrode grounded, biased or floating? | A floating trim may give zero control; our model grounds all terminals | Q-DEV-03, A-003 | Study all three cases and report each |
| M-04 | **Fixed-bound-charge treatment.** Is it acceptable to model the ferroelectric as a fixed bound charge at F1, bounded by the depolarization limit, or is a self-consistent treatment expected? | Sets the credibility of the coupling numbers | A-048, Q-DEV-04 | Treat as a scenario with the analytic bound; label F1 |
| M-05 | **A_VT target.** Is there a mismatch coefficient or offset target we should use, or should we sweep sigma? | Sets the size of the problem; no source found yet | Q-DEV-01, A-036, H-06 | Sweep sigma over a stated range; no single-number claim |
| M-06 | **BSIM-CMG analogy.** Are FinFET or nanosheet BSIM-CMG cards (for example ASAP7) acceptable as an analogy for a CFET, given that no open CFET cards exist? | Level-1 cards are synthetic | Q-CIR-01..04 | Stay with level-1 cards and say so |
| M-07 | **Wall fabrication and programming voltage.** Is a conformal HZO wall plus electrode on a nanosheet face plausible, and what programming voltage is realistic against logic-dielectric limits? | Feasibility and industry-relevance wording | Q-PRC-01, Q-PRC-02 | Present as discussion, not a process claim |
| M-08 | **GPL tool licensing.** May we use GPL tools (Gmsh GPLv2+, OpenVAF GPL-3.0) as separate optional programs without linking or vendoring them, given the competition IP terms? | Affects which tools can appear in the submission | Q-CIR-04, H-04 | Keep them optional and out of the repository |
| M-09 | **AI-assistance disclosure.** What is the organizer's policy on AI-assisted code and writing, and what disclosure form is required? | Submission compliance | H-02 | Disclose assistance prominently; students verify and own all work |
| M-10 | **Success thresholds.** When can numeric success thresholds (offset reduction, overhead limits) be frozen? | Prevents moving goalposts | H-06 | Freeze before G4 runs; record the date |

Not questions for mentors, tracked elsewhere: abstract recovery (H-01), deadline discrepancy (H-03), workstream owners (H-05), compute platform (H-09).
