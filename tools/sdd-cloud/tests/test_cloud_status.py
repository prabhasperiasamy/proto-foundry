"""Working out `sdd status` in the cloud, from the bucket alone (phase 6, package P1; spec FR-70;
ADR-SDDC-17; tasks T115).

`cloud_status()` rebuilds the base from its bundle, unpacks the laptop's newest driver state
(T114's snapshot), lays the newest outputs of every feature the cloud holds over it, and runs the
driver's `status --json` as a job does. A feature queued or running in the cloud shows as `cloud`,
as the laptop shows it. The proof is a twin: the laptop's own `sdd status`, once it has pulled
what the cloud holds.
"""
import json

import pytest
from driver import DRIVER, FEATURE_ID
from test_round_trip import CONFIG, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import driver_status, pull, run
from sdd_cloud.cloud_status import SnapshotStale, cloud_status
from sdd_cloud.layout import STATE_LATEST_KEY
from sdd_cloud.nightly import sync_base


def row(rows, feature_id):
    (found,) = [item for item in rows if item["id"] == feature_id]
    return found


def test_fr70_cloud_status_gives_the_laptops_own_status(tmp_path):
    # F-900 started on the laptop: its status needs its run state and its spec decision too.
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)

    in_the_cloud = cloud_status(store, tmp_path / "cloud", CONFIG, DRIVER)

    assert in_the_cloud == driver_status(home, CONFIG, DRIVER)
    assert row(in_the_cloud, FEATURE_ID)["status"] == "approved"


def test_fr70_a_feature_the_cloud_holds_shows_its_newest_outputs(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    bucket = tmp_path / "bucket"
    store = FolderObjectStore(bucket)
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    job = run_job(tmp_path, bucket, run_id)
    assert job.returncode == 0, job.stdout + job.stderr

    in_the_cloud = cloud_status(store, tmp_path / "cloud", CONFIG, DRIVER)
    pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert in_the_cloud == driver_status(home, CONFIG, DRIVER)
    assert row(in_the_cloud, FEATURE_ID)["status"] != "cloud"


def test_fr70_a_feature_queued_in_the_cloud_shows_as_cloud_as_on_the_laptop(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)

    in_the_cloud = cloud_status(store, tmp_path / "cloud", CONFIG, DRIVER)

    assert (row(in_the_cloud, FEATURE_ID)["status"], row(in_the_cloud, FEATURE_ID)["detail"]) == ("cloud", f"queued {run_id}")
    assert in_the_cloud == driver_status(home, CONFIG, DRIVER)   # the laptop's lease copy shows it the same way


def test_fr70_a_stale_snapshot_is_refused_with_the_command_to_run(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    store.put_bytes(STATE_LATEST_KEY, json.dumps({"commit": "0" * 40, "snapshot": f"state/{'0' * 40}.tar.gz"}).encode())

    with pytest.raises(SnapshotStale, match="sdd-cloud sync-base"):
        cloud_status(store, tmp_path / "cloud", CONFIG, DRIVER)


def test_fr70_with_no_snapshot_nothing_is_worked_out(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    store.delete(STATE_LATEST_KEY, store.read(STATE_LATEST_KEY)[1])

    with pytest.raises(SnapshotStale, match="sdd-cloud sync-base"):
        cloud_status(store, tmp_path / "cloud", CONFIG, DRIVER)


def test_fr70_with_no_base_nothing_is_worked_out(tmp_path):
    with pytest.raises(SnapshotStale, match="sdd-cloud sync-base"):
        cloud_status(FolderObjectStore(tmp_path / "bucket"), tmp_path / "cloud", CONFIG, DRIVER)
