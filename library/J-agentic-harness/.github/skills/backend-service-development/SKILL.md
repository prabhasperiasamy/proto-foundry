---
name: backend-service-development
description: "Plan or build a custom backend service or the backend-for-frontend under services/: endpoints, domain rules, token validation, authorisation on every request, on-behalf-of calls, idempotency, queues, health checks and audit logging. Use it whenever a task mentions an API, endpoint, service, BFF, middleware, background job or server-side rule, and whenever someone proposes a new service."
license: Proprietary
---
<!-- id: J-skill-backend-service-development | version: 2.5.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Backend service development

## Why this matters
The service is where access is actually enforced. Custom code is also meant to stay small in this product, so each service has to earn its place and keep its rules where they can be tested without a network.

## When to use
- A task touches `services/`.
- A plan proposes a new service or endpoint.

## Inputs
- `governance/standards/backend-service-standard.md` (rules `BE-`)
- `governance/standards/security-standard.md` (rules `SC-`)
- The feature's contracts and `data-model.md`
- Functional Specification section 4 (access model)

## Procedure
1. Confirm the service is in the approved plan. If it is new, the plan needs an ADR saying which platform feature was considered and why it does not fit (BE-01).
2. Start from the service template. Keep the three layers: `api`, `domain`, `ports` (BE-03, BE-05).
3. Write the domain rule and its unit test first; no framework or vendor import in the domain (BE-04).
4. Add the endpoint from the contract: validate the token, check role, action, scope and sensitivity, validate input (BE-08, BE-09, BE-11).
5. Reach other systems only through a port implemented by a connector, on behalf of the user (BE-10, BE-16).
6. Return problem-details errors; accept an idempotency key on writes; page lists (BE-12 to BE-14).
7. Add structured logs with the correlation ID, and the audit events the NFRs require (BE-19, BE-21).
8. Test: unit, contract, and one refusal test per authorisation rule (BE-22).

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- Authorisation is decided on the server, every request.
- Secrets come from the key vault through a managed identity.

## Output
- Service code and tests.
- Updated contract tests and, for a new dependency, the degradation row for the plan.

## Stop conditions
- A new service, store, dependency or application-only permission is needed and is not approved.

## Examples
- Good: A domain function `canExport(user, record)` with tests for the grant and the refusal.
- Bad: Filtering restricted records in the controller after reading everything with a system identity.
