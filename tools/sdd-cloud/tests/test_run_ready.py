"""`sdd-cloud run --ready` (spec FR-56, US-04 point 3; plan section 12, "Dependent features";
tasks T059, T060).

After a local merge, the coordinator runs `run --ready`. It queues every feature that `sdd status`
shows as `ready` and that is not on hold, with the same checks as `run` for each. A `blocked`
feature is never queued: dependencies stay with the driver. A feature that one of `run`'s checks
refuses is skipped with the reason, and the others are still queued.
"""
import json

from conftest import FIXTURES
from driver import DRIVER, FEATURE_ID, make_sdd_home
from test_round_trip import CONFIG

import sdd_cloud.cli as cli
from sdd_cloud.actions import ready_features
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.lease import read_lease
from sdd_cloud.lease_commands import hold

ROWS = json.loads((FIXTURES / "status-ready-mixed.json").read_text())


def test_fr56_only_ready_features_are_chosen_and_a_blocked_one_never():
    assert ready_features(ROWS) == ["F-911", "F-912", "F-914"]


def test_fr56_held_features_are_skipped_and_a_refused_one_does_not_stop_the_others(tmp_path, monkeypatch):
    store = FolderObjectStore(tmp_path / "bucket")
    hold(tmp_path, "F-912", store, "owner")
    tried = []

    def fake_run(repo, feature_id, config, store, driver, **settings):
        tried.append(feature_id)
        if feature_id == "F-914":
            raise cli.CliRefusal("the main checkout has uncommitted changes under features.yml")
        return f"{feature_id}-20261210T010000-abcd"

    monkeypatch.setattr(cli, "driver_status", lambda repo, config, driver: ROWS)
    monkeypatch.setattr(cli, "run", fake_run)

    report = cli.run_ready(tmp_path, CONFIG, store, DRIVER, None)

    assert tried == ["F-911", "F-914"]
    assert "F-911: queued as run F-911-20261210T010000-abcd" in report
    assert "F-912: skipped: on hold" in report
    assert "F-914: skipped: the main checkout has uncommitted changes under features.yml" in report
    assert "F-913" not in report and "F-915" not in report


def test_fr56_a_ready_feature_is_queued_once_and_a_second_call_queues_nothing_new(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")

    first = cli.run_ready(home, CONFIG, store, DRIVER, None)
    second = cli.run_ready(home, CONFIG, store, DRIVER, None)

    assert read_lease(store, FEATURE_ID).data["state"] == "queued"
    assert f"{FEATURE_ID}: queued as run" in first
    assert "nothing is ready" in second
    assert len(store.list("queue/")) == 1


def test_fr56_run_s_own_checks_still_apply(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")
    (home / "features.yml").write_text((home / "features.yml").read_text() + "# an unsaved change\n")
    store = FolderObjectStore(tmp_path / "bucket")

    report = cli.run_ready(home, CONFIG, store, DRIVER, None)

    assert f"{FEATURE_ID}: skipped:" in report and "features.yml" in report
    assert read_lease(store, FEATURE_ID) is None
