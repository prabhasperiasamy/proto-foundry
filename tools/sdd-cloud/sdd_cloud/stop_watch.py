"""Whether a build stage's agent has stopped for a person (T036 finding 12; the coordinator's
overnight retrospective of 11 Dec 2026, item 2).

F-033's build ran rounds 8 and 9 after its agent had stopped on a refused command, and neither round
changed anything. A person must act on such a stop, so more rounds only cost time. The job checks
this watch while a heavy stage runs, and ends the stage once it says a person is needed
(`entrypoint.run_stage`).

A person is needed when either of these is true since the stage began:
- the agent wrote a new stop note (governance/stops/, the G01 template);
- an agent's status block says "STATUS: stopped" (A6), and nothing in the worktree has changed since
  the status block before it, or since the stage began.

A stop after a change does not end the stage: the next round may build on that change.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from sdd_cloud.gitops import tree_hash
from sdd_cloud.outcome import stop_notes

# An A6 status block's first line, in the forms agents write it: "STATUS: stopped",
# "**STATUS:** stopped", "- STATUS: partial".
STATUS_LINE = re.compile(r"^\W*STATUS\W*(done|partial|stopped)\b", re.MULTILINE)


@dataclass(frozen=True)
class PersonNeeded:
    """Why the stage should end now, and the stop note that says so, if the agent wrote one."""
    why: str
    stop_note: str | None


class StopWatch:
    """Reads what a stage has written so far. Each check reads only what is new since the last."""

    def __init__(self, worktree: Path, notes_before: set[str], log: Path, exclude: list):
        self.worktree, self.notes_before, self.log, self.exclude = Path(worktree), notes_before, Path(log), exclude
        self.log_read_up_to = self.log.stat().st_size if self.log.exists() else 0
        self.tree_at_last_status = tree_hash(self.worktree, exclude)

    def check(self) -> PersonNeeded | None:
        new_notes = sorted(stop_notes(self.worktree) - self.notes_before)
        if new_notes:
            return PersonNeeded(f"stop note {new_notes[-1]}", new_notes[-1])
        statuses = self.new_statuses()
        if not statuses:
            return None
        # Only the newest status counts: if several arrived since the last check, a change made
        # between them still shows as a changed worktree.
        tree = tree_hash(self.worktree, self.exclude)
        unchanged, self.tree_at_last_status = tree == self.tree_at_last_status, tree
        if statuses[-1] == "stopped" and unchanged:
            return PersonNeeded("the agent stopped and changed nothing", None)
        return None

    def new_statuses(self) -> list[str]:
        """The status block values in the whole log lines written since the last check. A line still
        being written is left for the next check."""
        if not self.log.exists():
            return []
        with self.log.open("rb") as log:
            log.seek(self.log_read_up_to)
            written = log.read()
        whole = written[:written.rfind(b"\n") + 1]
        self.log_read_up_to += len(whole)
        return STATUS_LINE.findall(whole.decode(errors="replace"))
