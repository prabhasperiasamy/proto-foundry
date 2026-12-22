#!/usr/bin/env python3
"""PreToolUse hook for Edit, Write and MultiEdit: block agent edits to human-owned files.

Exit code 2 blocks the tool call and sends the reason back to the agent.
The list of human-owned paths is in protected_paths.py, shared with the other guardrails.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from protected_paths import protected_by, relative_to_root


def main():
    data = json.load(sys.stdin)
    tool_input = data.get("tool_input", {}) or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or tool_input.get("path") or ""
    root = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())
    relative = relative_to_root(path, root)

    pattern = protected_by(relative)
    if pattern:
        sys.stderr.write(f"BLOCKED: {relative} is human-owned ({pattern}). "
                         "Stop and raise a change request (G03) or a stop note (G01).\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
