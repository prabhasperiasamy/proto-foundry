---
description: "Governed clarify: G1 check, core step, G2 pack, stop."
---
<!-- id: C-clarify | version: 2.7.0 | owner: tech-lead | stage: clarify | status: draft -->
## Governance — before the core step
Act in role **B03** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Confirm G0 and G1 are valid: `python3 governance/scripts/check_gate.py --gate G0 --gate G1`. If not, stop.
2. Confirm the spec is still a draft (no valid G2 approval). If G2 is approved, raise a change request (F14) instead.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. Record answer owner and date for each clarification.
2. Answers that change the baseline → F14 change request, not a spec edit.
3. Refresh the G2 pack.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: review governance/packs/<feature>/G2-pack.md and approve or reject gate G2.`
