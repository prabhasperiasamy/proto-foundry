"""Tests for the lease and the folder object store (spec FR-23, FR-24, FR-54; plan section 5.2;
tasks T011).

The lease says who holds a feature: the laptop (no lease) or the cloud. Every change uses the
object's generation as a precondition, so two writers cannot both win.
"""
import itertools

import pytest
from contract_object_store import ObjectStoreContract

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.lease import (ALLOWED_MOVES, LEASE_STATES, LeaseExists, LeaseMoved, MoveNotAllowed, create_lease,
                             move_lease, read_lease, release_lease)

FEATURE_ID = "F-900"
RUN_ID = "F-900-20261208T000000-ab12"
NOW = "2026-12-08T00:00:00+00:00"


class TestFolderObjectStore(ObjectStoreContract):
    @pytest.fixture
    def store(self, tmp_path):
        return FolderObjectStore(tmp_path / "bucket")


@pytest.fixture
def store(tmp_path):
    return FolderObjectStore(tmp_path / "bucket")


def new_lease(store):
    return create_lease(store, FEATURE_ID, RUN_ID, stage_class="heavy", priority=2, started_by="owner", now=NOW)


def lease_in(store, state):
    """A lease moved along allowed moves until it is in `state`."""
    path = {"queued": [], "running": ["running"], "held": ["running", "held"], "failed": ["running", "failed"]}
    lease = new_lease(store)
    for step in path[state]:
        lease = move_lease(store, lease, step, now=NOW)
    return lease


def test_fr23_run_creates_a_queued_lease_with_its_fields(store):
    lease = new_lease(store)

    assert lease.data["feature"] == FEATURE_ID
    assert lease.data["run_id"] == RUN_ID
    assert lease.data["state"] == "queued"
    assert lease.data["class"] == "heavy"
    assert lease.data["priority"] == 2
    assert lease.data["started_by"] == "owner"
    assert lease.data["updated_at"] == NOW
    assert read_lease(store, FEATURE_ID) == lease


def test_fr23_a_second_run_is_refused_while_a_lease_exists(store):
    new_lease(store)

    with pytest.raises(LeaseExists, match=FEATURE_ID):
        new_lease(store)


@pytest.mark.parametrize("before, after", sorted(ALLOWED_MOVES))
def test_fr23_each_move_of_the_plan_is_allowed(store, before, after):
    lease = lease_in(store, before)

    moved = move_lease(store, lease, after, now=NOW)

    assert moved.data["state"] == after
    assert read_lease(store, FEATURE_ID).data["state"] == after
    assert moved.data["history"][-1] == {"from": before, "to": after, "at": NOW}


OTHER_MOVES = sorted(set(itertools.product(LEASE_STATES, LEASE_STATES)) - ALLOWED_MOVES)


@pytest.mark.parametrize("before, after", OTHER_MOVES)
def test_fr23_every_other_move_is_refused(store, before, after):
    lease = lease_in(store, before)

    with pytest.raises(MoveNotAllowed, match=f"{before} to {after}"):
        move_lease(store, lease, after, now=NOW)
    assert read_lease(store, FEATURE_ID).data["state"] == before


def test_fr23_a_change_is_refused_when_the_generation_moved(store):
    first_reader = new_lease(store)
    second_reader = read_lease(store, FEATURE_ID)
    move_lease(store, first_reader, "running", now=NOW)

    with pytest.raises(LeaseMoved, match=FEATURE_ID):
        move_lease(store, second_reader, "held", now=NOW)


def test_fr24_the_lease_is_held_not_deleted_when_a_job_ends(store):
    running = lease_in(store, "running")

    move_lease(store, running, "held", now=NOW, execution="sdd-step-abc12", attempt=1)

    lease = read_lease(store, FEATURE_ID)
    assert lease.data["state"] == "held"
    assert lease.data["execution"] == "sdd-step-abc12"
    assert lease.data["attempt"] == 1


@pytest.mark.parametrize("state", ["held", "failed"])
def test_fr23_pull_or_a_break_deletes_a_held_or_failed_lease(store, state):
    lease = lease_in(store, state)

    release_lease(store, lease)

    assert read_lease(store, FEATURE_ID) is None


@pytest.mark.parametrize("state", ["queued", "running"])
def test_fr23_a_queued_or_running_lease_cannot_be_deleted(store, state):
    lease = lease_in(store, state)

    with pytest.raises(MoveNotAllowed, match=state):
        release_lease(store, lease)
    assert read_lease(store, FEATURE_ID).data["state"] == state


def test_fr23_a_lease_changed_since_it_was_read_is_not_deleted(store):
    held = lease_in(store, "held")
    move_lease(store, held, "queued", now=NOW)

    with pytest.raises(LeaseMoved):
        release_lease(store, held)
    assert read_lease(store, FEATURE_ID).data["state"] == "queued"


def test_no_lease_reads_as_none(store):
    assert read_lease(store, FEATURE_ID) is None
