# ADR-SDDC-02 — A stage's uncommitted work travels as a `wip` commit on the feature branch

- **Status:** Accepted, 8 Dec 2026, by Prabha Periasamy, product owner: "I sign ADR-SDDC-01 to 15" (typed in the sdd-cloud review session and relayed to this session). The signature covers this record as it stood at commit `1715b684`.
- **Plan decision:** D2
- **Requirements driving it:** FR-14, FR-18, FR-19; SC-01
- **Context:** The builder never commits (`prompts/implement-guardrails.md`: "Do not commit"); the workflow commits only at `finish`. A git bundle carries commits only, so a stage's edits must become a commit to travel. The laptop's `snapshot-all.sh` already makes `wip` commits for the same reason.
- **Options considered:**
  - **A. A `wip(F-NNN): cloud <stage> <execution> (<outcome>)` commit on the feature branch.** Pros: what the laptop already does; `pull` is a plain fast-forward; a person can read each cloud stage in `git log`. Cons: tool commits in the feature's history.
  - **B. A snapshot commit outside the branch, restored on the laptop as uncommitted changes.** Pros: the branch stays free of tool commits. Cons: more restore code, and a restore can clash with local edits.
  - **C. A tar of the worktree.** Cons: loses git's own checks (tree hashes, fast-forward safety).
- **Decision:** A.
- **Consequences:** One `wip` commit per cloud stage, plus one before upload if the laptop had uncommitted changes. Git-ignored files the driver needs travel in the state archive. Paths in `snapshot_exclude` never travel; the P21 evidence folder must never be listed there (spec R15).
- **Reversal:** Switch `gitops.py` to option B; the bucket layout does not change.
- **Sources:** spec R1, R15, FR-14, FR-18; plan section 4; `prompts/implement-guardrails.md` (7203d19, `bc27da9e9852`).
