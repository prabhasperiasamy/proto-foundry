"""Checkpoints after each build round and at a crash (the coordinator's overnight retrospective of
11 Dec 2026, item 7).

The job already uploaded a checkpoint every 15 minutes (T043, progress.py), but only `peek` used it.
F-034's job crashed after its whole stage had run (finding 11), and since item 3 `pull` gives such a
feature back as it was sent, so the stage's work was lost. Now:
- a build round that ends (a new line in the driver's `.sdd-verify/build-rounds.log`) brings the next
  checkpoint forward at once;
- a job that crashes while it holds the feature writes one last checkpoint, scanned like the others;
- `pull` after a crash fetches that checkpoint into the peek ref and names the one command that keeps
  it. It keeps nothing by itself: the checkpoint is the worktree as it was mid-way, and a person
  decides.
"""
import datetime as dt
import time

from driver import DRIVER, FEATURE_ID
from gitrepo import TEST_IDENTITY, git
from test_crash_hand_back import crash_like_f034
from test_outcome import load_entrypoint
from test_progress import FEATURE_DIR, TASKS, wait_for, worktree_mid_implement
from test_redact import stage_writes, synthetic_credential
from test_round_trip import CONFIG, feature_at_approved_spec, job_env

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull, run
from sdd_cloud.layout import checkpoint_key, peek_ref
from sdd_cloud.progress import StageWatch

RUN_ID = f"{FEATURE_ID}-20261211T060000-0001"


# After each build round -------------------------------------------------------------------------

def watch_on(tmp_path, store, worktree, head):
    """A progress watch whose 15-minute checkpoint never comes during the test."""
    inputs = {"feature": FEATURE_ID, "run_id": RUN_ID, "stage": "implement", "feature_head": head,
              "base_commit": head, "settings": {"snapshot_exclude": []}, "git_identity": list(TEST_IDENTITY)}
    log = tmp_path / "stage.log"
    log.write_text("")
    return StageWatch(store, inputs, worktree, log, "local", 1, {},
                      {"follow": 0.05, "progress": 3600, "checkpoint": 3600})


def test_each_build_round_that_ends_brings_a_checkpoint_at_once(tmp_path):
    worktree = worktree_mid_implement(tmp_path, dt.datetime.now(dt.timezone.utc))
    head = git(worktree, "rev-parse", "HEAD")
    rounds = worktree / ".sdd-verify" / "build-rounds.log"
    rounds.parent.mkdir()
    rounds.write_text("round 1: ticked 2, tasks 2/3 done -> another round\n")   # before the watch began
    store = FolderObjectStore(tmp_path / "bucket")
    key = checkpoint_key(FEATURE_ID, RUN_ID, 1)
    watch = watch_on(tmp_path, store, worktree, head)

    watch.start()
    try:
        time.sleep(0.5)   # several of the watch's checks
        assert not store.list(key)   # a round logged before the watch began brings none
        (worktree / FEATURE_DIR / "tasks.md").write_text(TASKS.replace("- [ ] T003", "- [x] T003"))
        with rounds.open("a") as log:
            log.write("round 2: ticked 1, tasks 3/3 done -> stop: every task is ticked\n")
        wait_for(lambda: store.list(key), seconds=30)
    finally:
        watch.stop()

    commit = watch.checkpoint["commit"]
    assert "- [x] T003" in git(worktree, "show", f"{commit}:{FEATURE_DIR}/tasks.md")


# At a crash -----------------------------------------------------------------------------------

def crashed_after_the_stage(tmp_path, monkeypatch, **extra):
    """A laptop feature sent to the cloud, and a job, run in this process, that crashes as F-034's
    did: after the stage, when it commits the stage's work. Returns (home, worktree, store, run_id)."""
    home, worktree = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    for name, value in job_env(tmp_path, tmp_path / "bucket", run_id, **extra).items():
        monkeypatch.setenv(name, value)
    entrypoint = load_entrypoint()
    monkeypatch.setattr(entrypoint, "commit_wip", crash_like_f034)
    assert entrypoint.step_job() == 0
    return home, worktree, store, run_id


def test_a_crash_leaves_a_last_checkpoint_with_the_stage_work(tmp_path, monkeypatch):
    home, worktree, store, run_id = crashed_after_the_stage(tmp_path, monkeypatch)

    assert store.list(checkpoint_key(FEATURE_ID, run_id, 1))


def test_pull_after_a_crash_fetches_the_checkpoint_and_names_the_command_that_keeps_it(tmp_path, monkeypatch):
    home, worktree, store, run_id = crashed_after_the_stage(tmp_path, monkeypatch)
    sent_head = git(worktree, "rev-parse", "HEAD")

    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    ref = peek_ref(FEATURE_ID)
    assert git(home, "show", f"{ref}:{FEATURE_DIR}/plan.md").startswith("# Probe feature plan.md")
    assert git(worktree, "rev-parse", "HEAD") == sent_head   # pull keeps nothing by itself
    keep = f"git -C .sdd/worktrees/{FEATURE_ID} merge --ff-only {ref}"
    assert keep in report
    git(worktree, "merge", "--ff-only", ref)   # the command works: the checkpoint is on the sent head
    assert (worktree / FEATURE_DIR / "plan.md").exists()


def test_a_crash_checkpoint_holding_a_secret_is_never_uploaded(tmp_path, monkeypatch):
    value = synthetic_credential()
    home, worktree, store, run_id = crashed_after_the_stage(
        tmp_path, monkeypatch, ANTHROPIC_API_KEY=value,
        SDD_STUB_EXTRA_FILES=stage_writes(tmp_path, {f"{FEATURE_DIR}/notes.md": f"{value}\n"}))

    assert not store.list(checkpoint_key(FEATURE_ID, run_id, 1))
    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)
    assert "with its branch as it was sent" in report and peek_ref(FEATURE_ID) not in report
