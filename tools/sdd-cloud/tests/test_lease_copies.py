"""The laptop learns which features the cloud started by itself (phase 6, package P2; spec FR-72,
SC-05; tasks T116).

From phase 6 the cloud can start a feature with no laptop command (T118). The driver shows a
feature as `cloud`, and refuses its own commands for it, only while the laptop has a copy of its
lease (adapter A3, A5). So before any other step, every sdd-cloud command that opens the bucket
copies each bucket lease the laptop lacks into `.sdd/cloud/leases/`. A copy already there is left
as it is: `run`, `pull` and the lease commands keep their own.
"""
import json

from driver import FEATURE_ID, make_sdd_home, run_driver
from test_round_trip import CONFIG

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import command_line, dispatch
from sdd_cloud.layout import local_lease_copy
from sdd_cloud.lease import create_lease

RUN_ID = f"{FEATURE_ID}-20261218T030000-abcd"


def cloud_started(tmp_path, monkeypatch):
    """A laptop that has never seen F-900, and a bucket where the cloud started it."""
    home = make_sdd_home(tmp_path / "laptop")
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    store = FolderObjectStore(tmp_path / "bucket")
    lease = create_lease(store, FEATURE_ID, RUN_ID, "light", 0, "claude-coordinator", now="2026-12-18T03:00:00+00:00")
    return home, lease


def laptop_command(home, *argv):
    return dispatch(command_line().parse_args(list(argv)), home, CONFIG)


def driver_row(home):
    done = run_driver(home, "status", "--json")
    assert done.returncode == 0, done.stderr
    (row,) = [item for item in json.loads(done.stdout) if item["id"] == FEATURE_ID]
    return row["status"], row["detail"]


def test_fr72_a_cloud_started_feature_shows_as_cloud_after_any_command(tmp_path, monkeypatch):
    home, lease = cloud_started(tmp_path, monkeypatch)
    assert driver_row(home)[0] == "ready"   # before: the laptop would start it again

    laptop_command(home, "status")

    assert json.loads(local_lease_copy(home, FEATURE_ID).read_text()) == lease.data
    assert driver_row(home) == ("cloud", f"queued {RUN_ID}")


def test_fr72_sdd_start_refuses_a_cloud_started_feature(tmp_path, monkeypatch):
    home, _ = cloud_started(tmp_path, monkeypatch)
    laptop_command(home, "status")

    started = run_driver(home, "start", FEATURE_ID)

    # The driver's start skips any feature that is not ready (start_one), and says why.
    assert f"{FEATURE_ID}: skipped (cloud queued {RUN_ID})" in started.stdout
    assert not (home / ".sdd" / "worktrees" / FEATURE_ID).exists()


def test_fr72_the_note_goes_to_stderr_so_status_json_stays_json(tmp_path, monkeypatch, capsys):
    home, _ = cloud_started(tmp_path, monkeypatch)

    report = laptop_command(home, "status", "--json")

    json.loads(report)
    assert f"{FEATURE_ID}: the cloud started it" in capsys.readouterr().err


def test_fr72_a_lease_copy_the_laptop_already_has_is_left_as_it_is(tmp_path, monkeypatch):
    home, _ = cloud_started(tmp_path, monkeypatch)
    copy = local_lease_copy(home, FEATURE_ID)
    copy.parent.mkdir(parents=True)
    copy.write_text('{"feature": "F-900", "state": "running", "run_id": "the laptop\'s own copy"}')

    laptop_command(home, "status")

    assert "the laptop's own copy" in copy.read_text()
