"""The owner's lease commands: `lease break`, `cancel`, `hold` and `release` (spec FR-26, FR-52;
plan section 5.2; tasks T033, T034).

- `lease break` gives a stuck feature back to the laptop. It asks first, refuses while the run's
  execution is still running (and for a queued run, which a job may still start), and logs who
  broke it. The run's outputs stay in the bucket.
- `cancel` stops a queued or running run and leaves the lease `held`; `pull` then gives the feature
  back, with nothing to bring if no result was written.
- `hold` and `release` stop and allow automatic next runs. The hold is an object in the bucket, so
  later the dispatcher and the coordinator job can see it too.
- `copy_missing_leases`, before every command that opens the bucket (phase 6, FR-72; T116), gives
  the laptop a copy of each lease the cloud took by itself.

Each command is logged in the laptop's audit trail (audit_trail.py).
"""
from __future__ import annotations

import json

from sdd_cloud.audit_trail import log_owner_event
from sdd_cloud.commit_guard import remove_commit_guard
from sdd_cloud.layout import hold_key, local_lease_copy
from sdd_cloud.lease import LeaseError, move_lease, read_lease, release_lease, utc_now
from sdd_cloud.monitoring import all_leases
from sdd_cloud.state_archive import FeatureState


class LeaseCommandRefused(LeaseError):
    """The command cannot go ahead. The message says what to do instead."""


def break_lease(repo, feature_id: str, store, runner, confirm, who: str) -> str:
    """Spec FR-26: delete a held, failed or dead running lease after `confirm(question)` says yes,
    and give the feature back to the laptop. `who` is the laptop's git identity."""
    lease = lease_or_refuse(store, feature_id)
    state, run_id = lease.data["state"], lease.data["run_id"]
    if state == "queued":
        raise LeaseCommandRefused(f"{feature_id} is queued (run {run_id}), and a job may still start it. "
                                  f"Cancel it first: sdd-cloud cancel {feature_id}, then sdd-cloud pull {feature_id}")
    if state == "running" and find_execution(runner, lease)["state"] == "running":
        raise LeaseCommandRefused(f"{feature_id}'s execution {lease.data['execution']} is still running. "
                                  f"Cancel it first: sdd-cloud cancel {feature_id}")
    if not confirm(f"Break the lease of {feature_id} (run {run_id}, {state})? Nothing comes back from that run; "
                   "its outputs stay in the bucket. [y/N] "):
        return f"{feature_id}: lease kept."
    if state == "running":
        lease = move_lease(store, lease, "failed")   # only a held or failed lease can be deleted
    release_lease(store, lease)
    give_back_to_laptop(repo, feature_id)
    log_owner_event(repo, "lease_broken", feature_id, run_id=run_id, state=state, by=who)
    return (f"{feature_id}: lease of run {run_id} broken. The laptop holds the feature again, with its branch "
            "as it was sent.")


def cancel_run(repo, feature_id: str, store, runner, who: str) -> str:
    """Spec FR-52: cancel a queued run, or a running run's execution, and leave the lease `held`."""
    lease = lease_or_refuse(store, feature_id)
    state, run_id = lease.data["state"], lease.data["run_id"]
    if state == "held":
        raise LeaseCommandRefused(f"{feature_id}'s run {run_id} has finished: nothing is queued or running. "
                                  f"Bring it back with: sdd-cloud pull {feature_id}")
    if state == "failed":
        raise LeaseCommandRefused(f"{feature_id}'s run {run_id} failed: nothing is queued or running. "
                                  f"Give it back with: sdd-cloud lease break {feature_id}")
    if state == "running":
        runner.cancel(find_execution(runner, lease)["name"])
    move_lease(store, lease, "held", cancelled_by=who)
    log_owner_event(repo, "run_cancelled", feature_id, run_id=run_id, state=state, by=who)
    return f"{feature_id}: run {run_id} cancelled. Give the feature back to the laptop with: sdd-cloud pull {feature_id}"


def hold(repo, feature_id: str, store, who: str) -> str:
    store.put_bytes(hold_key(feature_id), json.dumps({"by": who, "at": utc_now()}).encode())
    log_owner_event(repo, "hold", feature_id, by=who)
    return f"{feature_id}: on hold. No next stage is queued for it automatically until: sdd-cloud release {feature_id}"


def lift_hold(repo, feature_id: str, store, who: str) -> str:
    if not on_hold(store, feature_id):
        return f"{feature_id} was not on hold. Nothing changed."
    _, generation = store.read(hold_key(feature_id))
    store.delete(hold_key(feature_id), generation)
    log_owner_event(repo, "release", feature_id, by=who)
    return f"{feature_id}: released. Next stages may be queued for it again."


def on_hold(store, feature_id: str) -> bool:
    return bool(store.list(hold_key(feature_id)))


def copy_missing_leases(repo, store) -> list[str]:
    """Spec FR-72: copy each bucket lease the laptop lacks into `.sdd/cloud/leases/`, so the driver
    shows the feature as `cloud` and refuses its own commands for it (adapter A3, A5). From phase 6
    the cloud starts features by itself (T118), and nothing else would tell the laptop. A copy
    already here is left as it is. Returns the features copied."""
    copied = []
    for lease in all_leases(store):
        copy = local_lease_copy(repo, lease.data["feature"])
        if copy.exists():
            continue
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text(json.dumps(lease.data, indent=2))
        copied.append(lease.data["feature"])
    return copied


def give_back_to_laptop(repo, feature_id: str) -> None:
    """Remove the worktree's commit guard and the local lease copy, as `pull` does at its end."""
    feature = FeatureState(repo, feature_id, [])
    if feature.worktree.exists():
        remove_commit_guard(feature.worktree)
    local_lease_copy(repo, feature_id).unlink(missing_ok=True)


def lease_or_refuse(store, feature_id: str):
    lease = read_lease(store, feature_id)
    if lease is None:
        raise LeaseCommandRefused(f"{feature_id} has no lease: the laptop already holds it.")
    return lease


def find_execution(runner, lease) -> dict:
    """The lease's execution as Cloud Run lists it (`name` in full, and `state`). The job records its
    job and execution names when it starts; without them, nothing can be checked, so refuse."""
    feature_id, job, execution = lease.data["feature"], lease.data.get("job"), lease.data.get("execution")
    if runner is None or not job or not execution:
        raise LeaseCommandRefused(f"cannot tell whether {feature_id}'s execution is still running: the lease names "
                                  "no Cloud Run job, or there is no Cloud Run here. Check it in the Cloud Run console.")
    for listed in runner.executions(job):
        if listed["name"].rsplit("/", 1)[-1] == execution:
            return listed
    raise LeaseCommandRefused(f"Cloud Run lists no execution {execution} of job {job}, so {feature_id} cannot be "
                              "checked. Look in the Cloud Run console.")
