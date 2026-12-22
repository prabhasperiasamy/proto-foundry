<!-- id: K-std-integration | version: 2.7.0 | owner: architect | stage: plan | status: draft -->
# Integration architecture standard

## Purpose
One way to decide how the frontend reaches each backend, and one set of patterns for errors, retries, paging and versioning.

Rules are **Proposed** unless a baseline ID is cited.

## The three patterns

| Pattern | What it is | Use it when |
|---|---|---|
| **Direct call** | The browser calls a service with the signed-in user's own delegated token | The target accepts browser calls, needs no secret, and returns only what that user may see |
| **Backend-for-frontend (BFF)** | The browser calls our service, which calls the target | The call needs a secret, joins several sources, reshapes data, or must enforce hub access rules |
| **Connector** | A module behind a fixed interface that talks to one external system; called by a service, never by the browser | Every backend. Each has one connector, with a mock for simulated mode |

## Decision matrix (IA-01)

Answer each question for every integration touchpoint in the plan. **Any "yes" in the right-hand column rules out a direct call.**

| Question | If yes |
|---|---|
| Does the call need a client secret, certificate, API key or application-only permission? | BFF + connector |
| Must hub access rules (scope, sensitivity, column security) be applied to the result? | BFF + connector |
| Is the token audience anything other than the service being called? | BFF + connector |
| Does the response join or reshape data from more than one system? | BFF |
| Does the target throttle, so that calls need batching, caching or back-off shared across users? | BFF + connector |
| Is the data classed Sensitive or higher, or ring-fenced? | BFF + connector |
| Is the target a SaaS product, warehouse, database or reporting tool? | BFF + connector |
| None of the above, the target is a Microsoft service the user already has rights to, and all four conditions of NFR-INT-06 hold | Direct call is allowed. List it in the plan, record the scope in the Graph permission register, and keep the code in `apps/web/src/shared/direct/` |

The plan records the answer in its integration decision table, with the rule ID. The default, when unsure, is BFF + connector.

## Rules

| ID | Rule |
|---|---|
| IA-01 | Every touchpoint is decided with the matrix above and justified in `plan.md`. |
| IA-02 | Ports and adapters: domain code depends on an interface (the port); the connector is the adapter. No vendor SDK outside a connector. |
| IA-03 | Contract first: the OpenAPI or AsyncAPI file is approved before code (`api-contract-standard.md`). |
| IA-04 | Every external system has an entry in `governance/semantics/integration-catalogue.yaml` before any code is written for it. |
| IA-05 | Live integration at MVP is limited to Microsoft 365 services (NFR-INT-01). A connector is still built and proven against a mock for every backend in the integration catalogue (NFR-INT-07); switching one to live for any other system needs the approvals in NFR-INT-02 first. |
| IA-06 | No integration with operational technology or energy-market systems, by any route (`REG-010`). |
| IA-07 | Synchronous calls are for reads a user is waiting on. Anything that can take more than a few seconds, or must not be lost, is asynchronous: accept, queue, process, notify. |
| IA-08 | Every asynchronous flow is safe to run twice (idempotent) and reports failures (NFR-INT-03). |
| IA-09 | Retries: only for errors that can succeed later (time-outs, HTTP 429, 502, 503, 504). Honour `Retry-After`. Back off with random jitter. Cap the attempts. Never retry a 4xx other than 429. |
| IA-10 | Each connector has a circuit breaker. When it opens, the hub degrades as the plan says and keeps working for manual entry, search and dashboards (NFR-AVL-10). |
| IA-11 | Stay within platform request limits with 50% headroom at peak (NFR-PERF-10). The plan shows the sum. |
| IA-12 | Cache only what the plan names, never across users, and never data the user's access could change for. State the maximum age. |
| IA-13 | Paging uses the target's cursor or delta token where one exists. No "fetch everything then filter". |
| IA-14 | Interfaces are versioned. A breaking change is a new version plus a change request. |
| IA-15 | One correlation ID travels the whole path and is sent to the target where the target accepts one. |
| IA-16 | Data crossing a boundary is filtered by classification first: a connector sends a field to a target only if the target's entry in the integration catalogue allows that data class. |
| IA-17 | Each flow has a sequence diagram showing the happy path, sign-in, throttling, retry and failure (template D10). |
| IA-18 | Direct calls are few and listed (SIM-DIR-01). Each is tested against the mock of that Microsoft service in simulated mode, against the real service in sandbox mode, and with injected throttling and errors (SIM-DIR-02). The web app can reach no connector target directly (SIM-DIR-03), and a user sees the same records by either path (SIM-DIR-04). |
| IA-19 | Every connector runs in three modes chosen by a setting: simulated, sandbox and live (NFR-INT-05). Live is set only by a person, only in a client environment, and only after certification (NFR-INT-12). |
| IA-20 | The hub sends nothing to a person or organisation outside the client on its own (NFR-INT-13). |

## Stop conditions
A touchpoint has no catalogue entry, the matrix gives no clear answer, or a task needs sandbox or live use of a system (building and testing against its mock is always allowed).
