<!-- id: K-std-data | version: 2.7.0 | owner: architect | stage: plan,implement | status: draft -->
# Data stores, warehouse and reporting standard

## Purpose
Rules for where data lives, how it moves to a warehouse, and how reports stay inside the same access rules as the app.

Rules are **Proposed** unless a baseline ID is cited.

## Baseline position
- Dataverse holds records and SharePoint holds documents; they are the system of record (FS section 3).
- No data store, index, cache or log sits outside the client's tenant (NFR-ARC-01).
- The hub owns no other store: custom components keep no copy of business records (decision D12).
- The client's data warehouse, databases and reporting tools other than Power BI are reached through connectors (CON-24, CON-25, CON-26). Those connectors are built and tested against mocks now; going live with any of them needs the approvals in NFR-INT-02. An approved load to the client's own system is an export, not a second system of record.

## Rules

### Ownership
| ID | Rule |
|---|---|
| DS-01 | Each attribute has one master system, recorded in `governance/semantics/system-of-record-matrix.yaml`. Every other copy is read-only and says where it came from. |
| DS-02 | The canonical model in `packages/` is owned by the product owner (meaning) and the architect (shape). Every field carries a data class (DC-03). |
| DS-03 | The hub does not master data that another system owns. It stores a reference and reads the value when needed. |

### Databases
| ID | Rule |
|---|---|
| DS-04 | A new store is proposed by ADR. The ADR states why Dataverse or SharePoint cannot hold the data, the region, the backup and restore method, and the retention rule. |
| DS-05 | Access is by managed identity. No connection string with a password; no shared database user. |
| DS-06 | Every schema change is a migration script in version control, reversible, and tested forward and back. Never change a schema by hand. |
| DS-07 | Queries use parameters. Never build a query by joining strings. |
| DS-08 | Personal and opinion fields are encrypted at rest and masked in logs; column-level access matches FS-ACC-05. |
| DS-09 | Deletes are soft unless the records rules say otherwise; disposal follows the approved step in NFR-DAT-05. A legal hold stops disposal (NFR-DAT-04). |
| DS-10 | Audit history is kept seven years and cannot be edited by any hub role (NFR-DAT-01, NFR-DAT-02). |

### Warehouse and data movement
| ID | Rule |
|---|---|
| DS-11 | A load to a warehouse is an integration: it has a catalogue entry, a contract, a connector and an owner. |
| DS-12 | Loads carry scope and sensitivity with every row, so the warehouse can apply the same access rules. A row with no scope is rejected. |
| DS-13 | Restricted records and opinion fields leave the hub only if the catalogue entry for the target allows that data class (IA-16). The default is that they do not. |
| DS-14 | Loads are incremental (change tracking or delta), safe to re-run, and reconciled: row counts and checksums are compared and the result is logged. |
| DS-15 | Every warehouse table records its source record ID and load time, so any reported number can be traced back to hub records. |
| DS-16 | The warehouse and its compute run in an Australian region. |

### Reporting
| ID | Rule |
|---|---|
| DS-17 | A report applies the viewer's scope and sensitivity through row-level security or the access method chosen for FS-RPT-04 (MS-24). It is tested with the ring-fencing test pack (NFR-RF-01). |
| DS-18 | Measures are defined once, in a shared semantic model, with the definition and owner written down. Two reports never compute the same measure two ways. |
| DS-19 | Exports from a report follow the export right and are logged; bulk export alerts above the threshold (NFR-SEC-D05). |
| DS-20 | Standard dashboards render within 10 seconds with security applied (NFR-PERF-04). |

### Test data
| ID | Rule |
|---|---|
| DS-21 | Development and test stores hold synthetic or masked data only (NFR-SEC-D07). Production data is never copied to Development (NFR-ARC-04). |

## Stop conditions
A task needs a store outside the client tenant, a schema change with no migration, a load without scope and sensitivity, or real data in a non-production store.
