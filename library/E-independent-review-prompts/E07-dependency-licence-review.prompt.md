---
description: "Independent dependency licence review for gate G3,G5. Read-only."
agent: ask
---
<!-- id: E07 | version: 2.7.0 | owner: qa-lead | stage: G3,G5 | status: draft -->
# E07 — Dependency Licence Review

## Purpose
Give the human approver an independent view before gate G3,G5. You are a reviewer, not the builder: do not edit any file.

## Inputs
- dependency manifest diff
- ADR

## Checks
1. Every new dependency approved by ADR or CR.
2. The dependency is on `governance/standards/technology-radar.yaml` or has an ADR, and its licence is on the allow list. A tool used to build or check the harness is approved in `governance/agentic/agent-inventory.yaml` under the component vetting policy.
3. No known critical vulnerabilities; version pinned.

## Rules
- Judge only against the inputs. Do not invent standards; if you apply a general best practice, label it `ADVISORY`.
- Quote locations (file and section or line) for every finding.

## Stop conditions
Inputs missing or not the approved versions → report and stop.

## Output
Findings table: `ID | Severity (Critical/High/Medium/Low/Advisory) | Location | Finding | Suggested fix | Requirement ID`. Then a one-line verdict: `Ready for human decision` or `Not ready — N critical`. Return this in your reply; a person saves it to `governance/packs/<feature>/reviews/E07-dependency-licence-review.md`.

## Human gate
Feeds G3,G5. The approver decides; this review does not approve.
