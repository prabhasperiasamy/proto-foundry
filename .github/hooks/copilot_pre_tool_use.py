#!/usr/bin/env python3
"""GitHub Copilot preToolUse hook: apply the same three guardrails Claude Code uses.

Copilot sends one JSON object on stdin, for example:
    {"timestamp": 1704614400000, "cwd": "/repo", "toolName": "bash", "toolArgs": "{\\"command\\":\\"ls\\"}"}
Note that toolArgs is itself a JSON string, so it is parsed a second time.

This script turns that into the shape the existing hooks understand and runs them:
    .claude/hooks/guard_bash.py      which commands may run
    .claude/hooks/protect_paths.py   where an agent may write
    .claude/hooks/guard_content.py   what an agent may write

If any of them blocks (exit code 2), this script prints a "deny" decision for Copilot.
Keeping one copy of the rules means Claude Code and Copilot cannot drift apart.

Standard library only.

STATUS: written from GitHub's hooks reference; NOT yet run inside Copilot. The reference
documents the argument name for the bash tool ("command") but not for the edit and create
tools, so this script looks for the usual names. Before relying on it, run Copilot CLI
locally, ask it to edit AGENTS.md, and confirm the edit is denied.
"""
import json
import os
import subprocess
import sys

SHELL_TOOLS = {"bash", "powershell", "shell"}
PATH_KEYS = ["path", "file_path", "filePath", "filename", "file"]
CONTENT_KEYS = ["content", "file_text", "new_str", "new_string", "newString", "text"]


def repo_root(start):
    """Walk up from the starting folder to the one that holds .github."""
    folder = os.path.abspath(start)
    while True:
        if os.path.isdir(os.path.join(folder, ".github")):
            return folder
        parent = os.path.dirname(folder)
        if parent == folder:
            return os.path.abspath(start)
        folder = parent


def parse_tool_args(raw):
    """toolArgs arrives as a JSON string; accept an object too, in case that changes."""
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def first_value(args, keys):
    """Return the first non-empty string found under any of the given keys."""
    for key in keys:
        value = args.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def run_hook(root, script, tool_input):
    """Run one Claude-style hook. Return its reason if it blocked, otherwise None."""
    script_path = os.path.join(root, ".claude", "hooks", script)
    if not os.path.isfile(script_path):
        return f"guardrail script {script} is missing, so the action cannot be checked"
    result = subprocess.run(
        [sys.executable, script_path],
        input=json.dumps({"tool_input": tool_input}),
        capture_output=True, text=True, cwd=root,
        env={**os.environ, "CLAUDE_PROJECT_DIR": root},
    )
    if result.returncode == 2:
        return result.stderr.strip() or "blocked by a guardrail"
    return None


def decide(payload):
    """Return a reason to deny the tool call, or None to let it through."""
    root = repo_root(payload.get("cwd") or os.getcwd())
    tool = str(payload.get("toolName", "")).lower()
    args = parse_tool_args(payload.get("toolArgs"))

    if tool in SHELL_TOOLS:
        return run_hook(root, "guard_bash.py", {"command": first_value(args, ["command", "script"])})

    path = first_value(args, PATH_KEYS)
    content = "\n".join(args[key] for key in CONTENT_KEYS if isinstance(args.get(key), str))
    if not path and not content:
        return None   # a read-only tool, or one whose arguments we do not recognise

    if path:
        reason = run_hook(root, "protect_paths.py", {"file_path": path})
        if reason:
            return reason
    return run_hook(root, "guard_content.py", {"file_path": path, "content": content})


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    reason = decide(payload)
    if reason:
        print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
