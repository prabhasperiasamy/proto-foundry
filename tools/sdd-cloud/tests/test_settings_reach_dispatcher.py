"""The dispatcher's settings follow every base sync (phase 6, FR-71, FR-73; tasks T138).

The dispatch job has no checkout, so it reads `slots`, `auto_start`, `retry` and the features open
to coordination from settings the laptop saves in the bucket. Before T138 only `run` and `intake`
saved them. So an `auto_start` turned on at G0, committed at the base and sent with `sync-base` (the
intake report's last step) or `land`, never reached the dispatcher: no starter pass was queued
until some `run`. Now `sync_base`, behind `run`, `sync-base` and `land`, saves them each time.
"""
import dataclasses
import json

from driver import make_sdd_home
from test_round_trip import CONFIG

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.layout import dispatch_settings_key
from sdd_cloud.nightly import sync_base

AUTO_START_ON = {"enabled": True, "waves": ["W1"], "max_running": 2}
RETRY_ON = {"failed": 1, "usage_limit": True}


def saved(store):
    return json.loads(store.read(dispatch_settings_key())[0])


def test_fr71_each_base_sync_sends_the_settings_the_dispatcher_reads(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")

    sync_base(home, dataclasses.replace(CONFIG, auto_start=AUTO_START_ON, retry=RETRY_ON), store)

    settings = saved(store)
    assert (settings["auto_start"], settings["retry"], settings["slots"]) == (AUTO_START_ON, RETRY_ON, CONFIG.slots)


def test_fr71_turning_automatic_starts_off_reaches_the_dispatcher_at_the_next_sync(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, dataclasses.replace(CONFIG, auto_start=AUTO_START_ON), store)

    sync_base(home, CONFIG, store)   # the same base: only the settings changed

    assert saved(store)["auto_start"] == CONFIG.auto_start
