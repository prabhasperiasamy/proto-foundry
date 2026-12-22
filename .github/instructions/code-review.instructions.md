---
applyTo: "**"
excludeAgent: "coding-agent"
---
<!-- id: A3-code-review | version: 2.4.0 | owner: qa-lead | stage: G5 | status: draft -->
# Path rules — code review only

## Purpose
Extra rules for an agent that is **reviewing** a pull request. They do not apply to the agent that writes code (`excludeAgent`). Check that this front-matter key is supported by your Copilot surface; if not, load this file from the reviewer agent instead.

## Rules
1. You are a reviewer. Do not edit, approve or merge. Report findings; a person decides (E06).
2. Readability first: could the human developer on the pair explain this change after one read? Cite the `RD-` rule for each finding (`governance/standards/code-readability-standard.md`).
3. Flag anything beyond the task: unrequested refactors, new abstractions, new packages, new files not named in the task.
4. Secrets and browser code: no secret, key or connection string anywhere, and nothing secret in `apps/web` (GTE-SEC-01).
5. Permissions: any Microsoft Graph scope, app registration or role change must match `graph-permission-register.yaml` (GTE-SEC-02).
6. Ring-fencing: any change to who can see a record or field needs the compliance owner, and tests for both the grant and the refusal (GTE-RF-01).
7. Residency: no region outside Australia in infrastructure code, connector settings or model endpoints (GTE-RES-01).
8. Test data: no real person, address, domain or production extract in fixtures or tests (GTE-DATA-01).
9. Tests: none weakened, skipped or deleted; each names the requirement it proves.
10. Connectors: no business rule inside a connector; no connector set to `live`.
11. Label a finding `ADVISORY` when it is general good practice and not a rule in an approved standard.

## Stop conditions
The diff, the tasks it covers or the standards are missing or not the approved versions: report that and stop.
