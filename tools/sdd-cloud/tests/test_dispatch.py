"""The dispatcher: queued runs start within the slot limits (spec FR-36 to FR-38, US-04; plan
section 12; tasks T037, T038).

`run` writes a queue entry beside the lease. The dispatcher, inline in `run` and on a schedule in
the `sdd-dispatch` job, starts queued runs while a slot is free: the highest priority first, then
the earliest queued. Slots in use are the step jobs' running executions as Cloud Run lists them,
so a run started any other way counts too. Only one dispatcher acts at a time. It also checks each
running lease against its execution: one that ended with no result becomes `failed`, with an event.

Cloud Run is the in-memory FakeJobRunner; the bucket is a folder.
"""
import datetime as dt
import json
import re

import pytest
from driver import DRIVER, FEATURE_ID, REPO_ROOT
from fake_cloud_run import FakeJobRunner
from test_outcome import load_entrypoint
from test_round_trip import CONFIG, EXECUTION, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run, send
from sdd_cloud.dispatch import LOCK_KEY, STEP_JOBS, dispatch, enqueue, take_lock
from sdd_cloud.events import read_events
from sdd_cloud.layout import result_key
from sdd_cloud.lease import create_lease, move_lease, read_lease

SLOTS = {"total": 3, "heavy": 2}
NOW = dt.datetime(2026, 12, 10, 1, 0, tzinfo=dt.timezone.utc)


def queued(store, feature, stage_class="heavy", priority=0, minute=0):
    """A queued lease and its queue entry, queued `minute` minutes after midnight UTC."""
    at = f"2026-12-10T00:{minute:02d}:00+00:00"
    lease = create_lease(store, feature, f"{feature}-20261210T00{minute:02d}00-abcd", stage_class, priority,
                         "owner", now=at)
    enqueue(store, lease.data)
    return lease.data["run_id"]


def started(runner):
    return [item["overrides"]["SDD_FEATURE"] for item in runner.runs]


def test_fr36_runs_start_within_the_total_and_heavy_slot_limits(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    for minute, (feature, stage_class) in enumerate(
            [("F-101", "heavy"), ("F-102", "heavy"), ("F-103", "heavy"), ("F-104", "light"), ("F-105", "light")]):
        queued(store, feature, stage_class, minute=minute)

    report = dispatch(store, runner, SLOTS, now=NOW)

    assert started(runner) == ["F-101", "F-102", "F-104"]   # two heavy, then the total of three is reached
    assert [item["job"] for item in runner.runs] == ["sdd-step", "sdd-step", "sdd-step-light"]
    assert read_lease(store, "F-103").data["state"] == "queued"
    assert "F-103" in report.text() and "F-105" in report.text()


def test_fr36_executions_already_running_use_slots_however_they_were_started(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={"sdd-step": 2})          # for example started by hand with gcloud
    queued(store, "F-101", "heavy", minute=0)
    queued(store, "F-102", "light", minute=1)

    dispatch(store, runner, SLOTS, now=NOW)

    assert started(runner) == ["F-102"]                      # no heavy slot left; a light one fits


def test_fr36_us04_highest_priority_first_then_the_earliest_queued(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    queued(store, "F-101", priority=0, minute=0)
    queued(store, "F-102", priority=5, minute=2)
    queued(store, "F-103", priority=5, minute=1)

    dispatch(store, runner, {"total": 2, "heavy": 2}, now=NOW)

    assert started(runner) == ["F-103", "F-102"]


def test_fr36_a_started_run_moves_to_running_with_its_execution_and_leaves_the_queue(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    run_id = queued(store, "F-101", "light")

    dispatch(store, runner, SLOTS, now=NOW)

    assert runner.runs[0]["overrides"] == {"SDD_RUN_ID": run_id, "SDD_FEATURE": "F-101", "SDD_JOB_KIND": "step"}
    lease = read_lease(store, "F-101").data
    assert (lease["state"], lease["execution"], lease["job"]) == ("running", runner.runs[0]["execution"],
                                                                  "sdd-step-light")
    assert store.list("queue/") == []


def test_fr37_only_one_dispatcher_acts_at_a_time(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    queued(store, "F-101")
    assert take_lock(store, NOW) is not None                  # another dispatcher holds the lock

    report = dispatch(store, runner, SLOTS, now=NOW)

    assert runner.runs == [] and "another dispatcher" in report.text()


def test_fr37_a_lock_left_by_a_dispatcher_that_died_is_taken_over_once_it_expires(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    queued(store, "F-101")
    take_lock(store, NOW - dt.timedelta(hours=1))

    dispatch(store, runner, SLOTS, now=NOW)

    assert started(runner) == ["F-101"]
    assert store.list(LOCK_KEY) == []                         # released when done


def test_fr38_a_running_lease_whose_execution_ended_with_no_result_becomes_failed_with_an_event(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    run_id = queued(store, "F-101")
    dispatch(store, runner, SLOTS, now=NOW)
    execution = runner.runs[0]["execution"]
    runner.end(execution, "failed")

    report = dispatch(store, runner, SLOTS, now=NOW)

    lease = read_lease(store, "F-101").data
    assert lease["state"] == "failed" and execution in lease["failed_reason"]
    events = read_events(store)
    assert [(event["kind"], event["feature"], event["run_id"]) for event in events] == [("lease-failed", "F-101", run_id)]
    assert "F-101" in report.text()


def test_fr38_a_running_lease_whose_execution_wrote_its_result_is_held_for_pull(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    run_id = queued(store, "F-101")
    dispatch(store, runner, SLOTS, now=NOW)
    runner.end(runner.runs[0]["execution"], "failed")         # it died after writing the result (FR-32)
    store.create(result_key("F-101", run_id), json.dumps({"attempt": 1, "result": "awaiting"}).encode())

    dispatch(store, runner, SLOTS, now=NOW)

    assert read_lease(store, "F-101").data["state"] == "held"


def test_fr38_a_lease_whose_execution_still_runs_is_left_alone(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    queued(store, "F-101")
    dispatch(store, runner, SLOTS, now=NOW)

    dispatch(store, runner, SLOTS, now=NOW)

    assert read_lease(store, "F-101").data["state"] == "running" and len(runner.runs) == 1


def test_fr36_a_queue_entry_whose_run_is_no_longer_queued_is_removed_and_not_started(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    queued(store, "F-101")
    lease = read_lease(store, "F-101")
    move_lease(store, lease, "running", execution=EXECUTION, attempt=1, job="sdd-step")   # started by hand

    dispatch(store, runner, SLOTS, now=NOW)

    assert runner.runs == [] and store.list("queue/") == []


def test_fr37_run_queues_and_dispatches_once_inline(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    report = send(home, FEATURE_ID, CONFIG, store, DRIVER, runner)

    lease = read_lease(store, FEATURE_ID).data
    assert lease["state"] == "running" and runner.runs[0]["overrides"]["SDD_RUN_ID"] == lease["run_id"]
    assert f"{FEATURE_ID}: started" in report


def test_fr37_without_cloud_run_here_run_only_queues(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")

    report = send(home, FEATURE_ID, CONFIG, store, DRIVER, None)

    assert read_lease(store, FEATURE_ID).data["state"] == "queued"
    assert len(store.list("queue/")) == 1
    assert "queued" in report


def test_fr36_run_records_the_priority_and_the_slot_limits_for_the_cloud_dispatcher(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")

    run(home, FEATURE_ID, CONFIG, store, DRIVER, priority=7)

    assert read_lease(store, FEATURE_ID).data["priority"] == 7
    assert json.loads(store.read("settings/dispatch.json")[0])["slots"] == CONFIG.slots


def test_fr37_the_dispatch_job_uses_the_slot_limits_run_recorded(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    store.put_bytes("settings/dispatch.json", json.dumps({"slots": {"total": 1, "heavy": 1}}).encode())
    queued(store, "F-101", minute=0)
    queued(store, "F-102", minute=1)

    load_entrypoint().run_dispatch(store, runner, now=NOW)

    assert started(runner) == ["F-101"]


def test_fr36_a_job_runs_nothing_when_its_lease_names_another_execution(tmp_path):
    # Two starts of one run (the dispatcher and a start by hand) must not both run the stage.
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    move_lease(store, read_lease(store, FEATURE_ID), "running", execution="sdd-step-other", attempt=1, job="sdd-step")

    job = run_job(tmp_path, tmp_path / "bucket", run_id)

    assert job.returncode == 0, job.stderr
    assert "sdd-step-other" in job.stdout
    assert store.list(result_key(FEATURE_ID, run_id)) == []
    assert read_lease(store, FEATURE_ID).data["execution"] == "sdd-step-other"


def test_fr36_the_step_job_names_match_the_terraform():
    jobs_tf = (REPO_ROOT / "tools" / "sdd-cloud" / "terraform" / "jobs.tf").read_text()
    declared = dict(re.findall(r'(heavy|light) = \{ name = "([a-z-]+)"', jobs_tf))
    assert declared == STEP_JOBS
