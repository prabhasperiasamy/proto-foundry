"""Automatic starts reach the dispatcher (phase 6, package P3; spec FR-71, SC-14; tasks T117).

`auto_start: {enabled: false, waves: [], max_running: N}` in `sdd-cloud.yaml`. `run` records it
for the scheduled dispatcher, beside the slot limits. When it is enabled and a slot is free, each
dispatcher pass queues one `start` entry, which starts the coordinator job with SDD_JOB_KIND=start.
That job (T118) works out what is ready and starts it within `max_running`. Off by default, so
nothing changes until the owner turns it on.
"""
import datetime as dt
import json
import subprocess
import sys

import pytest
from driver import DRIVER, FEATURE_ID, REPO_ROOT
from fake_cloud_run import FakeJobRunner
from test_outcome import load_entrypoint
from test_round_trip import CONFIG, ENTRYPOINT, feature_at_approved_spec

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.config import ConfigError, load_config
from sdd_cloud.dispatch import COORDINATE_JOB, dispatch, queue_entries

SLOTS = {"total": 3, "heavy": 2}
ON = {"enabled": True, "waves": ["W2"], "max_running": 2}
NOW = dt.datetime(2026, 12, 18, 4, 0, tzinfo=dt.timezone.utc)


def write_config(tmp_path, extra: str):
    path = tmp_path / "sdd-cloud.yaml"
    path.write_text((REPO_ROOT / "sdd-cloud.yaml").read_text() + extra)
    return load_config(path)


def starts(runner):
    return [item for item in runner.runs if item["overrides"].get("SDD_JOB_KIND") == "start"]


def start_entries(store):
    return [entry for _, _, entry in queue_entries(store) if entry.get("kind") == "start"]


# The setting ---------------------------------------------------------------------------------

def test_fr71_auto_start_is_off_by_default():
    assert CONFIG.auto_start == {"enabled": False, "waves": [], "max_running": None}


def test_fr71_auto_start_is_read_with_its_waves_and_cap(tmp_path):
    config = write_config(tmp_path, "auto_start: {enabled: true, waves: [W2], max_running: 2}\n")

    assert config.auto_start == ON


@pytest.mark.parametrize("value", [
    "{enabled: true, waves: [W2]}",                    # no cap
    "{enabled: true, waves: [W2], max_running: 0}",    # a cap that starts nothing
    "{enabled: yes-please, waves: [], max_running: 1}",
    "{enabled: true, waves: W2, max_running: 1}",      # waves is a list
    "{enabled: true, waves: [], max_running: 1, every: 5m}",
])
def test_fr71_an_auto_start_setting_that_cannot_be_trusted_is_refused(tmp_path, value):
    with pytest.raises(ConfigError, match="auto_start"):
        write_config(tmp_path, f"auto_start: {value}\n")


def test_fr71_run_records_auto_start_for_the_cloud_dispatcher(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")

    run(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert json.loads(store.read("settings/dispatch.json")[0])["auto_start"] == CONFIG.auto_start


# The dispatcher ------------------------------------------------------------------------------

@pytest.mark.parametrize("auto_start", [None, {"enabled": False, "waves": ["W2"], "max_running": 2}])
def test_sc14_off_nothing_is_queued_or_started(tmp_path, auto_start):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    dispatch(store, runner, SLOTS, now=NOW, auto_start=auto_start)

    assert start_entries(store) == [] and runner.runs == []


def test_fr71_on_with_a_free_slot_one_start_entry_per_pass_starts_the_coordinator(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    report = dispatch(store, runner, SLOTS, now=NOW, auto_start=ON)

    (started,) = runner.runs
    assert started["job"] == COORDINATE_JOB
    assert started["overrides"]["SDD_JOB_KIND"] == "start" and "SDD_FEATURE" not in started["overrides"]
    assert start_entries(store) == []   # started, so no longer queued
    assert "auto-start" in report.text()


def test_sc14_on_with_no_free_slot_no_start_entry_is_queued(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={"sdd-step": 2, "sdd-step-light": 1})   # all three slots in use

    dispatch(store, runner, SLOTS, now=NOW, auto_start=ON)

    assert start_entries(store) == [] and starts(runner) == []


def test_sc14_a_start_entry_still_waiting_is_not_joined_by_another(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    assert queue_one_start_by_hand(store)
    runner = FakeJobRunner(running={"sdd-step": 2})   # one total slot free: the waiting entry takes it

    dispatch(store, runner, SLOTS, now=NOW, auto_start=ON)

    # A second entry would still be queued here, for want of a slot.
    assert len(starts(runner)) == 1 and start_entries(store) == []


def test_fr71_a_start_entry_is_removed_once_auto_start_is_turned_off(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    queue_one_start_by_hand(store)

    report = dispatch(store, runner, SLOTS, now=NOW, auto_start={"enabled": False, "waves": [], "max_running": 1})

    assert start_entries(store) == [] and runner.runs == []
    assert report.removed


def test_fr71_the_dispatch_job_uses_the_auto_start_run_recorded(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    store.put_bytes("settings/dispatch.json", json.dumps({"slots": SLOTS, "auto_start": ON}).encode())

    load_entrypoint().run_dispatch(store, runner, now=NOW)

    assert len(starts(runner)) == 1


def test_fr71_a_start_execution_runs_the_starter_which_says_why_it_started_nothing(tmp_path):
    env = {"PATH": "/usr/bin:/bin", "SDD_JOB_KIND": "start", "SDD_RUN_ID": "start-20261218T040000",
           "SDD_CLOUD_FOLDER": str(tmp_path / "bucket"), "HOME": str(tmp_path),
           "SDD_CLOUD_WORK": str(tmp_path / "work")}

    job = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)

    assert job.returncode == 0, job.stderr
    assert "nothing started: the bucket has no base yet" in job.stdout   # starter.py, T118
    assert FolderObjectStore(tmp_path / "bucket").list("features/") == []


def queue_one_start_by_hand(store) -> bool:
    """A start entry left by an earlier pass that found no slot for it."""
    entry = {"kind": "start", "feature": "auto-start", "run_id": "start-20261218T035500", "class": "coordinate",
             "priority": 0, "queued_at": "2026-12-18T03:55:00+00:00"}
    store.put_bytes("queue/000-20261218T035500-start-20261218T035500.json", json.dumps(entry).encode())
    return len(start_entries(store)) == 1
