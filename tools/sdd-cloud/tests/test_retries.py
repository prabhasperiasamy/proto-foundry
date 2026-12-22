"""The coordinator's retry check (phase 6, package P4; spec FR-73, SC-14, Q19; tasks T120).

The dispatcher starts the coordinator job with SDD_JOB_KIND=requeue for a held run that ended
`failed` at a step, or at a usage limit once it reset (T119). The job:
1. does nothing if the run is no longer held in the cloud, or the owner put the feature on hold;
2. counts the failed attempts at that step, back along the runs it retried. The job's own stage
   retry in one execution (FR-31) counts as an attempt;
3. stops when the step failed again after its one retry (FR-73), or after three failed attempts at
   the step (G04): a `retry-limit` event, and `status` says why and names the next command;
4. otherwise rebuilds the repository from the run's outputs, as for a gate draft, and queues a
   `retry` run as the coordinator: new inputs, the lease moved `held` -> `queued` naming the run
   it retries, a record of which run that is, a queue entry and a `retried` event.

Q19 (B): the job records when a usage limit resets, from the line the CLI prints ("resets 9pm"),
as a time with its zone in the run's manifest, which the dispatcher compares (T119).
"""
import datetime as dt
import json
import subprocess
import sys
from zoneinfo import ZoneInfo

import pytest
from conftest import FIXTURES
from driver import DRIVER, FEATURE_ID
from gitrepo import git
from test_monitoring import cloud_feature, put_json
from test_round_trip import CONFIG, ENTRYPOINT, feature_at_approved_spec, job_env

from sdd_cloud.agent_context import COORDINATOR
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.events import publish, read_events
from sdd_cloud.layout import attempt_folder, hold_key, input_folder, result_key, retry_record_key
from sdd_cloud.lease import read_lease
from sdd_cloud.monitoring import event_line, status_data
from sdd_cloud.outcome import classify, reset_time
from sdd_cloud.retries import Attempts, attempts_at_step, limit_reason

SLOTS = {"total": 3, "heavy": 2}
LIMIT_LINE = "Claude usage limit reached · resets 9pm"


# Helpers -----------------------------------------------------------------------------------------

def failed_in_cloud(tmp_path, failures: int, **step_env):
    """F-900's plan stage ran in the cloud and failed at its step (the stub fails `failures` times
    in all, across runs). The base commit carries sdd-cloud.yaml, which the coordinator reads."""
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    # The stub fails at the plan step, so its retry is the stage retry:plan, which needs a class.
    settings = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text()
    assert settings.count(" finish]") == 1
    (home / "sdd-cloud.yaml").write_text(settings.replace(" finish]", ' finish, "retry:plan"]'))
    git(home, "add", "sdd-cloud.yaml")
    git(home, "commit", "-q", "-m", "sdd-cloud settings")
    store = FolderObjectStore(tmp_path / "bucket")
    counter = tmp_path / "stub-failures"
    counter.write_text(str(failures))
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    stepped = in_job(tmp_path, "step-1", run_id, "step", SDD_STUB_FAILURES=str(counter), **step_env)
    assert stepped.returncode == 0, stepped.stderr
    return store, run_id, counter


def in_job(tmp_path, name, run_id, kind, **extra):
    """Run the entrypoint as Cloud Run would, as job `kind`, in its own folder."""
    (tmp_path / name).mkdir()
    env = job_env(tmp_path / name, tmp_path / "bucket", run_id, SDD_JOB_KIND=kind,
                  CLOUD_RUN_EXECUTION=f"sdd-{name}", **extra)
    return subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)


def result_of(store, run_id):
    result = json.loads(store.read(result_key(FEATURE_ID, run_id))[0])
    return json.loads(store.read(f"{result['outputs']}/manifest.json")[0])


def event_kinds(store):
    return [event["kind"] for event in read_events(store)]


def earlier_run(store, feature, run_id, result, step, retried_from=None, stage_retry_used=False):
    """A run that ended before the one the cloud holds now: its result and manifest, and, if it
    was itself a retry, the record naming the run it retried."""
    folder = attempt_folder(feature, run_id, 1)
    put_json(store, f"{folder}/manifest.json", {"result": result, "detail": step, "stage_retry_used": stage_retry_used,
                                                "result_text": f"failed at {step}" if result == "failed" else result})
    put_json(store, result_key(feature, run_id), {"attempt": 1, "result": result, "outputs": folder})
    if retried_from:
        put_json(store, retry_record_key(feature, run_id), {"previous_run": retried_from, "step": step})


def held_after(store, feature, result, step, retried_from, stage_retry_used=False):
    """The run the cloud holds now, a retry of `retried_from`."""
    run_id = cloud_feature(store, feature, "held", minute=9, result=result,
                           result_text=f"failed at {step}" if result == "failed" else result)
    folder = attempt_folder(feature, run_id, 1)
    put_json(store, f"{folder}/manifest.json", {"result": result, "detail": step, "stage_retry_used": stage_retry_used,
                                                "result_text": f"failed at {step}" if result == "failed" else result})
    put_json(store, retry_record_key(feature, run_id), {"previous_run": retried_from, "step": step})
    return run_id


# The retry (FR-73) -------------------------------------------------------------------------------

def test_fr73_a_failed_step_is_sent_again_as_a_retry_run_which_carries_on(tmp_path):
    store, run_id, _ = failed_in_cloud(tmp_path, failures=1)
    assert result_of(store, run_id)["result_text"] == "failed at plan"

    checked = in_job(tmp_path, "requeue-1", run_id, "requeue")

    assert checked.returncode == 0, checked.stderr
    lease = read_lease(store, FEATURE_ID).data
    assert lease["state"] == "queued" and lease["run_id"] != run_id
    assert (lease["previous_run"], lease["started_by"]) == (run_id, COORDINATOR)
    retry_run = lease["run_id"]
    inputs = json.loads(store.read(f"{input_folder(FEATURE_ID, retry_run)}/manifest.json")[0])
    assert inputs["action"] == "retry"
    assert json.loads(store.read(retry_record_key(FEATURE_ID, retry_run))[0])["previous_run"] == run_id
    assert any(json.loads(store.read(key)[0])["run_id"] == retry_run for key in store.list("queue/"))
    assert event_kinds(store)[-1] == "retried"
    assert f"queued run {retry_run}" in checked.stdout

    stepped = in_job(tmp_path, "step-2", retry_run, "step")   # the stub fails no more

    assert stepped.returncode == 0, stepped.stderr
    assert result_of(store, retry_run)["result_text"] == "awaiting plan"


def test_fr73_a_step_that_fails_again_after_its_retry_stops_and_status_says_why(tmp_path):
    store, run_id, counter = failed_in_cloud(tmp_path, failures=2)
    in_job(tmp_path, "requeue-1", run_id, "requeue")
    retry_run = read_lease(store, FEATURE_ID).data["run_id"]
    in_job(tmp_path, "step-2", retry_run, "step", SDD_STUB_FAILURES=str(counter))
    queued_before = sorted(store.list("queue/"))

    checked = in_job(tmp_path, "requeue-2", retry_run, "requeue")

    assert checked.returncode == 0, checked.stderr
    lease = read_lease(store, FEATURE_ID).data
    assert (lease["state"], lease["run_id"]) == ("held", retry_run)   # left for a person
    assert sorted(store.list("queue/")) == queued_before
    (limit,) = [event for event in read_events(store) if event["kind"] == "retry-limit"]
    assert limit["run_id"] == retry_run and limit["details"]["step"] == "plan"
    assert "plan failed again after its one retry" in limit["details"]["reason"]
    (row,) = status_data(store, None, SLOTS)["features"]
    assert row["next_command"] == f"sdd-cloud pull {FEATURE_ID}"
    assert "plan failed again after its one retry" in row["note"] and "G04" in row["note"]


# Counting failed attempts (FR-73, G04) -------------------------------------------------------------

def test_g04_the_third_failed_attempt_at_a_step_stops(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    earlier_run(store, "F-103", "F-103-r1", "usage-limit", "implement")
    earlier_run(store, "F-103", "F-103-r2", "usage-limit", "implement", retried_from="F-103-r1")
    run_id = held_after(store, "F-103", "usage-limit", "implement", retried_from="F-103-r2")

    attempts = attempts_at_step(store, "F-103", run_id)

    assert attempts == Attempts(step="implement", attempts=3, failed_runs=0)
    assert "3 failed attempts at implement" in limit_reason(attempts)


def test_g04_two_usage_limits_at_a_step_are_still_retried(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    earlier_run(store, "F-103", "F-103-r1", "usage-limit", "implement")
    run_id = held_after(store, "F-103", "usage-limit", "implement", retried_from="F-103-r1")

    assert limit_reason(attempts_at_step(store, "F-103", run_id)) is None


def test_g04_the_jobs_own_stage_retry_counts_as_an_attempt(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    earlier_run(store, "F-103", "F-103-r1", "failed", "implement", stage_retry_used=True)
    run_id = held_after(store, "F-103", "usage-limit", "implement", retried_from="F-103-r1")

    assert attempts_at_step(store, "F-103", run_id).attempts == 3


def test_fr73_a_failure_at_another_step_is_counted_on_its_own(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    earlier_run(store, "F-103", "F-103-r1", "failed", "plan")
    run_id = held_after(store, "F-103", "failed", "implement", retried_from="F-103-r1")

    attempts = attempts_at_step(store, "F-103", run_id)

    assert attempts == Attempts(step="implement", attempts=1, failed_runs=1)
    assert limit_reason(attempts) is None


def test_g04_a_run_at_the_limit_is_stopped_before_anything_is_rebuilt(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    earlier_run(store, FEATURE_ID, f"{FEATURE_ID}-r1", "failed", "implement")
    run_id = held_after(store, FEATURE_ID, "failed", "implement", retried_from=f"{FEATURE_ID}-r1")

    checked = in_job(tmp_path, "requeue", run_id, "requeue")

    assert checked.returncode == 0, checked.stderr
    assert event_kinds(store) == ["retry-limit"]
    assert not (tmp_path / "requeue" / "job-work" / "repo").exists()


# Nothing is retried (FR-52) ----------------------------------------------------------------------

def test_fr52_no_retry_for_a_feature_on_hold(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = cloud_feature(store, FEATURE_ID, "held", minute=3, result="failed", result_text="failed at implement")
    put_json(store, hold_key(FEATURE_ID), {"by": "owner", "at": "2026-12-18T04:00:00+00:00"})
    lease_before = store.read(f"features/{FEATURE_ID}/lease.json")

    checked = in_job(tmp_path, "requeue", run_id, "requeue")

    assert checked.returncode == 0, checked.stderr
    assert "on hold" in checked.stdout
    assert store.read(f"features/{FEATURE_ID}/lease.json") == lease_before and read_events(store) == []


def test_fr73_a_run_pulled_meanwhile_is_left_alone(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = cloud_feature(store, FEATURE_ID, "held", minute=3, result="failed", result_text="failed at implement")
    _, generation = store.read(f"features/{FEATURE_ID}/lease.json")
    store.delete(f"features/{FEATURE_ID}/lease.json", generation)   # what pull does

    checked = in_job(tmp_path, "requeue", run_id, "requeue")

    assert checked.returncode == 0, checked.stderr
    assert "no longer held" in checked.stdout and read_events(store) == []


# status and watch name the next command ------------------------------------------------------------

def test_fr73_watch_says_what_a_retry_queued_and_what_a_limit_leaves_to_a_person():
    retried = {"at": "2026-12-18T04:00:00+00:00", "feature": "F-103", "kind": "retried", "run_id": "F-103-r1",
               "details": {"step": "implement", "result_text": "failed at implement", "next_run": "F-103-r2",
                           "stage": "retry:implement"}}
    limit = {"at": "2026-12-18T06:00:00+00:00", "feature": "F-103", "kind": "retry-limit", "run_id": "F-103-r2",
             "details": {"step": "implement", "attempts": 2, "reason": "implement failed again after its one retry"}}

    assert event_line(retried) == ("2026-12-18T04:00:00+00:00 F-103 retried (failed at implement; run F-103-r2 "
                                   "(retry:implement) queued). Next: none: the dispatcher starts it (sdd-cloud status)")
    assert event_line(limit) == ("2026-12-18T06:00:00+00:00 F-103 retry-limit (implement failed again after its one "
                                 "retry). Next: sdd-cloud pull F-103; a person decides the next step (G04)")


def test_q19_status_shows_when_a_usage_limit_resets(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = cloud_feature(store, "F-103", "held", minute=3, result="usage-limit")
    key = f"{attempt_folder('F-103', run_id, 1)}/manifest.json"
    put_json(store, key, {**json.loads(store.read(key)[0]), "resets_at": "2026-12-18T21:00:00+00:00"})

    (row,) = status_data(store, None, SLOTS)["features"]

    assert "the usage limit resets at 2026-12-18T21:00:00+00:00" in row["note"]


def test_fr73_status_keeps_the_limit_for_the_run_it_stopped_only(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = cloud_feature(store, "F-103", "held", minute=3, result="failed", result_text="failed at implement")
    publish(store, "retry-limit", "F-103", "F-103-an-earlier-run", "sdd-coordinate-x",
            {"step": "implement", "attempts": 3, "reason": "3 failed attempts at implement"})

    (row,) = status_data(store, None, SLOTS)["features"]

    assert row["run_id"] == run_id and "retry" not in row["note"]


# Q19 (B): when a usage limit resets ------------------------------------------------------------------

UTC_EVENING = dt.datetime(2026, 12, 18, 10, 0, tzinfo=dt.timezone.utc)


@pytest.mark.parametrize("line, now, resets_at", [
    (LIMIT_LINE, UTC_EVENING, "2026-12-18T21:00:00+00:00"),
    (LIMIT_LINE, UTC_EVENING.replace(hour=22), "2026-12-19T21:00:00+00:00"),   # 9pm has passed today
    ("Claude usage limit reached · resets 9:30am", UTC_EVENING, "2026-12-19T09:30:00+00:00"),
    ("Claude usage limit reached · resets 12am", UTC_EVENING, "2026-12-19T00:00:00+00:00"),
    ("You've reached your 5-hour usage limit · resets 3pm (Australia/Sydney)", UTC_EVENING,
     "2026-12-19T15:00:00+11:00"),   # 10:00 UTC is 21:00 in Sydney, so 3pm there is tomorrow's
    ("spend limit reached · resets Aug 8", UTC_EVENING, "2027-08-08T00:00:00+00:00"),
    ("spend limit reached · resets Dec 25, 6am", UTC_EVENING, "2026-12-25T06:00:00+00:00"),
])
def test_q19_the_reset_time_the_cli_prints_is_read_as_a_time_with_its_zone(line, now, resets_at):
    log = f"[agent_stage] stage=implement\n{line}\n\nStatus: failed\n"

    assert reset_time(log, now) == resets_at


@pytest.mark.parametrize("log", [
    "usage credit limit reached\n",                                  # no reset time printed
    "Credit balance is too low\n",
    'API Error: 429 {"type":"error","error":{"type":"rate_limit_error"}}\n',
    "Claude usage limit reached · resets soon\n",
    "Claude usage limit reached · resets 13pm\n",
    "spend limit reached · resets Feb 30\n",                         # a day the month does not have
    "the cache resets 9pm\n",                                        # not a limit message
])
def test_q19_no_reset_time_when_the_cli_printed_none_that_can_be_read(log):
    assert reset_time(log, UTC_EVENING) is None


def test_q19_the_newest_limit_line_gives_the_reset_time():
    log = "Claude usage limit reached · resets 2pm\nlater\nClaude usage limit reached · resets 9pm\n"

    assert reset_time(log, UTC_EVENING) == "2026-12-18T21:00:00+00:00"


def test_q19_classify_keeps_the_reset_time_of_a_usage_limit_only():
    row = {"id": FEATURE_ID, "status": "failed", "detail": "implement"}

    limited = classify(row, f"{LIMIT_LINE}\n", [], now=UTC_EVENING)
    noted = classify(row, f"{LIMIT_LINE}\n", ["governance/stops/F-900-note.md"], now=UTC_EVENING)

    assert (limited.result, limited.resets_at) == ("usage-limit", "2026-12-18T21:00:00+00:00")
    assert (noted.result, noted.resets_at) == ("stopped", None)


def test_q19_the_job_records_the_reset_time_in_the_runs_manifest(tmp_path):
    store, run_id, _ = failed_in_cloud(tmp_path, failures=1, SDD_STUB_FAILURE_TEXT=LIMIT_LINE, TZ="UTC")

    outcome = result_of(store, run_id)

    assert outcome["result"] == "usage-limit"
    resets_at = dt.datetime.fromisoformat(outcome["resets_at"])
    assert resets_at.astimezone(ZoneInfo("UTC")).strftime("%H:%M") == "21:00"
