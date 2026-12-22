---
applyTo: "tests/**,**/*.test.*,**/*_test.*,**/test_*"
---
<!-- id: A3-testing | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — testing

## Purpose
Extra rules when working on files matching `tests/**,**/*.test.*,**/*_test.*,**/test_*`. Adjust the glob to your repo layout.

## Rules
1. Each test names the requirement it proves (FR/NFR/AC ID).
2. Never weaken, skip or delete a failing test to make a build pass; stop and report.
3. Cover the unhappy paths listed in the spec's edge cases.
4. NFR tests (performance, security, accessibility) follow D05.
5. Synthetic data only: no real person, address, domain or production extract (SIM-PRN-01, SYN-SAF-01).
6. Every access rule has a test for the refusal as well as the grant.
7. A test reads as arrange, act, assert, with no hidden logic (RD-26).
8. Tests must be repeatable: no network, time or order dependence unless marked integration.

## Stop conditions
Stop and raise G01 if a task needs you to break any rule above.
