#!/usr/bin/env python3
"""The one list of human-owned paths, shared by every guardrail.

protect_paths.py (file edits), guard_bash.py (shell writes), the Copilot hook and the CI job
all use this module, so the list cannot drift between them.

  echo "AGENTS.md" | python3 .claude/hooks/protected_paths.py --check-list
      prints each protected path it was given and exits 1 if there was one (used by CI)

An agent may write product code, specs for the active feature and its own working notes.
Everything that governs how agents behave, or that people approve, is human-owned.
Standard library only.
"""
import fnmatch
import os
import sys

# Human-owned. Patterns are matched without regard to case, because macOS and Windows
# file systems treat AGENTS.md and agents.md as the same file.
PROTECTED = [
    "AGENTS.md", "CLAUDE.md",
    ".claude/**",                     # permission rules, hooks, agent definitions, skills
    ".github/**",                     # workflows, CODEOWNERS, skills, path rules, agents, prompts, hooks, templates
    ".specify/memory/**", ".specify/presets/**", ".specify/extensions/**", ".specify/extensions.yml", ".specify/templates/**",
    "governance/**",                  # standards, registers, prompts, templates, approvals, baseline, scripts (see ALLOWED)
    "environments/**",                # settings per environment, including each connector's mode
    "policy/**", ".gitleaks.toml", ".spectral.yaml", ".dependency-cruiser.cjs",
    # The sdd driver, when it is installed: the backlog, the pipeline and the agent's permissions.
    "features.yml", "agent.env", "tools/sdd.py", "tools/sdd_governed.py", "tools/agent_stage.py", "workflows/**", "prompts/**",
]

# The working folders inside governance/ that agents write to.
ALLOWED = [
    "governance/packs/**",            # gate packs and drafts for people to review
    "governance/handoffs/**", "governance/stops/**", "governance/defects/**",
    "governance/open-items.md",
]


def _matches(path, patterns):
    path = path.lower()
    for pattern in patterns:
        pattern = pattern.lower()
        if fnmatch.fnmatchcase(path, pattern):
            return pattern
        if pattern.endswith("/**") and (path == pattern[:-3] or path.startswith(pattern[:-2])):
            return pattern
    return None


def protected_by(relative_path):
    """Return the pattern that protects this repo-relative path, or None if an agent may write it."""
    relative_path = relative_path.replace(os.sep, "/")
    if relative_path.startswith("./"):
        relative_path = relative_path[2:]
    if _matches(relative_path, ALLOWED):
        return None
    return _matches(relative_path, PROTECTED)


def relative_to_root(path, root):
    """Turn any path into one relative to the repo root, following symlinks."""
    absolute = os.path.realpath(os.path.join(root, path))
    return os.path.relpath(absolute, os.path.realpath(root)).replace(os.sep, "/")


def main():
    if "--check-list" not in sys.argv:
        sys.exit(__doc__)
    hits = [line.strip() for line in sys.stdin if line.strip() and protected_by(line.strip())]
    for path in hits:
        print(path)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
