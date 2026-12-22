"""The coordinator's retry check: send a failed run again, within limits (phase 6, package P4;
spec FR-73, SC-14, Q19; plan section 19.2; tasks T120).

While `retry` is on, the dispatcher starts the coordinator job with SDD_JOB_KIND=requeue for a held
run that ended `failed` at a step, or at a usage limit once it reset (dispatch.py, step 4c, T119).
This module, in that job:

1. does nothing if the run is no longer held in the cloud (pulled, broken or already retried), or
   the owner put the feature on hold (FR-52);
2. counts the failed attempts at the step the run failed at: its own, and those of the runs it
   retried, back along their retry records while they failed at the same step. The job's own
   stage retry in one execution (FR-31) is an attempt too;
3. stops when the step failed again after its one retry (FR-73), or after three failed attempts
   (G04, rule 1): a `retry-limit` event, which `status` and `watch` show with the next command, and
   the lease stays `held` for a person;
4. otherwise rebuilds the repository from the run's outputs, as for a gate draft, and queues a
   `retry` run as the coordinator: new inputs, a record of the run it retries, the lease moved
   `held` -> `queued` on the new run, a queue entry, and a `retried` event.

It never approves, merges or pushes (SC-12).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from sdd_cloud.actions import ActionRefused, choose_action, row_for
from sdd_cloud.agent_context import COORDINATOR
from sdd_cloud.cli import CliRefusal, driver_status, new_run_id, upload_run_inputs
from sdd_cloud.coordinate import read_json, restore_gate
from sdd_cloud.delegated import repository_config
from sdd_cloud.dispatch import RETRIED_RESULTS, enqueue
from sdd_cloud.events import publish
from sdd_cloud.layout import result_key, retry_record_key
from sdd_cloud.lease import Lease, LeaseError, move_lease, read_lease
from sdd_cloud.lease_commands import on_hold
from sdd_cloud.state_archive import FeatureState

# G04, rule 1: after three failed attempts on the same check, stop.
MAX_FAILED_ATTEMPTS = 3
# Spec FR-73: a failed step is sent again at most once.
MAX_RETRIES_OF_A_FAILED_STEP = 1


@dataclass(frozen=True)
class Attempts:
    """The failed attempts at one step, back along the runs that retried it."""
    step: str
    attempts: int      # the job's own stage retry included
    failed_runs: int   # runs that ended `failed` there (not at a usage limit)


def requeue(store, feature_id: str, run_id: str, work: Path, execution: str, driver_for) -> str:
    """Steps 1 to 4 of the module docstring. `driver_for(repo, inputs)` is the driver the job runs
    for a rebuilt repository. Returns a line for the job's log."""
    lease = read_lease(store, feature_id)
    if lease is None or lease.data["run_id"] != run_id or lease.data["state"] != "held":
        return f"{feature_id}: run {run_id} is no longer held in the cloud (pulled, broken or already retried); nothing to do"
    if on_hold(store, feature_id):
        return f"{feature_id}: the owner put it on hold, so no retry starts by itself"
    attempts = attempts_at_step(store, feature_id, run_id)
    if attempts is None:
        return f"{feature_id}: run {run_id} did not end failed or at a usage limit, so there is nothing to retry"
    reason = limit_reason(attempts)
    if reason:
        publish(store, "retry-limit", feature_id, run_id, execution,
                {"step": attempts.step, "attempts": attempts.attempts, "reason": reason})
        return f"{feature_id}: not retried: {reason}. Next: sdd-cloud pull {feature_id}; a person decides (G04)"

    repo, inputs = restore_gate(store, feature_id, run_id, work)
    config = repository_config(repo)
    if config is None:
        return f"{feature_id}: not retried: sdd-cloud.yaml at the run's base commit is missing or does not load"
    try:
        next_run, stage = queue_retry(store, repo, inputs, config, driver_for(repo, inputs), lease, attempts)
    except (ActionRefused, CliRefusal, LeaseError) as error:
        return f"{feature_id}: not retried: {error}"
    publish(store, "retried", feature_id, run_id, execution,
            {"step": attempts.step, "result_text": result_text(store, feature_id, run_id), "next_run": next_run,
             "stage": stage})
    return f"{feature_id}: {attempts.step} sent again; queued run {next_run} ({stage})"


def result_text(store, feature_id: str, run_id: str) -> str:
    """How `status` says the run ended, such as "failed at implement"."""
    result = read_json(store, result_key(feature_id, run_id)) or {}
    manifest = read_json(store, f"{result.get('outputs')}/manifest.json") or {}
    return manifest.get("result_text") or result.get("result", "")


def attempts_at_step(store, feature_id: str, run_id: str) -> Attempts | None:
    """Step 2: the failed attempts at the step `run_id` failed at, or None if it did not fail."""
    step, attempts, failed_runs = None, 0, 0
    current = run_id
    while current:
        result = read_json(store, result_key(feature_id, current))
        if not result or result["result"] not in RETRIED_RESULTS:
            break
        manifest = read_json(store, f"{result['outputs']}/manifest.json") or {}
        if step is None:
            step = manifest.get("detail") or ""
        elif manifest.get("detail") != step:
            break   # it failed at another step, whose attempts are counted on their own
        attempts += 2 if manifest.get("stage_retry_used") else 1
        failed_runs += result["result"] == "failed"
        record = read_json(store, retry_record_key(feature_id, current))
        current = record["previous_run"] if record else None
    return Attempts(step, attempts, failed_runs) if step is not None else None


def limit_reason(attempts: Attempts) -> str | None:
    """Step 3: why the step is not sent again, or None."""
    if attempts.attempts >= MAX_FAILED_ATTEMPTS:
        return f"{attempts.attempts} failed attempts at {attempts.step} (G04 stops at three)"
    if attempts.failed_runs > MAX_RETRIES_OF_A_FAILED_STEP:
        return f"{attempts.step} failed again after its one retry (FR-73)"
    return None


def queue_retry(store, repo: Path, inputs: dict, config, driver: Path, lease: Lease,
                attempts: Attempts) -> tuple[str, str]:
    """Step 4, as delegated mode queues a next stage (delegated.py). The lease moves only if it is
    still as read in step 1, so a feature the owner pulled meanwhile is never taken back. Returns the
    new run and its stage."""
    feature_id, run_id = lease.data["feature"], lease.data["run_id"]
    row = row_for(driver_status(repo, config, driver), feature_id)
    choice = choose_action(row, config)
    if choice.action != "retry":
        raise ActionRefused(f"sdd status shows {feature_id} as {row['status']} {row['detail']} after the rebuild, "
                            "not a failed step")
    feature = FeatureState(repo, feature_id, config.worktree_ignored_keep)
    next_run = new_run_id(feature_id)
    upload_run_inputs(repo, feature, next_run, choice, config, store, COORDINATOR,
                      f"wip({feature_id}): before run {next_run}, which retries {attempts.step}",
                      identity=inputs["git_identity"])
    store.create(retry_record_key(feature_id, next_run),
                 json.dumps({"previous_run": run_id, "step": attempts.step}).encode())
    moved = move_lease(store, lease, "queued", run_id=next_run, started_by=COORDINATOR, previous_run=run_id,
                       execution=None, job=None, attempt=0, **{"class": choice.stage_class})
    enqueue(store, moved.data)
    return next_run, choice.stage
