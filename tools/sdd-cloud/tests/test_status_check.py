"""The job's status check after a stage (plan section 6, step 10; spec FR-16, FR-29 to FR-31).

T036 finding (9 Dec 2026): F-021's spec stage reached its gate in the cloud, then `sdd status
--json` failed in the job (KeyError: 'worktree', from another feature started on the laptop). The
job crashed before it wrote its outcome, so Cloud Run's retry ran the whole stage again, which
crashed the same way, and the lease stayed `running` with nothing to pull.

Two rules follow. Another feature started on the laptop never stops the job reading its own
feature's status. And if the status still cannot be read, the stage's work goes back to the laptop
as `failed at status check (...)`, with exit 0 and no stage retry: the stage may have finished, so
it is never run twice for this.
"""
import json

from driver import DRIVER, FEATURE_ID, PROBE_MANIFEST, REPO_ROOT
from gitrepo import git
from test_outcome import load_entrypoint
from test_retry import ENOUGH_TIME, attempt_outcome
from test_round_trip import CONFIG, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull, run
from sdd_cloud.lease import read_lease
from sdd_cloud.outcome import Outcome

OTHER_FEATURE = "F-901"
# What `pull` and the wip commit say when the status could not be read after the stage.
UNREADABLE = "failed at status check (sdd status --json exited 1: KeyError: 'worktree')"

# A driver whose `status --json` fails as the real one did in the job; every other command is the
# real driver. The job uses it through SDD_PACKAGE_DIR, as for a repository with no driver.
FAILING_STATUS_DRIVER = f'''\
import runpy
import sys

REAL = {str(REPO_ROOT / "tools" / "sdd.py")!r}
if sys.argv[1:] == ["status", "--json"]:
    print("Traceback (most recent call last):", file=sys.stderr)
    print("KeyError: 'worktree'", file=sys.stderr)
    sys.exit(1)
sys.path.insert(0, REAL.rsplit("/", 1)[0])
sys.argv[0] = REAL
runpy.run_path(REAL, run_name="__main__")
'''


def another_feature_started_on_the_laptop(home):
    """F-901 in the manifest, started on the laptop: its state has a run and a worktree."""
    (home / "features.yml").write_text(PROBE_MANIFEST + (
        f"  - id: {OTHER_FEATURE}\n"
        "    title: Second probe feature\n"
        "    description: A synthetic feature started on the laptop.\n"))
    git(home, "commit", "-q", "-am", "a second probe feature")
    (home / ".sdd" / "state" / f"{OTHER_FEATURE}.json").write_text(json.dumps(
        {"id": OTHER_FEATURE, "run_id": "run-on-the-laptop",
         "worktree": str(home / ".sdd" / "worktrees" / OTHER_FEATURE)}))


def failing_status_driver(tmp_path):
    package = tmp_path / "package"
    (package / "tools").mkdir(parents=True)
    (package / "tools" / "sdd.py").write_text(FAILING_STATUS_DRIVER)
    return str(package)


def test_fr16_a_feature_started_on_the_laptop_does_not_stop_the_job(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    another_feature_started_on_the_laptop(home)
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)

    job = run_job(tmp_path, tmp_path / "bucket", run_id)

    assert job.returncode == 0, job.stdout + job.stderr
    assert attempt_outcome(store, run_id)["result_text"] == "awaiting plan"
    assert "awaiting plan" in pull(home, FEATURE_ID, CONFIG, store, DRIVER)


def test_fr30_an_unreadable_status_sends_the_work_back_without_running_the_stage_again(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)

    job = run_job(tmp_path, tmp_path / "bucket", run_id,
                  SDD_PACKAGE_DIR=failing_status_driver(tmp_path), SDD_TASK_TIMEOUT=ENOUGH_TIME)

    assert job.returncode == 0, job.stdout + job.stderr   # Cloud Run does not retry the task
    assert "KeyError: 'worktree'" in job.stderr           # the status call's own error is in the log
    outcome = attempt_outcome(store, run_id)
    assert outcome["result_text"] == UNREADABLE
    assert outcome["stage_retry_used"] is False
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)
    assert "awaiting plan" in report                       # the laptop reads the status itself
    assert f"result: {UNREADABLE}" in report


def test_fr31_an_unreadable_status_is_never_a_reason_to_retry_the_stage():
    entrypoint = load_entrypoint()
    unreadable = Outcome("failed", UNREADABLE.removeprefix("failed at "))

    assert entrypoint.stage_retry_allowed(unreadable, stage_seconds=60, seconds_left=600) is False
    assert entrypoint.stage_retry_allowed(Outcome("failed", "plan"), stage_seconds=60, seconds_left=600) is True
