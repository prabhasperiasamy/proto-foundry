"""Tests for the git side of the round trip on real temporary repositories
(spec FR-13, FR-14, FR-19, FR-20; tasks T003)."""
import errno
import os
import subprocess

import pytest
from gitrepo import BASE_BRANCH, FEATURE_BRANCH, FEATURE_ID, TEST_IDENTITY, git, make_laptop_repo

from sdd_cloud.gitops import (GitRefusal, commit_wip, create_bundle, fast_forward, fetch_from_bundle,
                              tree_hash)

EXCLUDE = ["test-results/"]
CLOUD_REF = f"refs/remotes/cloud/{FEATURE_ID}"
# Linux will not start a program when one argument, with its closing NUL byte, is over 32 pages
# (MAX_ARG_STRLEN, 128 KiB): errno 7, "Argument list too long". The job runs on Linux; macOS has no
# such limit, so the tests below impose it. F-034's builder-mode merge hit it on 10 Dec 2026.
LINUX_ARGUMENT_LIMIT = 32 * 4096
MANY_FILES = 3000
NAMED_IN_MESSAGE = 200


@pytest.fixture
def linux_argument_limit(monkeypatch):
    """subprocess.run as the job's Linux sees it: a program given an argument over the limit does not start."""
    real_run = subprocess.run

    def run(args, *rest, **options):
        if any(len(os.fsencode(arg)) + 1 > LINUX_ARGUMENT_LIMIT for arg in args):
            raise OSError(errno.E2BIG, "Argument list too long", args[0])
        return real_run(args, *rest, **options)

    monkeypatch.setattr(subprocess, "run", run)


def restore_in_job(bundle, root):
    """What the job does with a bundle: clone it, check out the base, add the feature worktree."""
    repo = root / "job"
    git(root, "clone", "-q", "-b", BASE_BRANCH, str(bundle), str(repo))
    git(repo, "config", "user.name", TEST_IDENTITY[0])
    git(repo, "config", "user.email", TEST_IDENTITY[1])
    git(repo, "branch", "-q", FEATURE_BRANCH, f"origin/{FEATURE_BRANCH}")
    worktree = repo / ".sdd" / "worktrees" / FEATURE_ID
    git(repo, "worktree", "add", "-q", str(worktree), FEATURE_BRANCH)
    return repo, worktree


def test_fr14_wip_commit_takes_tracked_and_untracked_changes_and_lists_them(tmp_path):
    _, worktree = make_laptop_repo(tmp_path)
    (worktree / "README.md").write_text("changed\n")
    (worktree / "spec.md").write_text("new file\n")

    commit = commit_wip(worktree, f"wip({FEATURE_ID}): local changes", EXCLUDE)

    message = git(worktree, "log", "-1", "--format=%B", commit)
    assert message.startswith(f"wip({FEATURE_ID}): local changes")
    assert "README.md" in message
    assert "spec.md" in message
    assert git(worktree, "status", "--porcelain") == ""


def test_fr14_wip_commit_leaves_out_excluded_paths(tmp_path):
    _, worktree = make_laptop_repo(tmp_path)
    (worktree / "test-results").mkdir()
    (worktree / "test-results" / "trace.zip").write_text("big output\n")
    (worktree / "spec.md").write_text("new file\n")

    commit = commit_wip(worktree, f"wip({FEATURE_ID}): local changes", EXCLUDE)

    committed = git(worktree, "show", "--name-only", "--format=", commit).splitlines()
    assert committed == ["spec.md"]


def test_fr14_wip_commit_makes_no_commit_when_nothing_changed(tmp_path):
    _, worktree = make_laptop_repo(tmp_path)

    assert commit_wip(worktree, f"wip({FEATURE_ID}): local changes", EXCLUDE) is None


def test_fr14_a_wip_commit_of_thousands_of_files_names_200_and_keeps_them_all(tmp_path, linux_argument_limit):
    _, worktree = make_laptop_repo(tmp_path)
    folder = worktree / "data" / "synthetic" / "generated"
    folder.mkdir(parents=True)
    for number in range(MANY_FILES):   # about 240 KB of names, like a merge of a big base branch
        (folder / f"record-{number:05d}-brought-in-by-a-merge-of-a-big-base-branch.json").write_text(f"{number}\n")

    commit = commit_wip(worktree, f"merge into {FEATURE_BRANCH}: conflicts resolved by the revise round", EXCLUDE)

    message = git(worktree, "log", "-1", "--format=%B", commit)
    assert message.count("\n- data/synthetic/generated/") == NAMED_IN_MESSAGE
    assert message.endswith(f"\n- and {MANY_FILES - NAMED_IN_MESSAGE} more")
    assert len(git(worktree, "show", "--name-only", "--format=", commit).splitlines()) == MANY_FILES
    assert git(worktree, "status", "--porcelain") == ""


def test_fr13_bundle_holds_the_feature_and_base_branches(tmp_path):
    repo, _ = make_laptop_repo(tmp_path)
    bundle = tmp_path / "repo.bundle"

    create_bundle(repo, bundle, [BASE_BRANCH, FEATURE_BRANCH])

    heads = git(repo, "bundle", "list-heads", str(bundle))
    assert f"refs/heads/{BASE_BRANCH}" in heads
    assert f"refs/heads/{FEATURE_BRANCH}" in heads


def test_fr19_round_trip_keeps_the_tree_and_fast_forwards_the_laptop(tmp_path):
    repo, worktree = make_laptop_repo(tmp_path)
    (worktree / "spec.md").write_text("from the laptop\n")
    commit_wip(worktree, f"wip({FEATURE_ID}): local changes", EXCLUDE)
    create_bundle(repo, tmp_path / "in.bundle", [BASE_BRANCH, FEATURE_BRANCH])
    _, job_worktree = restore_in_job(tmp_path / "in.bundle", tmp_path)
    assert tree_hash(job_worktree, EXCLUDE) == tree_hash(worktree, EXCLUDE)

    (job_worktree / "plan.md").write_text("from the cloud\n")
    commit_wip(job_worktree, f"wip({FEATURE_ID}): cloud plan", EXCLUDE)
    create_bundle(job_worktree, tmp_path / "out.bundle", [FEATURE_BRANCH])
    fetch_from_bundle(repo, tmp_path / "out.bundle", FEATURE_BRANCH, CLOUD_REF)
    fast_forward(worktree, CLOUD_REF, EXCLUDE)

    assert tree_hash(worktree, EXCLUDE) == tree_hash(job_worktree, EXCLUDE)
    assert (worktree / "plan.md").read_text() == "from the cloud\n"


def test_fr20_refuses_to_fast_forward_when_the_local_branch_moved(tmp_path):
    repo, worktree = make_laptop_repo(tmp_path)
    create_bundle(repo, tmp_path / "in.bundle", [BASE_BRANCH, FEATURE_BRANCH])
    _, job_worktree = restore_in_job(tmp_path / "in.bundle", tmp_path)
    (job_worktree / "plan.md").write_text("from the cloud\n")
    commit_wip(job_worktree, f"wip({FEATURE_ID}): cloud plan", EXCLUDE)
    create_bundle(job_worktree, tmp_path / "out.bundle", [FEATURE_BRANCH])
    (worktree / "local.md").write_text("made on the laptop meanwhile\n")
    commit_wip(worktree, f"wip({FEATURE_ID}): local change", EXCLUDE)
    fetch_from_bundle(repo, tmp_path / "out.bundle", FEATURE_BRANCH, CLOUD_REF)

    with pytest.raises(GitRefusal, match="moved since the upload"):
        fast_forward(worktree, CLOUD_REF, EXCLUDE)


def test_fr20_refuses_to_fast_forward_a_dirty_worktree(tmp_path):
    repo, worktree = make_laptop_repo(tmp_path)
    create_bundle(repo, tmp_path / "in.bundle", [BASE_BRANCH, FEATURE_BRANCH])
    _, job_worktree = restore_in_job(tmp_path / "in.bundle", tmp_path)
    (job_worktree / "plan.md").write_text("from the cloud\n")
    commit_wip(job_worktree, f"wip({FEATURE_ID}): cloud plan", EXCLUDE)
    create_bundle(job_worktree, tmp_path / "out.bundle", [FEATURE_BRANCH])
    (worktree / "uncommitted.md").write_text("not committed\n")
    fetch_from_bundle(repo, tmp_path / "out.bundle", FEATURE_BRANCH, CLOUD_REF)

    with pytest.raises(GitRefusal, match="uncommitted changes"):
        fast_forward(worktree, CLOUD_REF, EXCLUDE)


def test_fr19_fetch_puts_the_cloud_head_under_refs_remotes_cloud(tmp_path):
    repo, _ = make_laptop_repo(tmp_path)
    create_bundle(repo, tmp_path / "in.bundle", [BASE_BRANCH, FEATURE_BRANCH])

    fetch_from_bundle(repo, tmp_path / "in.bundle", FEATURE_BRANCH, CLOUD_REF)

    assert git(repo, "rev-parse", CLOUD_REF) == git(repo, "rev-parse", FEATURE_BRANCH)
