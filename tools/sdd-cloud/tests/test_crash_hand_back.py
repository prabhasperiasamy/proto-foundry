"""A job whose own code fails gives the feature back (T036 finding 13: the coordinator's overnight
retrospective of 11 Dec 2026, item 3).

F-034's job crashed with "Argument list too long" (finding 11). Its lease was then marked failed, and
only a person could break it before the laptop held the feature again. Now the job writes a result
that says it crashed, with the stage log, and leaves the lease `held`. `pull` then gives the feature
back with its branch as it was sent. Nothing from the stage is kept: a crash can stop the job half way
through a commit or a merge.
"""
import errno
import json

from driver import DRIVER, FEATURE_ID
from gitrepo import git
from test_outcome import load_entrypoint
from test_round_trip import CONFIG, feature_at_approved_spec, job_env

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull, run
from sdd_cloud.lease import read_lease


def start_job_here(tmp_path, monkeypatch, bucket, run_id):
    """The job's entrypoint in this process, with the environment Cloud Run gives it, so a test can
    make one of its steps fail."""
    for key, value in job_env(tmp_path, bucket, run_id).items():
        monkeypatch.setenv(key, value)
    return load_entrypoint()


def crash_like_f034(*args, **kwargs):
    raise OSError(errno.E2BIG, "Argument list too long", "git")


def test_a_job_that_crashes_leaves_a_result_and_the_lease_held(tmp_path, monkeypatch):
    home, worktree = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    entrypoint = start_job_here(tmp_path, monkeypatch, tmp_path / "bucket", run_id)
    monkeypatch.setattr(entrypoint, "commit_wip", crash_like_f034)   # fails after the stage, as F-034's did

    assert entrypoint.step_job() == 0   # a retry would meet the same fault

    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    result = json.loads(store.read(f"features/{FEATURE_ID}/runs/{run_id}/result.json")[0])
    assert result["result"] == "infrastructure-error" and result["as_sent"] is True


def test_pull_after_a_crash_gives_the_feature_back_as_sent_with_the_log(tmp_path, monkeypatch):
    home, worktree = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    sent_head = git(worktree, "rev-parse", "HEAD")
    entrypoint = start_job_here(tmp_path, monkeypatch, tmp_path / "bucket", run_id)
    monkeypatch.setattr(entrypoint, "commit_wip", crash_like_f034)
    entrypoint.step_job()

    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert "crashed" in report and "Argument list too long" in report
    assert "with its branch as it was sent" in report
    assert read_lease(store, FEATURE_ID) is None
    assert not (home / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json").exists()
    assert git(worktree, "rev-parse", "HEAD") == sent_head
    log = (home / ".sdd" / "logs" / f"{FEATURE_ID}.log").read_text()
    assert "the job crashed: OSError" in log and "Traceback" in log


def test_a_crash_before_the_job_holds_the_lease_leaves_the_lease_alone(tmp_path, monkeypatch):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    entrypoint = start_job_here(tmp_path, monkeypatch, tmp_path / "bucket", run_id)
    monkeypatch.setattr(entrypoint, "start_lease", crash_like_f034)

    assert entrypoint.step_job() == 1   # as before: Cloud Run may retry, then the dispatcher marks it

    assert read_lease(store, FEATURE_ID).data["state"] == "queued"
    assert not store.list(f"features/{FEATURE_ID}/runs/{run_id}/result.json")
