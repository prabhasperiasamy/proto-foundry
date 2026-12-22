"""Test helpers: small real git repositories in a temporary folder (tasks T003, T017).

A "laptop" repository has a base branch and a feature branch checked out in its own worktree,
the same shape the SDD driver makes (`.sdd/worktrees/<id>` on `sdd/<id>`). Names and identities are
synthetic.
"""
import subprocess
from pathlib import Path

BASE_BRANCH = "base"
FEATURE_ID = "F-900"
FEATURE_BRANCH = f"sdd/{FEATURE_ID}"
TEST_IDENTITY = ("Test Person", "test.person@example.invalid")


def git(cwd: Path, *args: str) -> str:
    """Run git in `cwd` and return its output; fail the test on any error."""
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def make_laptop_repo(root: Path) -> tuple[Path, Path]:
    """Create a repository with one commit on the base branch and a feature worktree.
    Returns (repository folder, feature worktree folder)."""
    repo = root / "laptop"
    repo.mkdir()
    git(repo, "init", "-q", "-b", BASE_BRANCH)
    git(repo, "config", "user.name", TEST_IDENTITY[0])
    git(repo, "config", "user.email", TEST_IDENTITY[1])
    (repo / "README.md").write_text("sample repository\n")
    (repo / ".gitignore").write_text(".sdd/\n.specify/feature.json\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "initial")
    worktree = repo / ".sdd" / "worktrees" / FEATURE_ID
    git(repo, "worktree", "add", "-q", "-b", FEATURE_BRANCH, str(worktree), BASE_BRANCH)
    return repo, worktree
