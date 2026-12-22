---
description: "Governed taskstoissues: G4 check, human confirmation, core step, stop."
---
<!-- id: C-taskstoissues | version: 2.7.0 | owner: tech-lead | stage: taskstoissues | status: draft -->
## Governance — before the core step
Act in role **B06** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Confirm G4 is valid: `python3 governance/scripts/check_gate.py --feature <NNN> --gate G4`. This command creates items in an external system; show the list and get explicit human confirmation before creating anything.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. Each issue links to its task ID and trace IDs. Report what was created.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: review the issues that were created. G4 is already approved; nothing new needs approval.`
