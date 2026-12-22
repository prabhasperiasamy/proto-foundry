"""The starter: the coordinator job's `start` kind (phase 6, package P3; spec FR-71, FR-72, SC-14;
tasks T118).

Each test builds a laptop repository with two waves and a DLG-001, syncs its base and driver state
to a folder bucket, and runs one starter pass as the cloud would: from the bucket alone. A feature
is started only if it is ready, its wave is in `auto_start.waves`, and DLG-001 names it (by feature
or by wave); never beyond `max_running` or the free slots. Every feature not started is listed with
the reason, and `sdd-cloud status` shows it (FR-72).
"""
import dataclasses
import datetime as dt
import json

from driver import DRIVER, make_sdd_home
from fake_cloud_run import FakeJobRunner
from gitrepo import TEST_IDENTITY, git
from test_round_trip import CONFIG

from sdd_cloud.actions import Choice
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.dispatch import queue_entries
from sdd_cloud.layout import STARTER_LOCK_KEY, STARTER_REPORT_KEY, STATE_LATEST_KEY, input_folder
from sdd_cloud.lease import create_lease, read_lease
from sdd_cloud.monitoring import status_data, status_text
from sdd_cloud.nightly import sync_base
from sdd_cloud.starter import STARTED_BY, start_one, start_pass

MANIFEST = """\
defaults:
  gate_policy: {medium: [spec, plan, tasks, convergence, pr]}
waves:
  - {id: W1, name: First wave}
  - {id: W2, name: Second wave}
features:
  - {id: F-901, title: First probe, wave: W1, description: A synthetic probe feature.}
  - {id: F-902, title: Second probe, wave: W1, description: A synthetic probe feature.}
  - {id: F-903, title: Third probe, wave: W1, description: A synthetic probe feature.}
  - {id: F-904, title: Fourth probe, wave: W2, description: A synthetic probe feature.}
"""
DELEGATION = "governance/decisions/agent-delegation.yaml"
# A stand-in for the product's gate check: it always finds G0 unapproved.
G0_NOT_APPROVED = "import sys\nprint('G0: no approval record for the baseline')\nsys.exit(1)\n"
EXECUTION = "sdd-coordinate-start1"
NOW = dt.datetime(2026, 12, 18, 4, 0, tzinfo=dt.timezone.utc)
SLOTS = {"total": 3, "heavy": 2}


def laptop(tmp_path, features=("F-901", "F-902", "F-903"), waves=(), expires="2099-12-31",
           constitution_closed=True, gate_check=None):
    """A laptop repository synced to a folder bucket: features.yml with waves, and DLG-001 naming
    `features` and `waves`. Returns (laptop repository, bucket)."""
    home = make_sdd_home(tmp_path / "laptop")
    (home / "features.yml").write_text(MANIFEST)
    record = home / DELEGATION
    record.parent.mkdir(parents=True)
    record.write_text(f'id: DLG-001\ndelegate_github: claude-coordinator\nexpires: "{expires}"\n'
                      f"features_named: {json.dumps(list(features))}\nwaves_named: {json.dumps(list(waves))}\n")
    if gate_check is not None:
        script = home / "governance" / "scripts" / "check_gate.py"
        script.parent.mkdir(parents=True)
        script.write_text(gate_check)
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "two waves and DLG-001")
    if not constitution_closed:
        (home / ".sdd" / "state" / "C-0.json").unlink()
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    return home, store


def settings(enabled=True, waves=("W1",), max_running=3, slots=SLOTS):
    """sdd-cloud.yaml at the base, as the starter reads it."""
    return dataclasses.replace(CONFIG, slots=dict(slots),
                               auto_start={"enabled": enabled, "waves": list(waves), "max_running": max_running})


def one_pass(tmp_path, store, config, name="cloud", now=NOW):
    return start_pass(store, tmp_path / name, EXECUTION, config=config, driver=DRIVER, now=now)


def line_for(lines, feature_id):
    (found,) = [line for line in lines if line.startswith(f"{feature_id}:")]
    return found


def queued_runs(store):
    return sorted(entry["feature"] for _, _, entry in queue_entries(store))


# What is started ----------------------------------------------------------------------------

def test_fr71_the_ready_features_dlg001_names_in_the_listed_waves_are_started(tmp_path):
    _, store = laptop(tmp_path, features=("F-901", "F-902"))

    report = one_pass(tmp_path, store, settings())

    assert queued_runs(store) == ["F-901", "F-902"]
    lease = read_lease(store, "F-901").data
    assert (lease["state"], lease["started_by"], lease["class"]) == ("queued", STARTED_BY, "light")
    inputs = json.loads(store.read(f"{input_folder('F-901', lease['run_id'])}/manifest.json")[0])
    assert (inputs["action"], inputs["stage"], inputs["started_by"]) == ("start", "specify", STARTED_BY)
    assert inputs["git_identity"] == list(TEST_IDENTITY)   # the base commit's author, as the laptop's run
    assert line_for(report.started, "F-901") == f"F-901: started as run {lease['run_id']} (specify)"


def test_fr71_a_wave_in_waves_named_names_each_of_its_features(tmp_path):
    _, store = laptop(tmp_path, features=(), waves=("W1",))

    one_pass(tmp_path, store, settings())

    assert queued_runs(store) == ["F-901", "F-902", "F-903"]


def test_fr72_a_feature_dlg001_does_not_name_is_not_started_and_the_report_says_why(tmp_path):
    _, store = laptop(tmp_path, features=("F-901",))

    report = one_pass(tmp_path, store, settings())

    assert queued_runs(store) == ["F-901"]
    assert line_for(report.not_started, "F-902") == "F-902: not started: DLG-001 does not name F-902 or its wave W1."


def test_fr71_a_feature_outside_the_listed_waves_is_not_started(tmp_path):
    _, store = laptop(tmp_path, waves=("W1",))

    report = one_pass(tmp_path, store, settings(waves=("W2",)))

    assert queued_runs(store) == []
    assert line_for(report.not_started, "F-901") == "F-901: not started: its wave W1 is not in auto_start.waves."


def test_fr72_an_expired_dlg001_names_nothing(tmp_path):
    _, store = laptop(tmp_path, expires="2026-01-31")

    report = one_pass(tmp_path, store, settings())

    assert queued_runs(store) == []
    assert "DLG-001 does not name claude-coordinator, or it has expired" in line_for(report.not_started, "F-901")


def test_fr71_off_at_the_base_nothing_is_started(tmp_path):
    _, store = laptop(tmp_path)

    report = one_pass(tmp_path, store, settings(enabled=False))

    assert queued_runs(store) == []
    assert report.not_started == ["nothing started: auto_start is off in sdd-cloud.yaml at the base."]


# Refusals: the laptop's lease, a stale snapshot ---------------------------------------------

def test_fr72_a_feature_the_laptop_sent_meanwhile_is_refused_by_its_lease(tmp_path):
    _, store = laptop(tmp_path)
    one_pass(tmp_path, store, settings(enabled=False))   # leaves the rebuilt repository in tmp_path/cloud
    create_lease(store, "F-901", "F-901-laptop-run", "light", priority=0, started_by="owner")

    started, line = start_one(store, tmp_path / "cloud" / "base", settings(), "F-901",
                              Choice(action="start", stage="specify", stage_class="light"))

    assert not started
    assert line.startswith("F-901: not started: F-901 already has a lease")
    assert read_lease(store, "F-901").data["run_id"] == "F-901-laptop-run"
    assert queued_runs(store) == []


def test_fr72_a_feature_the_laptop_sent_shows_as_cloud_and_is_not_started_again(tmp_path):
    home, store = laptop(tmp_path)
    run_id = run(home, "F-901", CONFIG, store, DRIVER)

    one_pass(tmp_path, store, settings())

    assert read_lease(store, "F-901").data["run_id"] == run_id
    assert queued_runs(store) == ["F-901", "F-902", "F-903"]   # its own entry, and the two others


def test_fr70_on_a_stale_snapshot_nothing_is_started_and_the_report_names_the_command(tmp_path):
    _, store = laptop(tmp_path)
    store.put_bytes(STATE_LATEST_KEY, json.dumps({"commit": "0" * 40, "snapshot": f"state/{'0' * 40}.tar.gz"}).encode())

    report = one_pass(tmp_path, store, settings())

    assert queued_runs(store) == []
    (line,) = report.not_started
    assert line.startswith("nothing started:") and "sdd-cloud sync-base" in line


# The cap and the slots (SC-14) --------------------------------------------------------------

def test_sc14_no_more_than_max_running_features_are_started(tmp_path):
    _, store = laptop(tmp_path)

    report = one_pass(tmp_path, store, settings(max_running=2))

    assert queued_runs(store) == ["F-901", "F-902"]
    assert line_for(report.not_started, "F-903") == ("F-903: not started: the cloud already holds 2 features, "
                                                     "and auto_start.max_running is 2.")


def test_sc14_a_feature_the_laptop_sent_counts_against_max_running(tmp_path):
    home, store = laptop(tmp_path)
    run(home, "F-901", CONFIG, store, DRIVER)

    one_pass(tmp_path, store, settings(max_running=2))

    assert queued_runs(store) == ["F-901", "F-902"]   # the laptop's run, and one more


def test_sc14_no_more_are_started_than_there_are_free_slots(tmp_path):
    home, store = laptop(tmp_path)
    run(home, "F-901", CONFIG, store, DRIVER)   # queued: it will take one of the two slots

    report = one_pass(tmp_path, store, settings(slots={"total": 2, "heavy": 1}))

    assert queued_runs(store) == ["F-901", "F-902"]
    assert line_for(report.not_started, "F-903") == "F-903: not started: all 2 slots are taken or promised."


# The constitution ---------------------------------------------------------------------------

def test_fr71_the_constitution_is_started_first_when_it_has_never_run(tmp_path):
    _, store = laptop(tmp_path, constitution_closed=False)

    report = one_pass(tmp_path, store, settings())

    assert queued_runs(store) == ["C-0"]
    lease = read_lease(store, "C-0").data
    inputs = json.loads(store.read(f"{input_folder('C-0', lease['run_id'])}/manifest.json")[0])
    assert (inputs["action"], inputs["stage"], lease["class"]) == ("constitution", "constitution", "light")
    assert report.started == [f"C-0: started as run {lease['run_id']} (constitution)"]


def test_fr71_the_constitution_waits_for_g0(tmp_path, monkeypatch):
    monkeypatch.delenv("SDD_GOVERNED", raising=False)
    _, store = laptop(tmp_path, constitution_closed=False, gate_check=G0_NOT_APPROVED)

    report = one_pass(tmp_path, store, settings())

    assert queued_runs(store) == []
    assert report.not_started == ["C-0: not started: G0 is not approved yet "
                                  "(G0: no approval record for the baseline)."]


# One starter at a time (SC-14) --------------------------------------------------------------

def lock_held_by(store, execution, at):
    store.put_bytes(STARTER_LOCK_KEY, json.dumps({"execution": execution, "at": at.isoformat()}).encode())


def test_sc14_while_another_starter_runs_this_one_starts_nothing(tmp_path):
    _, store = laptop(tmp_path)
    lock_held_by(store, "sdd-coordinate-other", NOW - dt.timedelta(minutes=10))

    report = one_pass(tmp_path, store, settings())

    assert queued_runs(store) == []
    assert report.not_started == ["nothing started: another starter is running (execution sdd-coordinate-other, "
                                  f"since {(NOW - dt.timedelta(minutes=10)).isoformat()})."]
    assert json.loads(store.read(STARTER_LOCK_KEY)[0])["execution"] == "sdd-coordinate-other"   # left alone


def test_sc14_a_lock_older_than_the_coordinator_timeout_is_taken_over(tmp_path):
    _, store = laptop(tmp_path)
    lock_held_by(store, "sdd-coordinate-stopped", NOW - dt.timedelta(hours=2))

    one_pass(tmp_path, store, settings())

    assert queued_runs(store) == ["F-901", "F-902", "F-903"]


def test_sc14_cloud_runs_retry_of_the_same_execution_takes_its_own_lock(tmp_path):
    _, store = laptop(tmp_path)
    lock_held_by(store, EXECUTION, NOW - dt.timedelta(minutes=5))

    one_pass(tmp_path, store, settings())

    assert queued_runs(store) == ["F-901", "F-902", "F-903"]


def test_sc14_the_lock_is_given_back_after_each_pass(tmp_path):
    _, store = laptop(tmp_path)

    one_pass(tmp_path, store, settings())
    one_pass(tmp_path, store, settings(), name="cloud-again")

    assert store.list(STARTER_LOCK_KEY) == []


# Status says why (FR-72) --------------------------------------------------------------------

def test_fr72_status_shows_the_starters_newest_report(tmp_path):
    _, store = laptop(tmp_path, features=("F-901",))
    one_pass(tmp_path, store, settings())

    text = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW))

    report = json.loads(store.read(STARTER_REPORT_KEY)[0])
    assert (report["execution"], report["at"]) == (EXECUTION, NOW.isoformat(timespec="seconds"))
    assert f"auto-start at {NOW.isoformat(timespec='seconds')}:" in text
    assert "  F-902: not started: DLG-001 does not name F-902 or its wave W1." in text
