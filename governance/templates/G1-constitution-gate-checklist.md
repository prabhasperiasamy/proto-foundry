<!-- id: F-G1 | version: 2.7.0 | owner: tech-lead + architect | stage: constitution | status: draft -->
# G1 — Constitution approved

**Approver:** tech-lead + architect  **Artifacts approved:** `.specify/memory/constitution.md`

## Entry checks
- [ ] E00 constitution review has no Critical findings
- [ ] Every principle is testable and has a source
- [ ] Non-negotiables present (human gates, readable code for the human pair, test-first with synthetic data, security, privacy, one access rule on every surface, data location, system of record, a real connector and a mock for every backend, cost, AI use)
- [ ] Each principle names its gate control (`GTE-…`); standards, registers and the agent inventory approved by their owners
- [ ] Amendment process defined
- [ ] Security lead consulted
- [ ] Approval record created from F11 with current file hashes (`python3 governance/scripts/check_gate.py --hash <files>`)

## Decision
Approve / Approve with conditions (list, owner, date) / Reject (reasons, back to stage)

## Rule
The approver is a named person, not an agent or bot account, and is not the author of the artifacts.
