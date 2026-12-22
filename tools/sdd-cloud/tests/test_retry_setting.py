"""Bounded retries reach the dispatcher (phase 6, package P4; spec FR-73, SC-14; tasks T119).

`retry: {failed: 0, usage_limit: false}` in `sdd-cloud.yaml`, off by default. `run` records it for
the scheduled dispatcher, beside the slot limits. With it on, each dispatcher pass queues one
`requeue` entry for each run the cloud holds whose result a retry may clear:
- `failed` at a step, when `retry.failed` is 1. Never when only the status check after the stage
  failed: the stage may have finished (T036 finding).
- `usage-limit`, when `retry.usage_limit` is true and the reset time the CLI reported has passed
  (Q19: B). With no reset time recorded, a person decides (spec Q19's ASSUMPTION).
A create-only marker queues each run once. The entry starts the coordinator job with
SDD_JOB_KIND=requeue, which decides the retry from T120; the dispatcher itself never moves the lease.
`secret-found`, `stopped` and `merge-conflict` are never queued.
"""
import datetime as dt
import json
import subprocess
import sys

import pytest
from driver import DRIVER, FEATURE_ID
from fake_cloud_run import FakeJobRunner
from test_monitoring import cloud_feature, put_json
from test_auto_start import write_config
from test_outcome import load_entrypoint
from test_round_trip import CONFIG, ENTRYPOINT, feature_at_approved_spec

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.config import ConfigError
from sdd_cloud.dispatch import COORDINATE_JOB, dispatch, queue_entries
from sdd_cloud.layout import attempt_folder, hold_key, result_key

SLOTS = {"total": 3, "heavy": 2}
ON = {"failed": 1, "usage_limit": True}
NOW = dt.datetime(2026, 12, 18, 4, 0, tzinfo=dt.timezone.utc)


def held_run(store, feature, result, result_text=None, **manifest):
    """A run the cloud holds, ended with `result`. `manifest` adds fields the job wrote beside it,
    such as its `detail` or a usage limit's `resets_at`."""
    run_id = cloud_feature(store, feature, "held", minute=3, result=result, result_text=result_text or result)
    key = f"{attempt_folder(feature, run_id, 1)}/manifest.json"
    if result != "secret-found":
        put_json(store, key, {**json.loads(store.read(key)[0]), **manifest})
    return run_id


def requeues(runner):
    return [item for item in runner.runs if item["overrides"].get("SDD_JOB_KIND") == "requeue"]


def requeue_entries(store):
    return [entry for _, _, entry in queue_entries(store) if entry.get("kind") == "requeue"]


# The setting ---------------------------------------------------------------------------------

def test_fr73_retries_are_off_by_default():
    assert CONFIG.retry == {"failed": 0, "usage_limit": False}


def test_fr73_retry_is_read_with_both_kinds(tmp_path):
    config = write_config(tmp_path, "retry: {failed: 1, usage_limit: true}\n")

    assert config.retry == ON


@pytest.mark.parametrize("value", [
    "{failed: 2}",                    # a failed step is sent again at most once
    "{failed: true}",
    "{failed: 1.0}",
    "{usage_limit: yes-please}",
    "{failed: 1, every: 5m}",
    "1",                              # not a set of key: value lines
])
def test_fr73_a_retry_setting_that_cannot_be_trusted_is_refused(tmp_path, value):
    with pytest.raises(ConfigError, match="retry"):
        write_config(tmp_path, f"retry: {value}\n")


def test_fr73_run_records_retry_for_the_cloud_dispatcher(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")

    run(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert json.loads(store.read("settings/dispatch.json")[0])["retry"] == CONFIG.retry


# The dispatcher ------------------------------------------------------------------------------

@pytest.mark.parametrize("retry", [None, {"failed": 0, "usage_limit": False}])
def test_fr73_off_a_failed_run_is_not_queued_again(tmp_path, retry):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    held_run(store, "F-103", "failed", "failed at implement", detail="implement")

    dispatch(store, runner, SLOTS, now=NOW, retry=retry)

    assert requeue_entries(store) == [] and runner.runs == []


def test_fr73_on_a_failed_run_starts_one_requeue_and_the_dispatcher_leaves_the_lease(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    run_id = held_run(store, "F-103", "failed", "failed at implement", detail="implement")
    lease_before = store.read("features/F-103/lease.json")

    report = dispatch(store, runner, SLOTS, now=NOW, retry=ON)

    assert [(item["job"], item["overrides"]) for item in runner.runs] == [(COORDINATE_JOB, {
        "SDD_JOB_KIND": "requeue", "SDD_RUN_ID": run_id, "SDD_FEATURE": "F-103"})]
    assert store.read("features/F-103/lease.json") == lease_before   # the requeue kind moves it (T120)
    assert requeue_entries(store) == []   # started, so no longer queued
    assert "F-103: its run ended failed at implement; queued a retry check" in report.text()


def test_fr73_a_run_is_queued_again_once_however_many_passes_see_it(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    held_run(store, "F-103", "failed", "failed at implement", detail="implement")

    for minutes in (0, 10, 20):
        dispatch(store, runner, SLOTS, now=NOW + dt.timedelta(minutes=minutes), retry=ON)

    assert len(requeues(runner)) == 1


@pytest.mark.parametrize("result", ["secret-found", "stopped", "merge-conflict", "infrastructure-error",
                                    "awaiting", "done"])
def test_fr73_a_result_a_retry_cannot_clear_is_never_queued(tmp_path, result):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    held_run(store, "F-103", result, detail="implement", resets_at="2026-12-18T03:00:00+00:00")

    dispatch(store, runner, SLOTS, now=NOW, retry=ON)

    assert requeue_entries(store) == [] and requeues(runner) == []


def test_fr73_a_run_cancelled_before_its_result_is_not_queued(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    run_id = cloud_feature(store, "F-103", "held", minute=3, result="failed")
    store.delete(result_key("F-103", run_id), store.read(result_key("F-103", run_id))[1])

    dispatch(store, runner, SLOTS, now=NOW, retry=ON)

    assert requeues(runner) == []


def test_t036_a_failed_status_check_is_never_queued_the_stage_may_have_finished(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    held_run(store, "F-103", "failed", "failed at status check (sdd status --json exited 1)",
             detail="status check (sdd status --json exited 1)")

    dispatch(store, runner, SLOTS, now=NOW, retry=ON)

    assert requeues(runner) == []


def test_fr73_failed_0_leaves_failed_runs_to_a_person_while_usage_limits_still_retry(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    held_run(store, "F-103", "failed", "failed at implement", detail="implement")
    held_run(store, "F-104", "usage-limit", detail="implement", resets_at="2026-12-18T03:00:00+00:00")

    dispatch(store, runner, SLOTS, now=NOW, retry={"failed": 0, "usage_limit": True})

    assert [item["overrides"]["SDD_FEATURE"] for item in requeues(runner)] == ["F-104"]


# Usage limits wait for the reset time the CLI reported (Q19: B) --------------------------------------

def test_q19_a_usage_limit_is_queued_only_once_its_reset_time_has_passed(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    held_run(store, "F-103", "usage-limit", detail="implement", resets_at="2026-12-18T05:00:00+00:00")

    dispatch(store, runner, SLOTS, now=NOW, retry=ON)
    assert requeue_entries(store) == [] and runner.runs == []

    dispatch(store, runner, SLOTS, now=NOW + dt.timedelta(hours=1), retry=ON)
    assert len(requeues(runner)) == 1


@pytest.mark.parametrize("resets_at", [None, "", "9pm", "2026-12-18T03:00:00"])   # none, or no time zone
def test_q19_a_usage_limit_with_no_reset_time_waits_for_a_person(tmp_path, resets_at):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    extra = {} if resets_at is None else {"resets_at": resets_at}
    held_run(store, "F-103", "usage-limit", detail="implement", **extra)

    dispatch(store, runner, SLOTS, now=NOW + dt.timedelta(days=7), retry=ON)

    assert requeues(runner) == []


def test_fr73_usage_limit_false_leaves_usage_limits_to_a_person(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    held_run(store, "F-103", "usage-limit", detail="implement", resets_at="2026-12-18T03:00:00+00:00")

    dispatch(store, runner, SLOTS, now=NOW, retry={"failed": 1, "usage_limit": False})

    assert requeues(runner) == []


# Slots and settings ----------------------------------------------------------------------------

def test_sc14_a_requeue_waits_for_a_free_slot_and_is_queued_once(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    held_run(store, "F-103", "failed", "failed at implement", detail="implement")
    runner = FakeJobRunner(running={"sdd-step": 2, "sdd-step-light": 1})   # all three slots in use

    report = dispatch(store, runner, SLOTS, now=NOW, retry=ON)

    assert runner.runs == [] and "F-103" in report.waiting and len(requeue_entries(store)) == 1
    runner.end(runner.executions("sdd-step-light")[0]["name"].rsplit("/", 1)[-1])
    dispatch(store, runner, SLOTS, now=NOW + dt.timedelta(minutes=10), retry=ON)
    assert len(requeues(runner)) == 1 and requeue_entries(store) == []


def test_fr73_a_requeue_entry_is_removed_once_retries_are_turned_off(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    held_run(store, "F-103", "failed", "failed at implement", detail="implement")
    dispatch(store, FakeJobRunner(running={"sdd-step": 2, "sdd-step-light": 1}), SLOTS, now=NOW, retry=ON)
    runner = FakeJobRunner()

    report = dispatch(store, runner, SLOTS, now=NOW + dt.timedelta(minutes=10), retry=None)

    assert requeue_entries(store) == [] and runner.runs == [] and report.removed


def test_fr73_a_requeue_entry_is_removed_once_the_run_is_pulled(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    held_run(store, "F-103", "failed", "failed at implement", detail="implement")
    dispatch(store, FakeJobRunner(running={"sdd-step": 2, "sdd-step-light": 1}), SLOTS, now=NOW, retry=ON)
    _, generation = store.read("features/F-103/lease.json")
    store.delete("features/F-103/lease.json", generation)   # what pull does
    runner = FakeJobRunner()

    dispatch(store, runner, SLOTS, now=NOW + dt.timedelta(minutes=10), retry=ON)

    assert requeue_entries(store) == [] and runner.runs == []


def test_fr73_the_dispatch_job_uses_the_retry_run_recorded(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    held_run(store, "F-103", "failed", "failed at implement", detail="implement")
    store.put_bytes("settings/dispatch.json", json.dumps({"slots": SLOTS, "retry": ON}).encode())

    load_entrypoint().run_dispatch(store, runner, now=NOW)

    assert len(requeues(runner)) == 1


def test_fr73_a_requeue_execution_for_a_feature_on_hold_exits_0_and_leaves_the_lease_held(tmp_path):
    # The retry check itself is T120's (test_retries.py); a feature on hold is never retried.
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = held_run(store, "F-103", "failed", "failed at implement", detail="implement")
    put_json(store, hold_key("F-103"), {"by": "owner", "at": "2026-12-18T04:00:00+00:00"})
    lease_before = store.read("features/F-103/lease.json")
    env = {"PATH": "/usr/bin:/bin", "SDD_JOB_KIND": "requeue", "SDD_RUN_ID": run_id, "SDD_FEATURE": "F-103",
           "SDD_CLOUD_FOLDER": str(tmp_path / "bucket"), "HOME": str(tmp_path)}

    job = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)

    assert job.returncode == 0, job.stderr
    assert "F-103" in job.stdout
    assert store.read("features/F-103/lease.json") == lease_before
