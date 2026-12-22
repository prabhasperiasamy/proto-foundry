<!-- id: J-Art5 | version: 2.7.0 | owner: security-lead | stage: all | status: draft -->
# Art. 5 — Tool governance

## Purpose
Control which tools agents can use, with what access, and how that is enforced.

## One source of truth
`tool-policy.yaml` holds the values. Everything else is a copy and must match it:

| Copy | Where | Why it exists |
|---|---|---|
| Stage table | `governance/prompts/A5-tool-mcp-data-handling.md` | Tells the agent in plain words |
| Claude Code rules | `.claude/settings.json`, `.claude/agents/*.md` | Blocks the tool call |
| Copilot agent tools | `tools:` in `.github/agents/*.agent.md` | Limits the agent's tool list |
| MCP servers | `governance/mcp-allowlist.yaml` | The only list of allowed servers |

A change starts in `tool-policy.yaml` and updates the copies in the same pull request. A difference between them is a defect.

## Principles
- **Deny by default.** Only tools in `tool-policy.yaml` are allowed.
- **Least privilege per role and stage.** Reviewers get read-only access; only the implementer can run commands.
- **Ask before risky actions:** push, install, web fetch, creating issues.
- **Never from an agent:** merge, deploy, infrastructure apply, production access.

## Roles in brief
| Role | May | Never |
|---|---|---|
| Author or planner | Read approved context; write draft artifacts in the feature folder | Edit policy or approvals |
| Builder | Edit named paths on a feature branch; run approved checks | Write to protected branches, read secrets, change permissions |
| Reviewer | Read artifacts, diffs and test evidence | Write, approve, merge or deploy |
| Convergence assessor | Read evidence; append the Convergence phase to `tasks.md` | Change code or waive a gate |
| Release operator | A human-approved pipeline identity, limited to one reviewed artifact and environment | Run commands or use credentials supplied by an agent |

## MCP servers
1. Each server has an owner, a reason, read-only access by default and the stages where it's allowed.
2. Credentials are scoped to the server's job, short-lived and never visible to the model.
3. New servers are approved by the security lead by pull request.

## Enforcement
| Layer | Where |
|---|---|
| Claude Code | `.claude/settings.json` deny/ask/allow rules + PreToolUse hooks |
| Copilot | `tools:` list in each `.agent.md`; org MCP policy |
| Repo | Branch rules, CODEOWNERS, required CI checks |
| Network | Allowed outbound endpoints for agent runners |

Hooks check the real target of each call: the file an edit would touch, and the files a shell command would write to, using one shared list (`.claude/hooks/protected_paths.py`). They read the command text; they cannot see what a script does when it runs. Branch rules, code owners and the CI job catch that.

## By subject
The plain-words view of what an agent may do alone, must ask first, or may never do, for the frontend, services, connectors, Microsoft Graph, Dataverse, data stores, SaaS products and infrastructure, is `governance/agentic/agent-authority-matrix.md`. It must agree with `tool-policy.yaml`.

## Content checks
`guard_content.py` checks what is written, not only where: secrets, browser-side secrets and non-Australian regions are blocked at write time.

## New package or service
Check its licence and known vulnerabilities, then propose it in an ADR. Install only after approval.

## Stop conditions
A task needs a tool, path, server or network destination that `tool-policy.yaml` does not list.
