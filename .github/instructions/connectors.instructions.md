---
applyTo: "connectors/**"
---
<!-- id: A3-connectors | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — connectors

## Purpose
Extra rules when working on files matching `connectors/**`. The detail is in `governance/standards/connector-framework-standard.md` (rules `CF-`) and `integration-architecture-standard.md` (rules `IA-`). Adjust the glob to your repo layout at G3.

## Rules
1. The target system has an entry and a connector ID in `governance/semantics/integration-catalogue.yaml` before any code is written (IA-04). Every backend there gets a real connector and a mock service; build the connector against its mock.
2. A connector implements the domain's port. Inputs and outputs are canonical-model types; vendor types never leave the connector (CF-01, CF-02).
3. Mapping lives in `mapping.ts` and follows the reviewed `mapping.md` (CF-03).
4. A connector holds no business rule and no access decision (CF-04).
5. Work in `simulated` mode only. Never set a connector to `live`, and never call a production endpoint (CF-12, agent authority matrix).
6. Credentials come from the key vault, including in simulated mode (CF-05).
7. Drop any field whose data class the target may not receive, and log that you did (CF-09).
8. Map every failure to the shared error taxonomy. Honour `Retry-After`; back off with jitter; cap retries; use the circuit breaker (CF-08, IA-09, IA-10).
9. The same contract tests pass in simulated mode (run by you) and in sandbox mode (run by a person, where a sandbox exists). Test all five fault modes: down, slow, throttled, bad data, duplicate (CF-13, CF-14).
10. No connector to operational technology, energy-market, customer, billing or metering systems, ever (IA-06).

## Stop conditions
Stop and raise G01 if the target has no catalogue entry, a task needs sandbox or live mode or real data, or a business rule would have to go inside the connector.
