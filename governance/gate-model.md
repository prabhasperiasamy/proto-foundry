# Gate model — who approves what

| Gate | After stage(s) | What is approved | Approver (accountable) | Must consult | Agent autonomy before gate |
|---|---|---|---|---|---|
| **G0** Baseline | Intake | Exact versions of every input in the manifest: business intent and the four specifications | Product owner | Sponsor, architect | Read and summarise only |
| **G1** Constitution | `/speckit.constitution` | Project principles and non-negotiables | Tech lead + architect | Security lead | Draft only |
| **G2** Specification | `/speckit.specify`, `/speckit.clarify` | `spec.md` per feature, trace to baseline | Product owner | Business SMEs, QA lead | Draft in feature folder |
| **G3** Plan & design | `/speckit.plan`, `/speckit.checklist` | `plan.md`, data model, contracts, ADRs, threat model, NFR plan, architecture views and sequence diagrams, connector specifications, cost model, and the privacy and ring-fencing assessments where flagged | Architect | Security lead, tech lead | Draft in feature folder |
| **G4** Ready to build | `/speckit.tasks`, `/speckit.analyze` | `tasks.md`, analysis report with no open critical findings | Tech lead | QA lead | Draft in feature folder |
| **G5** Change review | `/speckit.implement` (each PR) | Code, tests, evidence per PR | Code owner (human) | Security lead for sensitive paths | Edit code in feature branch; never merge |
| **G6** Convergence | `/speckit.converge` | Built = specified; open gaps accepted or scheduled | Product owner + tech lead | QA lead | Append gap tasks only |
| **G7** Release | Release | Go-live readiness, rollback, run book | Delivery lead / change board | Ops, security | Prepare pack only |

## Rules that apply to every gate
- **Agents never approve.** Approval is a human pull-request review plus an approval record in `governance/approvals/`.
- **Approval is bound to content.** Each record stores the SHA-256 of the files approved. If a file changes afterwards, CI marks the approval stale and blocks the next stage.
- **Builder ≠ reviewer.** The independent review prompts (folder E) run under a reviewer role with read-only tools.
- **Change after approval** needs a change request (F14), an independent impact review (E11) and re-approval of the earliest affected gate and every gate after it.
- **Defects after release** are assessed under B11 and fixed through G5; a defect that needs a spec or design change is a change request.

## Controls checked at each gate
The individual controls (`GTE-…`), their pass rules, evidence and where each is enforced are in `governance/gates/gate-catalogue.yaml`. Decision rights beyond the gate approvers (compliance owner, cost owner, client representative) are in `governance/charter.md`.

## Independent reviews per gate
| Gate | Reviews the approver should see |
|---|---|
| G0 | E00 |
| G1 | E00 |
| G2 | E01 |
| G3 | E02, E03, E04, E07, E09 (if the product uses AI), E12 (integrations), E13 (data access, people data, new locations), E14 |
| G4 | E05, E10 |
| G5 | E06, E03 (sensitive paths), E05, E07, E08 (UI), E09 (AI), E12 (connectors), E13 (data access), E14 (infrastructure cost) |
| G6 | E04, E08, E10, E13 (ring-fencing test pack), user acceptance record D09 |
| G7 | Audit and evidence summary F16 |
| Change request | E11 |
