"""Events: what happened in the cloud, one object each in the bucket (spec FR-38, FR-39, FR-44;
plan section 5.1, `events/`).

There are no push notifications (spec Q6). `sdd-cloud status` and `watch` read these objects, and
the coordinator agent reports them in the Claude Code chat. An event is written once and never
changed, so a reader only has to remember the last key it saw.
"""
from __future__ import annotations

import datetime as dt
import json

from sdd_cloud.backends.base import AlreadyExists, ObjectStore

EVENTS_PREFIX = "events/"


def publish(store: ObjectStore, kind: str, feature: str, run_id: str | None, execution: str | None,
            details: dict | None = None, now: dt.datetime | None = None) -> str:
    """Write one event and return its key, `events/<date>/<time>-<execution>-<kind>-<nn>.json`. The
    time is to the microsecond, so keys sort by time and listing them gives the events in order: a
    job's `started` and its result can fall in the same second."""
    at = now or dt.datetime.now(dt.timezone.utc)
    record = {"kind": kind, "feature": feature, "run_id": run_id, "execution": execution,
              "at": at.isoformat(timespec="seconds"), "details": details or {}}
    stem = f"{EVENTS_PREFIX}{at:%Y-%m-%d}/{at:%H%M%S%f}-{execution or 'laptop'}-{kind}"
    for number in range(1, 100):   # the same event twice at the same moment: -01, -02, in order
        key = f"{stem}-{number:02d}.json"
        try:
            store.create(key, json.dumps(record, sort_keys=True).encode())
            return key
        except AlreadyExists:
            continue
    raise AlreadyExists(f"too many {kind} events from {execution} at one moment")


def read_events(store: ObjectStore, after_key: str | None = None) -> list[dict]:
    """Every event after `after_key` (all of them if None), oldest first, each with its `key`."""
    keys = [key for key in store.list(EVENTS_PREFIX) if after_key is None or key > after_key]
    return [{**json.loads(store.read(key)[0]), "key": key} for key in keys]
