"""The stage retry inside one execution, and Cloud Run's second attempt (spec FR-31, FR-32; plan
section 6, steps 2, 9 and 13; tasks T023, T024).

FR-31: a stage that failed at a step is retried once with `sdd retry`, if enough of the task's time
remains. The plan leaves "enough" open; the rule here (PROPOSAL, implementation-notes.md T023) is
that the time left is at least what the first try took. The job learns its time limit from
SDD_TASK_TIMEOUT, which Terraform sets to the job's own timeout.

FR-32: Cloud Run's second attempt starts again from the same inputs, writes under its own number,
and never replaces a finished result.
"""
import json

import pytest
from driver import DRIVER, FEATURE_ID
# The round trip's helpers: the same laptop feature and the same job run as T017's test.
from test_outcome import load_entrypoint
from test_round_trip import CONFIG, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull, run
from sdd_cloud.layout import attempt_folder, result_key
from sdd_cloud.lease import move_lease, read_lease
from sdd_cloud.outcome import Outcome

ENOUGH_TIME = "3600s"   # Cloud Run's form for a timeout: a number of seconds and "s"


@pytest.fixture(scope="module")
def entrypoint():
    return load_entrypoint()


@pytest.mark.parametrize("outcome, allowed", [
    (Outcome("failed", "plan"), True),
    (Outcome("awaiting", "plan"), False),
    (Outcome("done"), False),
    (Outcome("stopped", "plan", "governance/stops/note.md"), False),   # a person decides first
    (Outcome("usage-limit", "plan"), False),                           # it would hit the same limit
])
def test_fr31_only_a_failed_step_is_retried(entrypoint, outcome, allowed):
    assert entrypoint.stage_retry_allowed(outcome, stage_seconds=60, seconds_left=600) is allowed


def test_fr31_a_retry_needs_as_much_time_left_as_the_first_try_took(entrypoint):
    failed = Outcome("failed", "implement")

    assert entrypoint.stage_retry_allowed(failed, stage_seconds=600, seconds_left=600) is True
    assert entrypoint.stage_retry_allowed(failed, stage_seconds=601, seconds_left=600) is False
    assert entrypoint.stage_retry_allowed(failed, stage_seconds=60, seconds_left=None) is False   # limit unknown


def test_fr31_the_time_left_comes_from_the_task_timeout(entrypoint):
    assert entrypoint.seconds_left(100.0, {"SDD_TASK_TIMEOUT": "3600s"}, now=160.0) == 3540.0
    assert entrypoint.seconds_left(100.0, {}, now=160.0) is None
    assert entrypoint.seconds_left(100.0, {"SDD_TASK_TIMEOUT": "1h"}, now=160.0) is None   # not Cloud Run's form


def queued_run(tmp_path):
    """A laptop feature approved at the spec gate and sent to the folder bucket."""
    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    store = FolderObjectStore(tmp_path / "bucket")
    return home, store, run(home, FEATURE_ID, CONFIG, store, DRIVER)


def failures(tmp_path, count):
    """The stub's failure counter: each resume fails while it is above 0."""
    counter = tmp_path / "stub-failures"
    counter.write_text(str(count))
    return str(counter)


def attempt_outcome(store, run_id, attempt=1):
    return json.loads(store.read(f"{attempt_folder(FEATURE_ID, run_id, attempt)}/manifest.json")[0])


def test_fr31_a_failed_step_is_retried_once_when_time_remains(tmp_path):
    home, store, run_id = queued_run(tmp_path)

    job = run_job(tmp_path, tmp_path / "bucket", run_id,
                  SDD_STUB_FAILURES=failures(tmp_path, 1), SDD_TASK_TIMEOUT=ENOUGH_TIME)

    assert job.returncode == 0, job.stdout + job.stderr
    outcome = attempt_outcome(store, run_id)
    assert (outcome["result_text"], outcome["stage_retry_used"]) == ("awaiting plan", True)
    assert "awaiting plan" in pull(home, FEATURE_ID, CONFIG, store, DRIVER)


def test_fr31_no_retry_when_the_time_left_is_too_short(tmp_path):
    home, store, run_id = queued_run(tmp_path)

    # 0s: no time left at all. (1s was not enough to make the point: the stub stage takes well under
    # a second, so a retry still fitted.)
    job = run_job(tmp_path, tmp_path / "bucket", run_id,
                  SDD_STUB_FAILURES=failures(tmp_path, 1), SDD_TASK_TIMEOUT="0s")

    assert job.returncode == 0, job.stdout + job.stderr   # a failed step is an answer, not a crash
    outcome = attempt_outcome(store, run_id)
    assert (outcome["result_text"], outcome["stage_retry_used"]) == ("failed at plan", False)


def test_fr31_the_stage_is_retried_once_only(tmp_path):
    _, store, run_id = queued_run(tmp_path)

    job = run_job(tmp_path, tmp_path / "bucket", run_id,
                  SDD_STUB_FAILURES=failures(tmp_path, 2), SDD_TASK_TIMEOUT=ENOUGH_TIME)

    assert job.returncode == 0, job.stdout + job.stderr
    outcome = attempt_outcome(store, run_id)   # a second retry would have reached the gate
    assert (outcome["result_text"], outcome["stage_retry_used"]) == ("failed at plan", True)


def lease_running_for_attempt_1(store):
    """Where Cloud Run's second attempt finds the lease: attempt 1 took it, then the task died."""
    return move_lease(store, read_lease(store, FEATURE_ID), "running", execution="sdd-step-abc12", attempt=1)


def test_fr32_a_second_attempt_after_a_crash_writes_under_its_own_number(tmp_path):
    home, store, run_id = queued_run(tmp_path)
    lease_running_for_attempt_1(store)
    partial = f"{attempt_folder(FEATURE_ID, run_id, 1)}/log.txt"
    store.put_bytes(partial, b"attempt 1 died here\n")

    job = run_job(tmp_path, tmp_path / "bucket", run_id, CLOUD_RUN_TASK_ATTEMPT="1")   # Cloud Run counts from 0

    assert job.returncode == 0, job.stdout + job.stderr
    assert json.loads(store.read(result_key(FEATURE_ID, run_id))[0])["attempt"] == 2
    assert store.read(partial)[0] == b"attempt 1 died here\n"   # attempt 1's leftovers are not touched
    assert attempt_outcome(store, run_id, attempt=2)["result_text"] == "awaiting plan"
    assert "awaiting plan" in pull(home, FEATURE_ID, CONFIG, store, DRIVER)


def test_fr32_a_second_attempt_never_replaces_a_finished_result(tmp_path):
    _, store, run_id = queued_run(tmp_path)
    lease_running_for_attempt_1(store)
    # Attempt 1 wrote its result, then died before it could move the lease to held.
    store.create(result_key(FEATURE_ID, run_id), json.dumps({"attempt": 1, "execution": "sdd-step-abc12"}).encode())

    job = run_job(tmp_path, tmp_path / "bucket", run_id, CLOUD_RUN_TASK_ATTEMPT="1")

    assert job.returncode == 0, job.stdout + job.stderr
    assert json.loads(store.read(result_key(FEATURE_ID, run_id))[0])["attempt"] == 1
    assert store.list(attempt_folder(FEATURE_ID, run_id, 2)) == []   # the stage did not run again
    lease = read_lease(store, FEATURE_ID)
    assert (lease.data["state"], lease.data["attempt"]) == ("held", 1)
