"""The coordinator pass: the gate watch in code, on a schedule (engine feature ENG-01; ADR-ENGINE-02; spec
ENG1-FR-01, ENG1-FR-02, ENG1-FR-06, ENG1-FR-09, ENG1-NFR-03; plan section 2.2; tasks ENG1-T007 to ENG1-T010).

The `sdd-pass` job runs this every `pass_interval` (Terraform). One pass, under its own lock:
1. reads the bucket: the leases and what `status` reads with them, the events, the queue, the newest base
   and the laptop's snapshot of the driver state (ADR-SDDC-17);
2. takes the repository settings from the base (`coordination.overdue_minutes`, `gate_suite`, wave approvals);
   with no base, or one it cannot restore, the defaults and a warning;
3. works out what waits for a person (pass_report.pending_rows), from the cloud's rows and, when the snapshot
   goes with the base, the driver's own status in the rebuilt base (cloud_status), which names features the
   laptop holds;
4. publishes one `gate-overdue` event per gate waiting longer than the threshold (ENG1-FR-05);
5. outside wave approvals, queues one gate suite for a feature held at its pr gate whose head has none
   (ENG1-FR-06), restoring the gate as the coordinator does and uploading the suite as the laptop would;
6. writes `reports/pending.json` and `.md`, replacing the last, and releases the lock.

It decides nothing: no lease moves to a decided state, no decision is recorded, nothing is pushed, no secret
is read (ENG1-SC-03). A pass that cannot read something writes what it could with a warning and exits 0; it
never retries itself (ENG1-FR-09). With a shared bucket (phase 6, SC-11) one job passes the bucket's own keys,
when a lease or a base lives there, then each registered repository under its prefix (ENG1-NFR-03).
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import traceback
from pathlib import Path

from sdd_cloud.backends.base import NotFound
from sdd_cloud.cloud_status import SnapshotStale, check_snapshot_goes_with_base, status_rows
from sdd_cloud.config import DEFAULT_COORDINATION, DEFAULT_SLOTS
from sdd_cloud.coordinate import restore_gate
from sdd_cloud.dispatch import release_lock, take_lock
from sdd_cloud.delegated import repository_config
from sdd_cloud.events import publish
from sdd_cloud.gate_suite import suite_for_head
from sdd_cloud.gitops import run_git
from sdd_cloud.layout import (BASE_LATEST_KEY, PASS_LOCK_KEY, PASS_STARTED_KEY, STATE_LATEST_KEY, dispatch_settings_key,
                              feature_branch)
from sdd_cloud.lease import read_lease
from sdd_cloud.monitoring import all_leases, status_data
from sdd_cloud.nightly import restore_base
from sdd_cloud.pass_report import (OVERDUE_EVENT, REPORT_JSON_KEY, REPORT_MARKDOWN_KEY, overdue, pending_rows,
                                   render_markdown, suite_wanted)
from sdd_cloud.repositories import registered_repositories, repository_store
from sdd_cloud.state_of_record import unpack_driver_state
from sdd_cloud.waves import queue_suite

PASS_LOCK_SECONDS = 540   # under the job's 10-minute timeout (Terraform pass_timeout), so a dead pass is taken over
NO_BASE = "no base in the bucket yet: sdd-cloud sync-base, or any run, uploads it; the defaults apply"


@dataclasses.dataclass
class PassReport:
    """What one pass found and did. `rows` are pass_report's rows; `overdue` and `suites_queued` name features
    and suites; `warnings` say what could not be read, one line each."""
    at: str
    interval_minutes: int | None
    snapshot: dict | None
    rows: list
    overdue: list
    suites_queued: list
    warnings: list
    slots: dict | None = None
    vcpu: dict | None = None

    def data(self) -> dict:
        return dataclasses.asdict(self)

    def text(self) -> str:
        """The job log's summary."""
        lines = [f"pass at {self.at}: {len(self.rows)} waiting, {len(self.overdue)} overdue, "
                 f"{len(self.suites_queued)} gate suite(s) queued, {len(self.warnings)} warning(s)"]
        lines += [f"  overdue: {feature}" for feature in self.overdue]
        lines += [f"  warning: {warning}" for warning in self.warnings]
        return "\n".join(lines)


def run_pass(store, runner, work: Path, now: dt.datetime | None = None, interval_minutes: int | None = None,
             config=None, driver: Path | None = None, execution: str = "local") -> PassReport | None:
    """One pass in the empty folder `work`. Returns None when another live pass holds the lock. `config` is
    the repository's settings: the job leaves it None, to read them from the rebuilt base; a test passes its
    own. `driver` overrides the driver the snapshot's status runs with (tests). `execution` is Cloud Run's
    execution name: the lock's holder, so a retry takes over its own dead attempt's lock (0.3.1)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    work = Path(work)
    lock = take_lock(store, now, key=PASS_LOCK_KEY, seconds=PASS_LOCK_SECONDS, holder=execution)
    if lock is None:
        print(f"sdd-cloud pass: another pass holds the lock ({lock_holder(store)}); nothing to do")
        return None
    # 0.3.1: the mark comes first, before the base is cloned. A pass killed outright (out of memory) writes
    # nothing else, and status reads this mark to say so instead of looking as if no pass were set up.
    store.put_bytes(PASS_STARTED_KEY, json.dumps({
        "at": now.isoformat(timespec="seconds"), "execution": execution, "interval_minutes": interval_minutes,
        "until": (now + dt.timedelta(seconds=PASS_LOCK_SECONDS)).isoformat(timespec="seconds")}).encode())
    try:
        report = pass_once(store, runner, work, now, interval_minutes, config, driver)
        store.put_bytes(REPORT_JSON_KEY, json.dumps(report.data(), indent=2, sort_keys=True).encode())
        store.put_bytes(REPORT_MARKDOWN_KEY, render_markdown(report.data()).encode())
        return report
    finally:
        release_lock(store, lock, key=PASS_LOCK_KEY)


def pass_once(store, runner, work: Path, now: dt.datetime, interval_minutes, config, driver) -> PassReport:
    warnings: list[str] = []
    base = read_json(store, BASE_LATEST_KEY)
    repo = None
    if base is None:
        warnings.append(NO_BASE)
    else:
        try:
            repo = restore_base(store, work / "base", base)
        except Exception as error:   # a missing bundle, a bad clone: the settings default, the cloud rows stand
            warnings.append(f"the base {base.get('commit', '?')[:12]} could not be restored ({describe(error)}); "
                            "the defaults apply")
    if config is None and repo is not None:
        config = repository_config(repo)
        if config is None:
            warnings.append("sdd-cloud.yaml at the base is missing or does not load; the defaults apply")
    coordination = dict(config.coordination) if config is not None else dict(DEFAULT_COORDINATION)
    settings = read_json(store, dispatch_settings_key()) or {}
    slots = (config.slots if config is not None else None) or settings.get("slots") or DEFAULT_SLOTS
    data = status_data(store, runner, slots, now=now, vcpu=settings.get("vcpu") if runner is not None else None)
    snapshot = snapshot_rows(store, repo, config, work, now, base, driver, warnings)
    rows = pending_rows(data["features"], store, now, coordination, snapshot)
    late = overdue(rows, coordination.get("overdue_minutes", DEFAULT_COORDINATION["overdue_minutes"]))
    for row in late:
        publish(store, OVERDUE_EVENT, row["feature"], row["run_id"], None,
                {"gate": row["gate"], "waits_for": row["waits_for"], "minutes": row["minutes"],
                 "command": row["command"], "since": row["since"]}, now=now)
    queued = []
    wanted = suite_wanted(rows, bool(config is not None and config.gate_suite), bool(coordination.get("wave_approvals")))
    for row in wanted:
        try:
            suite_id = queue_suite_if_new(store, row, config, work / "gates" / row["feature"])
        except Exception as error:   # one feature's trouble is one warning
            warnings.append(f"{row['feature']}: the gate suite could not be queued ({describe(error)})")
            continue
        if suite_id:
            queued.append(suite_id)
    return PassReport(at=now.isoformat(timespec="seconds"), interval_minutes=interval_minutes, snapshot=snapshot,
                      rows=rows, overdue=[row["feature"] for row in late], suites_queued=queued, warnings=warnings,
                      slots=data.get("slots"), vcpu=data.get("vcpu"))


def snapshot_rows(store, repo, config, work: Path, now: dt.datetime, base: dict | None, driver, warnings: list) -> dict | None:
    """The driver's status in the rebuilt base with the laptop's snapshot laid over it (cloud_status), or None
    with a warning: no base, no settings, a snapshot that does not go with the base, or a status that failed."""
    if repo is None or config is None:
        return None
    latest = read_json(store, STATE_LATEST_KEY)
    try:
        check_snapshot_goes_with_base(base, latest)
    except SnapshotStale as stale:
        warnings.append(str(stale))
        return None
    try:
        store.get_file(latest["snapshot"], work / "state.tar.gz")
        unpack_driver_state(work / "state.tar.gz", repo)
        rows = status_rows(store, repo, config, work, Path(driver) if driver else repo / config.driver)
    except Exception as error:
        warnings.append(f"the laptop snapshot {latest['commit'][:12]} could not be read ({describe(error)})")
        return None
    uploaded = latest.get("uploaded_at") or base.get("uploaded_at") or now.isoformat(timespec="seconds")
    age = max(0, int((now - dt.datetime.fromisoformat(uploaded)).total_seconds() // 60))
    return {"commit": latest["commit"], "at": uploaded, "age_minutes": age,
            "rows": [{"id": row["id"], "status": row["status"], "detail": row.get("detail", "")} for row in rows]}


def queue_suite_if_new(store, row: dict, config, work: Path) -> str | None:
    """ENG1-FR-06: restore the gate as the coordinator does, and queue a gate suite for the feature's head unless
    one exists for it (uploaded, queued or running: suite_for_head sees the request). Returns the suite id."""
    feature_id, run_id = row["feature"], row["run_id"]
    repo, inputs = restore_gate(store, feature_id, run_id, work)
    head = run_git(Path(repo), "rev-parse", feature_branch(feature_id))
    if suite_for_head(store, feature_id, head):
        return None
    lease = read_lease(store, feature_id)
    priority = lease.data.get("priority", 0) if lease else 0
    return queue_suite(store, repo, inputs, config, feature_id, run_id, priority)


def run_every_pass(store, runner, work: Path, now: dt.datetime | None = None, interval_minutes: int | None = None,
                   execution: str = "local") -> str:
    """ENG1-NFR-03: the bucket's own keys when a lease or a base lives there, then each registered repository
    under its prefix. Returns the log text."""
    lines = []
    if all_leases(store) or read_json(store, BASE_LATEST_KEY) is not None:
        report = run_pass(store, runner, Path(work) / "bucket", now=now, interval_minutes=interval_minutes,
                          execution=execution)
        lines.append(report.text() if report else "bucket: another pass holds the lock")
    for name in registered_repositories(store):
        report = run_pass(repository_store(store, name), runner, Path(work) / "repos" / name, now=now,
                          interval_minutes=interval_minutes, execution=execution)
        lines.append(f"repository {name}: " + (report.text() if report else "another pass holds the lock"))
    text = "\n".join(lines) or "nothing in the bucket to pass over"
    print("sdd-cloud pass:")
    print(text)
    return text


def read_json(store, key: str) -> dict | None:
    try:
        return json.loads(store.read(key)[0])
    except NotFound:
        return None


def lock_holder(store) -> str:
    """Who holds the pass lock and until when, for the job log."""
    held = read_json(store, PASS_LOCK_KEY) or {}
    return f"execution {held.get('holder') or 'unknown'} until {held.get('expires_at', '?')}"


def describe(error: BaseException) -> str:
    text = str(error).strip().splitlines()
    return (text[0] if text else type(error).__name__)[:200] or traceback.format_exception_only(error)[-1].strip()
