<!-- id: J-Art6 | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->
# Art. 6 — Agent orchestration

## Purpose
Set out how agents plan, hand work to each other and run the workflow.

## Roles and order
The gates, approvers and reviews are defined once, in `governance/gate-model.md`. This table only shows who hands to whom.

| Stage | Agent role | Hands to | Gate |
|---|---|---|---|
| Intake | intake-curator | Reviewer (E00) → Human | G0 |
| constitution | constitution-steward | Reviewer (E00) → Human | G1 |
| specify → clarify | spec-author → clarifier | Reviewer (E01) → Human | G2 |
| plan → checklist | architect-planner → requirements-quality | Reviewers (E02, E03, E04, E07, E12, E14; E09 and E13 where they apply) → Human | G3 |
| tasks → analyze | task-planner → consistency-analyst | Reviewers (E05, E10) → Human | G4 |
| implement | implementer (one per task group) | Reviewers (E06; E03, E05, E07, E08, E09, E12, E13, E14 where they apply) → Human per pull request | G5 |
| converge | convergence-assessor | Reviewers (E04, E10), people run user acceptance → Human | G6 |
| release | release-handover | Human | G7 |
| change after approval | — | Reviewer (E11) → approver of the earliest affected gate | F14 |
| defect after release | defect-triage → implementer | Reviewers (E06; E03, E05, E07, E08, E09, E12, E13, E14 where they apply) → Human per pull request | G5 |

## Rules
1. One role per agent. The builder and the reviewer are always different agents; the reviewer's tools are read-only.
2. Only a person moves work to the next stage. The Spec Kit workflow pauses at each gate.
3. A stage may loop for corrections. It never skips its exit gate.
4. Parallel work only on tasks marked `[P]` that touch different files.
5. Convergence may propose follow-up tasks. It never starts another build without a valid G4.

## Delegation
Follow prompt G09. A sub-agent gets the same or fewer permissions, the smallest context, and cannot approve or delegate again. Its result is a claim to check, not a fact.

## Hand-offs
- Through files: gate packs, `tasks.md` ticks, handoff notes in `governance/handoffs/` (prompt G06).
- Each hand-off states: what was done, the checks state, open items and the next step.
- A restart after a stop follows prompt G10.

## Loop and failure limits
- 3 failed attempts on the same check → stop (G04).
- A blocked or denied action is never retried.
- Session cost or token limit reached → stop and hand off.
- A conflict between agents' outputs goes to a person; agents never "vote".
- A new material requirement, or drift from an approved artifact, makes the affected approvals stale and returns work to the owning stage.

## Stop conditions
The next step belongs to another role or another stage, or needs a gate that is missing or stale.
