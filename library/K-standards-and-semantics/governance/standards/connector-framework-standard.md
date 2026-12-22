<!-- id: K-std-connector | version: 2.7.0 | owner: architect | stage: plan,implement | status: draft -->
# Connector framework standard

## Purpose
Every external system is reached through a connector with the same shape, so that one connector can be swapped for a simulated one by a setting, and a developer who has read one connector can read them all.

Rules are **Proposed** unless a baseline ID is cited. The scope is set by the Integration Simulation Specification v1.5 (draft): a real connector is built for each of the 26 backends in its section 3.2, and a mock service is built for each one, including Microsoft 365, for MVP and pilot development and integration testing. `governance/semantics/integration-catalogue.yaml` lists them. Where a flow makes the call, a Power Platform custom connector follows the same rules (SIM-MCK-03).

## What a connector is
A small module in `connectors/<system>/` that turns hub requests into calls on one external system and turns the replies into the hub's canonical model. It holds no business rules.

## Modes

| Mode | Talks to | Data | Used for |
|---|---|---|---|
| `simulated` | A mock service that reads the same OpenAPI file and seed files. Every backend has one, Microsoft services included | Synthetic only | Local development with no tenant, and the simulated test suite on every change |
| `sandbox` | A real test system: the UST simulation tenant for Microsoft services, a vendor's test system for others | Synthetic only | The sandbox test suite (nightly and each release candidate), platform-behaviour checks, the showcase |
| `live` | The real system | Real | Client environments only. Never from an agent session or a developer machine |

The mode is one setting per connector per environment (SIM-PRN-04). Code never branches on the mode outside the connector's factory.

## Rules

### The interface
| ID | Rule |
|---|---|
| CF-01 | Each connector implements the port defined by the domain, plus the common operations: `health()`, `capabilities()` and a typed error for every failure. |
| CF-02 | Inputs and outputs are canonical-model types. Vendor types never leave the connector. |
| CF-03 | Mapping lives in one place per connector (`mapping.ts`) and follows the field-level mapping spec in `governance/semantics/`. |
| CF-04 | A connector holds no business rule, no access decision and no state between calls other than tokens and paging cursors. |

### Auth and secrets
| ID | Rule |
|---|---|
| CF-05 | In sandbox and live mode the connector gets credentials from the key vault through a managed identity. In simulated mode it gets a made-up key from a local secret store that stands in for the vault, so the same code path runs with no tenant (SIM-MCK-04). Nothing is hard-coded in any mode. |
| CF-06 | For user-driven calls the connector uses the user's delegated identity, so the target applies the user's own permissions. |

### Behaviour
| ID | Rule |
|---|---|
| CF-07 | Rate limits from the integration catalogue are enforced in the connector, not left to the target. |
| CF-08 | Errors map to one shared taxonomy: `unauthorised`, `forbidden`, `not_found`, `conflict`, `throttled`, `unavailable`, `timeout`, `bad_data`, `duplicate`. Callers never parse vendor error text. |
| CF-09 | Before sending, the connector drops any field whose data class the target is not allowed to receive (IA-16), and logs that it did. |
| CF-10 | Time-out, retry with back-off, and circuit breaker follow IA-09 and IA-10, with values from the catalogue. |
| CF-11 | Each call emits a span and metrics: target, operation, outcome, duration, retry count. No payloads in telemetry. |
| CF-12 | Each connector records where its target processes data. A target outside Australia cannot be set to `live` (GTE-RES-01). |

### Simulation
| ID | Rule |
|---|---|
| CF-13 | The simulated connector and the live one pass the **same** contract tests (parity). A behaviour that exists only in the mock is a defect. |
| CF-14 | Mocks offer the fault modes in SIM-MCK-05: down, slow, throttled, bad data, duplicate. Each has a test. |
| CF-15 | Mocks keep a request log and a reset endpoint (SIM-MCK-06), and return synthetic data only (SIM-PRN-01). |
| CF-16 | What the simulation cannot prove about a connector is listed in its specification and tested later in the client environment (SIM-PRN-09). |

### Mock services
| ID | Rule |
|---|---|
| CF-17 | Every connector has a mock service, ready before the feature that needs it is built (SIM-MCK-13). The connector is production code; the mock is test code, kept in a separate folder, and never deployed to a client (SIM-CON-10, NFR-INT-10). |
| CF-18 | All mocks start with one command, with no tenant and no internet access (SIM-MCK-14). A developer or an agent never needs a tenant credential to build or test a connector. |
| CF-19 | A Microsoft mock uses the same addresses, field names, paging and error format as the documented interface for the operations it copies, so the connector needs no change between modes (SIM-M365-01). |
| CF-20 | Mock tokens work only on mocks; a real token is refused by a mock (SIM-M365-04). |
| CF-21 | A mock applies a copy of the access rules for early warning. Evidence for access rules, AI behaviour, report security and platform limits comes from real services only (NFR-INT-11). Never cite a simulated run as proof of ring-fencing. |
| CF-22 | When the same contract test differs between simulated and sandbox mode, fix the mock, not the test (SIM-M365-06). |

## Connector certification checklist
A connector may be switched to `live` only when a person has ticked every line. The record is the connector specification (template D11).

- [ ] Entry in `integration-catalogue.yaml` complete, with owner, data classes and residency
- [ ] Approvals for the target system recorded (NFR-INT-02 for anything outside Microsoft 365)
- [ ] Contract file approved and lint clean
- [ ] Mapping spec reviewed by the data owner
- [ ] Parity tests pass in `simulated` and `sandbox`
- [ ] All five fault modes tested; no item lost on failure (NFR-INT-03)
- [ ] Permissions are least privilege and listed in the permission register
- [ ] Classification filter tested: a restricted field is not sent
- [ ] Telemetry visible with the correlation ID end to end
- [ ] Rate-limit headroom shown (NFR-PERF-10)
- [ ] Threat model updated; security lead has reviewed
- [ ] Run book covers: how to tell it is down, what the hub does meanwhile, how to replay failed items

## Stop conditions
A task needs `live` mode, real data in a mock, a business rule inside a connector, or a target with no catalogue entry.
