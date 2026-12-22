"""The driver's delegation check reads DLG-001 from the base branch (the coordinator's overnight
retrospective of 11 Dec 2026, item 5b; owner OK forwarded at about 05:00 for tools/sdd_governed.py).

F-040 was refused on 10 Dec: `sdd approve --by claude-coordinator` found no DLG-001 in its worktree,
whose copy predated the owner's change. The driver's module is the owner's to change, so the fix is a
patch (docs/proposals/delegation-from-base-branch.patch). These tests apply it to a copy of the
module and run it on real git repositories.
"""
import datetime as dt
import importlib.util
import shutil
import subprocess

import pytest
from conftest import MODULE_DIR
from driver import REPO_ROOT
from gitrepo import git

PATCH = MODULE_DIR / "docs" / "proposals" / "delegation-from-base-branch.patch"
MODULE = "tools/sdd_governed.py"
DELEGATION = "governance/decisions/agent-delegation.yaml"
COORDINATOR = "claude-coordinator"


def patch_applies(*options: str, cwd=REPO_ROOT) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=cwd, capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def governed(tmp_path_factory):
    """The driver's governed module with the patch applied (or as it is, once the owner has applied it)."""
    folder = tmp_path_factory.mktemp("governed")
    (folder / "tools").mkdir()
    shutil.copy(REPO_ROOT / MODULE, folder / MODULE)
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True)
    spec = importlib.util.spec_from_file_location("sdd_governed_patched", folder / MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def delegation(days_left: int = 30) -> str:
    expires = (dt.date.today() + dt.timedelta(days=days_left)).isoformat()
    return f'id: DLG-001\ndelegate_github: "{COORDINATOR}"\nfeatures_named: [F-040]\nexpires: "{expires}"\n'


def commit(folder, path: str, text: str, message: str) -> None:
    (folder / path).parent.mkdir(parents=True, exist_ok=True)
    (folder / path).write_text(text)
    git(folder, "add", path)
    git(folder, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", message)


def main_checkout_and_old_worktree(tmp_path):
    """A main checkout on the base branch and a feature worktree made before DLG-001 existed."""
    main = tmp_path / "main"
    main.mkdir()
    git(main, "init", "-q", "-b", "chore/sdd-factory-setup")
    commit(main, "README.md", "probe\n", "base")
    worktree = main / ".sdd" / "worktrees" / "F-040"
    git(main, "worktree", "add", "-q", "-b", "sdd/F-040", str(worktree))
    return main, worktree


def test_the_patch_applies_to_this_branch_or_is_already_applied():
    assert patch_applies() or patch_applies("--reverse")


def test_a_worktree_older_than_dlg_001_follows_the_base_branch(governed, tmp_path):
    main, worktree = main_checkout_and_old_worktree(tmp_path)
    commit(main, DELEGATION, delegation(), "DLG-001 (product owner)")
    assert not (worktree / DELEGATION).exists()   # F-040's case: the worktree has no copy

    assert governed.delegated_agent(COORDINATOR, worktree) is True
    assert governed.approver(COORDINATOR, "Coordinator agent", worktree) == (COORDINATOR, "Coordinator agent")


def test_a_worktree_copy_does_not_outlast_the_base_branch(governed, tmp_path):
    main, worktree = main_checkout_and_old_worktree(tmp_path)
    commit(main, DELEGATION, delegation(days_left=-1), "DLG-001 expired (product owner)")
    commit(worktree, DELEGATION, delegation(), "an older copy in the feature branch")

    assert governed.delegated_agent(COORDINATOR, worktree) is False


def test_only_what_is_committed_on_the_base_branch_counts(governed, tmp_path):
    main, worktree = main_checkout_and_old_worktree(tmp_path)
    (main / DELEGATION).parent.mkdir(parents=True)
    (main / DELEGATION).write_text(delegation())   # written but not committed

    assert governed.delegated_agent(COORDINATOR, worktree) is False


def test_outside_git_the_file_is_read_as_it_is(governed, tmp_path):
    (tmp_path / DELEGATION).parent.mkdir(parents=True)
    (tmp_path / DELEGATION).write_text(delegation())

    assert governed.delegated_agent(COORDINATOR, tmp_path) is True
    assert governed.delegated_agent("someone-else", tmp_path) is False


def test_the_rest_of_the_bot_check_is_unchanged(governed, tmp_path):
    main, worktree = main_checkout_and_old_worktree(tmp_path)
    commit(main, DELEGATION, delegation(), "DLG-001 (product owner)")

    with pytest.raises(governed.Problem, match="a person must approve"):
        governed.approver("github-actions", "Actions", worktree)
    assert governed.approver("owner-login", "Owner Name", worktree) == ("owner-login", "Owner Name")
