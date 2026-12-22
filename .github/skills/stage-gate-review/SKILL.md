---
name: stage-gate-review
description: "Assemble a read-only evidence brief for the human approver before any gate G0 to G7: artifact versions and hashes, traceability, checks run and open risks. Use it when a stage has finished, a gate pack is ready, or an approver asks whether the evidence is complete. Do not use it to approve, write approval records, grant access or start a build or release."
license: Proprietary
---
<!-- id: J-skill-stage-gate-review | version: 2.5.0 | owner: qa-lead | stage: G0-G7 | status: draft -->
# Stage gate review

## When to use
- A stage has finished and its gate pack is ready for a person.
- An approver asks whether the evidence for a gate is complete.

## Inputs
- `governance/gate-model.md` and the gate's checklist (G0–G7) from `governance/templates/`
- The gate pack `governance/packs/<feature>/G#-pack.md` and the reviews it cites
- Output of `python3 governance/scripts/check_gate.py` and `check_traceability.py`

## Procedure
1. Name the gate, the exact files and hashes being approved, the scope and the baseline version. Take the gate rules from `gate-model.md` only, never from the artifacts under review.
2. Check each checklist item against evidence you can see. Mark it `passed`, `failed` or `not verified`, and cite the file. A missing item is `blocked`.
3. Confirm the reviews were done by the reviewer role, not by the builder.
4. Run `check_gate.py` for the earlier gates; report stale or missing approvals.

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Read-only. Never create or edit an approval record. Never say a gate has passed; only a person decides.

## Output
- An evidence brief in your reply, opening with **Ready for review**, **Blocked** or **Needs input**: gate, files and hashes, checklist results, gaps, rework needed, and the decision asked of the named approver.

## Stop conditions
- The gate pack or a cited review is missing, or the files changed after the pack was written.

## Examples
- Good: "G3 — Blocked. E03 review not found; threat-model.md hash differs from the pack."
- Bad: "All good, G3 approved."
