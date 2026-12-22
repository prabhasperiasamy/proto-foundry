<!-- id: F-G0 | version: 2.7.0 | owner: product-owner | stage: baseline | status: draft -->
# G0 — Baseline approved

**Approver:** product-owner  **Artifacts approved:** `governance/baseline/*.md, BASELINE-MANIFEST.md`

## Entry checks
- [ ] E00 baseline review has no Critical findings
- [ ] No input is still marked draft or unapproved by its owner
- [ ] Every input (business intent and the functional, non-functional, integration simulation and synthetic data specifications) versioned, owned and hashed in the manifest
- [ ] Each specification names the current version of its companions; no known conflict between them is left unrecorded
- [ ] Requirement IDs unique and stable
- [ ] Known gaps and conflicts listed with owners
- [ ] Scope of first release agreed
- [ ] Approval record created from F11 with current file hashes (`python3 governance/scripts/check_gate.py --hash <files>`)

## Decision
Approve / Approve with conditions (list, owner, date) / Reject (reasons, back to stage)

## Rule
The approver is a named person, not an agent or bot account, and is not the author of the artifacts.
