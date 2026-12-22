---
applyTo: "contracts/**,specs/**/contracts/**,**/openapi*.{yml,yaml,json},services/**/api/**"
---
<!-- id: A3-api-contracts | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — api contracts

## Purpose
Extra rules when working on files matching `contracts/**,specs/**/contracts/**,**/openapi*.{yml,yaml,json},services/**/api/**`. Adjust the glob to your repo layout.

## Rules
1. The contract in `specs/<feature>/contracts/` is the source of truth; code follows it.
2. Breaking changes need a new version and an approved change request.
3. Every endpoint has auth, input limits, error model and rate limits as per NFR spec.
4. Contract tests must pass before implementation tasks are marked done.

## Stop conditions
Stop and raise G01 if a task needs you to break any rule above.
