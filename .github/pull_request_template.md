## Stage and gate
- Feature: `NNN-name`   Stage: specify / plan / tasks / implement / converge   Gate requested: G#
- Prepared by: person / agent (name the agent and session)

## What changed
- Files:
- Trace IDs:

## How to read this change
- Read the files in this order:
- Decisions worth a second look:

## Evidence
- [ ] Gate check passed (`check_gate.py`)
- [ ] Traceability passed (`check_traceability.py`)
- [ ] Build, tests, lint, type check, security scan green
- [ ] Residency and Graph scope checks green (`check_residency.py`, `check_graph_scopes.py`)
- [ ] No new dependency, permission, region, connector or cost without its approval record
- [ ] Gate pack: `governance/packs/<feature>/G#-pack.md`
- [ ] Independent review(s) attached (E##)

## For the human developer on the pair
- [ ] I have read every line and can explain this change (an agent never ticks this)

## For the human approver
- [ ] I am not the author of these changes
- [ ] I have read the gate pack and the diff
- [ ] Approval record added/updated with current hashes (for G0–G4, G6, G7). For G5 the approval is this pull request's review by the code owner
