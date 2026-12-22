"""The starter: the coordinator job's `start` kind (phase 6, package P3; spec FR-71, FR-72, SC-14;
tasks T118).

While `auto_start` is on, the dispatcher queues a start run on each pass with a free slot (T117).
One pass of the starter:
1. takes the starter lock, so two starters never share out the same free places (SC-14);
2. rebuilds the base with the laptop's driver state and works out `sdd status` from the bucket
   alone (cloud_status.py), refusing a stale snapshot (ADR-SDDC-17);
3. starts the constitution run (C-0) if it has never run and G0 is approved;
4. otherwise starts each replanning run that `land` left ready, a feature's (R-F-NNN; FR-69,
   T123) or a wave's (R-W<n>; T141, driver change DR2), then the
   ready features of `auto_start.waves` that DLG-001 names, by feature or by wave (Q18), while
   places are free: no more features in the cloud than `max_running`, and no more queued or
   running than the slots (Q21: no other cap). A replanning run follows the owner's own `land`,
   so DLG-001 is not asked (ASSUMPTION; plan section 19.1). With wave approvals on (phase 7,
   T156), a wave's features start instead from the wave's own base, once the owner's start
   approval has put it in the bucket, and only while the guard allows (start_wave_features). There
   the replanning runs come from the wave's own state: each feature's, then the wave's once every
   feature is closed or held, with the end pack (T162);
5. writes what it started, and why it started nothing else, for `sdd-cloud status` (FR-72).

Each start does what `sdd-cloud run` does on the laptop: the run's inputs from the rebuilt
repository, a create-only lease, then the queue entry. The inputs come before the lease, as in
`run`, so a failed upload never leaves a lease with nothing to run. The lease, being create-only,
still refuses a feature the laptop sent meanwhile.

The settings are sdd-cloud.yaml as committed at the base, which is what the owner merged. The copy
`run` recorded only tells the dispatcher to queue a start. If the base says off, nothing starts.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from sdd_cloud.actions import (CONSTITUTION_ID, REPLAN_PREFIX, ActionRefused, choose_action, constitution_choice,
                               replan_choice)
from sdd_cloud.agent_context import COORDINATOR, delegation_text, load_sdd_governed, named_by_dlg001
from sdd_cloud.backends.base import AlreadyExists, GenerationMismatch, NotFound
from sdd_cloud.cli import new_run_id, upload_run_inputs
from sdd_cloud.cloud_status import SnapshotStale, rebuild_base, status_rows
from sdd_cloud.delegated import owner_today, repository_config, wave_refusal
from sdd_cloud.dispatch import enqueue
from sdd_cloud.gitops import run_git
from sdd_cloud.layout import STARTER_LOCK_KEY, STARTER_REPORT_KEY
from sdd_cloud.lease import LeaseExists, create_lease, read_lease
from sdd_cloud.lease_commands import on_hold
from sdd_cloud.monitoring import all_leases
from sdd_cloud.state_archive import FeatureState
from sdd_cloud.waves import config_for_wave, read_wave, rebuild_wave_base, record_wave_replan, write_end_pack

# Who started the run, in its lease and inputs: the owner's `auto_start` setting, not a person.
STARTED_BY = "auto-start"
# Lease states that hold a slot, or will once the dispatcher starts them (lease.py). A held run
# waits for a decision and uses no slot, but it is still in the cloud, so it counts against the cap.
SLOT_STATES = ("queued", "running")
# A lock older than the coordinator job's timeout (coordinate_timeout, 3600s by default) belongs to
# an attempt Cloud Run has stopped, so the next starter takes it over.
LOCK_STALE_AFTER = dt.timedelta(hours=1)


class StarterBusy(Exception):
    """Another starter holds the lock. The message says which."""


@dataclass
class StartReport:
    """One line for each run started, and one for each ready feature not started, with the reason."""
    started: list[str] = field(default_factory=list)
    not_started: list[str] = field(default_factory=list)

    def text(self) -> str:
        return "\n".join(self.started + self.not_started) or "nothing is ready to start."


@dataclass
class Places:
    """SC-14's two limits, counted from the leases and kept up to date as this pass starts runs."""
    held: int    # features the cloud holds, whoever sent them
    busy: int    # of those, queued or running
    cap: int     # auto_start.max_running
    total: int   # slots.total

    def why_full(self) -> str | None:
        """Why no more runs may start, or None while a place is free."""
        if self.held >= self.cap:
            return f"the cloud already holds {self.held} features, and auto_start.max_running is {self.cap}."
        if self.busy >= self.total:
            return f"all {self.total} slots are taken or promised."
        return None

    def take(self) -> None:
        self.held += 1
        self.busy += 1


def start_pass(store, work: Path, execution: str, config=None, driver: Path | None = None,
               now: dt.datetime | None = None) -> StartReport:
    """One pass of the starter in the empty folder `work`. `config` is sdd-cloud.yaml at the base:
    the job leaves it None, to read it from the rebuilt base; a test passes its own."""
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        lock = take_lock(store, execution, now)
    except StarterBusy as busy:
        return StartReport(not_started=[f"nothing started: {busy}"])   # the starter running reports
    try:
        report = start_with_lock(store, Path(work), config, driver)
        save_report(store, report, execution, now)
    finally:
        give_back_lock(store, lock)
    return report


def start_with_lock(store, work: Path, config, driver: Path | None) -> StartReport:
    try:
        repo = rebuild_base(store, work)
    except SnapshotStale as stale:
        return StartReport(not_started=[f"nothing started: {stale}"])
    config = config or repository_config(repo)
    if config is None:
        return StartReport(not_started=["nothing started: the base has no sdd-cloud.yaml that loads."])
    if not (config.auto_start or {}).get("enabled"):
        return StartReport(not_started=["nothing started: auto_start is off in sdd-cloud.yaml at the base."])
    driver = Path(driver) if driver else repo / config.driver
    rows = status_rows(store, repo, config, work, driver)
    places = free_places(store, config)
    # The driver shows C-0 once it has state for it; with none, the constitution has never run.
    if not any(row["id"] == CONSTITUTION_ID for row in rows):
        return start_constitution(store, repo, config, driver, places)
    replanned = start_replanning(store, repo, config, rows, places)   # before features (plan section 19.1)
    if config.coordination.get("wave_approvals"):
        features = start_wave_features(store, repo, config, driver, rows, places, work)
    else:
        features = start_features(store, repo, config, driver, rows, places)
    return StartReport(replanned.started + features.started, replanned.not_started + features.not_started)


def free_places(store, config) -> Places:
    leases = [lease.data for lease in all_leases(store)]
    return Places(held=len(leases), busy=sum(1 for lease in leases if lease["state"] in SLOT_STATES),
                  cap=config.auto_start["max_running"], total=config.slots["total"])


def start_constitution(store, repo: Path, config, driver: Path, places: Places) -> StartReport:
    """FR-71: the constitution run, once G0 is approved, as the driver's own `sdd constitution`
    checks in a governed repository. It is not a feature, so DLG-001 does not name it, and its
    gate stays the owner's (agent_context.NOT_DELEGATED_GATES)."""
    governed = load_sdd_governed(driver)
    problem = governed.baseline_problem(repo, sys.executable) if governed.enabled(repo) else ""
    reason = f"G0 is not approved yet ({problem.splitlines()[0]})." if problem else places.why_full()
    if reason:
        return StartReport(not_started=[f"{CONSTITUTION_ID}: not started: {reason}"])
    started, line = start_one(store, repo, config, CONSTITUTION_ID, constitution_choice(config))
    return StartReport(started=[line]) if started else StartReport(not_started=[line])


def start_replanning(store, repo: Path, config, rows: list[dict], places: Places) -> StartReport:
    """FR-69: each replanning run that `land` left ready, started or listed with the reason: a
    feature's (R-F-NNN, driver change DR1) or a wave's (R-W<n>, DR2, T141). The owner holds it by
    holding either the feature or wave it follows, or its R- run."""
    report = StartReport()
    followed = {row["id"] for row in rows} | {row["wave"] for row in rows}
    for row in rows:
        replan_id = row["id"]
        feature_id = replan_id.removeprefix(REPLAN_PREFIX)
        if row["status"] != "ready" or replan_id == feature_id or feature_id not in followed:
            continue   # not a replanning run that follows a feature or wave of this repository
        held = next((name for name in (feature_id, replan_id) if on_hold(store, name)), None)
        reason = f"{held} is on hold (allow it with: sdd-cloud release {held})." if held else None
        try_start(store, repo, config, replan_id, lambda: replan_choice(config), reason, places, report)
    return report


def start_features(store, repo: Path, config, driver: Path, rows: list[dict], places: Places) -> StartReport:
    """FR-71, FR-72: every ready feature in `sdd status` order, each started or listed with the reason."""
    report = StartReport()
    record, names_nothing = delegation(repo, driver)
    for row in rows:
        if row["status"] != "ready" or row["id"].startswith(REPLAN_PREFIX):   # replanning went first
            continue
        reason = refusal(store, row, config, record, names_nothing)
        try_start(store, repo, config, row["id"], lambda: choose_action(row, config), reason, places, report)
    return report


def start_wave_features(store, repo: Path, config, driver: Path, rows: list[dict], places: Places,
                        work: Path) -> StartReport:
    """Phase 7, FR-83, FR-84: with wave approvals on, a wave's features start from the wave's own
    base. The owner's start approval puts that base in the bucket, so it, not `auto_start.waves`,
    says which waves run (ASSUMPTION, T156). A wave's readiness comes from its own driver state,
    as its features are built and merged there. A wave with no base, or one the guard refuses
    (delegated.wave_refusal), starts nothing, and the report says why."""
    report = StartReport()
    record, names_nothing = delegation(repo, driver)
    waiting = [row for row in rows if row["status"] == "ready" and not row["id"].startswith(REPLAN_PREFIX)]
    for wave in sorted({row["wave"] for row in waiting}):
        reason = wave_start_refusal(store, config, record, names_nothing, wave)
        if reason:
            report.not_started += [f"{row['id']}: not started: {reason}" for row in waiting if row["wave"] == wave]
            continue
        wave_work = Path(work) / "waves" / wave
        wave_repo = rebuild_wave_base(store, wave_work, wave)
        wave_config = config_for_wave(config, wave)
        wave_rows = status_rows(store, wave_repo, wave_config, wave_work, driver)
        # T162: each feature's replanning that a wave merge left ready, first, as on the base (plan 19.1)
        replanned = start_replanning(store, wave_repo, wave_config,
                                     [row for row in wave_rows if row["id"] != f"{REPLAN_PREFIX}{wave}"], places)
        report.started += replanned.started
        report.not_started += replanned.not_started
        for row in wave_rows:
            if row["wave"] != wave or row["status"] != "ready" or row["id"].startswith(REPLAN_PREFIX):
                continue
            held = f"it is on hold (allow it with: sdd-cloud release {row['id']})." if on_hold(store, row["id"]) else None
            try_start(store, wave_repo, wave_config, row["id"], lambda: choose_action(row, wave_config), held, places,
                      report)
        finish_wave(store, repo, wave_repo, wave_config, wave, wave_rows, places, report)
    return report


def finish_wave(store, base_repo: Path, wave_repo: Path, config, wave: str, rows: list[dict], places: Places,
                report: StartReport) -> None:
    """Phase 7, T162 (FR-90, FR-92): start R-<wave> once every feature of the wave is closed or held, and
    write the end pack when it starts. The driver records R-<wave> only once every feature is closed
    (DR2). A held feature is not closed but must not stop the wave, so with one held, the run's copy of
    the wave's state gets the same record the driver would write (waves.record_wave_replan)."""
    replan_id = f"{REPLAN_PREFIX}{wave}"
    members = [row for row in rows if row["wave"] == wave and not row["id"].startswith(REPLAN_PREFIX)]
    replan = next((row for row in rows if row["id"] == replan_id), None)
    if replan is not None and replan["status"] != "ready":
        return   # it has started: its own gate follows
    open_ones = [row for row in members if row["status"] != "closed" and not on_hold(store, row["id"])]
    if open_ones:
        waits_for = ", ".join(f"{row['id']} ({row['status']})" for row in open_ones)
        report.not_started.append(f"{replan_id}: not started: it waits for {waits_for}.")
        return
    if replan is None:
        record_wave_replan(wave_repo, wave)
    held = f"{wave} is on hold (allow it with: sdd-cloud release {wave})." if on_hold(store, wave) else None
    before = len(report.started)
    try_start(store, wave_repo, config, replan_id, lambda: replan_choice(config), held, places, report)
    if len(report.started) > before:
        write_end_pack(store, base_repo, wave_repo, wave, members, read_lease(store, replan_id).data["run_id"])


def wave_start_refusal(store, config, record: dict, names_nothing: str | None, wave: str) -> str | None:
    """Why no feature of `wave` starts now, or None: no start approval yet, then the guard."""
    if read_wave(store, wave) is None:
        return f"its wave {wave} has no start approval yet (the owner runs: sdd-cloud wave approve-start {wave})."
    if names_nothing:
        return names_nothing
    reason = wave_refusal(config, record, wave, owner_today())
    return f"{reason}." if reason else None


def try_start(store, repo: Path, config, run_for: str, choose, reason: str | None, places: Places,
              report: StartReport) -> None:
    """Start `run_for` if there is no `reason` not to and a place is free, or add why not to the report.
    `choose()` gives the run's action; it may refuse (ActionRefused), which the report says too."""
    reason = reason or places.why_full()
    if reason:
        report.not_started.append(f"{run_for}: not started: {reason}")
        return
    try:
        started, line = start_one(store, repo, config, run_for, choose())
    except ActionRefused as refused:
        started, line = False, f"{run_for}: not started: {refused}"
    if started:
        places.take()
    (report.started if started else report.not_started).append(line)


def refusal(store, row: dict, config, record: dict, names_nothing: str | None) -> str | None:
    """Why this ready feature is not started automatically, or None if it may be."""
    feature_id, wave = row["id"], row["wave"]
    if wave not in config.auto_start["waves"]:
        return f"its wave {wave} is not in auto_start.waves."
    if names_nothing:
        return names_nothing
    if not named_by_dlg001(record, feature_id, wave):
        return f"DLG-001 does not name {feature_id} or its wave {wave}."
    if on_hold(store, feature_id):   # spec FR-52
        return f"it is on hold (allow it with: sdd-cloud release {feature_id})."
    return None


def delegation(repo: Path, driver: Path) -> tuple[dict, str | None]:
    """DLG-001 as the driver reads it (at the base), and why it names no feature at all, if so.
    An expired DLG-001, or one that does not name the coordinator, names nothing (FR-72)."""
    governed = load_sdd_governed(driver)
    text = delegation_text(repo, governed)
    if text is None:
        return {}, f"there is no DLG-001 ({governed.DELEGATION}), so it names no feature."
    if not governed.delegated_agent(COORDINATOR, Path(repo)):
        return {}, f"DLG-001 does not name {COORDINATOR}, or it has expired."
    return yaml.safe_load(text) or {}, None


def start_one(store, repo: Path, config, feature_id: str, choice) -> tuple[bool, str]:
    """What `sdd-cloud run` does for one feature, from the rebuilt repository: its inputs, a
    create-only lease, then its queue entry. Returns whether it started, and the report line."""
    run_id = new_run_id(feature_id)
    upload_run_inputs(repo, FeatureState(repo, feature_id, config.worktree_ignored_keep), run_id, choice, config,
                      store, STARTED_BY, f"wip({feature_id}): before cloud run {run_id}",
                      identity=base_author(repo, config))
    try:
        lease = create_lease(store, feature_id, run_id, choice.stage_class, priority=0, started_by=STARTED_BY)
    except LeaseExists as held:   # the laptop sent it after the snapshot was taken: its run stands
        return False, f"{feature_id}: not started: {held}"
    enqueue(store, lease.data)
    return True, f"{feature_id}: started as run {run_id} ({choice.stage})"


def base_author(repo: Path, config) -> list[str]:
    """The name and email the job's commits carry. On the laptop `run` uses the laptop's git
    identity, which the cloud has not got; the base commit's author is the nearest (ASSUMPTION:
    the same person, since the owner merges and syncs the base)."""
    return run_git(repo, "log", "-1", "--format=%an%n%ae", config.base_branch).splitlines()


def take_lock(store, execution: str, now: dt.datetime) -> int:
    """The starter lock's generation, once this execution holds it. Raises StarterBusy while
    another execution's lock is younger than LOCK_STALE_AFTER. Cloud Run's retry of this
    execution takes over its own first attempt's lock."""
    body = json.dumps({"execution": execution, "at": now.isoformat(timespec="seconds")}).encode()
    try:
        return store.create(STARTER_LOCK_KEY, body)
    except AlreadyExists:
        pass
    try:
        data, generation = store.read(STARTER_LOCK_KEY)
        lock = json.loads(data)
        if lock["execution"] != execution and now - dt.datetime.fromisoformat(lock["at"]) < LOCK_STALE_AFTER:
            raise StarterBusy(f"another starter is running (execution {lock['execution']}, since {lock['at']}).")
        return store.replace(STARTER_LOCK_KEY, body, generation)
    except (NotFound, GenerationMismatch):   # it changed hands while this starter looked
        raise StarterBusy("another starter took the lock at the same moment.") from None


def give_back_lock(store, generation: int) -> None:
    try:
        store.delete(STARTER_LOCK_KEY, generation)
    except (NotFound, GenerationMismatch):
        pass   # a later starter took it over as stale, so it is that starter's now


def save_report(store, report: StartReport, execution: str, now: dt.datetime) -> None:
    """FR-72: the newest pass, which `sdd-cloud status` shows."""
    store.put_bytes(STARTER_REPORT_KEY, json.dumps({
        "at": now.isoformat(timespec="seconds"), "execution": execution,
        "started": report.started, "not_started": report.not_started}).encode())
