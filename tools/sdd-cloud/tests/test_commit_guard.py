"""The commit guard: no commit in a feature's worktree while the cloud holds the feature (spec FR-25,
K7, K8; plan section 4, `run` step 6 and `pull` step 6; decision D14; tasks T029, T030).

`run` sets the worktree's own hooks path to the module's `hooks` folder, whose pre-commit hook
refuses while the laptop has the feature's lease copy. `pull` removes the hooks path. The main
checkout and every other worktree are not touched.
"""
import subprocess

import pytest
from conftest import MODULE_DIR
from driver import DRIVER, FEATURE_ID
from gitrepo import git
# The round trip's helpers: the same laptop feature and the same job run as T017's test.
from test_round_trip import CONFIG, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, pull, run

HOOKS = MODULE_DIR / "hooks"
PULL_MESSAGE = f"{FEATURE_ID} is held by the cloud. Bring it back first: sdd-cloud pull {FEATURE_ID}"


def hooks_path(folder, scope="--worktree"):
    """The hooks path set for this worktree (or, with scope "--local", for the repository), or None."""
    done = subprocess.run(["git", "config", scope, "--get", "core.hooksPath"], cwd=folder,
                          capture_output=True, text=True)
    return done.stdout.strip() or None


def commit_in(folder, name="note.md"):
    """Add one file and commit it as a person or a laptop script would. Returns the finished git."""
    (folder / name).write_text("A synthetic note.\n")
    git(folder, "add", name)
    return subprocess.run(["git", "commit", "-q", "-m", "a local commit"], cwd=folder, capture_output=True, text=True)


def sent_to_the_cloud(tmp_path):
    home, worktree = feature_at_approved_spec(tmp_path / "cloud")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    return home, worktree, store, run_id


def test_fr25_run_sets_the_guard_on_the_feature_worktree_only(tmp_path):
    home, worktree, _, _ = sent_to_the_cloud(tmp_path)

    assert hooks_path(worktree) == str(HOOKS)
    assert hooks_path(home) is None
    assert hooks_path(home, scope="--local") is None   # no repository-wide change (D14)


def test_fr25_a_commit_in_a_worktree_the_cloud_holds_is_refused_with_the_pull_message(tmp_path):
    _, worktree, _, _ = sent_to_the_cloud(tmp_path)
    head = git(worktree, "rev-parse", "HEAD")

    done = commit_in(worktree)

    assert done.returncode != 0
    assert PULL_MESSAGE in done.stderr
    assert git(worktree, "rev-parse", "HEAD") == head


def test_fr25_other_worktrees_commit_as_before(tmp_path):
    home, _, _, _ = sent_to_the_cloud(tmp_path)
    other = tmp_path / "other-worktree"
    git(home, "worktree", "add", "-q", "-b", "other", str(other))

    assert commit_in(home).returncode == 0
    assert commit_in(other).returncode == 0


def test_fr25_pull_removes_the_guard(tmp_path):
    home, worktree, store, run_id = sent_to_the_cloud(tmp_path)
    job = run_job(tmp_path, tmp_path / "bucket", run_id)
    assert job.returncode == 0, job.stdout + job.stderr

    pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert hooks_path(worktree) is None
    assert commit_in(worktree).returncode == 0


def test_fr25_the_guard_lets_a_commit_through_once_the_lease_copy_is_gone(tmp_path):
    home, worktree, _, _ = sent_to_the_cloud(tmp_path)
    # For example after the lease was broken by hand: the hook asks the lease copy, not the hooks path.
    (home / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json").unlink()

    assert commit_in(worktree).returncode == 0


def test_fr25_run_refuses_when_per_worktree_settings_are_off(tmp_path):
    home, worktree = feature_at_approved_spec(tmp_path / "cloud")
    git(home, "config", "--unset", "extensions.worktreeConfig")
    store = FolderObjectStore(tmp_path / "bucket")
    head = git(worktree, "rev-parse", "HEAD")

    with pytest.raises(CliRefusal, match="git config extensions.worktreeConfig true"):
        run(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert store.list("features/") == []
    assert git(worktree, "rev-parse", "HEAD") == head   # nothing committed either
