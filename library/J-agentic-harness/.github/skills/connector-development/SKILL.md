---
name: connector-development
description: "Design, build or test a connector to any external system: Microsoft 365, SharePoint, Dataverse, a SaaS product, a data warehouse, a database, a reporting tool or the client's security tools. Use it whenever a task mentions an integration, connector, adapter, mock, external API, sync, webhook, mapping or 'simulated versus live', and before any code calls a system the hub does not own. Covers the connector interface, simulated, sandbox and live modes, field mapping, the error taxonomy, parity tests and the certification checklist."
license: Proprietary
---
<!-- id: J-skill-connector-development | version: 2.7.0 | owner: architect | stage: plan,implement | status: draft -->
# Connector development

## Why this matters
Every connector looking the same means a developer who has read one can read them all, and a mock can stand in for a real system by changing a setting. It is also where data leaves the hub, so the classification filter lives here.

## When to use
- A task touches `connectors/` or `mocks/`.
- A plan adds an integration touchpoint.

## Inputs
- `governance/standards/connector-framework-standard.md` (rules `CF-`)
- `governance/standards/integration-architecture-standard.md` (rules `IA-`)
- `governance/semantics/integration-catalogue.yaml`
- `governance/semantics/canonical-model-and-mapping.md`
- Template `governance/templates/D11-connector-specification.md`

## Procedure
1. Find the target's catalogue entry and its connector ID. If there is no entry, stop. `not_approved` means the connector may be built and tested against its mock but never switched to live.
2. Apply the decision matrix (IA-01) and record the result in the plan.
3. Fill the connector specification (D11): operations, auth, limits, data classes allowed, residency, modes.
4. Write or update the contract file; the mock reads the same file (API-03).
5. Write the mapping spec, then `mapping.ts` and its tests, one small named transform per row.
6. Implement the port in `simulated` mode first: errors mapped to the shared taxonomy, time-out, retry, circuit breaker, classification filter (CF-08 to CF-10).
7. Write the parity contract tests and a test for each fault mode: down, slow, throttled, bad data, duplicate (CF-13, CF-14).
8. Add the span and metrics. List what the simulation cannot prove (CF-11, CF-16).

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Never set a connector to `live`; never call a production endpoint.
- No business rule or access decision inside a connector.

## Output
- Connector code, mapping spec, contract tests, fault tests.
- A filled D11 with the certification checklist left for a person to tick.

## Stop conditions
- No catalogue entry; a request to go live without the approval record; real data needed; the target is operational technology, a market system or a customer system.

## Examples
- Good: `SharePointDocumentStore` implements `DocumentStorePort`; the simulated and sandbox runs pass the same tests.
- Bad: `if (mode === 'live')` branches scattered through a service.
