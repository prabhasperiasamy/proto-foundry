"""A wave's own base in the bucket, and the starter sending the wave's features with it (phase 7,
package P14; spec FR-83, FR-84; plan D24; tasks T156).

Under wave approvals, each wave is built on its own branch, sdd/W<n>, which the owner's start
approval makes (T169). The bucket keeps the branch's newest commit and its driver state under
waves/W<n>/. The starter then starts that wave's ready features from the wave's base, not the
repository's, so each branches from the wave and merges back into it. With the switch off,
everything is as before phase 7.

The starter tests' laptop has W1 (F-901 to F-903) and W2 (F-904); the driver keeps W2 waiting
until W1 closes, so these tests start W1.
"""
import dataclasses
import json

from fake_cloud_run import FakeJobRunner
from gitrepo import BASE_BRANCH, git
from test_round_trip import CONFIG
from test_starter import DELEGATION, NOW, SLOTS, laptop, line_for, one_pass, queued_runs, settings

from sdd_cloud.layout import input_folder, wave_latest_key
from sdd_cloud.lease import read_lease
from sdd_cloud.monitoring import status_data, status_text
from sdd_cloud.nightly import sync_base
from sdd_cloud.waves import read_wave, rebuild_wave_base, save_wave_base, started_waves, wave_branch

AT = "2026-12-19T00:00:00+00:00"
WAVES_ON = {"mode": "delegated", "features_from": None, "wave_approvals": True}
W1_FEATURES = ["F-901", "F-902", "F-903"]


def laptop_with_wave(tmp_path, wave_approvals=True, start_approved=True):
    """The starter tests' laptop with W1 named in DLG-001 (and, by default, wave approvals allowed).
    With `start_approved`, sdd/W1 is made from the base with one commit of its own and saved to
    the bucket, as the start approval does. Returns (laptop repository, bucket, the wave's record)."""
    home, store = laptop(tmp_path, features=(), waves=("W1",))
    if wave_approvals:
        with (home / DELEGATION).open("a") as record:
            record.write("wave_approvals: true\n")
        git(home, "commit", "-q", "-am", "DLG-001 allows wave approvals")
        sync_base(home, CONFIG, store)
    if not start_approved:
        return home, store, None
    git(home, "checkout", "-q", "-b", wave_branch("W1"))
    (home / "wave-note.md").write_text("A synthetic note made on the wave branch.\n")
    git(home, "add", "wave-note.md")
    git(home, "commit", "-q", "-m", "a commit of the wave's own")
    git(home, "checkout", "-q", BASE_BRANCH)
    return home, store, save_wave_base(home, store, "W1", AT)


def waves_on(**kwargs):
    return dataclasses.replace(settings(**kwargs), coordination=dict(WAVES_ON))


def inputs_of(store, feature_id):
    run_id = read_lease(store, feature_id).data["run_id"]
    return json.loads(store.read(f"{input_folder(feature_id, run_id)}/manifest.json")[0])


def test_t156_a_wave_base_goes_up_with_its_driver_state_and_comes_back(tmp_path):
    home, store, record = laptop_with_wave(tmp_path)

    assert read_wave(store, "W1") == record and started_waves(store) == ["W1"]
    assert record["commit"] == git(home, "rev-parse", "sdd/W1") != git(home, "rev-parse", BASE_BRANCH)
    wave = rebuild_wave_base(store, tmp_path / "cloud", "W1")
    assert git(wave, "rev-parse", "HEAD") == record["commit"]
    assert (wave / "wave-note.md").is_file() and (wave / ".sdd" / "state").is_dir()


def test_t156_with_wave_approvals_a_w1_feature_starts_from_the_wave_base(tmp_path):
    _, store, record = laptop_with_wave(tmp_path)

    one_pass(tmp_path, store, waves_on(waves=()))   # the start approval picks the wave, not auto_start.waves

    assert queued_runs(store) == W1_FEATURES
    inputs = inputs_of(store, "F-901")
    assert (inputs["base_branch"], inputs["base_commit"]) == ("sdd/W1", record["commit"])
    assert inputs["settings"]["wave_approvals"] is True


def test_t156_before_the_start_approval_nothing_of_the_wave_starts(tmp_path):
    _, store, _ = laptop_with_wave(tmp_path, start_approved=False)

    report = one_pass(tmp_path, store, waves_on())

    assert queued_runs(store) == []
    assert line_for(report.not_started, "F-901") == (
        "F-901: not started: its wave W1 has no start approval yet (the owner runs: sdd-cloud wave approve-start W1).")


def test_t156_the_guard_stops_a_wave_dlg001_does_not_allow(tmp_path):
    _, store, _ = laptop_with_wave(tmp_path, wave_approvals=False)

    report = one_pass(tmp_path, store, waves_on())

    assert queued_runs(store) == []
    assert line_for(report.not_started, "F-901").startswith("F-901: not started: DLG-001 does not allow wave approvals")


def test_t156_with_the_switch_off_everything_is_as_before(tmp_path):
    _, store, _ = laptop_with_wave(tmp_path)

    one_pass(tmp_path, store, settings())

    assert queued_runs(store) == W1_FEATURES
    inputs = inputs_of(store, "F-901")
    assert inputs["base_branch"] == CONFIG.base_branch and inputs["settings"]["wave_approvals"] is False


def test_t156_status_shows_each_wave_and_its_approvals(tmp_path):
    _, store, record = laptop_with_wave(tmp_path)

    text = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW))
    assert f"wave W1: sdd/W1 at {record['commit'][:12]}, saved {AT}; start: not recorded; end: waiting" in text

    # The start approval (T169) records itself in the wave's record; status shows it.
    store.put_bytes(wave_latest_key("W1"), json.dumps(
        {**record, "approvals": {"start": {"at": "2026-12-19T01:00:00+00:00"}}}).encode())
    text = status_text(status_data(store, FakeJobRunner(), SLOTS, now=NOW))
    assert "start: approved 2026-12-19T01:00:00+00:00; end: waiting" in text
