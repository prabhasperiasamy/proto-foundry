<!-- id: D14 | version: 2.4.0 | owner: compliance-owner | stage: plan,implement | status: draft -->
# Ring-fencing and data residency assessment — `specs/<NNN>/ring-fencing-residency.md`

Fill-in template. An agent may draft sections 1 to 4 as findings with evidence. It never states that an obligation is met; the compliance owner decides in section 5.

## 1. Surfaces
Every place a record from this feature can be seen, sent or stored.
| Surface (screen, list, search, direct link, document, report, export, notification, feed, AI answer) | Role | Action | Scope | Sensitivity | Column security | Refusal test (name) |
|---|---|---|---|---|---|---|

## 2. Leak checks
| Check | Result | Evidence |
|---|---|---|
| Counts, totals and "n more" hints do not reveal hidden records | | |
| Error messages do not confirm a hidden record exists | | |
| Search suggestions and recent items respect access | | |
| AI answers cite only records the user may open (FS-ACC-06) | | |
| Administrators and support staff gain no standing access (NFR-RF-03) | | |
| Access log and "who saw what" report cover the new records (NFR-RF-05) | | |

## 3. Where the data goes
| Component, store, log, SaaS product or model | Catalogue or radar entry | Data classes | Processing location | In Australia? |
|---|---|---|---|---|

## 4. Findings
| ID | Severity | Finding | Requirement ID | Evidence |
|---|---|---|---|---|

## 5. Decision (compliance owner only)
- Ring-fencing rules version used:
- Obligations considered (REG IDs):
- Conditions:
- Decision: Accepted / Accepted with conditions / Not accepted
- Name and date:
