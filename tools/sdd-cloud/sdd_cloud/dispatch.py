"""The dispatcher: starts queued runs within the slot limits (spec FR-36 to FR-38, US-04; plan
section 12; tasks T037, T038).

It runs inline in `sdd-cloud run` and on a schedule in the `sdd-dispatch` job, so queued work starts
while the laptop is off. One pass:

1. Take the lock (`locks/dispatch.json`), so only one dispatcher acts at a time (FR-37). A lock
   left by a dispatcher that died is taken over once it expires.
2. Count the slots in use: the step jobs' running executions, as Cloud Run lists them, so a run
   started any other way (by hand with gcloud, say) counts too.
3. Check each `running` lease against its execution (FR-38). One that ended with no result becomes
   `failed`, with an event; one that ended after writing its result becomes `held`, for `pull`.
4. For each gate waiting in the cloud (a `held` lease whose stage stopped at a gate) of a feature
   open to coordination, queue one `coordinate` run that drafts its decision (FR-49; phase 4). The
   plan says "for each new gate event": a waiting gate is what such an event leaves, and reading
   it from the lease needs no record of which events were seen. This comes before step 5, so a
   draft can start in the same pass.
4b. With automatic starts on (`auto_start`, phase 6, FR-71) and a total slot free, queue one
   `start` entry, unless one is still waiting. It starts the coordinator job as the starter (T118),
   which chooses the features; the entry names none.
4c. With retries on (`retry`, phase 6, FR-73), queue one `requeue` entry for each held run whose
   result a retry may clear: `failed` at a step, or `usage-limit` once the reset time the CLI
   reported has passed (Q19: B). A request marker, created only once, queues each run once. The
   entry starts the coordinator job, which decides the retry (T120); the dispatcher never moves
   the lease.
4d. Phase 7, T157: for each pr decision waiting for a gate suite (wave approvals), once the suite
   has ended, queue the decision again, once: the coordinator decides on the draft it wrote.
5. A gate suite the coordinator queued (`kind` suite) starts at once: it has its own job and takes
   no slot, as when the laptop starts one. Then start queue entries while a slot fits: the highest priority first, then the earliest queued
   (FR-36). A heavy run needs a heavy slot and a total slot; a light run, a draft, the starter or a
   retry check needs a total slot. An entry whose run is no longer queued, whose gate no longer
   waits, or (for the starter and a retry check) once its setting is off, is removed.
   With a vCPU budget (T080, spec Q29; `sdd_cloud/vcpu.py`), every entry, a suite included, also
   waits until the vCPU in use plus what it needs fits within `vcpu.max`, and while a suite waits
   for room no new heavy stage starts.
6. Release the lock.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

from sdd_cloud.backends.base import AlreadyExists, GenerationMismatch, NotFound, ObjectStore
from sdd_cloud.coordinate import coordination_features, read_json, waiting_gate
from sdd_cloud.events import publish
from sdd_cloud.gate_suite import SUITE_JOB, suite_report
from sdd_cloud.intake import INTAKE_PREFIX
from sdd_cloud.layout import (decide_request_key, gate_suite_queue_key, dispatch_settings_key, draft_request_key, queue_key,
                              requeue_request_key, result_key, suite_wait_key)
from sdd_cloud.lease import LeaseMoved, Lease, move_lease, read_lease
from sdd_cloud.outcome import STATUS_CHECK
from sdd_cloud.repositories import prefix_overrides
from sdd_cloud.vcpu import Room, budget_of, in_use as vcpu_in_use

# The step jobs for each class, as terraform/jobs.tf names them (local.step_jobs).
STEP_JOBS = {"heavy": "sdd-step", "light": "sdd-step-light"}
# The coordinator's job, which drafts gate decisions (terraform/jobs.tf; phase 4).
COORDINATE_JOB = "sdd-coordinate"

LOCK_KEY = "locks/dispatch.json"
# PROPOSAL: far longer than a pass takes (seconds), so only a dispatcher that died leaves it.
LOCK_SECONDS = 600

QUEUE_PREFIX = "queue/"
# A start entry names no feature: the starter chooses them (T118). This stands in its place in reports.
START_ENTRY = "auto-start"

# Phase 6, FR-73: the results a retry may clear. `secret-found`, `stopped` and `merge-conflict` need a
# person, and an infrastructure fault has Cloud Run's own retry, so none of those is queued again.
RETRIED_RESULTS = ("failed", "usage-limit")


@dataclass
class DispatchReport:
    """What one pass did, for the person or the job log."""
    started: list = field(default_factory=list)   # (feature, run ID, execution)
    waiting: list = field(default_factory=list)   # features still queued for want of a slot
    waiting_vcpu: list = field(default_factory=list)   # (feature, why): still queued for want of vCPU (T080)
    suites_waiting: list = field(default_factory=list)   # (feature, suite, vCPU in use, max): T080
    failed: list = field(default_factory=list)    # (feature, reason): leases marked failed
    held: list = field(default_factory=list)      # features whose execution ended after its result
    removed: list = field(default_factory=list)   # queue entries whose run was no longer queued
    drafts_queued: list = field(default_factory=list)   # (feature, gate)
    drafting: list = field(default_factory=list)        # (feature, gate, execution)
    decisions_queued: list = field(default_factory=list)  # (feature, gate, suite): phase 7, T157
    suites_started: list = field(default_factory=list)    # (feature, suite, execution): phase 7, T157
    pushes_started: list = field(default_factory=list)    # (wave, execution): phase 7, T164
    starter_queued: bool = False                         # a start entry was queued this pass
    starting: list = field(default_factory=list)        # executions started as the starter
    requeues_queued: list = field(default_factory=list)  # (feature, result as status says it)
    requeuing: list = field(default_factory=list)       # (feature, execution)
    errors: list = field(default_factory=list)
    locked_out: bool = False

    def text(self) -> str:
        if self.locked_out:
            return "another dispatcher is running, so this one started nothing. The next pass starts what is queued."
        lines = [f"{feature}: started run {run_id} as execution {execution}" for feature, run_id, execution in self.started]
        lines += [f"{feature}: the {gate} gate waits; queued a coordinator draft" for feature, gate in self.drafts_queued]
        lines += [f"{feature}: drafting the {gate} gate as execution {execution}" for feature, gate, execution in self.drafting]
        lines += [f"{feature}: gate suite {suite} has ended; queued the {gate} decision again"
                  for feature, gate, suite in self.decisions_queued]
        lines += [f"{feature}: gate suite {suite} runs as execution {execution}" for feature, suite, execution in self.suites_started]
        lines += [f"{wave}: its push runs as execution {execution}" for wave, execution in self.pushes_started]
        lines += [f"{START_ENTRY}: queued the starter"] if self.starter_queued else []
        lines += [f"{START_ENTRY}: the starter runs as execution {execution}" for execution in self.starting]
        lines += [f"{feature}: its run ended {result}; queued a retry check" for feature, result in self.requeues_queued]
        lines += [f"{feature}: checking the retry as execution {execution}" for feature, execution in self.requeuing]
        lines += [f"{feature}: queued, waiting for a free slot" for feature in self.waiting]
        lines += [f"{feature}: queued, waiting for free vCPU{why}" for feature, why in self.waiting_vcpu]
        lines += [f"{feature}: gate suite {suite} waits for free vCPU ({used} of {most} in use)"
                  for feature, suite, used, most in self.suites_waiting]
        lines += [f"{feature}: lease marked failed ({reason}). Give it back with: sdd-cloud lease break {feature}"
                  for feature, reason in self.failed]
        lines += [f"{feature}: its execution ended after writing its result. Bring it back with: sdd-cloud pull {feature}"
                  for feature in self.held]
        lines += [f"removed {key}: its run is no longer queued" for key in self.removed]
        lines += self.errors
        return "\n".join(lines) or "nothing queued"


def enqueue(store: ObjectStore, lease_data: dict) -> str:
    """Write the queue entry for a lease `run` just created. Returns its key."""
    queued_at = lease_data["updated_at"]
    entry = {"feature": lease_data["feature"], "run_id": lease_data["run_id"], "class": lease_data["class"],
             "priority": lease_data["priority"], "queued_at": queued_at}
    key = queue_key(lease_data["priority"], compact(queued_at), lease_data["run_id"])
    store.put_bytes(key, json.dumps(entry, sort_keys=True).encode())
    return key


def save_dispatch_settings(repo: Path, config, store: ObjectStore) -> None:
    """The dispatch job has no checkout, so it reads the slot limits, the features open to
    coordination, `auto_start` and `retry` from here (spec FR-36, FR-37, FR-49, FR-71, FR-73).
    `intake` writes them, and so does every base sync (nightly.sync_base, behind `run`,
    `sync-base` and `land`; T138)."""
    store.put_bytes(dispatch_settings_key(), json.dumps({"slots": config.slots, "jobs": STEP_JOBS,
                                                         "coordinate": coordination_features(repo, config),
                                                         "auto_start": config.auto_start,
                                                         "retry": config.retry, "vcpu": budget_of(config)}).encode())


def dispatch(store: ObjectStore, runner, slots: dict, now: dt.datetime | None = None,
             jobs: dict = STEP_JOBS, coordinate_features: list | tuple = (),
             auto_start: dict | None = None, retry: dict | None = None, vcpu: dict | None = None) -> DispatchReport:
    """One pass of the dispatcher (steps 1 to 6 of the module docstring). `coordinate_features`
    are the features open to coordination, `auto_start` the automatic-start setting, `retry`
    the retry setting and `vcpu` the vCPU budget (T080), as `run` recorded them."""
    now = now or dt.datetime.now(dt.timezone.utc)
    report = DispatchReport()
    lock = take_lock(store, now)
    if lock is None:
        report.locked_out = True
        return report
    try:
        listed = {job: runner.executions(job) for job in jobs.values()}
        in_use = {stage_class: count_running(listed[job]) for stage_class, job in jobs.items()}
        check_running_leases(store, runner, listed, report, now)
        jobs = dict(jobs)
        starting = bool(auto_start and auto_start.get("enabled"))
        retrying = bool(retry and (retry.get("failed") or retry.get("usage_limit")))
        if (coordinate_features or starting or retrying) and coordinator_listed(runner, in_use, report):
            jobs["coordinate"] = COORDINATE_JOB
            if coordinate_features:
                queue_drafts(store, coordinate_features, report, now)
                queue_decisions(store, coordinate_features, report, now)
            if starting:
                queue_start(store, slots, in_use, report, now)
            if retrying:
                queue_requeues(store, retry, report, now)
        room = room_now(runner, vcpu, in_use, report) if vcpu else None
        start_queued(store, runner, slots, jobs, in_use, report, now, starting, retry, room)
    finally:
        release_lock(store, lock)
    return report


def room_now(runner, budget: dict, in_use: dict, report: DispatchReport) -> Room:
    """T080: the vCPU in use before this pass starts anything: the stages counted for the slots, and the
    coordinator's and the gate suites' running executions, however they were started. A job that cannot be
    listed counts as none running, with an error in the report."""
    running = {"heavy": in_use["heavy"], "light": in_use["light"]}
    for kind, job in (("coordinate", COORDINATE_JOB), ("suite", SUITE_JOB)):
        if kind in in_use:
            running[kind] = in_use[kind]
            continue
        try:
            running[kind] = count_running(runner.executions(job))
        except Exception as error:   # any Cloud Run refusal
            report.errors.append(f"vCPU in use counted without {job}: it could not be listed ({error})")
    return Room(budget, vcpu_in_use(budget, running))


def take_lock(store: ObjectStore, now: dt.datetime, key: str = LOCK_KEY, seconds: int = LOCK_SECONDS,
              holder: str | None = None) -> int | None:
    """The lock's generation, or None if a live holder has it. The dispatcher's lock by default; the
    coordinator pass (ENG-01) takes its own under another key, with the same rules. `holder` names the
    execution: Cloud Run's retry of a task runs under the same execution name, so a retry takes over the
    live lock of its own dead attempt (0.3.1: a pass killed out of memory left its lock, and its retry did
    nothing) and never another execution's."""
    data = json.dumps({"expires_at": (now + dt.timedelta(seconds=seconds)).isoformat(), "holder": holder}).encode()
    try:
        return store.create(key, data)
    except AlreadyExists:
        pass
    try:
        held, generation = store.read(key)
    except NotFound:
        return None   # released while we looked: the next pass takes it
    holding = json.loads(held)
    own = holder is not None and holding.get("holder") == holder
    if dt.datetime.fromisoformat(holding["expires_at"]) > now and not own:
        return None
    try:
        return store.replace(key, data, generation)   # it expired, or it is our own dead attempt's
    except GenerationMismatch:
        return None


def release_lock(store: ObjectStore, generation: int, key: str = LOCK_KEY) -> None:
    try:
        store.delete(key, generation)
    except (GenerationMismatch, NotFound):
        pass   # taken over after it expired; the new holder releases it


def count_running(executions: list) -> int:
    return sum(1 for execution in executions if execution["state"] == "running")


def check_running_leases(store: ObjectStore, runner, listed: dict, report: DispatchReport, now: dt.datetime) -> None:
    """Step 3, spec FR-38."""
    for lease in running_leases(store):
        job, execution = lease.data.get("job"), lease.data.get("execution")
        if not job or not execution:
            continue   # nothing to check it against
        if job not in listed:
            listed[job] = runner.executions(job)
        state = next((item["state"] for item in listed[job] if short_name(item["name"]) == execution), None)
        if state in (None, "running"):
            continue   # still running, or no longer listed, so nothing can be said
        feature, run_id = lease.data["feature"], lease.data["run_id"]
        try:
            if store.list(result_key(feature, run_id)):
                move_lease(store, lease, "held", now=iso(now))
                report.held.append(feature)
                continue
            reason = f"execution {execution} ended {state} with no result"
            move_lease(store, lease, "failed", now=iso(now), failed_reason=reason)
        except LeaseMoved:
            continue   # its job moved it as we looked
        publish(store, "lease-failed", feature, run_id, execution, {"reason": reason}, now=now)
        report.failed.append((feature, reason))


def running_leases(store: ObjectStore) -> list[Lease]:
    return leases_in(store, "running")


def leases_in(store: ObjectStore, state: str) -> list[Lease]:
    leases = []
    for key in store.list("features/"):
        if key.endswith("/lease.json"):
            lease = read_lease(store, key.split("/")[1])
            if lease and lease.data["state"] == state:
                leases.append(lease)
    return leases


def coordinator_listed(runner, in_use: dict, report: DispatchReport) -> bool:
    """Count the coordinator's running executions. Before the owner applies phase 4 there is no
    sdd-coordinate job; then no draft is queued or started, and step runs start as before."""
    try:
        in_use["coordinate"] = count_running(runner.executions(COORDINATE_JOB))
        return True
    except Exception as error:   # any Cloud Run refusal: drafts wait, nothing else does
        report.errors.append(f"no coordinator drafts this pass: {COORDINATE_JOB} could not be listed ({error})")
        return False


def queue_drafts(store: ObjectStore, features: list | tuple, report: DispatchReport, now: dt.datetime) -> None:
    """Step 4, spec FR-49: one draft per gate waiting in the cloud. The request marker is created
    only once, so a gate is drafted once however many passes see it."""
    for lease in leases_in(store, "held"):
        feature, run_id = lease.data["feature"], lease.data["run_id"]
        gate = waiting_gate(store, lease.data) if feature in features else None
        if gate is None:
            continue
        try:
            store.create(draft_request_key(feature, run_id, gate), json.dumps({"queued_at": iso(now)}).encode())
        except AlreadyExists:
            continue
        entry = {"kind": "coordinate", "feature": feature, "run_id": run_id, "gate": gate, "class": "coordinate",
                 "priority": lease.data["priority"], "queued_at": iso(now)}
        store.put_bytes(queue_key(lease.data["priority"], compact(iso(now)), f"{run_id}-draft-{gate}"),
                        json.dumps(entry, sort_keys=True).encode())
        report.drafts_queued.append((feature, gate))


def queue_decisions(store: ObjectStore, features: list | tuple, report: DispatchReport, now: dt.datetime) -> None:
    """Step 4d, phase 7, T157: a pr decision that waited for a gate suite is queued again once the suite has ended
    (passed or not: the coordinator reads the verdict). The request marker is created only once."""
    for lease in leases_in(store, "held"):
        feature, run_id = lease.data["feature"], lease.data["run_id"]
        gate = waiting_gate(store, lease.data) if feature in features else None
        wait = read_json(store, suite_wait_key(feature, run_id, gate)) if gate else None
        if wait is None or suite_report(store, wait["suite"], now)["verdict"] == "running":
            continue
        try:
            store.create(decide_request_key(feature, run_id, gate), json.dumps({"queued_at": iso(now)}).encode())
        except AlreadyExists:
            continue
        entry = {"kind": "coordinate", "decide": True, "feature": feature, "run_id": run_id, "gate": gate,
                 "class": "coordinate", "priority": lease.data["priority"], "queued_at": iso(now)}
        store.put_bytes(queue_key(lease.data["priority"], compact(iso(now)), f"{run_id}-decide-{gate}"),
                        json.dumps(entry, sort_keys=True).encode())
        report.decisions_queued.append((feature, gate, wait["suite"]))


def enqueue_suite(store: ObjectStore, feature_id: str, run_id: str, suite_id: str, priority: int, now: str) -> str:
    """Phase 7, T157: queue a gate suite the coordinator uploaded, for the dispatcher to start (the coordinator's
    identity may start no job). Returns the entry's key."""
    entry = {"kind": "suite", "feature": feature_id, "run_id": run_id, "suite": suite_id, "class": "suite",
             "priority": priority, "queued_at": now}
    key = queue_key(priority, compact(now), f"{run_id}-suite")
    store.put_bytes(gate_suite_queue_key(suite_id), json.dumps({"queued_at": now}).encode())   # T080
    store.put_bytes(key, json.dumps(entry, sort_keys=True).encode())
    return key


def queue_start(store: ObjectStore, slots: dict, in_use: dict, report: DispatchReport, now: dt.datetime) -> None:
    """Step 4b, phase 6, FR-71: one start entry while a total slot is free and none is waiting, so
    automatic starts never queue beyond the free slots (SC-14)."""
    if sum(in_use.values()) >= slots["total"]:
        return
    if any(entry.get("kind") == "start" for _, _, entry in queue_entries(store)):
        return
    run_id = f"start-{compact(iso(now))}"
    entry = {"kind": "start", "feature": START_ENTRY, "run_id": run_id, "class": "coordinate", "priority": 0,
             "queued_at": iso(now)}
    store.put_bytes(queue_key(0, compact(iso(now)), run_id), json.dumps(entry, sort_keys=True).encode())
    report.starter_queued = True


def queue_requeues(store: ObjectStore, retry: dict, report: DispatchReport, now: dt.datetime) -> None:
    """Step 4c, phase 6, FR-73: one retry check per held run that `retry` sends again. The request
    marker is created only once, so a run is queued once however many passes see it."""
    for lease in leases_in(store, "held"):
        feature, run_id = lease.data["feature"], lease.data["run_id"]
        result = retry_due(store, lease.data, retry, now)
        if result is None:
            continue
        try:
            store.create(requeue_request_key(feature, run_id), json.dumps({"queued_at": iso(now)}).encode())
        except AlreadyExists:
            continue
        entry = {"kind": "requeue", "feature": feature, "run_id": run_id, "class": "coordinate",
                 "priority": lease.data["priority"], "queued_at": iso(now)}
        store.put_bytes(queue_key(lease.data["priority"], compact(iso(now)), f"{run_id}-requeue"),
                        json.dumps(entry, sort_keys=True).encode())
        report.requeues_queued.append((feature, result))


def retry_due(store: ObjectStore, lease_data: dict, retry: dict | None, now: dt.datetime) -> str | None:
    """The held run's result, as `status` says it, if `retry` sends it again now; else None.
    - A failed step only when `retry.failed` is 1, and never when only the status check after the
      stage failed: the stage may have finished (T036 finding, as for the job's own stage retry).
    - A usage limit only when `retry.usage_limit` is on and the reset time the job recorded from the
      CLI has passed (Q19: B). With none recorded, a person decides (spec Q19's ASSUMPTION).
    - Never an intake (T125): its retry is the owner's, who sends the intent again."""
    if not retry or lease_data["state"] != "held" or lease_data["feature"].startswith(INTAKE_PREFIX):
        return None
    result = read_json(store, result_key(lease_data["feature"], lease_data["run_id"]))
    if not result or result["result"] not in RETRIED_RESULTS:
        return None   # no result means the run was cancelled: a person chose to stop it
    manifest = read_json(store, f"{result['outputs']}/manifest.json") or {}
    said = manifest.get("result_text") or result["result"]
    if result["result"] == "failed":
        step = manifest.get("detail") or said.removeprefix("failed at ")
        return said if retry.get("failed") and not step.startswith(STATUS_CHECK) else None
    resets_at = reset_time(manifest.get("resets_at"))
    return said if retry.get("usage_limit") and resets_at is not None and resets_at <= now else None


def reset_time(text) -> dt.datetime | None:
    """A usage limit's reset time as the job recorded it: an ISO 8601 time with its time zone. Anything
    else ("9pm" as the CLI prints it, or a time with no zone) cannot be compared, so it reads as none."""
    try:
        when = dt.datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return when if when.tzinfo is not None else None


def start_queued(store: ObjectStore, runner, slots: dict, jobs: dict, in_use: dict, report: DispatchReport,
                 now: dt.datetime, starting: bool = False, retry: dict | None = None, room: Room | None = None) -> None:
    """Step 5, spec FR-36. A draft (`kind` coordinate) and a retry check (`kind` requeue) leave the
    lease as it is (FR-49, FR-73); the starter (`kind` start) has none. `starting` says whether
    automatic starts are on, and `retry` is the retry setting. With a vCPU budget (`room`, T080), an
    entry starts only if it fits, and while a gate suite waits for room no new heavy stage starts."""
    entries = queue_entries(store)
    if room:   # wherever the suite is in the queue: a stage of a higher priority comes before it
        room.suite_waiting = not room.fits("suite") and any(entry.get("kind") == "suite" for _, _, entry in entries)
    for key, generation, entry in entries:
        feature, run_id, stage_class, kind = entry["feature"], entry["run_id"], entry["class"], entry.get("kind")
        lease = None if kind == "start" else read_lease(store, feature)
        if not still_wanted(store, entry, lease, starting, retry, now):
            remove_entry(store, key, generation)
            report.removed.append(key)
            continue
        if kind == "suite":   # phase 7, T157: its own job, no slot, as when the laptop starts one
            if room and not room.fits("suite"):
                room.suite_waiting = True
                report.suites_waiting.append((feature, entry["suite"], room.used, room.budget["max"]))
                continue
            if room:
                room.take("suite")
            start_suite_entry(store, runner, key, generation, entry, report, now)
            continue
        if kind == "push":   # phase 7, T164: the coordinator's push, no slot: it takes seconds
            if room and not room.fits("coordinate"):
                report.waiting_vcpu.append((feature, f" ({room.used} of {room.budget['max']} in use)"))
                continue
            if room:
                room.take("coordinate")
            start_push_entry(store, runner, key, generation, entry, report)
            continue
        if not slot_fits(stage_class, in_use, slots):
            report.waiting.append(feature)
            continue
        if room and stage_class == "heavy" and room.suite_waiting:
            report.waiting_vcpu.append((feature, ": a gate suite waits first"))
            continue
        if room and not room.fits(stage_class):
            report.waiting_vcpu.append((feature, f" ({room.used} of {room.budget['max']} in use)"))
            continue
        job = jobs[stage_class]
        try:
            execution = short_name(runner.run(job, execution_overrides(store, entry)))
        except Exception as error:   # any Cloud Run refusal: keep the entry for the next pass
            report.errors.append(f"{feature}: Cloud Run did not start {job}: {error}")
            return
        in_use[stage_class] += 1
        if room:
            room.take(stage_class)
        remove_entry(store, key, generation)
        if kind == "start":
            report.starting.append(execution)
            continue
        if kind == "coordinate":
            report.drafting.append((feature, entry["gate"], execution))
            continue
        if kind == "requeue":
            report.requeuing.append((feature, execution))
            continue
        try:
            move_lease(store, lease, "running", now=iso(now), execution=execution, job=job, attempt=1)
        except LeaseMoved:
            pass   # the job started first and moved the lease itself
        report.started.append((feature, run_id, execution))


def start_suite_entry(store: ObjectStore, runner, key: str, generation: int, entry: dict, report: DispatchReport,
                      now: dt.datetime) -> None:
    """Start the gate suite job for a suite entry; on a Cloud Run refusal keep the entry for the next pass. The
    suite's tasks have their time from now, not from when it was queued (T080)."""
    try:
        execution = short_name(runner.run(SUITE_JOB, {"SDD_GATE_SUITE": entry["suite"], **prefix_overrides(store)}))
    except Exception as error:   # any Cloud Run refusal
        report.errors.append(f"{entry['feature']}: Cloud Run did not start {SUITE_JOB}: {error}")
        return
    queued = read_json(store, gate_suite_queue_key(entry["suite"])) or {"queued_at": entry["queued_at"]}
    store.put_bytes(gate_suite_queue_key(entry["suite"]), json.dumps({**queued, "started_at": iso(now)}).encode())
    remove_entry(store, key, generation)
    report.suites_started.append((entry["feature"], entry["suite"], execution))


def start_push_entry(store: ObjectStore, runner, key: str, generation: int, entry: dict, report: DispatchReport) -> None:
    """Start the coordinator's push kind for a wave (T164); on a Cloud Run refusal keep the entry for the next pass."""
    try:
        execution = short_name(runner.run(COORDINATE_JOB, {"SDD_JOB_KIND": "push", "SDD_WAVE": entry["wave"],
                                                           "SDD_FEATURE": entry["feature"], "SDD_RUN_ID": entry["run_id"],
                                                           **prefix_overrides(store)}))
    except Exception as error:   # any Cloud Run refusal
        report.errors.append(f"{entry['feature']}: Cloud Run did not start the push of {entry['wave']}: {error}")
        return
    remove_entry(store, key, generation)
    report.pushes_started.append((entry["wave"], execution))


def execution_overrides(store: ObjectStore, entry: dict) -> dict:
    """The environment a queue entry's job reads: its run, its feature and its kind, and the
    repository's prefix (phase 6, SC-11), so the job opens the store the entry was queued in."""
    if entry.get("kind") == "start":   # the starter chooses its features (T118)
        overrides = {"SDD_RUN_ID": entry["run_id"], "SDD_JOB_KIND": "start"}
    elif entry.get("kind") == "coordinate":
        overrides = {"SDD_RUN_ID": entry["run_id"], "SDD_FEATURE": entry["feature"], "SDD_JOB_KIND": "coordinate",
                     "SDD_GATE": entry["gate"]}
        if entry.get("decide"):   # phase 7, T157: decide on the draft already written
            overrides["SDD_DECIDE"] = "1"
    else:   # a stage, or a retry check (phase 6, FR-73)
        overrides = {"SDD_RUN_ID": entry["run_id"], "SDD_FEATURE": entry["feature"],
                     "SDD_JOB_KIND": "requeue" if entry.get("kind") == "requeue" else "step"}
    return {**overrides, **prefix_overrides(store)}


def still_wanted(store: ObjectStore, entry: dict, lease: Lease | None, starting: bool = False,
                 retry: dict | None = None, now: dt.datetime | None = None) -> bool:
    """A run is wanted while its lease is still queued; a draft while its gate still waits; the
    starter while automatic starts are on; a retry check while `retry` still sends its run again."""
    if entry.get("kind") == "start":
        return starting
    if entry.get("kind") in ("suite", "push"):   # once queued, a suite runs (its report is evidence whatever the
        return True                              # gate does), and a push copies what the bucket already holds
    if lease is None or lease.data["run_id"] != entry["run_id"]:
        return False
    if entry.get("kind") == "coordinate":
        return waiting_gate(store, lease.data) == entry["gate"]
    if entry.get("kind") == "requeue":
        return retry_due(store, lease.data, retry, now) is not None
    return lease.data["state"] == "queued"


def queue_entries(store: ObjectStore) -> list[tuple[str, int, dict]]:
    """(key, generation, entry) for each entry: the highest priority first, then the earliest queued."""
    entries = []
    for key in store.list(QUEUE_PREFIX):
        try:
            data, generation = store.read(key)
        except NotFound:
            continue
        entries.append((key, generation, json.loads(data)))
    return sorted(entries, key=lambda item: (-item[2]["priority"], item[2]["queued_at"], item[2]["run_id"]))


def slot_fits(stage_class: str, in_use: dict, slots: dict) -> bool:
    if stage_class not in in_use:   # a draft while sdd-coordinate cannot be listed
        return False
    if sum(in_use.values()) >= slots["total"]:
        return False
    return stage_class != "heavy" or in_use["heavy"] < slots["heavy"]


def remove_entry(store: ObjectStore, key: str, generation: int) -> None:
    try:
        store.delete(key, generation)
    except (GenerationMismatch, NotFound):
        pass   # another dispatcher removed it


def short_name(execution: str) -> str:
    """Cloud Run's full execution name ends with the short name the job sees (CLOUD_RUN_EXECUTION)."""
    return execution.rsplit("/", 1)[-1]


def compact(timestamp: str) -> str:
    """2026-12-10T10:42:00+00:00 -> 20261210T104200, for object keys."""
    return timestamp[:19].replace("-", "").replace(":", "")


def iso(now: dt.datetime) -> str:
    return now.isoformat(timespec="seconds")
