---
description: "Governed checklist: G2 check, core step, G3 pack, stop."
---
<!-- id: C-checklist | version: 2.7.0 | owner: tech-lead | stage: checklist | status: draft -->
## Governance — before the core step
Act in role **B05** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Confirm G2 is valid: `python3 governance/scripts/check_gate.py --feature <NNN> --gate G2`. If not, stop.
2. Confirm spec and plan exist for the active feature.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. Each checklist item cites an ID. Critical gaps go to the G3 pack as blockers.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: review governance/packs/<feature>/G3-pack.md and approve or reject gate G3.`
