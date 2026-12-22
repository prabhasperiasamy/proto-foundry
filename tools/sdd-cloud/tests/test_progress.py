"""Progress while a stage runs in the cloud, and `peek` (spec FR-35, FR-45; plan section 6, step 6;
tasks T039, T041).

The job writes `progress.json` beside the attempt's outputs at a fixed interval: the Spec Kit
step, the tasks ticked out of the total, and the minutes since the work last changed. At a longer
interval it writes `checkpoint.bundle`: the worktree as it is, committed from a temporary index,
so the branch, the index and the worktree stay as the stage left them. `sdd-cloud peek` prints the
record and fetches the checkpoint into a ref that is not a branch, and changes nothing else.

The owner made this a requirement for cloud-delegated builds on 9 Dec 2026, after F-021's
implement stage showed nothing while it ran (implementation-notes.md, "Phase 3, pulled ahead").
"""
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time

import pytest
from driver import DRIVER, FEATURE_ID
from gitrepo import TEST_IDENTITY, git
from test_round_trip import CONFIG, ENTRYPOINT, feature_at_approved_spec, job_env

from sdd_cloud.backends.base import NotFound
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, run

FEATURE_DIR = "specs/001-probe-feature"
TASKS = ("- [x] T001 [FR-01] first task\n"
         "- [X] T002 [FR-01] second task\n"
         "- [ ] T003 [FR-02] third task\n"
         "- [ ] a checklist line that is not a task\n")
# Short intervals, so a step the stub holds open gets several records and a checkpoint quickly.
FAST_PROGRESS = {"SDD_PROGRESS_SECONDS": "0.5", "SDD_CHECKPOINT_SECONDS": "1", "SDD_LOG_FOLLOW_SECONDS": "0.2"}


def progress_module():
    """Imported inside each test, so each test fails on its own until progress.py exists."""
    import sdd_cloud.progress as progress
    return progress


def layout_module():
    import sdd_cloud.layout as layout
    return layout


def commit_at(worktree, message, when):
    """Commit everything staged, dated `when`."""
    stamp = when.isoformat(timespec="seconds")
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=worktree, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp})


def worktree_mid_implement(root, now):
    """A git repository standing in for a feature's worktree during implement: an older Spec Kit
    run at a gate and the newest one at a running step, tasks.md with two of three tasks ticked,
    the last commit 30 minutes before `now`, and a new file written 10 minutes before `now`."""
    worktree = root / "worktree"
    worktree.mkdir(parents=True)
    git(worktree, "init", "-q", "-b", f"sdd/{FEATURE_ID}")
    git(worktree, "config", "user.name", TEST_IDENTITY[0])
    git(worktree, "config", "user.email", TEST_IDENTITY[1])
    (worktree / ".gitignore").write_text(".specify/feature.json\n.specify/workflows/runs/\n")
    (worktree / FEATURE_DIR).mkdir(parents=True)
    (worktree / FEATURE_DIR / "tasks.md").write_text(TASKS)
    git(worktree, "add", "-A")
    commit_at(worktree, "tasks", now - dt.timedelta(minutes=30))

    (worktree / ".specify").mkdir()
    (worktree / ".specify" / "feature.json").write_text(json.dumps({"feature_directory": FEATURE_DIR}))
    runs = worktree / ".specify" / "workflows" / "runs"
    for name, state, minutes_ago in (("older", {"status": "failed", "current_step_id": "gate-tasks"}, 60),
                                     ("newest", {"status": "running", "current_step_id": "implement"}, 1)):
        (runs / name).mkdir(parents=True)
        (runs / name / "state.json").write_text(json.dumps(state))
        stamp = (now - dt.timedelta(minutes=minutes_ago)).timestamp()
        os.utime(runs / name / "state.json", (stamp, stamp))

    new_file = worktree / "src" / "reminder.ts"
    new_file.parent.mkdir()
    new_file.write_text("export const reminder = 1;\n")
    stamp = (now - dt.timedelta(minutes=10)).timestamp()
    os.utime(new_file, (stamp, stamp))
    return worktree


# The progress record --------------------------------------------------------------------------

def test_fr35_the_record_holds_the_step_the_tasks_ticked_and_the_minutes_since_the_last_change(tmp_path):
    now = dt.datetime.now(dt.timezone.utc)
    worktree = worktree_mid_implement(tmp_path, now)

    record = progress_module().progress_record(worktree, now)

    assert (record["step"], record["step_status"]) == ("implement", "running")   # the newest run
    assert (record["tasks_ticked"], record["tasks_total"]) == (2, 3)             # task lines only
    assert record["minutes_since_change"] == 10                                  # the new file
    assert git(worktree, "status", "--porcelain") == "?? src/"                   # nothing staged


def test_fr35_before_spec_kit_runs_or_tasks_md_exists_the_record_says_so(tmp_path):
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    git(worktree, "init", "-q")
    git(worktree, "config", "user.name", TEST_IDENTITY[0])
    git(worktree, "config", "user.email", TEST_IDENTITY[1])
    (worktree / "notes.md").write_text("first\n")
    git(worktree, "add", "-A")
    now = dt.datetime.now(dt.timezone.utc)
    commit_at(worktree, "first", now)

    record = progress_module().progress_record(worktree, now)

    assert (record["step"], record["tasks_ticked"], record["tasks_total"]) == (None, None, None)
    assert record["minutes_since_change"] == 0


def test_fr35_the_record_reads_as_one_line_for_a_person(tmp_path):
    now = dt.datetime(2026, 12, 9, 2, 0, tzinfo=dt.timezone.utc)
    record = {"stage": "implement", "step": "implement", "step_status": "running", "tasks_ticked": 12,
              "tasks_total": 30, "last_change_at": "2026-12-09T01:53:00+00:00", "minutes_since_change": 4,
              "written_at": "2026-12-09T01:57:00+00:00"}
    starting = {"stage": "specify", "step": None, "step_status": None, "tasks_ticked": None, "tasks_total": None,
                "last_change_at": None, "minutes_since_change": None, "written_at": "2026-12-09T02:00:00+00:00"}

    assert progress_module().progress_text(record, now) == (
        "stage implement: step implement (running); tasks 12 of 30 ticked; "
        "last change 7 min ago; recorded 3 min ago")
    assert progress_module().progress_text(starting, now) == (
        "stage specify: no Spec Kit step yet; no tasks.md yet; no change yet; recorded 0 min ago")


# The checkpoint -------------------------------------------------------------------------------

def test_fr45_a_checkpoint_comes_from_a_temporary_index_and_leaves_branch_index_and_worktree_alone(tmp_path):
    now = dt.datetime.now(dt.timezone.utc)
    worktree = worktree_mid_implement(tmp_path, now)
    (worktree / FEATURE_DIR / "tasks.md").write_text(TASKS.replace("- [ ] T003", "- [x] T003"))
    git(worktree, "add", f"{FEATURE_DIR}/tasks.md")                        # staged
    (worktree / "README.md").write_text("not staged yet\n")                 # untracked
    (worktree / "test-results").mkdir()
    (worktree / "test-results" / "run.txt").write_text("excluded\n")       # snapshot_exclude
    head, branches = git(worktree, "rev-parse", "HEAD"), git(worktree, "for-each-ref", "refs/heads")
    status, staged = git(worktree, "status", "--porcelain"), git(worktree, "diff", "--cached")
    bundle = tmp_path / "checkpoint.bundle"

    commit = progress_module().write_checkpoint(worktree, head, ["test-results/"], TEST_IDENTITY, bundle)

    assert git(worktree, "rev-parse", "HEAD") == head
    assert git(worktree, "for-each-ref", "refs/heads") == branches
    assert git(worktree, "status", "--porcelain") == status
    assert git(worktree, "diff", "--cached") == staged
    assert git(worktree, "rev-parse", f"{commit}^") == head
    assert git(worktree, "show", f"{commit}:README.md") == "not staged yet"
    assert "- [x] T003" in git(worktree, "show", f"{commit}:{FEATURE_DIR}/tasks.md")
    assert "test-results" not in git(worktree, "ls-tree", "-r", "--name-only", commit)
    heads = git(worktree, "bundle", "list-heads", str(bundle))
    assert heads == f"{commit} {progress_module().CHECKPOINT_REF}"


# In the job, and `peek` -----------------------------------------------------------------------

def read_record(store, key):
    try:
        return json.loads(store.read(key)[0])
    except NotFound:
        return None


def wait_for(check, seconds=60):
    """Poll `check` until it returns something, or fail the test."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = check()
        if found:
            return found
        time.sleep(0.1)
    pytest.fail(f"nothing after {seconds} s")


def running_with_checkpoint(store, key):
    """The progress record once it shows the stub's running plan step and a checkpoint, else None."""
    record = read_record(store, key)
    if record and record["step"] == "plan" and (record.get("checkpoint") or {}).get("commit"):
        return record
    return None


def laptop_snapshot(home, worktree):
    """What peek must not change: the branches, the worktree and its index, and every file under
    .sdd except the worktrees (their content is covered by the worktree's status)."""
    sdd_files = {}
    for path in sorted((home / ".sdd").rglob("*")):
        if path.is_file() and "worktrees" not in path.relative_to(home / ".sdd").parts:
            sdd_files[str(path.relative_to(home))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"branches": git(home, "for-each-ref", "refs/heads", "refs/remotes"),
            "head": git(worktree, "rev-parse", "HEAD"), "status": git(worktree, "status", "--porcelain"),
            "staged": git(worktree, "diff", "--cached"), "sdd": sdd_files}


def test_fr35_fr45_while_the_stage_runs_peek_shows_its_progress_and_fetches_its_checkpoint(tmp_path):
    from sdd_cloud.cli import peek

    home, worktree = feature_at_approved_spec(tmp_path / "cloud")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    progress_key = layout_module().progress_key(FEATURE_ID, run_id, 1)
    # The stub keeps the plan step running, with plan.md written but not committed, until released.
    # The job's output goes to a file, so a long wait never fills a pipe and stops the job.
    release, out_file = tmp_path / "release-the-step", tmp_path / "job.out"
    with open(out_file, "w") as output:
        job = subprocess.Popen([sys.executable, str(ENTRYPOINT)], stdout=output, stderr=subprocess.STDOUT,
                               text=True, env=job_env(tmp_path, tmp_path / "bucket", run_id,
                                                      SDD_STUB_HOLD_UNTIL=str(release), **FAST_PROGRESS))
        try:
            wait_for(lambda: running_with_checkpoint(store, progress_key))
            before = laptop_snapshot(home, worktree)
            report = peek(home, FEATURE_ID, store)
            after = laptop_snapshot(home, worktree)
        finally:
            release.touch()
            job.wait(timeout=180)
    out = out_file.read_text()

    assert job.returncode == 0, out
    assert before == after                                   # no branch, worktree or .sdd file changed
    assert "step plan (running)" in report
    peek_ref = layout_module().peek_ref(FEATURE_ID)
    assert peek_ref in report and not peek_ref.startswith("refs/heads/")
    assert git(home, "rev-parse", f"{peek_ref}^") == before["head"]   # on top of the head the laptop sent
    assert git(home, "show", f"{peek_ref}:{FEATURE_DIR}/plan.md").startswith("# Probe feature plan.md")
    assert f"sdd-cloud progress: {FEATURE_ID}" in out          # each record is a line in Cloud Logging
    assert read_record(store, progress_key)["step"] == "gate-plan"   # a last record when the stage ends


def test_fr35_a_queued_run_has_no_progress_yet(tmp_path):
    from sdd_cloud.cli import peek

    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)

    report = peek(home, FEATURE_ID, store)

    assert report == f"{FEATURE_ID} is queued (run {run_id}): the stage has not started, so there is no progress yet."
    assert "peek" not in git(home, "for-each-ref")


def test_fr45_peek_refuses_a_feature_the_cloud_does_not_hold(tmp_path):
    from sdd_cloud.cli import peek

    home, _ = feature_at_approved_spec(tmp_path / "cloud")

    with pytest.raises(CliRefusal, match="not in the cloud"):
        peek(home, FEATURE_ID, FolderObjectStore(tmp_path / "bucket"))
