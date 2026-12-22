# GitHub Copilot guardrails

**Hooks (added in v2.5.0, not yet run inside Copilot).** `.github/hooks/governance.json` registers a `preToolUse` hook, `copilot_pre_tool_use.py`. It converts Copilot's payload and runs the same three scripts Claude Code uses (`.claude/hooks/guard_bash.py`, `protect_paths.py`, `guard_content.py`), so copy `.claude/hooks/` even if the team only uses Copilot. The file must be on the default branch for the cloud agent to use it. GitHub's reference documents the argument name for the shell tool but not for the edit and create tools, so test it: ask Copilot to edit `AGENTS.md` and confirm it is denied. `governance/scripts/test_hooks.py` tests the script with crafted payloads.

- Copy `.github/copilot-instructions.md`; copy A3 files to `.github/instructions/`; copy B agents to `.github/agents/`.
- Copilot instructions are guidance only. Real enforcement comes from branch rules, CODEOWNERS, required checks (`github/`) and, for the Copilot cloud agent, its firewall and the fact that its PRs need human approval.
- Limit each custom agent's `tools:` list (reviewer agents: read and search only). Check tool aliases for your Copilot surface (VS Code, CLI, github.com).
- Restrict MCP servers at org level to those in `mcp-allowlist.yaml`.
