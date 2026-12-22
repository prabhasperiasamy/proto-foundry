---
description: "Governed implement: G4 check, core step, G5 pack, stop."
---
<!-- id: C-implement | version: 2.7.0 | owner: tech-lead | stage: implement | status: draft -->
## Governance — before the core step
Act in role **B08** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Confirm G4 is valid and not stale: `check_gate.py --feature <NNN> --gate G4`. If it fails, stop before any edit.
2. Confirm you are on the feature branch, not main.
3. Re-read A3 path rules for the files the next task touches, and the standard they point to. Use the `readable-code` skill for every code change.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. Run build, test, lint, type check and scan after each task; tick only passing tasks. Where they exist, also run `check_residency.py` and `check_graph_scopes.py`.
2. Never change spec.md, plan.md or task wording. Stop and use G03 if they look wrong.
3. Open or update a draft PR with `G5-pack.md` and a "How to read this change" note for the human developer. Never merge, never push to main.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: review governance/packs/<feature>/G5-pack.md and approve or reject gate G5.`
