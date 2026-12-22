<!-- id: F-G5 | version: 2.7.0 | owner: code owner | stage: change-review | status: draft -->
# G5 — Pull request approved

**Approver:** code owner  **Artifacts approved:** `PR diff`

## Entry checks
- [ ] CI green: build, test, lint, type check, scan, gate check, traceability, residency, Graph scopes
- [ ] E06 reviewed; E03 for sensitive paths, E05, E07, E08 for screens, E09 for AI, E12 for connectors and mocks, E13 for data access, E14 for infrastructure cost
- [ ] The code is readable: the readability check is green, the pull request has a "How to read this change" note, and the human developer on the pair has ticked that they can explain the change
- [ ] Connectors ran in simulated mode only; no mock code in a deployable package; no connector set to live
- [ ] Only the listed tasks changed; no protected files
- [ ] Evidence attached in G5 pack
- [ ] Approval record created from F11 with current file hashes (`python3 governance/scripts/check_gate.py --hash <files>`)

## Decision
Approve / Approve with conditions (list, owner, date) / Reject (reasons, back to stage)

## Rule
The approver is a named person, not an agent or bot account, and is not the author of the artifacts.
