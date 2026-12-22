"""What a stage's result was, where it ran, and what is left for the laptop (plan section 6, steps
5, 10 and 15; spec FR-29, FR-30, FR-57, FR-58; tasks T021, T022, T062).

The job classifies a stage from three things it leaves: the feature's row of `sdd status --json`,
the driver's log for this execution, and any stop note the agent added under `governance/stops/`.
`merge-conflict` and `secret-found` are set by the merge and secret-scan steps, not here.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import json
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Spec FR-29, in its order.
RESULT_KINDS = ("awaiting", "failed", "done", "stopped", "usage-limit", "merge-conflict",
                "secret-found", "infrastructure-error")

# Claude's limit messages: "Credit balance is too low" was seen in the phase 1 probe; the others
# are in the pinned Claude Code 2.1.334 binary (tests/fixtures/outcome/README.md).
USAGE_LIMIT = re.compile(
    r"credit balance is too low|usage limit reached|usage credit limit reached|spend limit reached"
    r"|reached your (?:weekly |5-hour )?usage limit|rate_limit_error",
    re.IGNORECASE)

# Q19 (B): after a limit message Claude Code prints when the limit resets, as "resets 9pm",
# "resets 9:30am (Australia/Sydney)", "resets Aug 8" or "resets Dec 25, 6am" (the first and third are in
# the pinned binary; tests/fixtures/outcome). The parts are read one at a time.
RESET_CLOCK = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", re.IGNORECASE)
RESET_DAY = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})\b", re.IGNORECASE)
RESET_ZONE = re.compile(r"\(([A-Za-z_]+/[A-Za-z_/+-]+|UTC)\)")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")

STOPS_FOLDER = "governance/stops"

# The step a `failed` outcome names when the stage ran but `sdd status --json` could not be read
# after it (T036 finding). The stage may have finished, so it is never retried for this.
STATUS_CHECK = "status check"


@dataclass(frozen=True)
class Outcome:
    """A stage's result. `detail` is the gate for `awaiting`, the step for `failed`, `stopped` and
    `usage-limit`, and the ref for `merge-conflict`, whose files are in `conflicting_files`. A
    `usage-limit` keeps when the limit resets, if the CLI said (Q19), in `resets_at`."""
    result: str
    detail: str = ""
    stop_note: str | None = None
    conflicting_files: tuple[str, ...] = ()
    resets_at: str | None = None

    def text(self) -> str:
        """As `sdd status` and the wip commit say it: "awaiting plan", "failed at implement"."""
        if self.result == "awaiting":
            return f"awaiting {self.detail}"
        if self.result == "failed":
            return f"failed at {self.detail}"
        return self.result

    def exit_code(self) -> int:
        """Spec FR-30: only an infrastructure fault fails the task, so Cloud Run's one retry is
        never spent repeating an agent stage or hitting the same usage limit again."""
        return 1 if self.result == "infrastructure-error" else 0


def classify(status_row: dict, log_text: str, new_stop_notes: list[str], now: dt.datetime | None = None) -> Outcome:
    """The result of the stage that just ran (plan section 6, step 10). `now` is when it ended, for
    a usage limit's reset time; the job's own clock if not given."""
    status, detail = status_row["status"], status_row["detail"]
    note = sorted(new_stop_notes)[-1] if new_stop_notes else None
    if status in ("awaiting", "done"):
        # The stage finished. A limit message in the log is text the stage wrote, not a stop.
        return Outcome(status, detail if status == "awaiting" else "", note)
    if status == "failed":
        # A stop note asks a person to decide, so it comes before a limit that a later run could clear.
        if note:
            return Outcome("stopped", detail, note)
        if USAGE_LIMIT.search(log_text):
            return Outcome("usage-limit", detail, resets_at=reset_time(log_text, now))
        return Outcome("failed", detail)
    said = f"{status} {detail}".strip()
    return Outcome("infrastructure-error", f"sdd status says '{said}' after the stage: neither a gate nor a failed step")


def reset_time(log_text: str, now: dt.datetime | None = None) -> str | None:
    """Q19 (B): when the newest usage limit in the log resets, as an ISO time with its zone, or None
    when the CLI printed no reset time that can be read (then a person decides, spec Q19). A time
    with no day is its next one after `now`; a day with no time is that day's start. Claude Code
    prints the time in its own zone, which is the job's unless the line names one: `now` carries the
    job's zone (the job's clock and zone if not given)."""
    said = [line.split("resets", 1)[1] for line in log_text.splitlines() if USAGE_LIMIT.search(line) and "resets" in line]
    if not said:
        return None
    text = said[-1]
    clock, day = RESET_CLOCK.search(text), RESET_DAY.search(text)
    if not clock and not day:
        return None
    hour, minute = 0, 0
    if clock:
        if not 1 <= int(clock.group(1)) <= 12:
            return None
        hour = int(clock.group(1)) % 12 + (12 if clock.group(3).lower() == "pm" else 0)
        minute = int(clock.group(2) or 0)
    now = now or dt.datetime.now().astimezone()
    local = now.astimezone(named_zone(text) or now.tzinfo)
    try:
        when = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if day:
            when = when.replace(month=MONTHS.index(day.group(1).lower()) + 1, day=int(day.group(2)))
            if when <= local:
                when = when.replace(year=when.year + 1)
        elif when <= local:
            when += dt.timedelta(days=1)
    except ValueError:
        return None   # a day the month does not have, or a minute past 59
    return when.isoformat(timespec="seconds")


def named_zone(text: str) -> ZoneInfo | None:
    """The time zone a reset line names in brackets, such as (Australia/Sydney), or None."""
    found = RESET_ZONE.search(text)
    try:
        return ZoneInfo(found.group(1)) if found else None
    except (ZoneInfoNotFoundError, ValueError):
        return None


def laptop_steps(patterns: list, worktree: Path) -> list[str]:
    """Spec FR-58: the commands for the feature's package.json scripts that match a `laptop_only`
    pattern, to run on the laptop before the gate is decided. A pattern that matches no script adds
    nothing: there is nothing to run."""
    package = Path(worktree) / "package.json"
    if not patterns or not package.is_file():
        return []
    scripts = json.loads(package.read_text()).get("scripts", {})
    return [f"npm run {name}" for name in sorted(scripts)
            if any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)]


def stop_notes(folder: Path) -> set[str]:
    """The stop notes in a checkout, as paths from its root. The driver reads the same folder
    (`tools/sdd.py`, `cmd_expect`)."""
    stops = Path(folder) / STOPS_FOLDER
    return {f"{STOPS_FOLDER}/{note.name}" for note in stops.glob("*.md")} if stops.is_dir() else set()


def run_environment(execution: str, environ: dict) -> dict:
    """Where the stage ran and with which browser and font (spec FR-57). `summary` is the line the
    driver puts in each review pack (adapter A6), and `pull` prints."""
    environment = {
        "execution": execution,
        "os": platform.system(),
        "browser": "Playwright Chromium",
        "browser_version": chromium_version(environ),
        "playwright": environ.get("SDD_PIN_PLAYWRIGHT", "not recorded"),
        "sans_serif": default_sans_serif(environ),
    }
    environment["summary"] = (
        f"cloud job {execution}; {environment['os']}; browser: Playwright Chromium "
        f"({environment['browser_version']}; Playwright {environment['playwright']}); "
        f"sans-serif: {environment['sans_serif']}")
    return environment


def chromium_version(environ: dict) -> str:
    """The version Playwright's Chromium reports, from the browsers folder the image sets."""
    folder = environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if not folder or not Path(folder).is_dir():
        return "not found"
    for chrome in sorted(Path(folder).glob("chromium-*/*/chrome")):
        done = subprocess.run([str(chrome), "--version"], capture_output=True, text=True)
        if done.returncode == 0 and done.stdout.strip():
            return done.stdout.strip()
    return "not found"


def default_sans_serif(environ: dict) -> str:
    """The font fontconfig gives for sans-serif (Roboto in the image; spec R15)."""
    fc_match = shutil.which("fc-match", path=environ.get("PATH"))
    if not fc_match:
        return "not checked"
    return subprocess.run([fc_match, "sans-serif"], capture_output=True, text=True).stdout.strip() or "not checked"
