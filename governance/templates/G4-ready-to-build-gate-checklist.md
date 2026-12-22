<!-- id: F-G4 | version: 2.0.0 | owner: tech-lead | stage: ready-to-build | status: draft -->
# G4 — Ready to build

**Approver:** tech-lead  **Artifacts approved:** `specs/<NNN>/tasks.md, analysis-report.md`

## Entry checks
- [ ] `/speckit.analyze` has no Critical findings
- [ ] Traceability check passes (no orphan FR/NFR or tasks)
- [ ] Tasks small, ordered, test-first
- [ ] Closing tasks for NFR, security, run book, rollback present
- [ ] Approval record created from F11 with current file hashes (`python3 governance/scripts/check_gate.py --hash <files>`)

## Decision
Approve / Approve with conditions (list, owner, date) / Reject (reasons, back to stage)

## Rule
The approver is a named person, not an agent or bot account, and is not the author of the artifacts.
