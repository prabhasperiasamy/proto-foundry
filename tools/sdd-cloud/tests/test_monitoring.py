"""Events, `status`, `logs` after a run, and `watch` (spec FR-39, FR-41 to FR-44, US-03, SC-10;
plan section 12, "Monitoring"; tasks T042, T043).

There are no push notifications (spec Q6). Each execution writes its events as objects in the
bucket. `status` lists every feature in the cloud, what needs action first, with the next command.
`logs` reads Cloud Logging while a stage runs and the bucket afterwards. `watch` prints each new
event as it comes, with the next command.
"""
import datetime as dt
import json

import pytest
from driver import DRIVER, FEATURE_ID
from fake_cloud_run import FakeJobRunner
from test_round_trip import CONFIG, EXECUTION, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.cloud_logs import LogsRefused, logs
from sdd_cloud.dispatch import enqueue
from sdd_cloud.events import publish, read_events
from sdd_cloud.layout import attempt_folder, input_folder, progress_key, result_key
from sdd_cloud.lease import create_lease, move_lease, read_lease
from sdd_cloud.monitoring import status_data, status_text, watch

NOW = dt.datetime(2026, 12, 10, 2, 0, tzinfo=dt.timezone.utc)
SLOTS = {"total": 3, "heavy": 2}


# Events written by the job (FR-39) ------------------------------------------------------------

def test_fr39_a_stage_writes_started_then_gate_reached(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert run_job(tmp_path, tmp_path / "bucket", run_id).returncode == 0

    events = read_events(store)
    assert [(event["kind"], event["feature"], event["run_id"], event["execution"]) for event in events] == [
        ("started", FEATURE_ID, run_id, EXECUTION), ("gate", FEATURE_ID, run_id, EXECUTION)]
    assert events[1]["details"]["result_text"] == "awaiting plan"
    assert all(key.startswith("events/") for key in store.list("events/"))   # objects, nothing pushed


def test_fr39_a_failed_stage_writes_failed(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    failures = tmp_path / "failures"
    failures.write_text("2")                                  # the step fails, and so does its one retry

    run_job(tmp_path, tmp_path / "bucket", run_id, SDD_STUB_FAILURES=str(failures))

    assert [event["kind"] for event in read_events(store)] == ["started", "failed"]


# status (FR-41, FR-44, US-03, SC-10) ---------------------------------------------------------------

def put_json(store, key, data):
    store.put_bytes(key, json.dumps(data).encode())


def cloud_feature(store, feature, state, stage="implement", stage_class="heavy", minute=0, result=None,
                  result_text=None, progress=None, execution=None):
    """A feature in the cloud in `state`, with the objects status reads."""
    run_id = f"{feature}-20261210T00{minute:02d}00-abcd"
    lease = create_lease(store, feature, run_id, stage_class, 0, "owner", now=f"2026-12-10T00:{minute:02d}:00+00:00")
    put_json(store, f"{input_folder(feature, run_id)}/manifest.json", {"stage": stage, "files": {}})
    if state == "queued":
        enqueue(store, lease.data)
        return run_id
    lease = move_lease(store, lease, "running", now=f"2026-12-10T01:{minute:02d}:00+00:00",
                       execution=execution or f"sdd-step-{feature.lower()}", job="sdd-step", attempt=1)
    if progress:
        put_json(store, progress_key(feature, run_id, 1), progress)
    if state == "held":
        folder = attempt_folder(feature, run_id, 1) if result != "secret-found" else f"quarantine/{run_id}/attempt-1"
        put_json(store, f"{folder}/manifest.json", {"result_text": result_text or result, "files": {}})
        put_json(store, result_key(feature, run_id), {"attempt": 1, "result": result, "outputs": folder})
        move_lease(store, lease, "held", now=f"2026-12-10T01:{minute:02d}:30+00:00")
    if state == "failed":
        move_lease(store, lease, "failed", failed_reason="execution sdd-step-x ended failed with no result")
    return run_id


def busy_bucket(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    cloud_feature(store, "F-106", "queued", minute=6)
    cloud_feature(store, "F-105", "queued", minute=5)
    cloud_feature(store, "F-104", "running", minute=4, progress={
        "step": "implement", "step_status": "running", "tasks_ticked": 12, "tasks_total": 30,
        "last_change_at": "2026-12-10T01:55:00+00:00", "recorded_at": "2026-12-10T01:58:00+00:00"})
    cloud_feature(store, "F-103", "held", stage="plan", stage_class="light", minute=3, result="awaiting",
                  result_text="awaiting plan")
    cloud_feature(store, "F-102", "held", minute=2, result="secret-found")
    cloud_feature(store, "F-101", "failed", minute=1)
    return store


def test_fr41_fr44_status_lists_what_needs_action_first_with_the_next_command(tmp_path):
    store = busy_bucket(tmp_path)
    runner = FakeJobRunner()
    runner.add("sdd-step", "running", short="sdd-step-f-104")

    data = status_data(store, runner, SLOTS, now=NOW)

    rows = data["features"]
    assert [row["feature"] for row in rows] == ["F-101", "F-102", "F-103", "F-104", "F-105", "F-106"]
    assert [row["needs_action"] for row in rows] == [True, True, True, False, False, False]
    assert rows[0]["next_command"] == "sdd-cloud lease break F-101"
    assert "quarantine/F-102-" in rows[1]["next_command"] and "sdd-cloud lease break F-102" in rows[1]["next_command"]
    assert rows[2]["next_command"] == "sdd-cloud pull F-103" and rows[2]["last_outcome"] == "awaiting plan"
    assert (rows[3]["step"], rows[3]["tasks_ticked"], rows[3]["tasks_total"]) == ("implement", 12, 30)
    assert (rows[4]["queue_position"], rows[5]["queue_position"]) == (1, 2)   # F-105 was queued first
    assert rows[3]["stage"] == "implement" and rows[2]["stage"] == "plan"
    assert data["slots"] == {"heavy": {"in_use": 1, "limit": 2}, "total": {"in_use": 1, "limit": 3}}


def test_fr41_status_text_is_the_same_data_as_a_table(tmp_path):
    store = busy_bucket(tmp_path)

    text = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW))

    lines = text.splitlines()
    assert lines[0].split()[:4] == ["FEATURE", "STATE", "STAGE", "STEP"]
    assert lines[1].startswith("F-101") and "sdd-cloud lease break F-101" in lines[1]
    assert "12/30" in text and "slots: heavy 0/2, total 0/3" in text


def test_sc10_status_without_cloud_run_counts_running_leases_as_slots(tmp_path):
    store = busy_bucket(tmp_path)

    data = status_data(store, None, SLOTS, now=NOW)

    assert data["slots"]["heavy"]["in_use"] == 1


def test_fr44_status_lists_an_infrastructure_error_event_among_what_needs_action(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = cloud_feature(store, "F-104", "running", minute=4)
    publish(store, "infrastructure-error", "F-104", run_id, "sdd-step-f-104", {"error": "upload failed"}, now=NOW)

    rows = status_data(store, None, SLOTS, now=NOW)["features"]

    assert rows[0]["needs_action"] and "upload failed" in rows[0]["note"]


# logs after the run (FR-42) ------------------------------------------------------------------------

def never_read(command):
    raise AssertionError("Cloud Logging should not be read")


def test_fr42_after_the_stage_logs_come_from_the_bucket(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = cloud_feature(store, "F-103", "held", result="awaiting", result_text="awaiting plan")
    store.put_bytes(f"{attempt_folder('F-103', run_id, 1)}/log.txt", b"step one\nstep two\n")
    printed = []

    last = logs("F-103", store, "australia-southeast1", "sdd-test", never_read, out=printed.append)

    assert printed == ["step one", "step two"]
    assert "sdd-cloud pull F-103" in last


def test_fr42_execution_reads_cloud_logging_for_that_execution_even_after_the_stage(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    cloud_feature(store, "F-103", "held", result="awaiting")
    commands = []

    def read(command):
        commands.append(command)
        return [{"textPayload": "an older attempt's line", "timestamp": "2026-12-10T00:10:00Z"}]

    printed = []
    logs("F-103", store, "australia-southeast1", "sdd-test", read, execution="sdd-step-older", out=printed.append)

    assert printed == ["an older attempt's line"]
    assert "sdd-step-older" in commands[0][3]


def test_fr42_a_quarantined_run_s_log_is_not_printed(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    cloud_feature(store, "F-102", "held", result="secret-found")

    with pytest.raises(LogsRefused, match="quarantine"):
        logs("F-102", store, "australia-southeast1", "sdd-test", never_read)


# watch (FR-43) ---------------------------------------------------------------------------------------

def test_fr43_watch_prints_each_new_event_with_the_next_command(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    publish(store, "gate", "F-100", "F-100-20261210T000000-abcd", "sdd-step-old", {"result_text": "awaiting spec"},
            now=NOW - dt.timedelta(hours=1))                  # before watch started: not printed
    printed = []
    events_to_come = [("gate", "F-101", {"result_text": "awaiting plan"}), ("lease-failed", "F-102", {"reason": "x"})]

    def next_poll(seconds):
        if events_to_come:
            kind, feature, details = events_to_come.pop(0)
            publish(store, kind, feature, f"{feature}-20261210T010000-abcd", f"sdd-step-{feature.lower()}", details,
                    now=NOW)

    watch(store, out=printed.append, sleep=next_poll, polls=3)

    assert len(printed) == 2
    assert "F-101" in printed[0] and "awaiting plan" in printed[0] and "sdd-cloud pull F-101" in printed[0]
    assert "F-102" in printed[1] and "sdd-cloud lease break F-102" in printed[1]
