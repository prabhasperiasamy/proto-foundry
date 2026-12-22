"""Progress while a stage runs in the cloud (spec FR-35, FR-45, FR-42, FR-34; plan section 6, step
6; tasks T041, T043).

The owner made this a requirement for cloud-delegated builds on 9 Dec 2026, after F-021's
implement stage showed nothing for hours (implementation-notes.md, "Phase 3, pulled ahead").

While the stage runs, one background thread in the job (StageWatch) does three things:
- every FOLLOW_SECONDS, it copies each new complete line of the stage log to the job's output,
  with the credential's value removed. Cloud Run sends that output to the sdd-cloud log bucket
  (FR-42, FR-34);
- every PROGRESS_SECONDS, it writes `progress.json` beside the attempt's outputs: the Spec Kit
  step, the tasks ticked out of the total, and the minutes since the work last changed (FR-35).
  The same facts go to the log as one line;
- every CHECKPOINT_SECONDS, it writes `checkpoint.bundle`: the worktree as it is, committed from a
  temporary index on top of the branch's head. Like every upload, it is scanned for secrets first
  (FR-45, FR-34). A build round that ends brings the next checkpoint forward at once (the
  overnight retrospective of 11 Dec 2026, item 7), and so does a job that crashes (entrypoint.py).

`sdd-cloud peek` reads the record and the checkpoint (cli.py).

None of this may stop the stage. A step that fails prints one line, and the thread carries on.
The git commands here only read, or write objects, a temporary index and CHECKPOINT_REF. So they
never take the index lock that the agent's own git commands need.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

from sdd_cloud.gitops import GitError, run_git, tree_hash
from sdd_cloud.layout import checkpoint_key, progress_key
from sdd_cloud.redact import Finding, credential_in_commits, gitleaks, redact_fields, redact_text, scan_config

# Plan section 6, step 6 (PROPOSAL values): progress_minutes 5, and checkpoint_minutes 15, as
# snapshot-all.sh does on the laptop.
PROGRESS_SECONDS = 5 * 60
CHECKPOINT_SECONDS = 15 * 60
# PROPOSAL: often enough to watch the log in the console, and well under Cloud Logging's limits.
FOLLOW_SECONDS = 10

# In the job's repository only, so a checkpoint is never on the feature branch.
CHECKPOINT_REF = "refs/sdd-cloud/checkpoint"
# Where the driver logs each build round, one line a round (tools/sdd.py, ROUNDS_LOG).
ROUNDS_LOG = Path(".sdd-verify") / "build-rounds.log"
# A task line of tasks.md, counted as the driver counts them (tools/sdd.py, task_counts).
TASK_LINE = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*T\d+", re.MULTILINE)


# The progress record ----------------------------------------------------------------------------

def progress_record(worktree: Path, now: dt.datetime) -> dict:
    """The feature's progress as its worktree shows it now. Each value is None when there is
    nothing to show yet, for example before the driver has made the worktree."""
    worktree = Path(worktree)
    if not worktree.is_dir():
        return {"step": None, "step_status": None, "tasks_ticked": None, "tasks_total": None,
                "last_change_at": None, "minutes_since_change": None}
    step, step_status = spec_kit_step(worktree)
    ticked, total = task_counts(worktree)
    changed = last_change(worktree)
    return {"step": step, "step_status": step_status, "tasks_ticked": ticked, "tasks_total": total,
            "last_change_at": changed.isoformat(timespec="seconds") if changed else None,
            "minutes_since_change": minutes_between(changed, now) if changed else None}


def spec_kit_step(worktree: Path) -> tuple[str | None, str | None]:
    """The step and status of the newest Spec Kit run, which is the one being written to."""
    runs = worktree / ".specify" / "workflows" / "runs"
    states = list(runs.glob("*/state.json")) if runs.is_dir() else []
    if not states:
        return None, None
    newest = max(states, key=lambda state: state.stat().st_mtime)
    try:
        state = json.loads(newest.read_text())
    except ValueError:   # Spec Kit is rewriting it at this moment; the next record will read it
        return None, None
    return state.get("current_step_id"), state.get("status")


def task_counts(worktree: Path) -> tuple[int | None, int | None]:
    """(ticked, total) task lines in the feature's tasks.md, or (None, None) before it exists.
    The feature folder is the one Spec Kit names in .specify/feature.json."""
    try:
        folder = json.loads((worktree / ".specify" / "feature.json").read_text())["feature_directory"]
        text = (worktree / folder / "tasks.md").read_text()
    except (OSError, ValueError, KeyError):
        return None, None
    marks = TASK_LINE.findall(text)
    return sum(1 for mark in marks if mark.strip()), len(marks)


def last_change(worktree: Path) -> dt.datetime | None:
    """When the work last changed: the newest of the branch's last commit and the files git sees
    as changed or new. Files git ignores (node_modules, build output) do not count."""
    times = []
    try:
        times.append(int(run_git(worktree, "log", "-1", "--format=%ct")))
    except GitError:   # no commit yet
        pass
    listed = run_git(worktree, "ls-files", "--modified", "--others", "--exclude-standard", "-z")
    for name in filter(None, listed.split("\0")):
        path = worktree / name
        if path.is_file():   # a deleted file has no time
            times.append(path.stat().st_mtime)
    return dt.datetime.fromtimestamp(max(times), dt.timezone.utc) if times else None


def minutes_between(earlier: dt.datetime, later: dt.datetime) -> int:
    return max(0, int((later - earlier).total_seconds() // 60))


def progress_text(record: dict, now: dt.datetime) -> str:
    """The record as one line for a person, with every time counted back from `now`."""
    if record.get("step"):
        step = f"step {record['step']} ({record.get('step_status') or 'status unknown'})"
    else:
        step = "no Spec Kit step yet"
    if record.get("tasks_total") is not None:
        tasks = f"tasks {record['tasks_ticked']} of {record['tasks_total']} ticked"
    else:
        tasks = "no tasks.md yet"
    if record.get("last_change_at"):
        change = f"last change {minutes_between(dt.datetime.fromisoformat(record['last_change_at']), now)} min ago"
    else:
        change = "no change yet"
    recorded = minutes_between(dt.datetime.fromisoformat(record["written_at"]), now)
    return f"stage {record.get('stage')}: {step}; {tasks}; {change}; recorded {recorded} min ago"


# The checkpoint ---------------------------------------------------------------------------------

def rounds_logged(worktree: Path) -> int:
    """How many build rounds the driver has logged in the worktree so far; 0 before the first."""
    try:
        return len((Path(worktree) / ROUNDS_LOG).read_bytes().splitlines())
    except OSError:
        return 0


def write_checkpoint(worktree: Path, since: str, exclude: list, identity: tuple, bundle: Path) -> str:
    """Commit the worktree as it is on top of its head, from a temporary index, point
    CHECKPOINT_REF at it, and write `bundle` with the commits after `since` (the head the laptop
    sent, which the laptop has). Returns the checkpoint's commit. The branch, its index and the
    worktree are left as they were."""
    tree = tree_hash(worktree, exclude)   # a temporary index, as the round trip's tree check
    commit = run_git(worktree, "-c", f"user.name={identity[0]}", "-c", f"user.email={identity[1]}",
                     "commit-tree", tree, "-p", "HEAD", "-m", "sdd-cloud checkpoint (not on the feature branch)")
    run_git(worktree, "update-ref", CHECKPOINT_REF, commit)
    run_git(worktree, "bundle", "create", str(bundle), CHECKPOINT_REF, f"^{since}")
    return commit


def checkpoint_findings(worktree: Path, since: str, base_commit: str, folder: Path,
                        credentials: dict) -> list[Finding]:
    """Spec FR-34: the same scan as the stage's outputs get, on the commits the bundle carries."""
    revisions = f"{since}..{CHECKPOINT_REF}"
    config = scan_config(worktree, base_commit, folder)   # from the base commit, never the stage's copy
    found = [Finding(item["RuleID"], item["File"], item["Commit"])
             for item in gitleaks(["git", str(worktree), "--log-opts", revisions], config, folder, "checkpoint.json")]
    return found + credential_in_commits(worktree, revisions, credentials)


def withdraw_progress(store, feature_id: str, run_id: str, attempt: int) -> None:
    """Spec FR-34: when a stage's outputs go to quarantine, nothing of the stage stays outside it.
    The record and the checkpoint were only for watching it run, so they are deleted."""
    for key in (progress_key(feature_id, run_id, attempt), checkpoint_key(feature_id, run_id, attempt)):
        if store.list(key):
            _, generation = store.read(key)
            store.delete(key, generation)


# Copying the stage log --------------------------------------------------------------------------

class LogFollower:
    """Copies each new complete line of the stage log to `out`, with the credentials' values removed
    (spec FR-42, FR-34). A line still being written waits for its end, so a value written in two
    pieces is still found and removed."""

    def __init__(self, log: Path, credentials: dict, out=None):
        self.log = Path(log)
        self.credentials = credentials
        self.out = out or sys.stdout
        self.offset = self.log.stat().st_size if self.log.exists() else 0   # only what the stage adds
        self.pending = b""

    def copy_new_lines(self, final: bool = False) -> None:
        """Copy what was added since the last call. `final` copies an unfinished last line too."""
        if self.log.exists():
            with open(self.log, "rb") as handle:
                handle.seek(self.offset)
                added = handle.read()
            self.offset += len(added)
            self.pending += added
        end = len(self.pending) if final else self.pending.rfind(b"\n") + 1
        lines, self.pending = self.pending[:end], self.pending[end:]
        if not lines:
            return
        text = lines.decode(errors="replace")
        self.out.write(redact_text(text if text.endswith("\n") else text + "\n", self.credentials))
        self.out.flush()


# The thread -------------------------------------------------------------------------------------

def intervals_from(environ) -> dict:
    """The watch's intervals in seconds. The job's Terraform sets none, so the plan's values apply;
    tests set short ones."""
    return {"follow": float(environ.get("SDD_LOG_FOLLOW_SECONDS", FOLLOW_SECONDS)),
            "progress": float(environ.get("SDD_PROGRESS_SECONDS", PROGRESS_SECONDS)),
            "checkpoint": float(environ.get("SDD_CHECKPOINT_SECONDS", CHECKPOINT_SECONDS))}


class StageWatch:
    """Plan section 6, step 6: the progress thread. start() before the stage, stop() after it;
    stop() copies the rest of the log and writes a last record."""

    def __init__(self, store, inputs: dict, worktree: Path, log: Path, execution: str, attempt: int,
                 credentials: dict, intervals: dict):
        self.store = store
        self.inputs = inputs
        self.worktree = Path(worktree)
        self.execution = execution
        self.attempt = attempt
        self.credentials = credentials
        self.intervals = intervals
        self.follower = LogFollower(log, credentials)
        self.checkpoint = None   # what the newest record says about the checkpoint
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.watch, name="sdd-cloud progress", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stopped.set()
        self.thread.join()
        self.safely("copy the stage log", lambda: self.follower.copy_new_lines(final=True))
        self.safely("write progress", self.write_progress)

    def watch(self) -> None:
        began = time.monotonic()
        next_progress = began                                    # the first record comes at once
        next_checkpoint = began + self.intervals["checkpoint"]
        rounds = rounds_logged(self.worktree)
        while not self.stopped.wait(self.intervals["follow"]):
            self.safely("copy the stage log", self.follower.copy_new_lines)
            rounds_now = rounds_logged(self.worktree)
            if rounds_now > rounds or time.monotonic() >= next_checkpoint:   # a round ended, or it is time
                self.safely("write a checkpoint", self.write_checkpoint)
                next_checkpoint = time.monotonic() + self.intervals["checkpoint"]
                rounds = rounds_now
            if time.monotonic() >= next_progress:
                self.safely("write progress", self.write_progress)
                next_progress = time.monotonic() + self.intervals["progress"]

    def safely(self, what: str, action) -> None:
        """Run one step of the watch. A failure is reported in one line and never stops the stage."""
        try:
            action()
        except Exception as error:
            print(f"sdd-cloud progress: could not {what}: {redact_text(str(error), self.credentials)}",
                  file=sys.stderr, flush=True)

    def write_progress(self) -> None:
        now = dt.datetime.now(dt.timezone.utc)
        feature_id = self.inputs["feature"]
        record = redact_fields({
            "feature": feature_id, "run_id": self.inputs["run_id"], "execution": self.execution,
            "attempt": self.attempt, "stage": self.inputs["stage"], **progress_record(self.worktree, now),
            "checkpoint": self.checkpoint, "written_at": now.isoformat(timespec="seconds"),
        }, self.credentials)
        self.store.put_bytes(progress_key(feature_id, self.inputs["run_id"], self.attempt),
                             json.dumps(record, indent=2).encode())
        print(f"sdd-cloud progress: {feature_id} {progress_text(record, now)}", flush=True)

    def write_checkpoint(self) -> None:
        if not self.worktree.is_dir():   # `start` has not made the worktree yet
            return
        since = self.inputs["feature_head"] or self.inputs["base_commit"]
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            bundle = folder / "checkpoint.bundle"
            commit = write_checkpoint(self.worktree, since, self.inputs["settings"]["snapshot_exclude"],
                                      tuple(self.inputs["git_identity"]), bundle)
            findings = checkpoint_findings(self.worktree, since, self.inputs["base_commit"], folder,
                                           self.credentials)
            written_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            if findings:   # never uploaded; the stage's own scan at the end will hold its outputs too
                self.checkpoint = {"held_back": "; ".join(finding.text() for finding in findings),
                                   "written_at": written_at}
                print(f"sdd-cloud progress: checkpoint held back, the secret scan found "
                      f"{self.checkpoint['held_back']}", file=sys.stderr, flush=True)
                return
            self.store.put_file(checkpoint_key(self.inputs["feature"], self.inputs["run_id"], self.attempt), bundle)
            self.checkpoint = {"commit": commit, "written_at": written_at}
