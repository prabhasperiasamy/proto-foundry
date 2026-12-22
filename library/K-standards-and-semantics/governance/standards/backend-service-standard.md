<!-- id: K-std-backend | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Backend service standard

## Purpose
Rules for custom services in `services/`, including the backend-for-frontend (BFF). A custom service exists only where a Microsoft 365 or Power Platform feature cannot meet the requirement (NFR-MNT-02: custom code kept to a minimum).

Rules are **Proposed** unless a baseline ID is cited.

## Rules

### When to build a service
| ID | Rule |
|---|---|
| BE-01 | Before proposing a service, the plan states which supported platform feature was considered and why it does not fit. The decision is an ADR. |
| BE-02 | Every service runs in an Australian region inside the client's environment (NFR-ARC-01, NFR-ARC-02). A service that would hold data outside the client tenant needs a baseline change first. |

### Shape of a service
| ID | Rule |
|---|---|
| BE-03 | Three layers, with imports pointing inward only: **api** (HTTP, validation, auth) → **domain** (business rules, no framework or vendor imports) → **ports** (interfaces). Connectors implement the ports. |
| BE-04 | The domain layer never imports a vendor SDK, an HTTP client or a database driver. That is what makes it testable and readable. |
| BE-05 | All services start from one template: same folder layout, same logging, same error handling, same health endpoints. |
| BE-06 | Configuration comes from the environment. Nothing differs between environments except settings (SIM-PRN-03, SIM-PRN-04). |
| BE-07 | Secrets come from the key vault through a managed identity (NFR-SEC-A06). None in code, config files, logs or examples. |

### Requests
| ID | Rule |
|---|---|
| BE-08 | Every endpoint validates the token: issuer, audience, expiry and signature. The audience is this service, never Microsoft Graph. |
| BE-09 | Authorisation is checked in the service on every request: role, action, scope and sensitivity (FS-ACC-01 to 04). Never trust a role, scope or user ID sent in the request body. |
| BE-10 | When a service calls another system for a user, it uses the on-behalf-of flow so the user's own permissions apply (NFR-AI-05, NFR-SEC-A07). An application-only identity is used only for jobs with no user, and each one is listed in the Graph permission register. |
| BE-11 | Validate every input against the contract at the edge. Reject unknown fields. Set size limits. |
| BE-12 | Errors follow the problem-details format (RFC 9457), with a stable `type`, a correlation ID and no internal detail (API-06). |
| BE-13 | Write operations accept an idempotency key, so a retry never creates a duplicate (NFR-INT-03). |
| BE-14 | Lists are paged; no endpoint returns an unbounded set. |

### Reliability
| ID | Rule |
|---|---|
| BE-15 | Each service has a liveness and a readiness endpoint. Readiness reports the state of each dependency without leaking detail. |
| BE-16 | Calls to other systems go through a connector, with a timeout, bounded retries with back-off, and a circuit breaker (CF-10). |
| BE-17 | Work that can fail and must not be lost goes on a queue and is retried; a failed item ends in a dead-letter store and raises an alert (NFR-AVL-11). |
| BE-18 | When a dependency is down the service degrades as the plan says, and tells the caller. It never returns stale data as fresh. |

### Logging and audit
| ID | Rule |
|---|---|
| BE-19 | Structured logs with one correlation ID carried from the browser through every service and connector to the target system (QP-25). |
| BE-20 | Never log tokens, secrets, message bodies, opinion fields or personal contact details. Log the record ID and the outcome. |
| BE-21 | Security events in NFR-SEC-L01 are written to the audit log: record access, change, export, permission change, admin action, AI query. |

### Tests
| ID | Rule |
|---|---|
| BE-22 | Domain rules have unit tests that need no network. Each endpoint has a contract test. Each authorisation rule has a test that proves the refusal. |
| BE-23 | Follow `code-readability-standard.md`. |

## Stop conditions
A task needs a new service not in the approved plan, a store outside the client tenant, an application-only permission not in the register, or business logic placed in a connector or controller to save time.
