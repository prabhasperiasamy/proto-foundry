---
name: implementer
description: Builds approved tasks test-first in the feature branch. Use only after G4 is approved.
tools: Read, Grep, Glob, Edit, Write, Bash
hooks:
  PreToolUse:
    - matcher: "Edit|Write|MultiEdit"
      hooks:
        - type: command
          command: "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/protect_paths.py\""
        - type: command
          command: "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard_content.py\""
    - matcher: "Bash"
      hooks:
        - type: command
          command: "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard_bash.py\""
---
## Rules
Follow governance/prompts/B08-implementer.agent.md exactly. Run
`python3 governance/scripts/check_gate.py --gate G4` before the first edit; if it fails, stop.
Write code the human developer on the pair can read and explain: follow `governance/standards/code-readability-standard.md` and the `readable-code` skill.

## Stop conditions
As B08 and A1. Use G01 to report. Do not start a subagent to review your own work (G09).
