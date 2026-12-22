# Claude Code guardrails
Copy `.claude/` and `CLAUDE.md` to the repo root.

- **Deny rules** always win over allow rules and apply even in bypass mode.
- **Hooks** are a deterministic backstop (exit code 2 blocks the tool call and tells the agent why).
- Three hooks: `protect_paths.py` (where an agent may write), `guard_bash.py` (which commands it may run) and `guard_content.py` (what it may write: no secrets, no secrets or token storage in `apps/web`, no Azure region outside Australia in infrastructure code). The allowed regions in `guard_content.py` must match `governance/standards/technology-radar.yaml`.
- Hooks and rules are repeated in the subagent files because subagent inheritance of hooks has varied between versions. Check yours: ask a subagent to edit `AGENTS.md` and confirm it is blocked.
- For company-wide enforcement, the security team can deploy the deny rules as **managed settings** (macOS: `/Library/Application Support/ClaudeCode/`), which developers cannot override.
- Rule syntax changes between versions; run `/permissions` in Claude Code to confirm the rules loaded.
