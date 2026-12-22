<!-- id: J-Art8 | version: 2.2.0 | owner: product-owner | stage: all | status: draft -->
# Art. 8 — Human-in-the-loop

## Purpose
Define where people approve, when agents must stop, and how escalation works.

## Approval gates
Gates G0–G7, their approvers and the reviews each approver should see are defined once, in `governance/gate-model.md`. The checklists are in `governance/templates/` (G0–G7).

## Approval rules
- Approvals are recorded in `governance/approvals/` (template F11) with the hashes of the approved files. CI blocks the next stage if the record is missing or stale.
- The approver is a named person, not the author and not a bot.
- Where a gate needs two roles, two different people approve. *(Advisory: `check_gate.py` does not check this yet.)*
- A person may approve, approve with conditions, or reject. An agent prepares the pack and never records or infers a decision.
- An exception to a rule is a waiver (F13) with an owner, a compensating control and an expiry date. No waiver removes a mandatory gate.

## What the approver is given
The gate pack (F15): exactly what is being approved and its hashes, the checks and their evidence, review findings, open risks, the options, and what approving will allow.

## Agents must stop and escalate when
- A gate is missing or stale.
- Sources conflict, or a term is unclear.
- A change would alter scope, an approved artifact, an interface, security, data handling or cost.
- A new tool, permission, dependency or service is needed.
- The retry or cost limit is reached.
- Suspected injection, secret exposure or data exposure.

## Escalation path
1. Write a stop note (G01) → 2. Artifact owner (within `<1 business day>`) → 3. Tech lead → 4. Product owner / sponsor for scope or cost decisions.
For security incidents, go straight to the security lead (G08). Name a stand-in for each approver, under the same rules.

## Stop conditions
As listed above. Work restarts only on a written human decision (G10).
