---
description: "Governed specify: G1 check, core step, G2 pack, stop."
---
<!-- id: C-specify | version: 2.7.0 | owner: tech-lead | stage: specify | status: draft -->
## Governance — before the core step
Act in role **B02** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Confirm G0 and G1 are valid: `check_gate.py --gate G0 --gate G1`. If not, stop.
2. Load the baseline manifest; use only IDs listed in it.
3. Confirm the feature scope statement names the baseline IDs in scope; if not, ask.
4. Load `governance/harness/glossary.yaml`, `governance/regulatory/domain-overlay-applicability.md` and `governance/standards/data-classification-privacy-standard.md`.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. Every FR/NFR carries `(src: ID @ doc vN)`. No technology choices in the spec.
2. Add the sections from the preset template addendum: Scope coverage, Actors and access, Data and classification, Integration touchpoints, NFRs referenced, Governance flags, Assumptions, Sources used. Answer every governance flag; do not decide whether an obligation applies.
3. Write `governance/packs/<feature>/G2-pack.md`. Recommend `/speckit.clarify` if any `[NEEDS CLARIFICATION]` remains.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: review governance/packs/<feature>/G2-pack.md and approve or reject gate G2.`
