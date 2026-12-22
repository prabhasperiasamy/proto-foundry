---
name: threat-modeling
description: "Draft a threat model for a feature or change, using STRIDE for security and LINDDUN for privacy, with added cases for in-product AI and connectors. Use it at plan stage and whenever a change adds a data flow, trust boundary, permission, connector, webhook, admin path or AI behaviour, or when someone asks 'what could go wrong' or 'is this secure'. It drafts; the security lead reviews."
license: Proprietary
---
<!-- id: J-skill-threat-modeling | version: 2.5.0 | owner: security-lead | stage: plan,implement | status: draft -->
# Threat modelling

## Why this matters
Threats found on a diagram cost a paragraph; threats found in production cost an incident report to the client. Tying each threat to a control and a test is what turns the model into evidence.

## When to use
- A plan is being written for a feature with a new flow, boundary, permission or AI behaviour.
- A change at G5 touches a sensitive path.

## Inputs
- Template `governance/templates/D04-threat-model.md`
- `governance/standards/security-standard.md` (SC-23 to SC-25)
- The feature's data-flow diagram and `plan.md`
- `governance/standards/data-classification-privacy-standard.md`

## Procedure
1. Start from the data-flow diagram. List each element, each trust boundary and each data class that crosses it.
2. For each boundary, walk STRIDE: spoofing, tampering, repudiation, information disclosure, denial of service, elevation of privilege.
3. For each flow of personal or opinion data, walk LINDDUN privacy threats.
4. Add the standing cases the NFRs name: the AI assistant, capture flows and admin access (NFR-SEC-S03).
5. For AI features, add prompt injection from stored content, leaking through answers, and acting without confirmation (NFR-AI-05, NFR-AI-08).
6. For connectors, add credential theft, over-broad scope, data sent to the wrong class of target, and replay.
7. Give each threat a control that already exists in the standards, or a proposed one, and a test that proves it.
8. Mark each threat Source, Assumption or Proposal. Hand the draft to the reviewer (E03).

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Read-only on code. Never rate a threat as accepted; a person accepts risk.
- Do not invent attack detail beyond what the design supports.

## Output
- `specs/<feature>/threat-model.md` draft with threat, control, test and owner per row.

## Stop conditions
- No data-flow diagram exists, or a boundary's data class is unknown.

## Examples
- Good: "Tampering: a replayed webhook creates a duplicate interaction. Control: idempotency key (BE-13). Test: duplicate fault mode."
- Bad: "All threats mitigated by Azure."
