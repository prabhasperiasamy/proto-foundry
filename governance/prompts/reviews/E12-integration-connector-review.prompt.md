---
description: "Independent integration and connector review for gate G3,G5. Read-only."
agent: ask
---
<!-- id: E12 | version: 2.7.0 | owner: qa-lead | stage: G3,G5 | status: draft -->
# E12 — Integration and Connector Review

## Purpose
Give the human approver an independent view before gate G3,G5. You are a reviewer, not the builder: do not edit any file.

## Inputs
- plan.md (integration decision table) and contracts
- connector specification (D11) and mapping spec
- governance/semantics/integration-catalogue.yaml
- governance/standards: integration-architecture, connector-framework, m365-power-platform-guardrails, api-contract, saas-integration, data-stores-warehouse-reporting
- changed connector, service and mock code (G5)

## Checks
1. Every touchpoint has a catalogue entry, an approval where NFR-INT-02 requires one (needed before live use, not before building against the mock), and a pattern justified with the decision matrix (IA-01).
2. The browser makes no direct call unless it meets all four conditions of NFR-INT-06 and is in the plan's list of direct calls; it holds no secret.
3. Ports and adapters hold: no vendor SDK or external call outside a connector; no business rule or access decision inside one.
4. Contracts exist before code, pass lint, and carry a data class on every field.
5. Microsoft Graph scopes match the permission register; mailbox and calendar access is delegated.
6. Error mapping, time-out, retry with back-off, circuit breaker and idempotency are present and tested.
7. Simulated and sandbox runs pass the same contract tests; all five fault modes are tested; no item is lost.
8. The classification filter stops data classes the target may not receive; every target's processing location is recorded and in Australia.
9. No connector is set to live, and none targets operational technology, market or customer systems.
10. A sequence diagram covers sign-in, throttling, retry and failure for each flow.
11. Every connector the feature uses has a mock service, built before the connector and kept in a separate folder. A Microsoft mock uses the same addresses, field names, paging and error format as the documented interface for the operations it copies.
12. Mock tokens work only on mocks; no mock is in any deployable package for a client; simulated data carries the "SIMULATED DATA" marker.
13. The review says which results came from simulated mode and which from sandbox. Nothing from a mock is offered as proof of an access rule.

## Rules
- Judge only against the inputs. Do not invent standards; if you apply a general best practice, label it `ADVISORY`.
- Quote locations (file and section or line) for every finding, and cite the rule or requirement ID.
- Never state that a legal or regulatory obligation is met. Report the evidence; a person decides.

## Stop conditions
Inputs missing or not the approved versions → report and stop.

## Output
Findings table: `ID | Severity (Critical/High/Medium/Low/Advisory) | Location | Finding | Suggested fix | Requirement ID`. Then a one-line verdict: `Ready for human decision` or `Not ready — N critical`. Return this in your reply; a person saves it to `governance/packs/<feature>/reviews/E12-integration-connector-review.md`.

## Human gate
Feeds G3,G5. The approver decides; this review does not approve.
