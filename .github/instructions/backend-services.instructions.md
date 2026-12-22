---
applyTo: "services/**"
---
<!-- id: A3-backend-services | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — backend services

## Purpose
Extra rules when working on files matching `services/**`. The detail is in `governance/standards/backend-service-standard.md` (rules `BE-`) and `security-standard.md` (rules `SC-`). Adjust the glob to your repo layout at G3.

## Rules
1. Layers point inward: `api` → `domain` → `ports`. The domain imports no framework, vendor SDK, HTTP client or database driver (BE-03, BE-04).
2. Validate the token on every request: issuer, audience, expiry, signature (BE-08).
3. Check role, action, scope and sensitivity on the server for every request. Never trust a user ID, role or scope from the request body (BE-09).
4. Call other systems on behalf of the user so their own permissions apply. An application-only identity needs a register entry (BE-10).
5. Validate input against the contract; reject unknown fields; page every list (BE-11, BE-14).
6. Errors use the problem-details format with a correlation ID and no internal detail (BE-12).
7. Writes accept an idempotency key. Work that must not be lost goes on a queue with retry and a dead-letter store (BE-13, BE-17). A queued item holds identifiers and pointers, not a copy of record content: custom components keep no copy of business records (decision D12). A queued item holds identifiers and pointers, not a copy of record content: custom components keep no copy of business records (decision D12).
8. Secrets come from the key vault through a managed identity. Configuration comes from the environment (BE-06, BE-07).
9. Never log tokens, message bodies, opinion fields or personal contact details. Log record IDs and outcomes (BE-20).
10. Every authorisation rule has a test that proves the refusal (BE-22).

## Stop conditions
Stop and raise G01 if a task needs a new service, a new store, an application-only permission, or business logic in a controller or connector.
