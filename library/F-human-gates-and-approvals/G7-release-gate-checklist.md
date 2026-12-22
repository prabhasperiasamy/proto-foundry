<!-- id: F-G7 | version: 2.7.0 | owner: delivery lead / change board | stage: release | status: draft -->
# G7 — Release approved

**Approver:** delivery lead / change board  **Artifacts approved:** `G7 pack`

## Entry checks
- [ ] No open Critical findings; waivers in date
- [ ] Rollback tested
- [ ] Monitoring and support ready
- [ ] Every connector going live is certified (NFR-INT-12) and, outside the MVP live set, approved (NFR-INT-02); no mock service is in the release
- [ ] Every processing location is recorded and in Australia; Graph consent matches the permission register; licence register attached
- [ ] Release notes approved
- [ ] Audit and evidence summary (F16) complete; no missing evidence left unexplained
- [ ] Approval record created from F11 with current file hashes (`python3 governance/scripts/check_gate.py --hash <files>`)

## Decision
Approve / Approve with conditions (list, owner, date) / Reject (reasons, back to stage)

## Rule
The approver is a named person, not an agent or bot account, and is not the author of the artifacts.
