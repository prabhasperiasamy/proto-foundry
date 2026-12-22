"""The commit guard on a feature's worktree while the cloud holds the feature (spec FR-25, K7, K8;
plan section 4, `run` step 6 and `pull` step 6; decision D14; tasks T029, T030).

`run` sets the worktree's own `core.hooksPath` to this module's `hooks` folder; its pre-commit hook
refuses while the laptop has the feature's lease copy. `pull` removes the setting. Only that
worktree's own settings change, never the repository's, so the main checkout and every other
worktree commit as before.

The path is absolute, to the module that ran `run`. The plan's relative `tools/sdd-cloud/hooks`
would be read inside the feature worktree, which has that folder only if the feature branched
after the module was merged; without it git would run no hook at all.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from sdd_cloud.gitops import run_git

HOOKS_FOLDER = Path(__file__).resolve().parents[1] / "hooks"

# What `git config --unset` returns when the setting was not there.
NOT_SET = 5


def worktree_settings_on(repo: Path) -> bool:
    """True if the repository keeps per-worktree settings (`extensions.worktreeConfig`), which the
    guard needs. The product repository has them on (Observed, D14)."""
    done = subprocess.run(["git", "config", "--bool", "--get", "extensions.worktreeConfig"], cwd=repo,
                          capture_output=True, text=True)
    return done.stdout.strip() == "true"


def set_commit_guard(worktree: Path) -> None:
    run_git(worktree, "config", "--worktree", "core.hooksPath", str(HOOKS_FOLDER))


def remove_commit_guard(worktree: Path) -> None:
    """Remove the worktree's hooks path. Already gone is fine: `pull` may run again."""
    done = subprocess.run(["git", "config", "--worktree", "--unset", "core.hooksPath"], cwd=worktree,
                          capture_output=True, text=True)
    if done.returncode not in (0, NOT_SET):
        raise RuntimeError(f"could not remove the commit guard in {worktree}: {done.stderr.strip()}")
