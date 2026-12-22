<!-- id: A5 | version: 2.7.0 | owner: security-lead | stage: all | status: draft -->

# A5 — Tool, MCP and data handling

## Purpose
Limit what tools the agent may use and what data may leave the repo.

## Inputs
Allowed tools list below; enforced by the agent permission rules and hooks (`.claude/settings.json`, `.claude/hooks/`, `.github/hooks/`), the Copilot agent `tools` lists, and CI. The role-by-role values and session limits are in `governance/harness/tool-policy.yaml`. That file is the source: if this table differs from it, the file wins and the difference is a defect to report.

## Rules
| Stage | Allowed | Not allowed |
|---|---|---|
| Intake, constitution, specify, clarify | read, search, edit inside `specs/<feature>/` and `governance/packs/` | shell, network, package install |
| Plan, checklist | as above + `docs/adr/` and `docs/architecture/` + read-only web docs on the allow list | package install, infra commands |
| Tasks, analyze | read, search, edit `tasks.md` and reports | code edits |
| Implement | read; edit `apps/`, `services/`, `connectors/`, `packages/`, `contracts/`, `solutions/`, `reporting/`, `warehouse/`, `infra/`, `mocks/`, `data/synthetic/`, `tests/`; run the build, test, lint, type check and scan commands listed in AGENTS.md; connectors in simulated mode only | `git push --force`, merge, deploy, infra apply, editing human-owned files |
| Converge | read, run tests, append to `tasks.md` | code edits |

- MCP servers: only those listed in `governance/mcp-allowlist.yaml`, read-only by default. Each needs an owner and a reason.
- Never paste product source, personal data or credentials into external tools or prompts outside the approved model endpoint.
- New package: check licence and known vulnerabilities, then propose it in an ADR. Do not install until G3/CR approval.
- Log every shell command run in the session status.
- Redact secrets and personal data in anything you write as evidence (logs, packs, status blocks). Show that a value exists, never the value.
- Stay inside the run budget for a session (time, tool calls, cost) set under `limits` in `governance/harness/tool-policy.yaml`. When it is used up, stop; do not ask a subagent to continue.
- Never route a denied action through another tool, a script or a subagent.
- Release, defect triage: read, search, edit inside `governance/packs/` and `governance/defects/` only. No deploy, migrate or roll back.

## Stop conditions
A task needs a tool or data flow not in this table.

## Output
"Tools used" list in the status summary.

## Human gate
Changes to this file need security-lead approval.
