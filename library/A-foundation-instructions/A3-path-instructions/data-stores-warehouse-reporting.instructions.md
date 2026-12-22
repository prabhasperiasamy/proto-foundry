---
applyTo: "warehouse/**,reporting/**,**/migrations/**,**/*.sql,**/*.pbip,**/*.tmdl"
---
<!-- id: A3-data-stores-warehouse-reporting | version: 2.7.0 | owner: tech-lead | stage: plan,implement | status: draft -->
# Path rules — data stores, warehouse and reporting

## Purpose
Extra rules when working on files matching `warehouse/**,reporting/**,**/migrations/**,**/*.sql,**/*.pbip,**/*.tmdl`. The detail is in `governance/standards/data-stores-warehouse-reporting-standard.md` (rules `DS-`). These rules add to `data-privacy.instructions.md`. Adjust the glob to your repo layout at G3.

## Rules
1. Check `governance/semantics/system-of-record-matrix.yaml`: the hub does not master data another system owns (DS-01, DS-03).
2. Custom components keep no copy of business records (decision D12). A new store needs an approved ADR first, and no store sits outside the client's environment (DS-04).
3. Every schema change is a reversible migration script, tested both ways. Never run one against a shared or production store (DS-06).
4. Queries use parameters; never join strings into a query (DS-07).
5. Access by managed identity; no connection string with a password (DS-05).
6. Every row loaded to a warehouse carries scope, sensitivity, source record ID and load time. A row with no scope is rejected (DS-12, DS-15).
7. Restricted records and opinion fields are not loaded unless the catalogue entry for the target allows that class (DS-13).
8. Loads are incremental, safe to re-run and reconciled (DS-14).
9. Reports apply the viewer's scope and sensitivity and are covered by the ring-fencing test pack (DS-17).
10. Define each measure once, in the shared semantic model (DS-18).

## Stop conditions
Stop and raise G01 if a task needs a new store, real data in a non-production store, or a report that bypasses row-level security.
