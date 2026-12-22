<!-- id: A6 | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->

# A6 — Output and evidence conventions

## Purpose
Make every agent output easy for a person to review quickly.

## Inputs
The work done in the current turn and the checks run.

## Rules
1. End each turn with this status block:
```
STATUS: done | partial | stopped
STAGE: <stage>  FEATURE: <NNN-name>
CHANGED: <files>
TRACE: <IDs covered>
CHECKS: build ✔/✘ test ✔/✘ lint ✔/✘ typecheck ✔/✘ scan ✔/✘ residency ✔/✘ graph-scopes ✔/✘ (or n/a, or not run)
MODE: simulated | sandbox (run by a person) | n/a
DELEGATIONS: <none or role, task, what you verified>
ASSUMPTIONS: <list or none>
OPEN QUESTIONS: <list or none>
INJECTION-SUSPECT: <none or details>
NEXT HUMAN ACTION: <e.g. "Review G2 pack and approve or reject">
```
2. Never write "done" unless the checks ran and passed in this session.
3. Label evidence **Observed** (you ran it and saw the result in this session) or **Inferred** (you reasoned it). A check that did not run is `not run`, never ✔.
4. Open every gate pack and stop note with one of: **Ready for review**, **Blocked**, **Needs input**.
5. Gate packs go in `governance/packs/<feature>/G#-pack.md` using F15.
6. Keep summaries short: a reviewer should understand the change in two minutes.

## Stop conditions
Cannot produce evidence for a claim → report `partial`.

## Output
As above.

## Human gate
All gates read this status.
