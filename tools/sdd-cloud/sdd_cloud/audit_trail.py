"""The audit trail on the laptop (spec FR-21; plan section 7.2, "Repudiation"; tasks T033, T034).

The driver appends to `.sdd/audit.jsonl`. Each cloud execution's events come back as their own
file, `.sdd/audit.d/<execution>.jsonl`, and the owner's lease commands write
`.sdd/audit.d/laptop.jsonl`. `sdd-cloud audit` reads them all as one trail in time order and never
rewrites any of them.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

# The owner's own lease commands (break, cancel, hold, release). No Cloud Run execution has this name.
LAPTOP_TRAIL = "laptop.jsonl"


class AuditReadError(ValueError):
    """A line of an audit file is not JSON."""


def merged_audit(repo: Path, feature_id: str | None = None) -> list[dict]:
    """Every event in `.sdd/audit.jsonl` and `.sdd/audit.d/*.jsonl` (only `feature_id`'s if given),
    sorted by time. Every writer records `at` in UTC in the same form, so the text sorts as time;
    events with the same time keep the order of the files and lines they came from."""
    sdd = Path(repo) / ".sdd"
    events = []
    for source in [sdd / "audit.jsonl", *sorted((sdd / "audit.d").glob("*.jsonl"))]:
        if not source.is_file():
            continue
        for number, line in enumerate(source.read_text().splitlines(), start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                raise AuditReadError(f"line {number} of {source} is not JSON") from None
            if feature_id is None or event.get("feature") == feature_id:
                events.append(event)
    return sorted(events, key=lambda event: event.get("at", ""))


def log_owner_event(repo: Path, event: str, feature_id: str, **fields) -> None:
    """Append one event to the laptop's own trail, in the driver's form (`at`, `event`, `feature`)."""
    trail = Path(repo) / ".sdd" / "audit.d" / LAPTOP_TRAIL
    trail.parent.mkdir(parents=True, exist_ok=True)
    at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with open(trail, "a") as lines:
        lines.write(json.dumps({"at": at, "event": event, "feature": feature_id, **fields}) + "\n")
