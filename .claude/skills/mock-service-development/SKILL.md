---
name: mock-service-development
description: "Build or change a mock service that stands in for a backend during development and integration testing: Outlook mail and calendar, Teams, SharePoint, OneNote, Dataverse, Power BI, Copilot Studio, identity, a SaaS product, a data warehouse, a database or a reporting tool. Use it whenever a task mentions a mock, simulator, stub, fake, fixture server, seed data, fault injection, or testing with no tenant, and before building a connector whose mock does not exist yet."
license: Proprietary
---
<!-- id: J-skill-mock-service-development | version: 2.7.0 | owner: tech-lead | stage: plan,tasks,implement | status: draft -->
# Mock service development

## Why this matters
Every connector is built and tested against a mock, so a developer needs no tenant and a test run needs no network. That only works if the mock behaves like the real backend for the operations the connector uses. A mock that is easier than the real thing hides defects until the client's environment; a mock that ships, or accepts a real token, is a security problem.

## When to use
- A task builds or changes anything under `mocks/`.
- A connector is planned and its mock does not exist yet (the mock comes first).
- A test needs a fault: down, slow, throttled, bad data or duplicate.

## Inputs
- Integration Simulation Specification: section 5.1 (rules for every mock), 5.16 to 5.18 (Microsoft mocks), and the section for the backend in hand
- `governance/standards/connector-framework-standard.md` (CF-13 to CF-22)
- `governance/semantics/integration-catalogue.yaml` (the entry for the backend)
- Synthetic Data Specification section 8.4 (seed rules)
- Template `governance/templates/D15-mock-service-specification.md`

## Procedure
1. Find the backend's catalogue entry and the connector it serves. List the operations the connector uses; mock those and no more.
2. Write or reuse the contract file. The mock reads the same file as the connector's contract tests (SIM-MCK-01).
3. For a Microsoft backend, copy the documented interface exactly for those operations: addresses, field names, paging, error format, and the retry time on a throttled reply (SIM-M365-01, 02). Take them from current Microsoft documentation, not from memory.
4. Keep state for the run and load it from a seed built from the synthetic data pack. Add a reset endpoint and a request log (SIM-MCK-06, 15).
5. Check the caller's mock token and return only what that seeded user may see. Say in the mock's notes that this is a copy of the access rules, for early warning (SIM-MCK-16).
6. Add the five fault modes, switched by the scenario engine (SIM-MCK-05).
7. Make it start with the others from one command, with no tenant and no internet (SIM-MCK-14).
8. Fill the mock specification (D15), including what the mock leaves out compared with the real backend (SIM-M365-05).
9. Write the tests: the contract tests pass against the mock; each fault mode behaves as specified; a real-looking token is refused.

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Mock code lives in `mocks/`, never beside connector code, and is never imported by product code or put in a deployable package (NFR-INT-10).
- Synthetic data only. Mock tokens work only on mocks.
- A result from a mock is never evidence for an access rule, AI behaviour or report security (NFR-INT-11).

## Output
- The mock, its seed loader and its tests under `mocks/`.
- A filled D15 mock specification, with the list of what a person must still confirm in sandbox mode.

## Stop conditions
- The real interface for an operation cannot be found in current documentation: ask, do not guess its shape.
- A task asks the mock to hold real data, accept a real token, or be deployed with the product.

## Examples
- Good: a mail mock that returns the throttled reply with a retry time, exactly as the documented interface does, and a test proving the connector waits.
- Bad: a mail mock that returns every mailbox to any caller because "it is only a mock".
