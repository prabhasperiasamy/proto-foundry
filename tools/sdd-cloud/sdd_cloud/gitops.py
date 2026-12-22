"""The git side of the round trip (spec FR-13, FR-14, FR-18 to FR-20; ADR-SDDC-01, ADR-SDDC-02).

A stage's work travels as commits in a git bundle. The builder never commits, so the module makes
one `wip` commit before each upload. The laptop takes the result back only by fast-forward, so a
local change made in between is never overwritten.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


# A commit message names at most this many files; git itself still records every file. A merge of a
# big base branch changes thousands, and a message naming them all was over Linux's 128 KiB limit
# on one program argument (F-034, 10 Dec 2026).
MESSAGE_FILE_LIMIT = 200


class GitError(RuntimeError):
    """A git command failed. The message has git's own error text."""


class GitRefusal(RuntimeError):
    """The module refuses a git step that could lose work. The message shows both sides."""


def run_git(cwd: Path, *args: str, env: dict | None = None, stdin: str | None = None) -> str:
    """Run git in `cwd`, with `stdin` as its input if given; return its output, or raise GitError
    with git's message."""
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env, input=stdin)
    if result.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.strip()


def pathspec_without(exclude: list) -> list:
    """The pathspec for 'everything except these paths' (sdd-cloud.yaml snapshot_exclude)."""
    return [".", *[f":(exclude){path}" for path in exclude]]


def commit_wip(worktree: Path, title: str, exclude: list, identity: tuple | None = None) -> str | None:
    """Commit every tracked and untracked change in `worktree` except `exclude`, as one commit whose
    message lists the files (spec FR-14, FR-18). Returns the commit ID, or None if nothing changed.
    `identity` is (name, email) for a commit made by the job; the laptop uses its own git identity."""
    run_git(worktree, "add", "-A", "--", *pathspec_without(exclude))
    files = run_git(worktree, "diff", "--cached", "--name-only").splitlines()
    if not files:
        return None
    message = title + "\n\nFiles:\n" + file_list(files)
    identity_args = []
    if identity:
        identity_args = ["-c", f"user.name={identity[0]}", "-c", f"user.email={identity[1]}"]
    # The message goes in on stdin, never as an argument, so its length has no limit.
    run_git(worktree, *identity_args, "commit", "-q", "-F", "-", stdin=message)
    return run_git(worktree, "rev-parse", "HEAD")


def file_list(files: list) -> str:
    """The files as a list for a commit message: the first MESSAGE_FILE_LIMIT names, then how many more."""
    lines = [f"- {name}" for name in files[:MESSAGE_FILE_LIMIT]]
    if len(files) > MESSAGE_FILE_LIMIT:
        lines.append(f"- and {len(files) - MESSAGE_FILE_LIMIT} more")
    return "\n".join(lines)


def tree_hash(worktree: Path, exclude: list) -> str:
    """The git tree ID of what is in `worktree` now, committed or not, except `exclude`. Two folders
    with the same content give the same ID. A temporary index is used, so the branch is untouched."""
    with tempfile.TemporaryDirectory() as scratch:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch) / "index")}
        run_git(worktree, "read-tree", "HEAD", env=env)
        run_git(worktree, "add", "-A", "--", *pathspec_without(exclude), env=env)
        return run_git(worktree, "write-tree", env=env)


def create_bundle(repo: Path, bundle: Path, branches: list) -> None:
    """Write a bundle with the full history of `branches` (spec FR-13)."""
    run_git(repo, "bundle", "create", str(bundle), *branches)


def fetch_from_bundle(repo: Path, bundle: Path, branch: str, into_ref: str) -> None:
    """Fetch `branch` from `bundle` into `into_ref` (for example refs/remotes/cloud/F-001), without
    touching any local branch (spec FR-19)."""
    run_git(repo, "fetch", "-q", str(bundle), f"+refs/heads/{branch}:{into_ref}")


def fast_forward(worktree: Path, ref: str, exclude: list) -> None:
    """Move the worktree's branch to `ref`, only by fast-forward (spec FR-19, FR-20).
    Raises GitRefusal when the worktree has uncommitted changes or its branch has commits that
    `ref` does not, because either would be overwritten or forked."""
    dirty = run_git(worktree, "status", "--porcelain", "--", *pathspec_without(exclude))
    if dirty:
        raise GitRefusal(f"{worktree} has uncommitted changes:\n{dirty}\n"
                         "Commit or remove them, then pull again.")
    if not is_ancestor(worktree, "HEAD", ref):
        local_only = run_git(worktree, "log", "--oneline", f"{ref}..HEAD")
        raise GitRefusal(f"the local branch moved since the upload. Commits only on the laptop:\n{local_only}\n"
                         f"Cloud head: {run_git(worktree, 'rev-parse', '--short', ref)}. "
                         "Decide which to keep before pulling.")
    run_git(worktree, "merge", "-q", "--ff-only", ref)


def is_ancestor(cwd: Path, older: str, newer: str) -> bool:
    """True when `older` is `newer` or one of its ancestors."""
    result = subprocess.run(["git", "merge-base", "--is-ancestor", older, newer], cwd=cwd,
                            capture_output=True, text=True)
    return result.returncode == 0
