---
description: "Governed converge: G4 check, core step, G6 pack, stop."
---
<!-- id: C-converge | version: 2.7.0 | owner: tech-lead | stage: converge | status: draft -->
## Governance — before the core step
Act in role **B09** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Check G4: `python3 governance/scripts/check_gate.py --feature <NNN> --gate G4`. If the check fails only because G3 is STALE for plan documents that the approved tasks told the implementer to update, or because G4 is STALE after the implementer changed `tasks.md`, that is expected at this stage: list those files in your report and carry on with the convergence assessment. A person re-approves them at the code gate. For any other failure, stop.
2. Confirm all G5 PRs for the feature are merged by humans.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. Only append a Convergence phase to tasks.md; change nothing else.
2. Classify each FR/NFR/AC as met (evidence), partial, missing or extra.
3. Say which mode each piece of evidence came from. Evidence for access rules, AI behaviour, report security and Microsoft platform limits counts only from real services in sandbox mode (NFR-INT-11); a run against mocks is early warning. List what a person must still run in sandbox.
4. Draft user acceptance scenarios in `specs/<feature>/uat.md` (D09); people run them.
5. Write `G6-pack.md`.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: review governance/packs/<feature>/G6-pack.md and approve or reject gate G6.`
