"""`sdd-cloud status` and `sdd-cloud watch`: what the cloud is doing and what needs a person
(spec FR-41, FR-43, FR-44, US-03, SC-10; plan section 12, "Monitoring"; tasks T042, T043).

There are no push notifications (spec Q6). `status` reads the bucket (leases, queue, progress
records, results and events) and Cloud Run's running executions, and lists first what needs
action: a lease marked failed, a secret found, a stage that ended badly, a gate waiting for a
decision. Each row says the next command. `--json` is the same data for the coordinator agent.
`watch` reads the bucket's events as they arrive and prints each with its next command.
"""
from __future__ import annotations

import datetime as dt
import json
import time

from sdd_cloud.agent_context import COORDINATOR
from sdd_cloud.backends.base import NotFound
from sdd_cloud.dispatch import COORDINATE_JOB, STEP_JOBS, count_running, queue_entries
from sdd_cloud.events import read_events
from sdd_cloud.layout import (NIGHTLY_STARTED_KEY, PASS_STARTED_KEY, PENDING_REPORT_KEY, STARTER_REPORT_KEY, draft_key,
                              draft_request_key, input_folder, progress_key, result_key)
from sdd_cloud.coordinate import decide_command, draft_decision
from sdd_cloud.lease import read_lease
from sdd_cloud.nightly import latest_nightly, result_word
from sdd_cloud.gate_suite import SUITE_JOB
from sdd_cloud.vcpu import in_use as vcpu_in_use
from sdd_cloud.waves import wave_line, wave_records

# PROPOSAL: how long `watch` waits between reads of the bucket.
WATCH_SECONDS = 30

# Results that ended a stage badly; a person looks before anything else runs (spec FR-44).
PROBLEM_RESULTS = ("failed", "usage-limit", "stopped", "merge-conflict", "infrastructure-error")

# The order rows are listed in: what needs action first (spec FR-44).
RANK = {"lease failed": 0, "secret found": 1, "problem": 2, "gate or done": 3, "running": 4, "queued": 5}


def status_data(store, runner, slots: dict, now: dt.datetime | None = None, jobs: dict = STEP_JOBS,
                vcpu: dict | None = None) -> dict:
    """Every feature in the cloud, needs-action first, the slots in use and, with a vCPU budget (T080), the
    vCPU in use against its max."""
    now = now or dt.datetime.now(dt.timezone.utc)
    positions = {entry["run_id"]: number for number, (_, _, entry) in enumerate(queue_entries(store), start=1)}
    events = read_events(store)
    infrastructure = {event["run_id"]: event["details"].get("error", "")
                      for event in events if event["kind"] == "infrastructure-error"}
    # Phase 6, FR-73: why the coordinator did not send a run again (retries.py).
    retry_limits = {event["run_id"]: event["details"].get("reason", "") for event in events if event["kind"] == "retry-limit"}
    leases = [lease.data for lease in all_leases(store)]
    rows = [feature_row(store, lease, positions, infrastructure, now, retry_limits) for lease in leases]
    rows.sort(key=lambda row: (row["rank"], row["queue_position"] or 0, row["feature"]))
    for row in rows:
        del row["rank"]   # only the order shows it
    pending = read_json(store, PENDING_REPORT_KEY)   # ENG-01, ENG1-FR-08: the coordinator pass's report, if any
    data = {"features": rows, "slots": slots_in_use(runner, leases, slots, jobs), "nightly": latest_nightly(store),
            "auto_start": read_json(store, STARTER_REPORT_KEY), "waves": wave_records(store),   # phase 7, FR-83
            "at": now.isoformat(timespec="seconds"), "pending": pending,
            "pass_age_seconds": int((now - dt.datetime.fromisoformat(pending["at"])).total_seconds()) if pending else None,
            # 0.3.1: the marks a pass and a nightly write first, for the job that was killed before it stored anything
            "pass_started": read_json(store, PASS_STARTED_KEY), "nightly_started": read_json(store, NIGHTLY_STARTED_KEY)}
    if vcpu and runner is not None:
        data["vcpu"] = vcpu_used(runner, vcpu, jobs)
    return data


def vcpu_used(runner, budget: dict, jobs: dict) -> dict:
    """T080: the vCPU in use, as the dispatcher counts it, against the budget's max."""
    kinds = {**jobs, "coordinate": COORDINATE_JOB, "suite": SUITE_JOB}
    running = {kind: count_running(runner.executions(job)) for kind, job in kinds.items()}
    return {"in_use": vcpu_in_use(budget, running), "max": budget["max"], "kept_free": budget["kept_free"]}


def all_leases(store) -> list:
    leases = []
    for key in store.list("features/"):
        if key.endswith("/lease.json"):
            lease = read_lease(store, key.split("/")[1])
            if lease:
                leases.append(lease)
    return leases


def feature_row(store, lease: dict, positions: dict, infrastructure: dict, now: dt.datetime,
                retry_limits: dict | None = None) -> dict:
    feature, run_id, state = lease["feature"], lease["run_id"], lease["state"]
    row = {"feature": feature, "state": state, "stage": read_field(store, f"{input_folder(feature, run_id)}/manifest.json", "stage"),
           "class": lease["class"], "run_id": run_id, "execution": lease.get("execution"),
           "step": None, "tasks_ticked": None, "tasks_total": None, "last_outcome": None,
           "age_minutes": minutes_since(lease["updated_at"], now), "queue_position": positions.get(run_id),
           "needs_action": False, "next_command": "", "note": ""}
    if state == "failed":
        return {**row, "rank": RANK["lease failed"], "needs_action": True, "note": lease.get("failed_reason", ""),
                "next_command": f"sdd-cloud lease break {feature}"}
    if state == "held":
        return {**row, **held_row(store, feature, run_id, (retry_limits or {}).get(run_id))}
    if state == "running":
        progress = read_json(store, progress_key(feature, run_id, lease.get("attempt") or 1)) or {}
        row.update(step=progress.get("step"), tasks_ticked=progress.get("tasks_ticked"),
                   tasks_total=progress.get("tasks_total"))
        if run_id in infrastructure:   # Cloud Run retries once; if that fails too, the lease is marked failed
            return {**row, "rank": RANK["problem"], "needs_action": True, "note": infrastructure[run_id],
                    "next_command": f"sdd-cloud logs {feature} (if the lease is then marked failed: "
                                    f"sdd-cloud lease break {feature})"}
        return {**row, "rank": RANK["running"], "next_command": f"sdd-cloud peek {feature}"}
    return {**row, "rank": RANK["queued"], "next_command": "none: it starts when a slot is free (sdd-cloud watch)"}


def held_row(store, feature: str, run_id: str, retry_limit: str | None = None) -> dict:
    """The fields of a held lease: the stage ended, or the run was cancelled before it wrote a result.
    `retry_limit` is why the coordinator did not send the run again, if it decided not to (FR-73)."""
    result = read_json(store, result_key(feature, run_id))
    if result is None:
        return {"rank": RANK["problem"], "needs_action": True, "last_outcome": "cancelled",
                "next_command": f"sdd-cloud pull {feature}"}
    if result["result"] == "secret-found":
        return {"rank": RANK["secret found"], "needs_action": True, "last_outcome": "secret-found",
                "next_command": f"read {result['outputs']}/manifest.json (it names the finding), then: "
                                f"sdd-cloud lease break {feature}"}
    manifest = read_json(store, f"{result['outputs']}/manifest.json") or {}
    outcome = manifest.get("result_text") or result["result"]
    rank = RANK["problem"] if result["result"] in PROBLEM_RESULTS else RANK["gate or done"]
    row = {"rank": rank, "needs_action": True, "last_outcome": outcome, "next_command": f"sdd-cloud pull {feature}"}
    if retry_limit:
        row["note"] = f"not sent again: {retry_limit}. A person decides the next step (G04)."
    elif result["result"] == "usage-limit" and manifest.get("resets_at"):   # Q19
        row["note"] = f"the usage limit resets at {manifest['resets_at']}"
    if result["result"] == "awaiting":
        row.update(gate_row(store, feature, run_id, manifest.get("detail") or outcome.removeprefix("awaiting ")))
    return row


def gate_row(store, feature: str, run_id: str, gate: str) -> dict:
    """A gate with a coordinator draft gives the draft's decide command (spec FR-50)."""
    key = draft_key(feature, run_id, gate)
    try:
        text = store.read(key)[0].decode()
    except NotFound:
        if store.list(draft_request_key(feature, run_id, gate)):
            return {"note": "a coordinator draft is being written (sdd-cloud watch)"}
        return {}
    return {"next_command": decide_command(feature, gate, draft_decision(text)), "note": f"draft: {key}"}


def slots_in_use(runner, leases: list, slots: dict, jobs: dict) -> dict:
    """Cloud Run's running executions of the step jobs; without Cloud Run here, the running leases."""
    if runner is None:
        heavy = sum(1 for lease in leases if lease["state"] == "running" and lease["class"] == "heavy")
        total = sum(1 for lease in leases if lease["state"] == "running")
    else:
        heavy = count_running(runner.executions(jobs["heavy"]))
        total = heavy + count_running(runner.executions(jobs["light"]))
    return {"heavy": {"in_use": heavy, "limit": slots["heavy"]}, "total": {"in_use": total, "limit": slots["total"]}}


def status_text(data: dict) -> str:
    """The same data as a table, needs-action first, then the slots. A failed nightly suite comes
    before everything (spec FR-44)."""
    nightly = data.get("nightly")
    now = dt.datetime.fromisoformat(data["at"])
    # ENG-01: the pass's report first; 0.3.1: or the pass or nightly that was killed before it stored anything
    lines = pending_lines(data.get("pending"), data.get("pass_age_seconds"), data.get("pass_started"), now)
    lines += killed_nightly_lines(nightly, data.get("nightly_started"), now)
    if nightly and not nightly["clean"]:
        if nightly.get("stopped") == "deadline":   # 0.3.1: the suite outlived its deadline and was stopped
            head = f"nightly {result_word(nightly)} on {nightly['commit'][:12]} ({nightly['finished_at']})"
        else:
            head = f"nightly FAILED on {nightly['commit'][:12]} (exit {nightly['exit_code']}, {nightly['finished_at']})"
        lines.append(f"{head}. Next: sdd-cloud pull --nightly, then read its log.txt in .sdd/coordinator/nightly/")
    lines += [f"{'FEATURE':<8} {'STATE':<8} {'STAGE':<18} {'STEP':<12} {'TASKS':<7} {'OUTCOME':<22} {'AGE':>6} "
             f"{'QUEUE':>5}  NEXT"]
    for row in data["features"]:
        tasks = f"{row['tasks_ticked']}/{row['tasks_total']}" if row["tasks_total"] is not None else "-"
        lines.append(f"{row['feature']:<8} {row['state']:<8} {row['stage'] or '-':<18} {row['step'] or '-':<12} "
                     f"{tasks:<7} {row['last_outcome'] or '-':<22} {str(row['age_minutes']) + 'm':>6} "
                     f"{row['queue_position'] or '-':>5}  {row['next_command']}")
        if row["note"]:
            lines.append(f"         {row['note']}")
    if not data["features"]:
        lines.append("nothing is in the cloud")
    slots = data["slots"]
    lines.append(f"slots: heavy {slots['heavy']['in_use']}/{slots['heavy']['limit']}, "
                 f"total {slots['total']['in_use']}/{slots['total']['limit']}")
    used = data.get("vcpu")
    if used:   # T080
        lines.append(f"vCPU: {used['in_use']} of {used['max']} in use ({used['kept_free']} kept free for a nightly run "
                     "and the dispatcher)")
    if nightly and nightly["clean"]:
        lines.append(f"nightly: {result_word(nightly)} on {nightly['commit'][:12]} at {nightly['finished_at']}")
    starter = data.get("auto_start")
    if starter:   # phase 6, FR-72: what the newest starter pass started, and why not the rest
        lines.append(f"auto-start at {starter['at']}: {len(starter['started'])} started, "
                     f"{len(starter['not_started'])} not started")
        lines += [f"  {line}" for line in starter["started"] + starter["not_started"]]
    lines += [wave_line(record) for record in data.get("waves") or []]   # phase 7: each wave and its approvals
    return "\n".join(lines)


def pending_lines(pending: dict | None, age_seconds: int | None, started: dict | None = None,
                  now: dt.datetime | None = None) -> list[str]:
    """ENG1-FR-08: what the coordinator pass found, overdue gates first. With no report and no start mark,
    nothing: the pass has not run in this foundry. A report older than two intervals means the pass is not
    running. A start mark newer than the report and past its lock means a pass was killed before its end
    (0.3.1): the fault of 25 Dec 2026, when status looked as if no pass were set up."""
    lines = killed_pass_lines(pending, started, now or dt.datetime.now(dt.timezone.utc))
    if not pending:
        return lines
    interval = pending.get("interval_minutes")
    if interval and age_seconds is not None and age_seconds > 2 * interval * 60:
        lines.append(f"the coordinator pass is NOT running: last pass at {pending['at']} ({age_seconds // 60} minutes "
                     f"ago, expected every {interval} minutes). Check the Cloud Scheduler job sdd-pass and its Cloud Run job.")
    overdue = set(pending.get("overdue") or [])
    rows = sorted(pending.get("rows") or [], key=lambda row: row["feature"] not in overdue)
    lines.append(f"pending (pass at {pending['at']}): {len(rows)} waiting, {len(overdue)} overdue"
                 + (f", {len(pending['suites_queued'])} gate suite(s) queued" if pending.get("suites_queued") else ""))
    for row in rows:
        what = f"{row['kind']} {row['gate']}" if row.get("gate") else row["kind"]
        marks = (" OVERDUE" if row["feature"] in overdue else "") + (" (on hold)" if row.get("on_hold") else "") \
            + (" (snapshot)" if row.get("source") == "snapshot" else "")
        lines.append(f"  {row['feature']} {what}{marks}: waits for the {row['waits_for']} since {row['since']} "
                     f"({row['minutes']}m): {row['command']}")
        lines += [f"      laptop: {step}" for step in row.get("laptop_steps") or []]
    lines += [f"  warning: {warning}" for warning in pending.get("warnings") or []]
    return lines


def killed_pass_lines(pending: dict | None, started: dict | None, now: dt.datetime) -> list[str]:
    """0.3.1: a start mark with no report after it. Past the mark's `until` (the pass's lock, under its timeout)
    the pass is dead; before it, with no report ever, it may still be at work."""
    if not started or (pending and pending["at"] >= started["at"]):
        return []
    minutes = int((now - dt.datetime.fromisoformat(started["at"])).total_seconds() // 60)
    if now > dt.datetime.fromisoformat(started["until"]):
        return [f"the coordinator pass started at {started['at']} (execution {started['execution']}, {minutes} minutes "
                "ago) and wrote no report: it was stopped before its end (out of memory, or past its timeout). "
                "Read that execution's log in Cloud Run; runbook section 11."]
    if pending:
        return []   # a pass at work, with the last report still standing
    return [f"a coordinator pass started at {started['at']} (execution {started['execution']}, {minutes} minutes ago) "
            "and has written no report yet."]


def killed_nightly_lines(latest: dict | None, started: dict | None, now: dt.datetime) -> list[str]:
    """0.3.1: the nightly's start mark with no result after it, past the task timeout the mark names."""
    if not started or not started.get("until") or (latest and latest["finished_at"] >= started["at"]):
        return []
    if now <= dt.datetime.fromisoformat(started["until"]):
        return []   # within its timeout: it may still be running
    return [f"the nightly started at {started['at']} on {started['commit'][:12]} (execution {started['execution']}) "
            "and stored no result: it was stopped before its end (out of memory, or past its timeout). Read that "
            "execution's log in Cloud Run; runbook section 12."]


def watch(store, out=print, sleep=time.sleep, polls: int | None = None) -> None:
    """Print each event written after `watch` started, with its next command (spec FR-43).
    Runs until stopped (Ctrl-C), or for `polls` reads."""
    events = read_events(store)
    last = events[-1]["key"] if events else None
    done = 0
    while polls is None or done < polls:
        sleep(WATCH_SECONDS)
        for event in read_events(store, after_key=last):
            out(event_line(event))
            last = event["key"]
        done += 1


def event_line(event: dict) -> str:
    details = event.get("details") or {}
    said = details.get("result_text") or details.get("reason") or details.get("error") or details.get("stage") or ""
    if event["kind"] == "draft":
        said = f"{details.get('decision')} at {details.get('gate')}"
    if event["kind"] == "delegated-approval":   # delegated mode (spec FR-50)
        said = (f"{details.get('gate')} approved by {COORDINATOR}; "
                f"run {details.get('next_run')} ({details.get('stage')}) queued")
    if event["kind"] == "retried":   # phase 6, FR-73
        said = f"{details.get('result_text')}; run {details.get('next_run')} ({details.get('stage')}) queued"
    if event["kind"] == "gate-overdue":   # ENG-01, ENG1-FR-05
        said = f"{details.get('gate')} has waited {details.get('minutes')} min for the {details.get('waits_for')}"
    what = f"{event['kind']} ({said})" if said else event["kind"]
    return f"{event['at']} {event['feature']} {what}. Next: {next_command(event)}"


def next_command(event: dict) -> str:
    """The command a person runs next for an event."""
    feature, kind = event["feature"], event["kind"]
    if kind == "started":
        return f"sdd-cloud peek {feature}"
    if kind == "secret-found":
        return f"read quarantine/{event['run_id']}/ (its manifest.json names the finding), then: sdd-cloud lease break {feature}"
    if kind == "lease-failed":
        return f"sdd-cloud lease break {feature}"
    if kind == "infrastructure-error":
        return f"sdd-cloud status (Cloud Run retries once; if the lease is then marked failed: sdd-cloud lease break {feature})"
    if kind == "usage-limit":
        return f"sdd-cloud pull {feature}, then run it again once the limit resets: sdd-cloud run {feature}"
    if kind == "nightly-failed":
        return "sdd-cloud pull --nightly, then read the log in .sdd/coordinator/nightly/"
    if kind == "nightly-passed":
        return "none"
    if kind in ("draft", "delegation-refused"):   # a refused delegation leaves the draft to the owner
        details = event.get("details") or {}
        return decide_command(feature, details.get("gate"), details.get("decision"))
    if kind in ("delegated-approval", "retried"):
        return "none: the dispatcher starts it (sdd-cloud status)"
    if kind == "retry-limit":   # phase 6, FR-73: G04 leaves the next step to a person
        return f"sdd-cloud pull {feature}; a person decides the next step (G04)"
    if kind == "gate-overdue":   # ENG-01, ENG1-FR-05: the pass copied the row's command into the event
        return (event.get("details") or {}).get("command") or f"sdd-cloud status (the {feature} gate is overdue)"
    return f"sdd-cloud pull {feature}"   # a gate reached, done, failed, stopped or a merge conflict


def read_json(store, key: str) -> dict | None:
    try:
        return json.loads(store.read(key)[0])
    except NotFound:
        return None


def read_field(store, key: str, field: str):
    data = read_json(store, key)
    return data.get(field) if data else None


def minutes_since(timestamp: str, now: dt.datetime) -> int:
    return int((now - dt.datetime.fromisoformat(timestamp)).total_seconds() // 60)
