---
description: "Governed plan: G2 check, core step, G3 pack, stop."
---
<!-- id: C-plan | version: 2.7.0 | owner: tech-lead | stage: plan | status: draft -->
## Governance — before the core step
Act in role **B04** (see `governance/prompts/` or `.github/agents/`). Follow A1, A4, A6.
1. Confirm G2 is valid for this feature: `check_gate.py --feature <NNN> --gate G2`. If not, stop.
2. Load `governance/standards/technology-radar.yaml`, `governance/gates/gate-catalogue.yaml`, `governance/semantics/integration-catalogue.yaml` and the standard for each area the feature touches (`governance/standards/README.md` lists them). Use the matching skills.

If any check fails: stop, write a stop note using G01, and do not run the core step.

{CORE_TEMPLATE}

## Governance — after the core step
1. Complete the Constitution Check; any breach needs a waiver (F13), never a silent workaround.
2. Produce ADRs (D03) for new choices, threat model (D04), NFR verification plan (D05), test strategy (D07), architecture views and sequence diagrams (D10), a connector specification (D11) for every connector the feature uses, and the cost model (D13); and, where the spec's governance flags say so, the privacy and automated-decision assessment (D12) and the ring-fencing and residency assessment (D14).
3. Decide every integration touchpoint with the matrix in `integration-architecture-standard.md`, name its connector (`CON-`) and whether its mock exists, list every direct call against NFR-INT-06, and record the processing location of every component. Complete the Simplicity check. Propose any change to `docs/architecture/architecture.md`.
4. Map every FR/NFR to plan sections. Write `G3-pack.md`. Recommend `/speckit.checklist`.

## Stop for human review
Do **not** start the next Spec Kit command. End with the A6 status block and:
`NEXT HUMAN ACTION: run /speckit.checklist, then review governance/packs/<feature>/G3-pack.md and approve or reject gate G3.`
