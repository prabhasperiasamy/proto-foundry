"""The nightly suite on the newest base (spec FR-40, FR-44; plan section 12, "Nightly"; tasks
T044, T045).

- `sync_base` (the `sync-base` command, and every `run`) uploads the base branch as a bundle, once
  per commit, and names it the newest base.
- `run_nightly` is the `sdd-nightly` job. It runs the command the base commit's own sdd-cloud.yaml
  names (`nightly.command`) on that commit, unless the commit already has a clean result, and
  stores the result, the log and the browser report under `nightly/<commit>/`. A failed suite is
  a result, not a fault of the job, so it is run again the next night.
- `pull_nightly` (`pull --nightly`) copies the results to `.sdd/coordinator/nightly/`, where the
  coordinator reads them. WVR-E2E-01's merge stop stays the coordinator's job.
"""
from __future__ import annotations

import datetime as dt
import json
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
from sdd_cloud.layout import BASE_LATEST_KEY, base_bundle_key, nightly_folder
from sdd_cloud.redact import credential_values, redact_text
from sdd_cloud.state_of_record import upload_snapshot

# Playwright's HTML report folder; kept beside the log when the suite writes one.
REPORT_FOLDER = "playwright-report"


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
    repo = restore_base(store, Path(work), latest)
    command = (load_config(repo / "sdd-cloud.yaml").nightly or {}).get("command")
    if not command:
        return f"the sdd-cloud.yaml of {commit[:12]} names no nightly command: nothing to run."

    started = now_text()
    # No Claude credential reaches the suite; it needs none.
    done = subprocess.run(["bash", "-c", command], cwd=repo, env=keep_only(dict(environ), None),
                          capture_output=True, text=True)
    store.put_bytes(f"{folder}/log.txt", redact_text(done.stdout + done.stderr, credential_values(environ)).encode())
    if (repo / REPORT_FOLDER).is_dir():
        report = Path(work) / "report.tar.gz"
        with tarfile.open(report, "w:gz") as archive:
            archive.add(repo / REPORT_FOLDER, arcname=REPORT_FOLDER)
        store.put_file(f"{folder}/report.tar.gz", report)
    clean = done.returncode == 0
    store.put_bytes(f"{folder}/result.json", json.dumps({
        "commit": commit, "branch": latest["branch"], "command": command, "exit_code": done.returncode,
        "clean": clean, "started_at": started, "finished_at": now_text(), "execution": execution}).encode())
    publish(store, "nightly-passed" if clean else "nightly-failed", "nightly", commit, execution,
            {"exit_code": done.returncode, "commit": commit})
    return f"nightly suite on {commit[:12]}: " + ("passed" if clean else f"failed (exit {done.returncode})")


def restore_base(store, work: Path, latest: dict) -> Path:
    """A checkout of the newest base commit from its bundle."""
    work.mkdir(parents=True, exist_ok=True)
    bundle, repo = work / "base.bundle", work / "base"
    store.get_file(base_bundle_key(latest["commit"]), bundle)
    run_git(work, "clone", "-q", "--branch", latest["branch"], str(bundle), str(repo))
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
    return "passed" if result["clean"] else f"FAILED (exit {result['exit_code']})"


def read_json(store, key: str) -> dict | None:
    try:
        return json.loads(store.read(key)[0])
    except NotFound:
        return None


def now_text() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
