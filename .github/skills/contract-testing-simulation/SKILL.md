---
name: contract-testing-simulation
description: "Write or review contract tests, mocks, fault-injection tests or simulation scenarios for an integration. Use it whenever a task mentions an OpenAPI or AsyncAPI file, a mock, a fixture, Pact, Dev Proxy, throttling or failure tests, 'what if the system is down', or parity between simulated and real systems."
license: Proprietary
---
<!-- id: J-skill-contract-testing-simulation | version: 2.7.0 | owner: qa-lead | stage: plan,tasks,implement | status: draft -->
# Contract testing and simulation

## Why this matters
The simulation is only worth trusting if the mock and the real system obey the same contract. Fault tests are where 'never lose an item' is actually proved.

## When to use
- A task adds or changes an interface, a mock or a scenario.
- A plan needs the test approach for an integration.

## Inputs
- `governance/standards/api-contract-standard.md` (rules `API-`)
- `governance/standards/connector-framework-standard.md` (CF-13 to CF-16)
- Integration Simulation Specification sections 5, 7 and 9
- The contract files in `specs/<feature>/contracts/` or `contracts/`

## Procedure
1. Lint the contract. Fix the contract, not the lint rule (API-12).
2. Point the mock at the same contract file (SIM-MCK-01).
3. Write the provider test (the service meets the contract) and the consumer test (the caller uses only what the contract offers) (API-13).
4. Run the same connector tests in `simulated` and, where one exists, `sandbox`. A difference is a defect in the mock (CF-13).
5. Add one test per fault mode: down, slow, throttled, bad data, duplicate. Assert that no item is lost and the user is told (SIM-MCK-05, NFR-INT-03).
6. For Microsoft 365 calls, add a throttled run with Dev Proxy or the mock hub (MS-31).
7. Name each test with the `SIM-`, `FS-` or `NFR-` ID it proves.
8. List what the simulation cannot prove for this integration (SIM-PRN-09).

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Synthetic data only.
- When simulated and sandbox results differ, fix the mock, not the test (CF-22). Never change a mock only to make a failing connector pass.

## Output
- Contract, parity and fault tests; an updated scenario file if needed; the list of limits.

## Stop conditions
- The contract is not approved, or the mock and the contract disagree.

## Examples
- Good: A throttled-mode test asserting the connector waits for `Retry-After` and the item is saved once.
- Bad: A mock that returns fields the contract does not define.
