<!-- id: K-std-api | version: 2.4.0 | owner: architect | stage: plan,implement | status: draft -->
# API contract standard

## Purpose
One format and one set of conventions for every interface the hub exposes or consumes, so that contracts can be linted, mocked and tested before code exists.

Rules are **Proposed** unless a baseline ID is cited.

## Rules

| ID | Rule |
|---|---|
| API-01 | HTTP interfaces are described in OpenAPI 3.1. Event and message interfaces are described in AsyncAPI. One file per interface, in `specs/<feature>/contracts/` while the feature is open and in `contracts/` once merged. |
| API-02 | The contract is approved at G3 before any code is written against it. Code follows the contract; the contract is never regenerated from code. |
| API-03 | Every mock reads the same contract file the real system uses (SIM-MCK-01), so the mock cannot drift. |
| API-04 | Names use glossary `code_name` values. Paths are plural nouns in kebab-case; JSON fields are camelCase; dates are ISO 8601 with a time zone. |
| API-05 | Every operation states: the auth scheme and scope, input limits (length, range, page size), each response, and its rate limit. |
| API-06 | Errors use the problem-details format (RFC 9457): `type`, `title`, `status`, `detail`, plus `correlationId`. The `type` values are a fixed list in the contract. |
| API-07 | Lists are paged with a cursor. The contract sets a maximum page size. |
| API-08 | Write operations accept an `Idempotency-Key` header (BE-13). |
| API-09 | Every schema field carries its data class as an extension (`x-data-class`), taken from the canonical model (DC-03). A field with no class fails lint. |
| API-10 | Versioning: the major version is in the path (`/v1/`). Adding an optional field is not breaking. Removing or renaming a field, changing a type or tightening validation is breaking and needs a new major version and a change request. |
| API-11 | Deprecation: a deprecated operation is marked in the contract, returns a `Deprecation` header, and stays for at least `<period set at G3>` after its replacement ships. |
| API-12 | Contracts are linted in CI with a shared ruleset that checks API-04 to API-09. A lint error blocks the pull request (GTE-ARCH-03). |
| API-13 | Each contract has contract tests on both sides: the provider proves it meets the contract, and each consumer proves it uses only what the contract offers. |
| API-14 | Examples in a contract use synthetic data only and carry no real name, address or identifier. |

## Stop conditions
Code is needed before its contract is approved, a breaking change has no change request, or a field's data class is unknown.
