"""Merging refs into the feature branch before the stage (spec FR-33, US-06; plan section 6,
step 7; tasks T025, T026).

`sdd-cloud run F-NNN --merge <branch>` sends the branch with the inputs; the job merges it into the
feature branch before the stage. On a conflict, `stop` (the default) aborts the merge and runs no
stage. `builder`, only at a rejected gate, adds the conflicting files to the rejection's feedback,
lets the revise round resolve them, and commits the merge only if no conflict marker is left. If one
is left, the job keeps nothing from the stage: the feature comes back exactly as it left.

The stub Spec Kit's revise round rewrites the spec, so a conflict in the spec is resolved by it and
a conflict in any other file is not.
"""
import json

import pytest
from driver import DRIVER, FEATURE_ID, make_sdd_home, run_driver
from gitrepo import BASE_BRANCH, git
from test_round_trip import CONFIG, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, pull, run
from sdd_cloud.layout import attempt_folder

SPEC = "specs/001-probe-feature/spec.md"
SHARED = "docs/shared.md"   # a file the stub's revise round never touches


def commit_file(folder, path, text, message):
    target = folder / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    git(folder, "add", path)
    git(folder, "commit", "-q", "-m", message)


def branch_with_change(home, path, text, name="other"):
    """A branch from the base with one file added, to merge into the feature."""
    git(home, "branch", name, BASE_BRANCH)
    scratch = home.parent / f"{name}-worktree"
    git(home, "worktree", "add", "-q", str(scratch), name)
    commit_file(scratch, path, text, f"{path} on {name}")
    git(home, "worktree", "remove", "--force", str(scratch))
    return git(home, "rev-parse", name)


def feature_rejected_at_spec(root):
    """A home whose F-900 is rejected at the spec gate, so the next stage is its revise round."""
    home = make_sdd_home(root)
    assert run_driver(home, "start", FEATURE_ID).returncode == 0
    rejected = run_driver(home, "reject", FEATURE_ID, "spec", "-m", "Tighten the scope.")
    assert rejected.returncode == 0, rejected.stderr
    return home, home / ".sdd" / "worktrees" / FEATURE_ID


def status_of(home):
    rows = json.loads(run_driver(home, "status", "--json").stdout)
    row = next(row for row in rows if row["id"] == FEATURE_ID)
    return f"{row['status']} {row['detail']}"


def send_and_run(tmp_path, home, **merge):
    """`run` with merge settings, then the job. Returns the store, run ID, the feature head sent and
    the attempt's outcome."""
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER, **merge)
    head_sent = git(home / ".sdd" / "worktrees" / FEATURE_ID, "rev-parse", "HEAD")
    job = run_job(tmp_path, tmp_path / "bucket", run_id)
    assert job.returncode == 0, job.stdout + job.stderr
    outcome = json.loads(store.read(f"{attempt_folder(FEATURE_ID, run_id, 1)}/manifest.json")[0])
    return store, run_id, head_sent, outcome


def test_fr33_a_clean_merge_is_committed_before_the_stage(tmp_path):
    home, worktree = feature_at_approved_spec(tmp_path / "cloud")
    other = branch_with_change(home, "docs/other.md", "Synthetic note from another branch.\n")

    store, _, _, outcome = send_and_run(tmp_path, home, merge_refs=["other"])
    pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert outcome["result_text"] == "awaiting plan"
    assert git(home, "merge-base", "--is-ancestor", other, f"sdd/{FEATURE_ID}") == ""   # merged
    assert (worktree / "docs" / "other.md").read_text() == "Synthetic note from another branch.\n"


def test_fr33_the_base_branch_itself_can_be_merged_before_the_stage(tmp_path):
    # T036, 9 Dec 2026: the owner merges the base into F-021 before its implement stage. The base
    # already travels in the bundle, so this checks that naming it again still merges it.
    home, worktree = feature_at_approved_spec(tmp_path / "cloud")
    commit_file(home, "docs/catalogue.md", "Synthetic catalogue line added on the base.\n", "catalogue on base")
    base_head = git(home, "rev-parse", BASE_BRANCH)

    store, _, _, outcome = send_and_run(tmp_path, home, merge_refs=[BASE_BRANCH])
    pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert outcome["result_text"] == "awaiting plan"
    assert git(home, "merge-base", "--is-ancestor", base_head, f"sdd/{FEATURE_ID}") == ""   # merged
    assert (worktree / "docs" / "catalogue.md").read_text() == "Synthetic catalogue line added on the base.\n"


def test_fr33_on_conflict_stop_aborts_the_merge_runs_no_stage_and_names_the_files(tmp_path):
    home, worktree = feature_at_approved_spec(tmp_path / "cloud")
    commit_file(worktree, SHARED, "The feature's version.\n", "shared on the feature")
    branch_with_change(home, SHARED, "The other branch's version.\n")

    store, _, head_sent, outcome = send_and_run(tmp_path, home, merge_refs=["other"])
    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert (outcome["result"], outcome["conflicting_files"]) == ("merge-conflict", [SHARED])
    assert f"conflicting files: {SHARED}" in report
    assert git(worktree, "rev-parse", "HEAD") == head_sent       # nothing merged, nothing committed
    assert status_of(home) == "approved spec"                    # no stage ran
    assert not (worktree / "specs" / "001-probe-feature" / "plan.md").exists()


def test_fr33_builder_mode_hands_the_conflict_to_the_revise_round_and_commits_the_merge(tmp_path):
    home, worktree = feature_rejected_at_spec(tmp_path / "cloud")
    other = branch_with_change(home, SPEC, "# Another branch's spec\n")

    store, _, _, outcome = send_and_run(tmp_path, home, merge_refs=["other"], on_conflict="builder")
    pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert outcome["result"] != "merge-conflict"
    assert git(home, "merge-base", "--is-ancestor", other, f"sdd/{FEATURE_ID}") == ""   # merged
    feedback = (worktree / "specs" / "001-probe-feature" / "review" / "spec-feedback-1.md").read_text()
    assert "Tighten the scope." in feedback and SPEC in feedback
    assert "<<<<<<<" not in (worktree / SPEC).read_text()


def test_fr33_builder_mode_keeps_nothing_if_a_conflict_marker_is_left(tmp_path):
    home, worktree = feature_rejected_at_spec(tmp_path / "cloud")
    commit_file(worktree, SHARED, "The feature's version.\n", "shared on the feature")
    branch_with_change(home, SHARED, "The other branch's version.\n")

    store, _, head_sent, outcome = send_and_run(tmp_path, home, merge_refs=["other"], on_conflict="builder")
    pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert (outcome["result"], outcome["conflicting_files"]) == ("merge-conflict", [SHARED])
    assert git(worktree, "rev-parse", "HEAD") == head_sent      # the feature came back as it left
    assert status_of(home) == "rejected spec"
    assert git(worktree, "status", "--porcelain") == ""


def test_fr33_builder_mode_is_refused_unless_the_gate_is_rejected(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    branch_with_change(home, SHARED, "The other branch's version.\n")

    with pytest.raises(CliRefusal, match="rejected"):
        run(home, FEATURE_ID, CONFIG, FolderObjectStore(tmp_path / "bucket"), DRIVER,
            merge_refs=["other"], on_conflict="builder")


def test_fr33_builder_mode_takes_one_ref(tmp_path):
    home, _ = feature_rejected_at_spec(tmp_path / "cloud")
    branch_with_change(home, SHARED, "One.\n", name="one")
    branch_with_change(home, "docs/two.md", "Two.\n", name="two")

    with pytest.raises(CliRefusal, match="one ref"):
        run(home, FEATURE_ID, CONFIG, FolderObjectStore(tmp_path / "bucket"), DRIVER,
            merge_refs=["one", "two"], on_conflict="builder")


def test_fr33_a_ref_must_be_a_local_branch(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "cloud")

    with pytest.raises(CliRefusal, match="no-such-branch"):
        run(home, FEATURE_ID, CONFIG, FolderObjectStore(tmp_path / "bucket"), DRIVER, merge_refs=["no-such-branch"])


def test_fr33_a_feature_that_has_not_started_has_no_branch_to_merge_into(tmp_path):
    home = make_sdd_home(tmp_path / "cloud")
    branch_with_change(home, SHARED, "The other branch's version.\n")

    with pytest.raises(CliRefusal, match="not started"):
        run(home, FEATURE_ID, CONFIG, FolderObjectStore(tmp_path / "bucket"), DRIVER, merge_refs=["other"])
