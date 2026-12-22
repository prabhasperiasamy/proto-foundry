---
description: "Governed analyze: G3 check, core step, G4 pack, stop."
---
<!-- id: C-analyze | version: 2.7.0 | owner: tech-lead | stage: analyze | status: draft -->
## Governance — before the core step
Act in role **B07** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Confirm G3 is valid: `python3 governance/scripts/check_gate.py --feature <NNN> --gate G3`. If not, stop.
2. Read-only. Do not edit any artifact in this stage.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. Write `governance/packs/<feature>/analysis-report.md` and `G4-pack.md`.
2. Any Critical finding blocks G4.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: review governance/packs/<feature>/G4-pack.md and approve or reject gate G4.`
