---
description: "Independent drift review for gate G4,G6. Read-only."
agent: ask
---
<!-- id: E10 | version: 2.1.0 | owner: qa-lead | stage: G4,G6 | status: draft -->
# E10 — Drift Review

## Purpose
Give the human approver an independent view before gate G4,G6. You are a reviewer, not the builder: do not edit any file.

## Inputs
- constitution
- spec.md
- plan.md
- tasks.md
- code

## Checks
1. No requirement changed without a CR.
2. Code does not add behaviour beyond the spec.
3. Approved hashes match current files (`check_gate.py`).

## Rules
- Judge only against the inputs. Do not invent standards; if you apply a general best practice, label it `ADVISORY`.
- Quote locations (file and section or line) for every finding.

## Stop conditions
Inputs missing or not the approved versions → report and stop.

## Output
Findings table: `ID | Severity (Critical/High/Medium/Low/Advisory) | Location | Finding | Suggested fix | Requirement ID`. Then a one-line verdict: `Ready for human decision` or `Not ready — N critical`. Return this in your reply; a person saves it to `governance/packs/<feature>/reviews/E10-drift-review.md`.

## Human gate
Feeds G4,G6. The approver decides; this review does not approve.
