"""The lease: which side holds a feature, the laptop or the cloud (plan section 5.2; spec FR-23, FR-24).

`sdd-cloud run` creates it (create-only), the dispatcher and the job move it, and `sdd-cloud pull`
deletes it. Every change passes the generation the caller read, so two writers cannot both win.
The capacity slot is not the lease: a slot is used only while the lease is `running` (FR-24).
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass

from sdd_cloud.backends.base import AlreadyExists, GenerationMismatch, NotFound, ObjectStore

LEASE_STATES = ("queued", "running", "held", "failed")

# The moves in plan section 5.2, and no others.
ALLOWED_MOVES = {
    ("queued", "running"),   # the dispatcher starts the execution
    ("running", "held"),     # the job wrote its result, or a cancel kept the last checkpoint
    ("running", "failed"),   # the execution ended with no result (dispatcher check)
    ("held", "queued"),      # a delegated decision in the cloud (phase 4b only)
    ("failed", "queued"),    # sdd-cloud run --retry-failed (owner)
    ("queued", "held"),      # cancel before it started
}

# Only these states can be deleted: by pull (held) or by an owner's confirmed break (failed).
DELETABLE_STATES = ("held", "failed")


class LeaseError(Exception):
    """A lease change was refused. The message says why."""


class LeaseExists(LeaseError):
    """The cloud already holds the feature."""


class LeaseMoved(LeaseError):
    """Someone changed the lease since it was read."""


class MoveNotAllowed(LeaseError):
    """The move is not one of plan section 5.2's."""


@dataclass(frozen=True)
class Lease:
    """The lease's fields and the generation they were read at."""
    data: dict
    generation: int


def lease_key(feature_id: str) -> str:
    return f"features/{feature_id}/lease.json"


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def create_lease(store: ObjectStore, feature_id: str, run_id: str, stage_class: str, priority: int,
                 started_by: str, now: str | None = None) -> Lease:
    """Create a `queued` lease, or raise LeaseExists if the cloud already holds the feature."""
    data = {
        "feature": feature_id, "run_id": run_id, "state": "queued", "class": stage_class,
        "priority": priority, "started_by": started_by, "execution": None, "attempt": 0,
        "updated_at": now or utc_now(), "history": [],
    }
    try:
        generation = store.create(lease_key(feature_id), encode(data))
    except AlreadyExists:
        raise LeaseExists(f"{feature_id} already has a lease: the cloud holds it. "
                          f"See sdd-cloud status {feature_id}") from None
    return Lease(data, generation)


def read_lease(store: ObjectStore, feature_id: str) -> Lease | None:
    """The feature's lease, or None when the laptop holds the feature."""
    try:
        data, generation = store.read(lease_key(feature_id))
    except NotFound:
        return None
    return Lease(json.loads(data), generation)


def move_lease(store: ObjectStore, lease: Lease, new_state: str, now: str | None = None, **fields) -> Lease:
    """Move the lease to `new_state` (setting any extra fields, such as `execution`), only if the
    move is allowed and nobody changed the lease since it was read."""
    feature_id, old_state = lease.data["feature"], lease.data["state"]
    if (old_state, new_state) not in ALLOWED_MOVES:
        raise MoveNotAllowed(f"{feature_id}: a lease cannot move from {old_state} to {new_state}")
    at = now or utc_now()
    data = {**lease.data, **fields, "state": new_state, "updated_at": at,
            "history": [*lease.data["history"], {"from": old_state, "to": new_state, "at": at}]}
    try:
        generation = store.replace(lease_key(feature_id), encode(data), lease.generation)
    except GenerationMismatch:
        raise LeaseMoved(f"{feature_id}: the lease changed since it was read. Read it again.") from None
    return Lease(data, generation)


def release_lease(store: ObjectStore, lease: Lease) -> None:
    """Delete a held or failed lease, only if nobody changed it since it was read."""
    feature_id, state = lease.data["feature"], lease.data["state"]
    if state not in DELETABLE_STATES:
        raise MoveNotAllowed(f"{feature_id}: a {state} lease cannot be deleted; only held or failed")
    try:
        store.delete(lease_key(feature_id), lease.generation)
    except GenerationMismatch:
        raise LeaseMoved(f"{feature_id}: the lease changed since it was read. Read it again.") from None


def encode(data: dict) -> bytes:
    return json.dumps(data, indent=2, sort_keys=True).encode()
