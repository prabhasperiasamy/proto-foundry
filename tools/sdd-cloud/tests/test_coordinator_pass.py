"""The coordinator pass on a folder bucket (ENG-01; spec ENG1-FR-01, ENG1-FR-02, ENG1-FR-05, ENG1-FR-06,
ENG1-FR-09, ENG1-NFR-03, ENG1-SC-03; tasks ENG1-T007 to ENG1-T010).

A pass reads the bucket and leaves a report, events and, outside wave approvals, a queued gate suite. It
decides nothing: the only keys it writes are under reports/, events/, queue/, gate-suite/ and locks/.
"""
import dataclasses
import datetime as dt
import json

import pytest

from driver import DRIVER, FEATURE_ID, make_sdd_home, run_driver
from fake_cloud_run import FakeJobRunner
from gitrepo import BASE_BRANCH, make_laptop_repo
from test_gate_suite import gate_suite_settings, write_settings
from test_monitoring import NOW, busy_bucket, cloud_feature
from test_outcome import load_entrypoint
from test_round_trip import CONFIG

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.config import load_config
from sdd_cloud.coordinator_pass import PASS_LOCK_KEY, run_every_pass, run_pass
from sdd_cloud.dispatch import queue_entries, take_lock
from sdd_cloud.events import read_events
from sdd_cloud.layout import BASE_LATEST_KEY, PASS_STARTED_KEY, STATE_LATEST_KEY, hold_key
from sdd_cloud.lease import read_lease
from sdd_cloud.nightly import sync_base
from sdd_cloud.pass_report import REPORT_JSON_KEY, REPORT_MARKDOWN_KEY
from sdd_cloud.repositories import repository_store, register

LATER = NOW + dt.timedelta(minutes=15)


def report_in(store) -> dict:
    return json.loads(store.read(REPORT_JSON_KEY)[0])


# ENG1-FR-02, ENG1-FR-04, ENG1-FR-09: the report ---------------------------------------------------------

def test_eng1_fr04_a_pass_writes_the_report_as_json_and_markdown(tmp_path):
    store = busy_bucket(tmp_path)

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW, interval_minutes=15)

    saved = report_in(store)
    assert [row["feature"] for row in saved["rows"]] == ["F-101", "F-102", "F-103"]
    assert saved["at"] == NOW.isoformat(timespec="seconds") and saved["interval_minutes"] == 15
    assert report.rows == saved["rows"]
    text = store.read(REPORT_MARKDOWN_KEY)[0].decode()
    assert "| F-101 |" in text and "sdd-cloud lease break F-101" in text


def test_eng1_fr09_with_no_base_in_the_bucket_the_pass_still_reports_with_a_warning(tmp_path):
    store = busy_bucket(tmp_path)

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW)

    assert report.snapshot is None and any("no base" in warning for warning in report.warnings)
    assert len(report.rows) == 3   # the cloud rows need no base


def test_eng1_fr09_a_base_whose_bundle_cannot_be_read_is_a_warning_not_a_failure(tmp_path):
    store = busy_bucket(tmp_path)
    store.put_bytes(BASE_LATEST_KEY, json.dumps({"commit": "0" * 40, "branch": "base", "uploaded_at": "x"}).encode())

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW)

    assert any("base" in warning for warning in report.warnings) and len(report.rows) == 3
    assert store.list(REPORT_JSON_KEY)


def test_eng1_fr03_the_snapshot_gives_the_rows_of_features_the_laptop_holds(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")
    assert run_driver(home, "start", FEATURE_ID).returncode == 0          # F-900 waits at spec, on the laptop
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store, now=NOW)

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=LATER, config=CONFIG, driver=DRIVER)

    assert report.snapshot["commit"] and report.snapshot["age_minutes"] == 15
    (row,) = [row for row in report.rows if row["feature"] == FEATURE_ID]
    assert (row["kind"], row["gate"], row["source"], row["waits_for"]) == ("gate", "spec", "snapshot", "owner")
    assert report.warnings == []


def test_eng1_fr09_a_stale_snapshot_is_a_warning_that_names_the_command(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")
    assert run_driver(home, "start", FEATURE_ID).returncode == 0
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store, now=NOW)
    latest = json.loads(store.read(STATE_LATEST_KEY)[0])
    store.put_bytes(STATE_LATEST_KEY, json.dumps({**latest, "commit": "1" * 40}).encode())   # the snapshot is of another base

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=LATER, config=CONFIG, driver=DRIVER)

    assert report.snapshot is None
    assert any("sync-base" in warning for warning in report.warnings)
    assert store.list(REPORT_JSON_KEY)


# ENG1-FR-05: the incident ----------------------------------------------------------------------------------

def test_eng1_fr05_one_gate_overdue_event_per_overdue_gate_each_pass(tmp_path):
    store = busy_bucket(tmp_path)   # F-103 has waited at plan for 56 minutes at NOW

    run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW)
    events = [event for event in read_events(store) if event["kind"] == "gate-overdue"]
    assert [(event["feature"], event["details"]["gate"], event["details"]["minutes"]) for event in events] == [
        ("F-103", "plan", 56)]
    assert events[0]["details"]["waits_for"] == "owner" and events[0]["details"]["command"] == "sdd-cloud pull F-103"

    run_pass(store, FakeJobRunner(), tmp_path / "work2", now=LATER)
    assert len([event for event in read_events(store) if event["kind"] == "gate-overdue"]) == 2


def test_eng1_fr05_a_gate_within_the_threshold_or_on_hold_raises_no_incident(tmp_path):
    store = busy_bucket(tmp_path)
    soon = dt.datetime(2026, 12, 10, 1, 20, tzinfo=dt.timezone.utc)   # 16 minutes after F-103 was held

    run_pass(store, FakeJobRunner(), tmp_path / "work", now=soon)
    assert not [event for event in read_events(store) if event["kind"] == "gate-overdue"]

    store.put_bytes(hold_key("F-103"), b"{}")
    run_pass(store, FakeJobRunner(), tmp_path / "work2", now=NOW)
    assert not [event for event in read_events(store) if event["kind"] == "gate-overdue"]


def test_eng1_fr05_the_threshold_comes_from_the_repository_settings(tmp_path):
    store = busy_bucket(tmp_path)
    config = write_settings(tmp_path, None)   # the round-trip settings: overdue_minutes left out, so 30

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW, config=config)
    assert report.overdue == ["F-103"]

    (tmp_path / "sdd-cloud.yaml").write_text((tmp_path / "sdd-cloud.yaml").read_text()
                                             + "coordination: {mode: draft, overdue_minutes: 0}\n")
    report = run_pass(store, FakeJobRunner(), tmp_path / "work2", now=NOW, config=load_config(tmp_path / "sdd-cloud.yaml"))
    assert report.overdue == []


# ENG1-FR-01: the lock ----------------------------------------------------------------------------------------

def test_eng1_fr01_a_live_lock_makes_the_pass_do_nothing(tmp_path):
    store = busy_bucket(tmp_path)
    assert take_lock(store, NOW, key=PASS_LOCK_KEY) is not None

    assert run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW) is None
    assert not store.list(REPORT_JSON_KEY)


def test_eng1_fr01_the_lock_is_released_after_a_pass(tmp_path):
    store = busy_bucket(tmp_path)

    run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW)

    assert not store.list(PASS_LOCK_KEY)


# ENG1-FR-06: the gate suite at the pr gate ---------------------------------------------------------------

def restored_gate(tmp_path):
    """What restore_gate would rebuild: a repository with the base and the feature's branch, and the run's inputs."""
    (tmp_path / "restored").mkdir(exist_ok=True)
    repo, _ = make_laptop_repo(tmp_path / "restored")
    return lambda store, feature_id, run_id, work: (repo, {"base_branch": BASE_BRANCH})


def test_eng1_fr06_a_feature_held_at_pr_gets_one_gate_suite_queued(tmp_path, monkeypatch):
    store = busy_bucket(tmp_path)
    cloud_feature(store, FEATURE_ID, "held", minute=9, result="awaiting", result_text="awaiting pr")
    config = write_settings(tmp_path, gate_suite_settings())
    monkeypatch.setattr("sdd_cloud.coordinator_pass.restore_gate", restored_gate(tmp_path))

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW, config=config)

    (suite_id,) = report.suites_queued
    assert store.list(f"gate-suite/{suite_id}/request.json")
    entries = [entry for _, _, entry in queue_entries(store) if entry.get("kind") == "suite"]
    assert [(entry["feature"], entry["suite"]) for entry in entries] == [(FEATURE_ID, suite_id)]
    assert read_lease(store, FEATURE_ID).data["state"] == "held"   # the pass moved nothing

    again = run_pass(store, FakeJobRunner(), tmp_path / "work2", now=LATER, config=config)
    assert again.suites_queued == [] and len([e for _, _, e in queue_entries(store) if e.get("kind") == "suite"]) == 1


def test_eng1_fr06_no_suite_without_settings_or_under_wave_approvals(tmp_path, monkeypatch):
    store = busy_bucket(tmp_path)
    cloud_feature(store, FEATURE_ID, "held", minute=9, result="awaiting", result_text="awaiting pr")
    monkeypatch.setattr("sdd_cloud.coordinator_pass.restore_gate", restored_gate(tmp_path))

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW, config=write_settings(tmp_path, None))
    assert report.suites_queued == [] and not store.list("gate-suite/")

    with_suite = write_settings(tmp_path, gate_suite_settings())
    waves = dataclasses.replace(with_suite, coordination={**with_suite.coordination, "mode": "delegated", "wave_approvals": True})
    report = run_pass(store, FakeJobRunner(), tmp_path / "work2", now=NOW, config=waves)
    assert report.suites_queued == [] and not store.list("gate-suite/")


def test_eng1_fr09_a_suite_that_cannot_be_queued_is_a_warning_for_that_feature_only(tmp_path, monkeypatch):
    store = busy_bucket(tmp_path)
    cloud_feature(store, FEATURE_ID, "held", minute=9, result="awaiting", result_text="awaiting pr")
    config = write_settings(tmp_path, gate_suite_settings())

    def broken(store, feature_id, run_id, work):
        raise RuntimeError("the bundle is missing")
    monkeypatch.setattr("sdd_cloud.coordinator_pass.restore_gate", broken)

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW, config=config)

    assert report.suites_queued == [] and any(FEATURE_ID in w and "bundle is missing" in w for w in report.warnings)
    assert len(report.rows) == 4 and store.list(REPORT_JSON_KEY)


# ENG1-SC-03: the pass writes only where a reader may ---------------------------------------------------

class RecordingStore:
    """A store that remembers every key it was asked to write."""
    def __init__(self, inner):
        self.inner, self.written = inner, []

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def create(self, key, data):
        self.written.append(key)
        return self.inner.create(key, data)

    def replace(self, key, data, generation):
        self.written.append(key)
        return self.inner.replace(key, data, generation)

    def delete(self, key, generation):
        self.written.append(key)
        return self.inner.delete(key, generation)

    def put_bytes(self, key, data):
        self.written.append(key)
        return self.inner.put_bytes(key, data)

    def put_file(self, key, path):
        self.written.append(key)
        return self.inner.put_file(key, path)


def test_eng1_sc03_the_pass_writes_only_reports_events_queue_suite_and_lock_keys(tmp_path, monkeypatch):
    store = RecordingStore(busy_bucket(tmp_path))
    cloud_feature(store.inner, FEATURE_ID, "held", minute=9, result="awaiting", result_text="awaiting pr")
    monkeypatch.setattr("sdd_cloud.coordinator_pass.restore_gate", restored_gate(tmp_path))

    run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW, config=write_settings(tmp_path, gate_suite_settings()))

    allowed = ("reports/", "events/", "queue/", "gate-suite/", "locks/")
    assert store.written and all(key.startswith(allowed) for key in store.written), store.written


# ENG1-NFR-03: a shared bucket ---------------------------------------------------------------------------

def test_eng1_nfr03_each_registered_repository_gets_its_own_report(tmp_path):
    root = FolderObjectStore(tmp_path / "bucket")
    register(root, "alpha", NOW)
    register(root, "beta", NOW)
    cloud_feature(repository_store(root, "alpha"), "F-101", "failed", minute=1)
    cloud_feature(repository_store(root, "beta"), "F-202", "failed", minute=2)

    text = run_every_pass(root, FakeJobRunner(), tmp_path / "work", now=NOW)

    assert [row["feature"] for row in report_in(repository_store(root, "alpha"))["rows"]] == ["F-101"]
    assert [row["feature"] for row in report_in(repository_store(root, "beta"))["rows"]] == ["F-202"]
    assert not root.list(REPORT_JSON_KEY)   # nothing lives under the bucket's own keys, so no report there
    assert "alpha" in text and "beta" in text


def test_eng1_nfr03_the_buckets_own_keys_are_passed_when_a_lease_lives_there(tmp_path):
    root = busy_bucket(tmp_path)

    run_every_pass(root, FakeJobRunner(), tmp_path / "work", now=NOW)

    assert report_in(root)["rows"]


# ENG1-FR-01: the job kind ---------------------------------------------------------------------------------

def test_eng1_fr01_the_pass_job_kind_runs_a_pass_over_the_folder_bucket(tmp_path, monkeypatch):
    store = busy_bucket(tmp_path)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    monkeypatch.setenv("SDD_CLOUD_WORK", str(tmp_path / "work"))
    monkeypatch.setenv("SDD_PASS_INTERVAL_MINUTES", "15")
    monkeypatch.setenv("SDD_JOB_KIND", "pass")
    monkeypatch.setenv("SDD_CLOUD_REGION", "australia-southeast1")

    assert load_entrypoint().main() == 0

    assert report_in(store)["interval_minutes"] == 15 and len(report_in(store)["rows"]) == 3


# The fault of 25 Dec 2026 (0.3.1): a pass killed out of memory left its lock, its retry did nothing and exited 0,
# and status looked as if the pass had never been set up ---------------------------------------------------------

def test_fault_25dec_a_retry_of_the_same_execution_takes_over_the_lock_its_dead_attempt_left(tmp_path):
    store = busy_bucket(tmp_path)
    assert take_lock(store, NOW, key=PASS_LOCK_KEY, holder="sdd-pass-jzx45") is not None   # the attempt that was killed

    report = run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW, interval_minutes=15, execution="sdd-pass-jzx45")

    assert report is not None and report_in(store)["at"] == NOW.isoformat(timespec="seconds")


def test_fault_25dec_another_executions_live_lock_still_makes_the_pass_do_nothing(tmp_path):
    store = busy_bucket(tmp_path)
    assert take_lock(store, NOW, key=PASS_LOCK_KEY, holder="sdd-pass-other") is not None

    assert run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW, execution="sdd-pass-jzx45") is None
    assert not store.list(REPORT_JSON_KEY)


def test_fault_25dec_the_pass_marks_its_start_before_it_reads_the_base(tmp_path, monkeypatch):
    """A pass killed outright runs no code at its end: the mark it left at its start is what status can read."""
    store = busy_bucket(tmp_path)

    def killed(*args, **kwargs):
        raise MemoryError("the container was killed")
    monkeypatch.setattr("sdd_cloud.coordinator_pass.pass_once", killed)
    with pytest.raises(MemoryError):
        run_pass(store, FakeJobRunner(), tmp_path / "work", now=NOW, interval_minutes=15, execution="sdd-pass-jzx45")

    started = json.loads(store.read(PASS_STARTED_KEY)[0])
    assert started == {"at": NOW.isoformat(timespec="seconds"), "execution": "sdd-pass-jzx45", "interval_minutes": 15,
                       "until": (NOW + dt.timedelta(seconds=540)).isoformat(timespec="seconds")}
    assert not store.list(REPORT_JSON_KEY)
