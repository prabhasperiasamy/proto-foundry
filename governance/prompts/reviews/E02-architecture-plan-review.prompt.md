---
description: "Independent architecture plan review for gate G3. Read-only."
agent: ask
---
<!-- id: E02 | version: 2.7.0 | owner: qa-lead | stage: G3 | status: draft -->
# E02 — Architecture Plan Review

## Purpose
Give the human approver an independent view before gate G3. You are a reviewer, not the builder: do not edit any file.

## Inputs
- plan.md
- ADRs
- contracts
- data-model.md
- constitution
- architecture views and sequence diagrams (D10), and docs/architecture/architecture.md
- connector specifications (D11) and the cost model (D13)
- governance/standards/technology-radar.yaml, governance/semantics/integration-catalogue.yaml, governance/gates/gate-catalogue.yaml

## Checks
1. Every FR/NFR maps to a design element.
2. Constitution Check complete; breaches have waivers.
3. New technology has an ADR with real options.
4. Cost, run and rollback impact stated.
5. Design is no bigger than the spec needs.
6. Conceptual, container and sequence views exist as text diagrams, use glossary terms and catalogue IDs, and show nothing that is not in the approved plan or catalogue.
7. Every integration touchpoint names its connector, pattern and matrix row; every direct call meets NFR-INT-06 and is listed; every connector the feature uses has a specification and a mock.
8. Custom code is limited to the web app, the backend-for-frontend and connectors; business rules, security and data stay in Dataverse and SharePoint; custom components keep no copy of business records.
9. Every component, store and service has a recorded processing location in Australia.
10. Every technology is on the technology radar or has an ADR; the Simplicity check lists each addition with the requirement that needs it.
11. The Constitution Check is filled in by gate control (`GTE-…`), and the system-level architecture document is updated or a change to it is proposed.

## Rules
- Judge only against the inputs. Do not invent standards; if you apply a general best practice, label it `ADVISORY`.
- Quote locations (file and section or line) for every finding.

## Stop conditions
Inputs missing or not the approved versions → report and stop.

## Output
Findings table: `ID | Severity (Critical/High/Medium/Low/Advisory) | Location | Finding | Suggested fix | Requirement ID`. Then a one-line verdict: `Ready for human decision` or `Not ready — N critical`. Return this in your reply; a person saves it to `governance/packs/<feature>/reviews/E02-architecture-plan-review.md`.

## Human gate
Feeds G3. The approver decides; this review does not approve.
