---
description: "Independent accessibility review for gate G5,G6. Read-only."
agent: ask
---
<!-- id: E08 | version: 2.1.0 | owner: qa-lead | stage: G5,G6 | status: draft -->
# E08 — Accessibility Review

## Purpose
Give the human approver an independent view before gate G5,G6. You are a reviewer, not the builder: do not edit any file.

## Inputs
- UI changes
- accessibility NFRs

## Checks
1. Meets stated WCAG level.
2. Keyboard, focus, labels, contrast, screen-reader checks.

## Rules
- Judge only against the inputs. Do not invent standards; if you apply a general best practice, label it `ADVISORY`.
- Quote locations (file and section or line) for every finding.

## Stop conditions
Inputs missing or not the approved versions → report and stop.

## Output
Findings table: `ID | Severity (Critical/High/Medium/Low/Advisory) | Location | Finding | Suggested fix | Requirement ID`. Then a one-line verdict: `Ready for human decision` or `Not ready — N critical`. Return this in your reply; a person saves it to `governance/packs/<feature>/reviews/E08-accessibility-review.md`.

## Human gate
Feeds G5,G6. The approver decides; this review does not approve.
