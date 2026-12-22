"""The Cloud Run vCPU budget (tasks T080; spec FR-36, FR-59, FR-63; NFR-16).

The owner, 22 Dec 2026: the project's Cloud Run CPU quota in australia-southeast1 is 200 vCPU and
could not be raised to 296, so "update the setup to change max vCPU to 200".

Before this, the worst case had no ceiling: the 10 stage slots (80 vCPU when all are heavy) plus
any number of gate suites (9 tasks at 8 vCPU each, 72), which start with no slot. With
`vcpu: {max: 200}` in sdd-cloud.yaml:
- every start, by the dispatcher or by the laptop, fits what is running plus what it needs within
  `max`, keeping 9 vCPU free for a nightly run (Cloud Scheduler starts it) and the dispatcher;
- what does not fit waits in the queue, and a gate suite that waits holds new heavy stages back, so
  it gets the room as they end;
- settings that could never fit, such as a train of 3 cars (216 vCPU of suites at once), are refused.
Without the setting, nothing changes.
"""
import dataclasses
import datetime as dt
import json

import pytest
import yaml
from driver import FEATURE_ID, make_sdd_home
from fake_cloud_run import FakeJobRunner
from test_dispatch import NOW, queued, started
from test_gate_suite import gate_suite_settings, laptop_with_feature, write_settings
from test_outcome import load_entrypoint
from test_round_trip import CONFIG

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.config import ConfigError, load_config
from sdd_cloud.dispatch import dispatch, enqueue_suite, queue_entries
from sdd_cloud.gate_suite import SUITE_JOB, start_suite, suite_report
from sdd_cloud.layout import dispatch_settings_key
from sdd_cloud.monitoring import status_data, status_text
from sdd_cloud.nightly import sync_base
from sdd_cloud.vcpu import budget_of

SLOTS = {"total": 10, "heavy": 10}   # this repository's slots (spec Q11)
BUDGET = {"max": 200, "kept_free": 9, "needs": {"heavy": 8, "light": 2, "coordinate": 2, "suite": 72}}


def settings_with(folder, vcpu, train=None, shards=8):
    """sdd-cloud.yaml in `folder` with 8-shard gate suites, these vCPU settings and, if given, a train."""
    folder.mkdir(parents=True, exist_ok=True)
    write_settings(folder, gate_suite_settings(shards=shards))
    extra = {"vcpu": vcpu, **({"train": train} if train else {})}
    with (folder / "sdd-cloud.yaml").open("a") as settings:
        settings.write(yaml.safe_dump(extra))
    return load_config(folder / "sdd-cloud.yaml")


def queued_suite(store, feature, suite, minute=0):
    return enqueue_suite(store, feature, f"{suite}-run", suite, 0, f"2026-12-10T00:{minute:02d}:00+00:00")


# The setting ------------------------------------------------------------------------------------

def test_t080_the_budget_counts_each_job_at_its_terraform_size(tmp_path):
    config = settings_with(tmp_path, {"max": 200})

    assert config.vcpu == {"max": 200, "heavy": 8, "light": 2}   # heavy_cpu and light_cpu's defaults
    assert budget_of(config) == BUDGET   # a suite is 8 shards plus 1 task, at the heavy size


def test_t080_without_the_setting_there_is_no_budget_and_nothing_changes(tmp_path):
    assert CONFIG.vcpu is None and budget_of(CONFIG) is None


def test_t080_a_train_whose_suites_cannot_run_together_within_max_is_refused(tmp_path):
    with pytest.raises(ConfigError, match=r"train max_cars is 3: its 3 gate suites need 216 vCPU at once, and 9 stay "
                                          r"free .* but vcpu max is 200\. Set max_cars to 2"):
        settings_with(tmp_path, {"max": 200}, train={"max_cars": 3})

    assert settings_with(tmp_path / "two", {"max": 200}, train={"max_cars": 2}).train["max_cars"] == 2


def test_t080_a_max_too_small_for_one_gate_suite_is_refused(tmp_path):
    with pytest.raises(ConfigError, match=r"vcpu max is 80: one gate suite needs 72 vCPU and 9 stay free"):
        settings_with(tmp_path, {"max": 80})


@pytest.mark.parametrize("vcpu, said", [
    ({"heavy": 8}, "vcpu in sdd-cloud.yaml is missing max"),
    ({"max": "200"}, "vcpu max is '200': it must be a whole number of vCPU"),
    ({"max": 200, "light": 0}, "vcpu light is '0': it must be a whole number of vCPU"),
    ({"max": 200, "heavy": True}, "vcpu heavy is 'True': it must be a whole number of vCPU"),
    ({"max": 200, "spare": 4}, "vcpu in sdd-cloud.yaml has an unknown key 'spare'"),
])
def test_t080_vcpu_settings_that_cannot_work_are_refused(tmp_path, vcpu, said):
    with pytest.raises(ConfigError, match=said):
        settings_with(tmp_path, vcpu)


def test_t080_each_base_sync_sends_the_budget_the_dispatcher_reads(tmp_path):
    home, store = make_sdd_home(tmp_path / "laptop"), FolderObjectStore(tmp_path / "bucket")
    config = dataclasses.replace(CONFIG, vcpu={"max": 200, "heavy": 8, "light": 2}, gate_suite={"shards": 8})

    sync_base(home, config, store)

    assert json.loads(store.read(dispatch_settings_key())[0])["vcpu"] == BUDGET


# The dispatcher ---------------------------------------------------------------------------------

def test_t080_heavy_stages_wait_once_the_budget_is_used(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={SUITE_JOB: 2})   # 144 vCPU, plus 9 kept free: 47 left
    for minute in range(7):
        queued(store, f"F-10{minute}", "heavy", minute=minute)

    report = dispatch(store, runner, SLOTS, now=NOW, vcpu=BUDGET)

    assert started(runner) == ["F-100", "F-101", "F-102", "F-103", "F-104"]   # 5 x 8 = 40; a sixth would be 201
    assert "F-105: queued, waiting for free vCPU (193 of 200 in use)" in report.text()


def test_t080_a_gate_suite_waits_for_room_and_holds_new_heavy_stages_back(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={"sdd-step": 6, SUITE_JOB: 1})   # 9 + 48 + 72 = 129: a suite would be 201
    queued_suite(store, "F-200", "F-200-suite-1", minute=0)
    queued(store, "F-201", "heavy", minute=1)
    queued(store, "F-202", "light", minute=2)

    report = dispatch(store, runner, SLOTS, now=NOW, vcpu=BUDGET)

    assert [run["job"] for run in runner.runs] == ["sdd-step-light"]   # 2 vCPU fit; the heavy stage waits too
    assert "F-200: gate suite F-200-suite-1 waits for free vCPU (129 of 200 in use)" in report.text()
    assert "F-201: queued, waiting for free vCPU: a gate suite waits first" in report.text()

    runner.end(runner.listed["sdd-step"][0]["name"].rsplit("/", 1)[-1])   # a heavy stage ends: 8 vCPU free
    runner.end(runner.runs[0]["execution"])                               # and the light one
    dispatch(store, runner, SLOTS, now=NOW, vcpu=BUDGET)

    assert [run["job"] for run in runner.runs][1:] == [SUITE_JOB]   # 121 + 72 = 193: the suite starts
    assert [entry["feature"] for _, _, entry in queue_entries(store)] == ["F-201"]   # 193 + 8 would be 201


def test_t080_without_a_budget_suites_start_at_once_as_before(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={"sdd-step": 10, SUITE_JOB: 3})
    queued_suite(store, "F-200", "F-200-suite-1")

    dispatch(store, runner, SLOTS, now=NOW)

    assert [run["job"] for run in runner.runs] == [SUITE_JOB]


def test_t080_the_dispatch_job_reads_the_budget_the_laptop_recorded(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    store.put_bytes(dispatch_settings_key(), json.dumps({"slots": SLOTS, "vcpu": BUDGET}).encode())
    runner = FakeJobRunner(running={SUITE_JOB: 2})
    for minute in range(7):
        queued(store, f"F-10{minute}", "heavy", minute=minute)

    load_entrypoint().run_dispatch(store, runner, now=NOW)

    assert len(runner.runs) == 5


# The laptop --------------------------------------------------------------------------------------

def test_t080_a_laptop_gate_suite_that_does_not_fit_is_queued_for_the_dispatcher(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    config = settings_with(repo, {"max": 200})
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={"sdd-step": 10, SUITE_JOB: 1})   # 9 + 80 + 72 = 161: a suite would be 233

    said = start_suite(repo, FEATURE_ID, config, store, runner)

    assert runner.runs == []
    (entry,) = [entry for _, _, entry in queue_entries(store)]
    assert entry["kind"] == "suite" and entry["feature"] == FEATURE_ID and entry["suite"].startswith(f"{FEATURE_ID}-")
    assert f"gate suite {entry['suite']} queued for {FEATURE_ID}" in said
    assert "161 of 200 vCPU are in use and it needs 72; the dispatcher starts it when they are free" in said


def test_t080_a_laptop_gate_suite_that_fits_starts_at_once(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    config = settings_with(repo, {"max": 200})
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={"sdd-step": 10})   # 89: a suite makes 161

    said = start_suite(repo, FEATURE_ID, config, store, runner)

    assert [run["job"] for run in runner.runs] == [SUITE_JOB] and "started for" in said
    assert list(queue_entries(store)) == []


def test_t080_status_shows_the_vcpu_in_use_against_max(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={"sdd-step": 10, SUITE_JOB: 1})

    data = status_data(store, runner, SLOTS, now=NOW, vcpu=BUDGET)

    assert data["vcpu"] == {"in_use": 161, "max": 200, "kept_free": 9}
    assert "vCPU: 161 of 200 in use (9 kept free for a nightly run and the dispatcher)" in status_text(data)
    assert "vCPU" not in status_text(status_data(store, runner, SLOTS, now=NOW))


def test_t080_a_queued_suite_has_its_full_time_from_when_the_dispatcher_starts_it(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    config = settings_with(repo, {"max": 200})
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={"sdd-step": 10, SUITE_JOB: 1})
    start_suite(repo, FEATURE_ID, config, store, runner)
    ((_, _, entry),) = list(queue_entries(store))
    hours_later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)

    waiting = suite_report(store, entry["suite"], now=hours_later)   # far past the 29 minutes it has to run

    assert waiting["verdict"] == "running" and waiting["try_again_after"]
    assert "task 0 (shard 1 of 8): waiting in the queue for free vCPU; it has 30 minutes from when the dispatcher " \
           "starts it" in waiting["notes"]

    for execution in list(runner.listed[SUITE_JOB]):
        runner.end(execution["name"].rsplit("/", 1)[-1])   # the other suite ends: 89 + 72 fits
    dispatch(store, runner, SLOTS, now=hours_later, vcpu=BUDGET)
    started_now = suite_report(store, entry["suite"], now=hours_later + dt.timedelta(minutes=10))

    assert [run["job"] for run in runner.runs] == [SUITE_JOB]
    assert started_now["verdict"] == "running"
    assert started_now["tasks"][0]["has_until"] == (hours_later + dt.timedelta(minutes=30)).isoformat(timespec="seconds")


def test_t080_a_waiting_suite_holds_back_heavy_stages_queued_ahead_of_it(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    runner = FakeJobRunner(running={"sdd-step": 6, SUITE_JOB: 1})   # 129: a suite would be 201
    queued_suite(store, "F-200", "F-200-suite-1", minute=0)
    queued(store, "F-201", "heavy", priority=5, minute=1)   # a higher priority comes first in the queue

    report = dispatch(store, runner, SLOTS, now=NOW, vcpu=BUDGET)

    assert runner.runs == []
    assert "F-201: queued, waiting for free vCPU: a gate suite waits first" in report.text()
