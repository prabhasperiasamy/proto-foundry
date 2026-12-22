<!-- id: F-G3 | version: 2.7.0 | owner: architect | stage: plan | status: draft -->
# G3 — Plan and design approved

**Approver:** architect  **Artifacts approved:** `specs/<NNN>/plan.md, data-model.md, contracts/**, threat-model.md, architecture/**, cost-model.md, connector specifications, privacy-assessment.md and ring-fencing-residency.md where flagged, docs/adr/*, proposed change to docs/architecture/architecture.md`

## Entry checks
- [ ] E02, E03, E04, E07, E12, E14 reviews, and E13 and E09 where they apply: no Critical findings
- [ ] Architecture views and a sequence diagram for each integration flow are present
- [ ] Every integration names its connector; every direct call meets NFR-INT-06; every connector has a specification and a mock (existing or tasked)
- [ ] Every component has a processing location in Australia; no new Graph permission without a register entry
- [ ] Constitution Check complete; waivers approved
- [ ] Every FR/NFR mapped to design
- [ ] NFR verification plan and test strategy agreed
- [ ] Cost and run impact accepted
- [ ] Approval record created from F11 with current file hashes (`python3 governance/scripts/check_gate.py --hash <files>`)

## Decision
Approve / Approve with conditions (list, owner, date) / Reject (reasons, back to stage)

## Rule
The approver is a named person, not an agent or bot account, and is not the author of the artifacts.
