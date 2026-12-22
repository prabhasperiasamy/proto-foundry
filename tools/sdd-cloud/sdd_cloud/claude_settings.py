"""Make the repository's Claude Code settings apply in the job exactly as on the laptop (spec FR-05;
tasks T068).

Claude Code ignores a project's `permissions.allow` entries until the person has trusted the
workspace. On the laptop the owner trusted the main checkout once, so its allow list applies to every
stage. The job starts with a fresh home that trusts nothing, so in the phase 1 probe the agent
lacked approval for scripts the laptop allows. The job records the same trust, for the repository
it restored and nothing wider, and then checks that Claude Code no longer warns. It adds no allow
entry and never uses a bypass mode.

What the pinned Claude Code does (Observed in the image, 8 Dec 2026; implementation-notes.md, T067):
with no credential it stops at "Not logged in", but first prints the warning this module looks for,
naming the main repository's path even when started in a worktree; trusting that exact path
removes the warning, and trusting the worktree or a parent folder does not.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from sdd_cloud.credentials import keep_only

# Part of the warning Claude Code prints when it ignores the repository's allow list.
TRUST_WARNING = "has not been trusted"
CHECK_TIMEOUT_SECONDS = 120


class RepositorySettingsIgnored(Exception):
    """Claude Code would ignore the repository's settings, so the stage must not run."""


def trust_repository(home: Path, repo: Path) -> None:
    """Record in the job user's ~/.claude.json that the restored repository is trusted, as the
    owner's acceptance of the trust dialog records it on the laptop. Everything else in the file
    stays as it is."""
    config = home / ".claude.json"
    data = json.loads(config.read_text()) if config.exists() else {}
    data.setdefault("projects", {}).setdefault(str(repo), {})["hasTrustDialogAccepted"] = True
    config.write_text(json.dumps(data, indent=2))


def check_repository_settings_apply(folder: Path, env: dict) -> None:
    """Start Claude Code once in `folder` and refuse if it says it would ignore the repository's
    settings. Every credential is removed first, so it stops at sign-in and nothing is sent or paid."""
    try:
        started = subprocess.run(["claude", "-p", "settings check", "--max-turns", "1"], cwd=folder,
                                 env=keep_only(env, None), capture_output=True, text=True,
                                 timeout=CHECK_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RepositorySettingsIgnored(f"could not start Claude Code to check the repository's settings: {error}")
    output = started.stdout + started.stderr
    if TRUST_WARNING in output:
        warning = next(line for line in output.splitlines() if TRUST_WARNING in line)
        raise RepositorySettingsIgnored(f"Claude Code would ignore the repository's settings: {warning}")
