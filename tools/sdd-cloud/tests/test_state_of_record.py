"""The driver's state of record in the bucket (phase 6, package P1; spec FR-70; ADR-SDDC-17; tasks T114).

`sync-base`, and every `run`, which calls it, uploads the base branch's bundle as before. It now
also uploads the laptop's driver state (`.sdd/state/`) as `state/<commit>.tar.gz`, named by the base
commit it goes with, then `state/latest.json`, then `base/latest.json`, written last. So nothing is
named latest before what it names exists.

It also fixes a fault found on 18 Dec 2026: `base/latest.json` was updated only when the base's
bundle was new, so syncing back to a base already in the bucket left the nightly on the other one.
Now `base/latest.json` always names the base just synced.
"""
import json
import tarfile

import pytest
from driver import FEATURE_ID
from gitrepo import git
from test_nightly import PASSING, home_with_nightly
from test_round_trip import CONFIG, feature_at_approved_spec

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.layout import BASE_LATEST_KEY, STATE_LATEST_KEY, dispatch_settings_key, state_snapshot_key
from sdd_cloud.nightly import sync_base
from sdd_cloud.state_of_record import SnapshotError, unpack_driver_state

BASE_BRANCH = CONFIG.base_branch


class RecordingStore(FolderObjectStore):
    """A folder bucket that remembers the order of its writes. The folder bucket's put_file goes
    through put_bytes, so recording there sees every write once."""

    def __init__(self, folder):
        super().__init__(folder)
        self.written = []

    def put_bytes(self, key, data):
        self.written.append(key)
        super().put_bytes(key, data)


class SnapshotUploadFails(FolderObjectStore):
    """A folder bucket whose snapshot upload fails, as a dropped connection would."""

    def put_file(self, key, path):
        if key.startswith("state/"):
            raise OSError("connection reset")
        super().put_file(key, path)


def test_fr70_sync_base_uploads_the_driver_state_named_by_the_base_commit(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    commit = git(home, "rev-parse", BASE_BRANCH)

    sync_base(home, CONFIG, store)

    assert store.list(state_snapshot_key(commit)) == [state_snapshot_key(commit)]
    latest = json.loads(store.read(STATE_LATEST_KEY)[0])
    assert (latest["commit"], latest["snapshot"]) == (commit, state_snapshot_key(commit))
    store.get_file(state_snapshot_key(commit), tmp_path / "snapshot.tar.gz")
    with tarfile.open(tmp_path / "snapshot.tar.gz") as archive:
        assert f"state/{FEATURE_ID}.json" in archive.getnames()


def test_fr70_nothing_is_named_latest_before_what_it_names_exists(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = RecordingStore(tmp_path / "bucket")
    commit = git(home, "rev-parse", BASE_BRANCH)

    sync_base(home, CONFIG, store)

    # T138: the dispatcher's settings come last, once the base and its driver state are in place.
    assert store.written == [f"base/{commit}.bundle", state_snapshot_key(commit), STATE_LATEST_KEY, BASE_LATEST_KEY,
                             dispatch_settings_key()]


def test_fr70_a_failed_snapshot_upload_leaves_both_latest_files_as_they_were(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = SnapshotUploadFails(tmp_path / "bucket")

    with pytest.raises(OSError):
        sync_base(home, CONFIG, store)

    assert store.list("state/") == [] and store.list(BASE_LATEST_KEY) == []


def test_fr70_the_fault_of_18_dec_base_latest_names_the_base_just_synced(tmp_path):
    # A base already in the bucket used to leave base/latest.json naming the other base.
    home, first = home_with_nightly(tmp_path / "laptop", PASSING)
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    git(home, "commit", "-q", "--allow-empty", "-m", "the base moves on")
    sync_base(home, CONFIG, store)
    git(home, "reset", "-q", "--hard", first)

    said = sync_base(home, CONFIG, store)

    assert json.loads(store.read(BASE_LATEST_KEY)[0])["commit"] == first
    assert json.loads(store.read(STATE_LATEST_KEY)[0])["commit"] == first
    assert "already" in said


def test_fr70_the_snapshot_names_no_laptop_folder(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    commit = git(home, "rev-parse", BASE_BRANCH)

    sync_base(home, CONFIG, store)

    store.get_file(state_snapshot_key(commit), tmp_path / "snapshot.tar.gz")
    with tarfile.open(tmp_path / "snapshot.tar.gz") as archive:
        state = json.loads(archive.extractfile(f"state/{FEATURE_ID}.json").read())
        for member in archive.getmembers():
            assert (member.uname, member.gname, member.uid, member.gid) == ("", "", 0, 0)
    assert state["worktree"] == f".sdd/worktrees/{FEATURE_ID}"
    assert str(tmp_path) not in json.dumps(state)


def test_fr70_the_snapshot_round_trip_gives_back_the_laptops_state(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    commit = git(home, "rev-parse", BASE_BRANCH)
    sync_base(home, CONFIG, store)
    store.get_file(state_snapshot_key(commit), tmp_path / "snapshot.tar.gz")
    cloud = tmp_path / "cloud-repo"

    unpack_driver_state(tmp_path / "snapshot.tar.gz", cloud)

    laptop_state = json.loads((home / ".sdd" / "state" / f"{FEATURE_ID}.json").read_text())
    cloud_state = json.loads((cloud / ".sdd" / "state" / f"{FEATURE_ID}.json").read_text())
    assert cloud_state["worktree"] == str(cloud / ".sdd" / "worktrees" / FEATURE_ID)
    assert {**cloud_state, "worktree": None} == {**laptop_state, "worktree": None}


@pytest.mark.parametrize("name", ["../escape.json", "state/../../escape.json", "/tmp/escape.json",
                                  "approvals/F-900/sub/x.json", "runs/F-900/../x.json", "worktree/x.json",
                                  "state/sub/F-900.json", "state/F-900.txt"])
def test_fr70_a_snapshot_with_any_other_path_is_refused_and_nothing_is_unpacked(tmp_path, name):
    archive = tmp_path / "bad.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        good = tmp_path / "good.json"
        good.write_text("{}")
        tar.add(str(good), arcname="state/F-901.json")
        tar.add(str(good), arcname=name)

    with pytest.raises(SnapshotError):
        unpack_driver_state(archive, tmp_path / "cloud-repo")

    assert not (tmp_path / "cloud-repo" / ".sdd" / "state" / "F-901.json").exists()
