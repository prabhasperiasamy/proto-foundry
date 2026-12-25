"""The nightly suite on the newest base (spec FR-40, FR-44; plan section 12, "Nightly"; tasks
T044, T045).

- `sync_base` (the `sync-base` command, and every `run`) uploads the base branch as a bundle, once
  per commit, and names it the newest base.
- `run_nightly` is the `sdd-nightly` job. It runs the command the base commit's own sdd-cloud.yaml
  names (`nightly.command`) on that commit, unless the commit already has a clean result, and
  stores the result, the log and the browser report under `nightly/<commit>/`. A failed suite is
  a result, not a fault of the job, so it is run again the next night.
- The deadline (0.3.1). From 10 to 24 Dec 2026 every night ran into the task's 6-hour timeout, was
  retried into it again, and stored nothing. Now the job stops the command at a deadline
  (`nightly.deadline_minutes`, or the task timeout less ten minutes to store what it has) and stores
  the stop as a failed result with the log so far. It also marks its start first, so a job killed
  outright leaves `status` something to say.
- `pull_nightly` (`pull --nightly`) copies the results to `.sdd/coordinator/nightly/`, where the
  coordinator reads them. WVR-E2E-01's merge stop stays the coordinator's job.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import signal
import subprocess
import tarfile
import tempfile
from pathlib import Path

from sdd_cloud.backends.base import NotFound
from sdd_cloud.config import load_config
from sdd_cloud.credentials import keep_only
from sdd_cloud.dispatch import save_dispatch_settings
from sdd_cloud.events import publish
from sdd_cloud.gitops import create_bundle, run_git
from sdd_cloud.layout import BASE_LATEST_KEY, NIGHTLY_STARTED_KEY, base_bundle_key, nightly_folder
from sdd_cloud.redact import credential_values, redact_text
from sdd_cloud.state_of_record import upload_snapshot

# Playwright's HTML report folder; kept beside the log when the suite writes one.
REPORT_FOLDER = "playwright-report"
# The deadline when the settings name none: the task timeout less this, to store the log and the report.
STORE_MINUTES = 10
# How often the job checks the deadline, and how long it waits after SIGTERM before SIGKILL.
CHECK_SECONDS = 1
STOP_GRACE_SECONDS = 5


def sync_base(repo: Path, config, store, now: dt.datetime | None = None) -> str:
    """Upload the base branch's bundle unless its commit is already in the bucket, and the laptop's
    driver state for that commit (phase 6, FR-70). Then name the base in base/latest.json, so nothing
    is named latest before what it names exists. Last, the settings the dispatcher reads (T138: so an
    `auto_start` or `retry` committed at the base reaches it without a run), which take effect only
    once the base and its driver state are in place."""
    commit = run_git(Path(repo), "rev-parse", config.base_branch)
    at = (now or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds")
    already = bool(store.list(base_bundle_key(commit)))
    if not already:
        with tempfile.TemporaryDirectory() as folder:
            bundle = Path(folder) / "base.bundle"
            create_bundle(Path(repo), bundle, [config.base_branch])
            store.put_file(base_bundle_key(commit), bundle)
    upload_snapshot(Path(repo), store, commit, at)
    # Always, even for a base already in the bucket: the fault of 18 Dec 2026 left the nightly on
    # another base when the laptop synced back to one the bucket already had.
    store.put_bytes(BASE_LATEST_KEY, json.dumps({"commit": commit, "branch": config.base_branch,
                                                 "uploaded_at": at}).encode())
    save_dispatch_settings(Path(repo), config, store)
    if already:
        return f"base {config.base_branch} at {commit[:12]} is already in the bucket; its driver state is updated."
    return f"base {config.base_branch} at {commit[:12]} uploaded for the nightly suite, with its driver state."


def run_nightly(store, work: Path, environ: dict, execution: str) -> str:
    """The sdd-nightly job's work. Returns what it did, for the job log."""
    latest = read_json(store, BASE_LATEST_KEY)
    if latest is None:
        return "no base in the bucket yet: sdd-cloud sync-base, or any run, uploads it."
    commit, folder = latest["commit"], nightly_folder(latest["commit"])
    earlier = read_json(store, f"{folder}/result.json")
    if earlier and earlier["clean"]:
        return f"{commit[:12]} already has a clean result ({earlier['finished_at']}): nothing to run."
    mark_start(store, commit, execution, environ)
    repo = restore_base(store, Path(work), latest)
    settings = load_config(repo / "sdd-cloud.yaml").nightly or {}
    command = settings.get("command")
    if not command:
        return f"the sdd-cloud.yaml of {commit[:12]} names no nightly command: nothing to run."

    started = now_text()
    deadline = deadline_minutes_for(settings, environ)
    # No Claude credential reaches the suite; it needs none.
    exit_code, output = run_until(command, repo, keep_only(dict(environ), None), deadline, Path(work) / "suite-output.txt")
    stopped = exit_code is None
    if stopped:
        output += f"\n(stopped at the deadline of {deadline} minutes; the task timeout would have ended it with nothing stored)\n"
    store.put_bytes(f"{folder}/log.txt", redact_text(output, credential_values(environ)).encode())
    if (repo / REPORT_FOLDER).is_dir():
        report = Path(work) / "report.tar.gz"
        with tarfile.open(report, "w:gz") as archive:
            archive.add(repo / REPORT_FOLDER, arcname=REPORT_FOLDER)
        store.put_file(f"{folder}/report.tar.gz", report)
    clean = exit_code == 0
    store.put_bytes(f"{folder}/result.json", json.dumps({
        "commit": commit, "branch": latest["branch"], "command": command, "exit_code": exit_code,
        "clean": clean, "started_at": started, "finished_at": now_text(), "execution": execution,
        "stopped": "deadline" if stopped else None, "deadline_minutes": deadline}).encode())
    publish(store, "nightly-passed" if clean else "nightly-failed", "nightly", commit, execution,
            {"exit_code": exit_code, "commit": commit, "stopped": "deadline" if stopped else None})
    outcome = "passed" if clean else (f"stopped at its deadline ({deadline} minutes)" if stopped else f"failed (exit {exit_code})")
    return f"nightly suite on {commit[:12]}: {outcome}"


def mark_start(store, commit: str, execution: str, environ: dict) -> None:
    """0.3.1: written before the base is restored. `until` is when the task timeout ends the job: a mark past
    it with no newer result means the job was killed outright (out of memory, or by the timeout itself)."""
    timeout = environ.get("SDD_NIGHTLY_TIMEOUT_SECONDS")
    began = dt.datetime.now(dt.timezone.utc)
    store.put_bytes(NIGHTLY_STARTED_KEY, json.dumps({
        "commit": commit, "execution": execution, "at": began.isoformat(timespec="seconds"),
        "until": (began + dt.timedelta(seconds=int(timeout))).isoformat(timespec="seconds") if timeout else None}).encode())


def deadline_minutes_for(settings: dict, environ: dict):
    """`nightly.deadline_minutes` from the settings; else the task timeout Terraform passes as
    SDD_NIGHTLY_TIMEOUT_SECONDS, less STORE_MINUTES; else None (a laptop run, which no timeout ends)."""
    if settings.get("deadline_minutes"):
        return settings["deadline_minutes"]
    timeout = environ.get("SDD_NIGHTLY_TIMEOUT_SECONDS")
    return max(1, int(timeout) // 60 - STORE_MINUTES) if timeout else None


def run_until(command: str, repo: Path, env: dict, deadline_minutes, output: Path) -> tuple[int | None, str]:
    """Run the suite's command with bash in its own process group, stopping it at the deadline. Returns its
    exit code (None when stopped) and what it printed. Its own process group, so a stop reaches the test
    runner's workers and the browsers they started."""
    ends_at = None if deadline_minutes is None else dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=float(deadline_minutes))
    with open(output, "w") as printed:
        running = subprocess.Popen(["bash", "-c", command], cwd=repo, env=env, stdout=printed, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        code = wait_until(running, ends_at)
    return code, output.read_text(errors="replace")


def wait_until(running: subprocess.Popen, ends_at: dt.datetime | None) -> int | None:
    while True:
        try:
            return running.wait(timeout=CHECK_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        if ends_at is not None and dt.datetime.now(dt.timezone.utc) >= ends_at:
            stop_group(running)
            return None


def stop_group(running: subprocess.Popen) -> None:
    """SIGTERM to the command's process group, then SIGKILL to whatever is left after STOP_GRACE_SECONDS."""
    for signal_number in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(running.pid, signal_number)
        except ProcessLookupError:
            return
        try:
            running.wait(timeout=STOP_GRACE_SECONDS)
            return
        except subprocess.TimeoutExpired:
            continue


def restore_base(store, work: Path, latest: dict) -> Path:
    """A checkout of the newest base commit from its bundle."""
    work.mkdir(parents=True, exist_ok=True)
    bundle, repo = work / "base.bundle", work / "base"
    store.get_file(base_bundle_key(latest["commit"]), bundle)
    # One thread for git's index-pack (0.3.1): with one per core it peaked near 950 MB on a 407 MB base pack
    # (measured 25 Dec 2026), past the coordinator pass's memory; with one thread near 400 MB. The clone
    # takes a few seconds longer, which no job here notices.
    run_git(work, "-c", "pack.threads=1", "-c", "index.threads=1", "clone", "-q", "--branch", latest["branch"],
            str(bundle), str(repo))
    return repo


def pull_nightly(repo: Path, store) -> str:
    """Copy every nightly result to .sdd/coordinator/nightly/<commit>/. Returns one line each."""
    lines = []
    for result in nightly_results(store):
        commit = result["commit"]
        target = Path(repo) / ".sdd" / "coordinator" / "nightly" / commit
        target.mkdir(parents=True, exist_ok=True)
        for name in ("result.json", "log.txt", "report.tar.gz"):
            if store.list(f"{nightly_folder(commit)}/{name}"):
                store.get_file(f"{nightly_folder(commit)}/{name}", target / name)
        lines.append(f"{commit[:12]}: {result_word(result)} at {result['finished_at']} ({target})")
    return "\n".join(lines) or "no nightly result in the bucket yet."


def latest_nightly(store) -> dict | None:
    """The result that finished last, for `status`; None before the first night."""
    results = nightly_results(store)
    return max(results, key=lambda result: result["finished_at"]) if results else None


def nightly_results(store) -> list[dict]:
    return [json.loads(store.read(key)[0]) for key in store.list("nightly/") if key.endswith("/result.json")]


def result_word(result: dict) -> str:
    if result["clean"]:
        return "passed"
    if result.get("stopped") == "deadline":
        return f"STOPPED at its deadline ({result.get('deadline_minutes')} minutes)"
    return f"FAILED (exit {result['exit_code']})"


def read_json(store, key: str) -> dict | None:
    try:
        return json.loads(store.read(key)[0])
    except NotFound:
        return None


def now_text() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
