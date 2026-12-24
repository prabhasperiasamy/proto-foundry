"""The pending report: what waits for a person, worked out from the bucket's own records (engine feature
ENG-01, the coordinator pass; spec ENG1-FR-03 to ENG1-FR-07; plan section 2.1; tasks ENG1-T001 to ENG1-T006).

The rows start from `status_data`'s needs-action rows, so every command here is the one `sdd-cloud status`
prints: nothing is re-worded. The report adds what a watcher needs and `status` did not say:
- since when a thing waits: the lease's history entry that moved it to its state (lease.py keeps one
  `{from, to, at}` per move), or the snapshot's time for a row the laptop's snapshot gave;
- who it waits for: `owner`, `delegation` (a gate the cloud should decide under `coordination.mode:
  delegated`), or `person` (a failure, a secret, a retry limit: nobody decides, someone repairs);
- which laptop steps remain at a pr gate (ENG1-FR-07): the pictures check (spec Q13) and the owner's
  decision; under wave approvals, the wave's end approval;
- which gates are overdue (ENG1-FR-05): a gate waiting longer than `coordination.overdue_minutes`, the
  owner's own gates included and labelled, a held feature excluded.

Everything here is a function over plain dicts and the store's records, with no clock of its own, so the
tests build a bucket by hand (test_monitoring's helpers) and pass the time in.
"""
from __future__ import annotations

import datetime as dt

from sdd_cloud.delegated import CLOUD_GATES, WAVE_GATES
from sdd_cloud.events import read_events
from sdd_cloud.layout import PENDING_REPORT_KEY, PENDING_REPORT_MARKDOWN_KEY
from sdd_cloud.lease import read_lease
from sdd_cloud.lease_commands import on_hold

REPORT_JSON_KEY = PENDING_REPORT_KEY
REPORT_MARKDOWN_KEY = PENDING_REPORT_MARKDOWN_KEY
OVERDUE_EVENT = "gate-overdue"
DEFAULT_OVERDUE_MINUTES = 30   # the first product's gate watch rule: a gate unseen for 30 minutes is an incident

# Results that are not a gate: a person repairs or pulls, nobody decides.
KINDS_BY_OUTCOME = {"secret-found": "secret", "failed": "failed", "cancelled": "cancelled"}
# The events the coordinator leaves when a gate it should have decided is the owner's after all.
LEFT_TO_OWNER = ("delegation-refused",)


def pending_rows(status_rows: list[dict], store, now: dt.datetime, coordination: dict,
                 snapshot: dict | None = None) -> list[dict]:
    """One row per thing that waits for a person: the cloud's needs-action rows first, in status order, then
    the snapshot's rows for features the cloud does not hold (ENG1-FR-03)."""
    events = read_events(store)
    rows = [cloud_row(row, store, now, coordination, events) for row in status_rows if row["needs_action"]]
    held_by_cloud = {row["feature"] for row in rows}
    for item in (snapshot or {}).get("rows") or []:
        if item["id"] in held_by_cloud or item["status"] not in ("awaiting", "failed"):
            continue
        rows.append(snapshot_row(item, snapshot, now, coordination))
    return rows


def cloud_row(row: dict, store, now: dt.datetime, coordination: dict, events: list[dict]) -> dict:
    feature, run_id = row["feature"], row["run_id"]
    kind, gate = kind_and_gate(row)
    since = since_when(store, feature, row["state"])
    waits_for = who_waits(kind, gate, feature, run_id, coordination, events)
    return {"feature": feature, "kind": kind, "gate": gate, "waits_for": waits_for, "since": since,
            "minutes": minutes_between(since, now), "command": row["next_command"], "source": "cloud",
            "run_id": run_id, "stage": row.get("stage"), "note": row.get("note") or "",
            "on_hold": on_hold(store, feature), "laptop_steps": laptop_steps(feature, gate, coordination)}


def snapshot_row(item: dict, snapshot: dict, now: dt.datetime, coordination: dict) -> dict:
    """A feature the laptop holds, as the newest snapshot saw it. Its wait is measured from the snapshot, not
    from the gate, so it is never overdue (the snapshot's age is reported instead)."""
    kind = "gate" if item["status"] == "awaiting" else "failed"
    gate = item.get("detail") or None if kind == "gate" else None
    what = f"decide {gate} for {item['id']}" if kind == "gate" else f"look at {item['id']} ({item.get('detail') or 'failed'})"
    return {"feature": item["id"], "kind": kind, "gate": gate, "waits_for": "owner" if kind == "gate" else "person",
            "since": snapshot["at"], "minutes": minutes_between(snapshot["at"], now),
            "command": f"on the laptop: {what} (the cloud does not hold it; as of the snapshot {snapshot['commit'][:12]})",
            "source": "snapshot", "run_id": None, "stage": item.get("detail"), "note": "", "on_hold": False,
            "laptop_steps": laptop_steps(item["id"], gate, coordination)}


def kind_and_gate(row: dict) -> tuple[str, str | None]:
    """`gate` with the gate's name for a run stopped at a gate; otherwise the result word."""
    if row["state"] == "failed":
        return "failed", None
    outcome = row.get("last_outcome") or ""
    if outcome.startswith("awaiting"):
        return "gate", outcome.removeprefix("awaiting").strip(" :") or None
    if "not sent again" in (row.get("note") or ""):
        return "retry-limit", None
    word = outcome.split(":")[0].strip()
    return KINDS_BY_OUTCOME.get(word, word or "problem"), None


def since_when(store, feature: str, state: str) -> str:
    """When the lease last moved to `state`, from its history; its last update if the history lacks it."""
    lease = read_lease(store, feature)
    if lease is None:
        return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    moves = [entry["at"] for entry in lease.data.get("history") or [] if entry.get("to") == state]
    return moves[-1] if moves else lease.data["updated_at"]


def who_waits(kind: str, gate: str | None, feature: str, run_id: str | None, coordination: dict,
              events: list[dict]) -> str:
    """`delegation` for a gate the cloud decides in delegated mode, unless the coordinator handed that gate to
    the owner (a refused delegation, or a draft that says `owner`); `owner` for any other gate; `person` else."""
    if kind != "gate":
        return "person"
    if coordination.get("mode") != "delegated":
        return "owner"
    cloud_gates = CLOUD_GATES + (WAVE_GATES if coordination.get("wave_approvals") else ())
    if gate not in cloud_gates:
        return "owner"
    for event in events:
        if event["feature"] != feature or event.get("run_id") != run_id:
            continue
        details = event.get("details") or {}
        if details.get("gate") != gate:
            continue
        if event["kind"] in LEFT_TO_OWNER or (event["kind"] == "draft" and details.get("decision") == "owner"):
            return "owner"
    return "delegation"


def laptop_steps(feature: str, gate: str | None, coordination: dict) -> list[str]:
    """ENG1-FR-07: what stays on the laptop at a pr gate. Nothing here is said to be done: the bucket does not
    see these steps."""
    if gate != "pr":
        return []
    if coordination.get("wave_approvals"):
        return [f"wave end approval: sdd-cloud wave approve-end W<n> -m \"...\" once every feature of the wave is in"]
    return [f"pictures check: sdd-cloud pictures check {feature} (spec Q13, on the laptop, on the feature's commit)",
            f"decide: sdd-cloud decide {feature} approve pr -m \"...\" (or reject)"]


def overdue(rows: list[dict], overdue_minutes: int) -> list[dict]:
    """ENG1-FR-05: the gates waiting longer than the threshold. 0 turns the incident off. A feature the owner
    put on hold waits on purpose; a snapshot row's age is the snapshot's."""
    if not overdue_minutes or overdue_minutes <= 0:
        return []
    return [row for row in rows if row["kind"] == "gate" and row["source"] == "cloud" and not row["on_hold"]
            and row["minutes"] > overdue_minutes]


def suite_wanted(rows: list[dict], has_suite_settings: bool, wave_approvals: bool) -> list[dict]:
    """ENG1-FR-06: the features held at their pr gate in the cloud for which the pass may queue a gate suite.
    Under wave approvals the coordinator queues it (FR-87), so nothing here. Whether the head already has a suite
    is checked by the pass, which has the repository."""
    if not has_suite_settings or wave_approvals:
        return []
    return [row for row in rows if row["kind"] == "gate" and row["gate"] == "pr" and row["source"] == "cloud"
            and not row["on_hold"]]


def render_markdown(report: dict) -> str:
    """The report for a person: overdue first, then every row in status order, then what the pass did and
    could not read (ENG1-FR-04)."""
    overdue_features = set(report.get("overdue") or [])
    rows = sorted(report["rows"], key=lambda row: (row["feature"] not in overdue_features,))
    lines = [f"# Pending: what waits for a person",
             "",
             f"Pass at {report['at']}, every {report.get('interval_minutes') or '?'} minutes."]
    snapshot = report.get("snapshot")
    if snapshot:
        lines.append(f"Laptop snapshot: {snapshot['commit'][:12]}, {snapshot['age_minutes']} minutes old.")
    lines += ["", "| Feature | What | Waits for | Since | Minutes | Next |", "|---|---|---|---|---|---|"]
    for row in rows:
        what = f"{row['kind']} {row['gate']}" if row["gate"] else row["kind"]
        flags = " OVERDUE" if row["feature"] in overdue_features else ""
        flags += " (on hold)" if row.get("on_hold") else ""
        flags += " (snapshot)" if row["source"] == "snapshot" else ""
        lines.append(f"| {row['feature']} | {what}{flags} | {row['waits_for']} | {row['since']} | {row['minutes']} | "
                     f"{cell(row['command'])} |")
        for step in row.get("laptop_steps") or []:
            lines.append(f"| | laptop step | | | | {cell(step)} |")
    if not rows:
        lines.append("| none | | | | | |")
    if report.get("suites_queued"):
        lines += ["", "Gate suites queued this pass: " + ", ".join(report["suites_queued"]) + "."]
    if report.get("warnings"):
        lines += ["", "## Warnings", ""] + [f"- {warning}" for warning in report["warnings"]]
    return "\n".join(lines) + "\n"


def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def minutes_between(since: str, now: dt.datetime) -> int:
    return max(0, int((now - dt.datetime.fromisoformat(since)).total_seconds() // 60))
