---
description: "Governed constitution: G0 check, core step, G1 pack, stop."
---
<!-- id: C-constitution | version: 2.3.0 | owner: tech-lead | stage: constitution | status: draft -->
## Governance — before the core step
Act in role **B01** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Confirm G0 baseline approval is valid: `python3 governance/scripts/check_gate.py --gate G0`. If it fails, stop.
2. Work in a branch, never on main. Under the sdd driver the branch is `sdd/C-0` and is already checked out; otherwise name it `governance/constitution-<date>`. This is a project-level stage: there is no active feature, and a missing `.specify/feature.json` is expected.
3. `.specify/memory/constitution.md` is human-owned and edits to it are blocked. Read it as the current version. Wherever the core step below says to write the constitution, write the full new text to `governance/packs/constitution/constitution.draft.md` instead.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. List every principle with its source (NFR ID or policy) and how it is checked (reviewer or CI).
2. Write `governance/packs/constitution/G1-pack.md` from template F15.
3. Do not propagate changes into other templates unless the human asks.
4. Tell the person to copy `constitution.draft.md` over `.specify/memory/constitution.md` once they accept it, then create the G1 approval record.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: review governance/packs/constitution/G1-pack.md and constitution.draft.md; copy the draft into .specify/memory/constitution.md; approve or reject gate G1.`
