---
applyTo: "services/**/data/**,packages/canonical-model/**,**/migrations/**,**/*.sql"
---
<!-- id: A3-data-privacy | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — data privacy

## Purpose
Extra rules when working on files matching `services/**/data/**,packages/canonical-model/**,**/migrations/**,**/*.sql`. Adjust the glob to your repo layout.

## Rules
1. Classify every new field using D06 before adding it.
2. Personal or sensitive data: minimise, mask in logs, respect retention rules in the NFR spec.
3. Schema migrations must be reversible and tested both ways.
4. No production data in tests; use generated fixtures.
5. Data location rules in the NFR spec are mandatory.

## Stop conditions
Stop and raise G01 if a task needs you to break any rule above.
