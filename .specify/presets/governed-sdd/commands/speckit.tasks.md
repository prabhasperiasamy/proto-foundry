---
description: "Governed tasks: G3 check, core step, G4 pack, stop."
---
<!-- id: C-tasks | version: 2.7.0 | owner: tech-lead | stage: tasks | status: draft -->
## Governance — before the core step
Act in role **B06** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Confirm G3 is valid: `check_gate.py --feature <NNN> --gate G3`. If not, stop.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. Each task lists trace IDs and file paths; test tasks come before build tasks.
2. Include the required task types from the preset template addendum (mock service and seed before its connector, contract, access grant and refusal, connector tests and fault modes, accessibility, observability, residency, performance, documents) and the closing tasks.
3. Run `check_traceability.py --feature <NNN> --stage tasks`. Recommend `/speckit.analyze`.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: run /speckit.analyze, then review governance/packs/<feature>/G4-pack.md and approve or reject gate G4.`
