#!/usr/bin/env python3
"""PreToolUse hook for the shell: block commands an agent must never run.

Three kinds of check, in this order:
  1. Commands that are never allowed (force push, merge, deploy, sign-in to a tenant, ...).
  2. Shell commands that would write to a human-owned file (the list is in protected_paths.py).
  3. A commit made directly on the main branch.

Exit code 2 blocks the command and sends the reason back to the agent.

Limits, stated plainly: this reads the command text. It cannot see what a script or a
`python -c` one-liner does when it runs. Branch rules, CODEOWNERS and the CI job are the
layers that catch that. Standard library only.
"""
import json
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from protected_paths import protected_by, relative_to_root

# (pattern, plain-words reason). Each is something only a person may do.
NEVER = [
    (r"git\s+push\s+.*(--force|-f\b|--force-with-lease)", "force push"),
    (r"git\s+push\s+\S+\s+(main|master)\b", "push to main"),
    (r"git\s+(reset\s+--hard|rebase|filter-branch|filter-repo)", "history rewrite"),
    (r"gh\s+pr\s+(merge|review\s+.*--approve)", "merge or approve"),
    (r"gh\s+release\b", "release"),
    (r"gh\s+api\b.*-X\s*DELETE", "delete through the GitHub API"),
    (r"(terraform|tofu)\s+(apply|destroy)|kubectl\s+(apply|delete)|helm\s+(install|upgrade|uninstall)", "infrastructure change"),
    (r"\baz\s+deployment\b|\bazd\s+(up|deploy|provision)\b|\bpac\s+solution\s+import\b", "deployment to Azure or Power Platform"),
    (r"\baz\s+[\w-]+(\s+[\w-]+)*\s+(create|delete|update)\b", "change to an Azure resource"),
    (r"\baz\s+login\b|\bpac\s+auth\b|\bm365\s+login\b|Connect-MgGraph|Connect-AzAccount|Connect-ExchangeOnline", "sign-in to a tenant (agents hold no tenant credential)"),
    (r"CONNECTOR_?MODE\s*=\s*['\"]?live", "connector set to live mode"),
    (r"(curl|wget)[^|]*\|\s*(ba|z)?sh", "pipe to shell"),
    (r"rm\s+-[a-zA-Z]*[rR][a-zA-Z]*\s+(-\S+\s+)*(/|~|\$HOME|\.|\.\.|\*)(\s|$)", "recursive delete of a whole tree"),
    (r"(^|[\s;&|])(cat|less|more|head|tail|grep|source|\.)\s+([^|;&]*\s)?(\S*/)?\.env(\.\w+)?(\s|$)", "reading secrets"),
    (r"--no-verify", "skipping checks"),
    # The sdd driver records human decisions. These four are always a person's.
    (r"\bsdd(\.py)?[\"']?\s+(wave-check|reset|rebind|constitution\s+--skip)\b", "a human gate decision"),
]

# Gate decisions an agent may record only where the product delegates them (constitution Article 2.1).
# The product says so in its own agent.env, naming the delegation record that allows it, for example
#   SDD_GATE_DECISIONS_BY_AGENT=DLG-001
# No line, or an empty value, keeps the library default: a person decides.
GATE_DECISIONS = r"\bsdd(\.py)?[\"']?\s+(approve|reject|merge|mark-merged)\b"
GATE_DECISIONS_KEY = "SDD_GATE_DECISIONS_BY_AGENT"


def gate_decisions_delegated(root):
    """True when the product's agent.env names a delegation record under GATE_DECISIONS_KEY."""
    try:
        with open(os.path.join(root, "agent.env")) as env:
            for line in env:
                key, _, value = line.strip().partition("=")
                if key.strip() == GATE_DECISIONS_KEY:
                    return bool(value.strip().strip("'\""))
    except OSError:
        return False
    return False

# Commands that write to the paths given as their arguments.
WRITERS = {"tee", "rm", "truncate", "touch", "mv"}           # every path argument is written or removed
DESTINATION_ONLY = {"cp", "install", "ln"}                   # only the last argument is written
SEPARATORS = {"|", "||", "&&", ";", "&", "|&"}


def split_commands(command):
    """Split a shell line into simple commands, each a list of words."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        return None                                           # unbalanced quotes: handled by the caller
    commands, current = [], []
    for word in words:
        if word in SEPARATORS:
            commands.append(current)
            current = []
        else:
            current.append(word)
    commands.append(current)
    return [c for c in commands if c]


def write_targets(words):
    """Return the paths one simple command would write to."""
    targets = []
    for index, word in enumerate(words):                      # output redirection: > file, >> file
        if word in (">", ">>") and index + 1 < len(words):
            targets.append(words[index + 1])
    name = os.path.basename(words[0])
    arguments = [w for w in words[1:] if not w.startswith("-") and w not in (">", ">>")]
    if name in WRITERS:
        targets += arguments
    elif name in DESTINATION_ONLY and arguments:
        targets.append(arguments[-1])
    elif name == "sed" and any(w.startswith("-i") for w in words[1:]):
        targets += arguments[1:]                              # the first argument is the sed script
    return targets


def main():
    command = (json.load(sys.stdin).get("tool_input", {}) or {}).get("command", "")
    root = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())

    for pattern, reason in NEVER:
        if re.search(pattern, command):
            sys.stderr.write(f"BLOCKED ({reason}): this needs a person. Use G01 to report.\n")
            return 2
    if re.search(GATE_DECISIONS, command) and not gate_decisions_delegated(root):
        sys.stderr.write(f"BLOCKED (a human gate decision): this needs a person, unless agent.env names the "
                         f"delegation record that allows it ({GATE_DECISIONS_KEY}). Use G01 to report.\n")
        return 2

    commands = split_commands(command)
    if commands is None:
        sys.stderr.write("BLOCKED: the command could not be read safely (unbalanced quotes). Rewrite it more simply.\n")
        return 2
    for words in commands:
        for target in write_targets(words):
            pattern = protected_by(relative_to_root(target, root))
            if pattern:
                sys.stderr.write(f"BLOCKED: shell write to a human-owned file ({target}, {pattern}). Use G03.\n")
                return 2

    if re.search(r"git\s+commit", command):
        branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()
        if branch in ("main", "master"):
            sys.stderr.write("BLOCKED: commit on main. Use the feature branch.\n")
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
