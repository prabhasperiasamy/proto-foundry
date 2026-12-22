---
name: data-warehouse-reporting
description: "Plan or build a database, schema migration, warehouse load, report, dashboard or measure. Use it whenever a task mentions SQL, a migration, a table outside Dataverse, an extract or load, a warehouse, analytics, a dashboard, a KPI, row-level security or reconciliation. Covers system of record, reversible migrations, loads that carry scope and sensitivity, reconciliation and one definition per measure."
license: Proprietary
---
<!-- id: J-skill-data-warehouse-reporting | version: 2.7.0 | owner: architect | stage: plan,implement | status: draft -->
# Data stores, warehouse and reporting

## Why this matters
A copy of data outside the hub escapes the hub's access rules unless scope and sensitivity travel with every row. Reports are also where executives form views, so a number must trace back to the records behind it.

## When to use
- A task touches `warehouse/`, `reporting/`, migrations or SQL.
- A plan adds a store, a load or a measure.

## Inputs
- `governance/standards/data-stores-warehouse-reporting-standard.md` (rules `DS-`)
- `governance/semantics/system-of-record-matrix.yaml`
- `governance/standards/data-classification-privacy-standard.md`
- Functional Specification section 6.12 (dashboards)

## Procedure
1. Find the master system for each attribute involved. The hub stores a reference to data it does not master (DS-01, DS-03).
2. For a store the hub itself would own: stop and draft the ADR (DS-04); custom components keep no copy of business records (decision D12). The client's warehouse, database and reporting tool are reached through connectors CON-24, CON-25 and CON-26, which are built and tested against their mocks.
3. For a schema change: write the migration and its reverse, and test both (DS-06).
4. For a load: define the contract, carry scope, sensitivity, source record ID and load time on every row, exclude classes the target may not receive, and reconcile counts (DS-12 to DS-15).
5. For a report: apply row-level security and add the report to the ring-fencing test pack (DS-17).
6. For a measure: check the shared semantic model first; define it once with an owner (DS-18).
7. Test with synthetic data at year-3 volumes where performance matters (NFR-PERF-04, NFR-PERF-09).

## Rules
- Follow the constitution and `governance/harness/guardrails.md`. This skill does not add permissions.
- Use terms from `governance/harness/glossary.yaml`.
- No real data in any non-production store.
- Never build a query by joining strings.

## Output
- Migrations, load code, report or model changes and tests.
- A reconciliation result for the gate pack.

## Stop conditions
- A store outside the client tenant, a live load to a warehouse that is not approved, or a report that would bypass access rules.

## Examples
- Good: A load that rejects rows with no scope and logs the count rejected.
- Bad: A dashboard that reads all rows and hides restricted ones with a visual filter.
