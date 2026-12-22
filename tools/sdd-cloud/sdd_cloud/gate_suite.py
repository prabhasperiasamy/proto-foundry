"""The gate suite: a feature's full unit and integration suite in shards, gitleaks and its browser specs,
in one Cloud Run execution (spec FR-59, FR-60, NFR-16; DEC-SDDC-GATE-01; tasks T076 to T078).

- `start_suite` (`sdd-cloud gate-suite F-NNN`, on the laptop) uploads the feature branch as a bundle
  with a request naming the head commit, its merge base, the commands and the browser specs, then
  starts `sdd-gate-suite`. Its Terraform gives it shards + 1 tasks, which Cloud Run runs in parallel,
  each in its own container, each told its index (CLOUD_RUN_TASK_INDEX).
- `run_task` (each task of that job) runs one part. Task i below the shard count installs the
  packages and runs shard i+1 of the unit and integration suite. The next task runs gitleaks over
  merge base..head, then the browser specs. Any further task has nothing to do. A failed test is a
  result: the task stores it and exits 0.
- While a command runs, the task watches it (T097). A progress reporter (vitest_progress.mjs) lists the shard's
  files and each one's start and end; the task uploads that progress and its log while it changes. At its deadline,
  or when Cloud Run sends SIGTERM, it stops the command and stores what it has. So a shard that hangs, is killed or
  is stopped still says which files ran, which was running, and which never started.
- With `balance: time` (T100), the laptop sends the times of its earlier suites' files, and each shard runs with a
  vitest sequencer (vitest_balanced.config.mjs) that gives every shard about the same seconds, longest file first.
- `show_report` (`sdd-cloud gate-suite F-NNN --report`, on the laptop) joins the tasks' results into
  one report under `.sdd/coordinator/gate-suite/`. The verdict is `passed` only when every task
  reported and nothing failed.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import secrets
import shlex
import signal
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from sdd_cloud.credentials import keep_only
from sdd_cloud.gitops import GitError, create_bundle, run_git
from sdd_cloud.layout import feature_branch, gate_suite_folder, gate_suite_queue_key, gate_suite_task_folder
from sdd_cloud.coordinate import read_json   # not nightly's copy: nightly imports dispatch, which imports this
from sdd_cloud.redact import credential_values, redact_text, scan_commits, scan_config
from sdd_cloud.repositories import prefix_overrides
from sdd_cloud.vcpu import budget_of, in_use as vcpu_in_use

SUITE_JOB = "sdd-gate-suite"
GOAL_MINUTES = 25        # NFR-16: the owner's brief asks for a code gate in 20 to 25 minutes
SLOWEST_SHOWN = 20       # the slowest files in the report; part E proposes cuts from them
# What `--report` brings back for each task, when the task stored it: its log, and a shard's vitest report.
TASK_FILES = ("log.txt", "report.json")
# A task watching a command (T097): how often it checks the deadline and Cloud Run's stop signal, and how often at
# most it uploads its progress and log while they change. Cloud Run gives a stopped task 10 seconds before it kills it.
CHECK_SECONDS = 1
UPLOAD_SECONDS = 15
STOP_GRACE_SECONDS = 3
PROGRESS_REPORTER = Path(__file__).with_name("vitest_progress.mjs")
# Shards balanced by time (T100): the configuration a shard runs with, copied into the checkout's node_modules, where it
# can import vitest and the repository's own configuration (the first of these names that the checkout has).
BALANCED_CONFIG = Path(__file__).with_name("vitest_balanced.config.mjs")
BALANCED_CONFIG_IN_CHECKOUT = Path("node_modules") / ".sdd-gate" / "vitest.config.mjs"
REPOSITORY_CONFIGS = ("vitest.config.ts", "vitest.config.mts", "vitest.config.js", "vitest.config.mjs",
                      "vite.config.ts", "vite.config.mts", "vite.config.js", "vite.config.mjs")
# How long a task with no result counts as running (T099): its deadline and a minute to store what it has, or, for a
# request without a deadline, the job's timeout (gate_suite_timeout in the Terraform, 1800s by default).
STORE_MINUTES = 1
QUEUED_RECHECK_MINUTES = 5   # T080: how soon to look again at a suite still waiting in the queue
TASK_TIMEOUT_MINUTES = 30
CGROUP = Path("/sys/fs/cgroup")   # the container's memory, in cgroup v2's files
GIB = 2 ** 30


class SuiteRefused(Exception):
    """A gate suite cannot be started or reported. The message says how to fix it."""


# What each task runs -------------------------------------------------------------------------------

def task_part(index: int, shards: int) -> tuple[str, int | None]:
    """('unit', shard number from 1) for the first `shards` tasks, then ('checks', None), then
    ('spare', None) for any task beyond the suite's needs."""
    if index < shards:
        return "unit", index + 1
    if index == shards:
        return "checks", None
    return "spare", None


def describe_part(part: str, shard: int | None, shards: int) -> str:
    return {"unit": f"shard {shard} of {shards}", "checks": "gitleaks and browser specs"}.get(part, "spare")


def unit_command(template: str, shard: int, shards: int, report: str) -> str:
    """The unit command for one shard. str.replace, not format: the command is shell text and may
    hold braces of its own."""
    return template.replace("{shard}", str(shard)).replace("{shards}", str(shards)).replace("{report}", report)


def browser_specs(repo: Path, merge_base: str, head: str, folder: str, always: list) -> list[str]:
    """Spec FR-60, after WVR-E2E-01: the always-run set, then the feature's new or changed specs under
    the browser folder (a deleted spec cannot run, and a helper is not a spec)."""
    changed = run_git(Path(repo), "diff", "--name-only", "--diff-filter=d", merge_base, head, "--", folder)
    own = sorted({Path(name).name for name in changed.splitlines() if name.endswith(".spec.ts")} - set(always))
    return list(always) + own


# Starting a suite (the laptop) ------------------------------------------------------------------------

def start_suite(repo: Path, feature_id: str, config, store, runner) -> str:
    """Send the head of the feature's branch and start one execution of the suite. Returns what it
    did and the next command (NFR-15)."""
    settings = config.gate_suite
    if not settings:
        raise SuiteRefused("sdd-cloud.yaml has no gate_suite settings. Add them (spec FR-59; DEC-SDDC-GATE-01 sets 8 shards).")
    branch = feature_branch(feature_id)
    try:
        run_git(Path(repo), "rev-parse", "--verify", "-q", f"refs/heads/{branch}")
    except GitError:
        raise SuiteRefused(f"there is no branch {branch} here. Start the feature, or pull it back from the cloud first.") from None
    return send_suite(repo, feature_id, branch, config, store, runner)[1]


def no_room_for_suite(config, runner) -> str | None:
    """T080: why a suite cannot start now under the vCPU budget, or None when it fits or there is no budget.
    It counts every running stage, coordinator job and suite, however they were started."""
    budget = budget_of(config)
    if budget is None:
        return None
    from sdd_cloud.dispatch import COORDINATE_JOB, STEP_JOBS, count_running   # here: dispatch imports this module
    jobs = {**STEP_JOBS, "coordinate": COORDINATE_JOB, "suite": SUITE_JOB}
    try:
        used = vcpu_in_use(budget, {kind: count_running(runner.executions(job)) for kind, job in jobs.items()})
    except Exception as error:   # any Cloud Run refusal: the dispatcher counts again before it starts it
        return f"The vCPU in use could not be counted ({error}); the dispatcher starts it once it fits."
    if used + budget["needs"]["suite"] <= budget["max"]:
        return None
    return (f"{used} of {budget['max']} vCPU are in use and it needs {budget['needs']['suite']}; the dispatcher starts "
            "it when they are free (T080).")


def send_suite(repo: Path, feature_id: str, branch: str, config, store, runner, train: dict | None = None) -> tuple:
    """Send the head of `branch` for `feature_id` and start one execution. A train car (FR-63) passes its own branch
    and `train` ({train, car, features}), which the request and the report carry. Returns (the suite id, what it
    did and the next command)."""
    suite_id, request = upload_suite(repo, feature_id, branch, config, store, train)
    settings, specs, balance = config.gate_suite, request["specs"], request["balance"]
    head, merge_base = request["head"], request["merge_base"]
    full = no_room_for_suite(config, runner)
    if full:   # T080: the dispatcher starts it once it fits
        from sdd_cloud.dispatch import enqueue_suite   # here: dispatch imports this module
        enqueue_suite(store, feature_id, suite_id, suite_id, 0, dt.datetime.now(dt.timezone.utc).isoformat())
        return suite_id, "\n".join([
            f"gate suite {suite_id} queued for {feature_id}: {branch} at {head[:12]}, merge base {merge_base[:12]} "
            f"on {config.base_branch}.", full,
            f"Next: sdd-cloud status shows when it runs; then sdd-cloud gate-suite {feature_id} --report {suite_id}",
        ])
    execution = runner.run(SUITE_JOB, {"SDD_GATE_SUITE": suite_id, **prefix_overrides(store)})   # phase 6, SC-11
    return suite_id, "\n".join([
        f"gate suite {suite_id} started for {feature_id}: {branch} at {head[:12]}, merge base {merge_base[:12]} "
        f"on {config.base_branch}.",
        f"It runs {settings['shards']} shards of the unit and integration suite, then gitleaks and {len(specs)} browser "
        f"specs ({', '.join(specs)}), as execution {execution.rsplit('/', 1)[-1]}.",
        split_text(settings, balance),
        f"Next, in about 20 minutes: sdd-cloud gate-suite {feature_id} --report {suite_id}",
    ])


def upload_suite(repo: Path, feature_id: str, branch: str, config, store, train: dict | None = None) -> tuple[str, dict]:
    """Upload the head of `branch` and the request that names it, for one suite of `feature_id`. Something else
    starts it: send_suite on the laptop, or the dispatcher for a wave's pr gate (phase 7, T157). Returns (the suite
    id, the request)."""
    settings = config.gate_suite
    extra = extra_branch_heads(Path(repo), settings.get("extra_branches", []))
    head = run_git(Path(repo), "rev-parse", "--verify", "-q", f"refs/heads/{branch}")
    merge_base = run_git(Path(repo), "merge-base", config.base_branch, branch)
    suite_id = new_suite_id(feature_id)
    folder = gate_suite_folder(suite_id)
    with tempfile.TemporaryDirectory() as temporary:
        bundle = Path(temporary) / "feature.bundle"
        create_bundle(Path(repo), bundle, [branch, *extra])
        store.put_file(f"{folder}/feature.bundle", bundle)
    specs = browser_specs(repo, merge_base, head, settings["browser_folder"], settings["browser_always"])
    balance = send_times(repo, store, folder) if settings.get("balance") == "time" else None
    request = {"suite": suite_id, "feature": feature_id, "branch": branch, "head": head, "merge_base": merge_base,
               "base_branch": config.base_branch, "shards": settings["shards"], "setup": settings["setup"],
               "unit": settings["unit"], "browser": settings["browser"], "specs": specs,
               "deadline_minutes": settings.get("deadline_minutes"), "extra_branches": extra, "balance": balance,
               "known_cloud_failures": settings.get("known_cloud_failures", []),
               "started_at": now_text()}
    if train:
        request["train"] = train
    store.put_bytes(f"{folder}/request.json", json.dumps(request, indent=2).encode())
    return suite_id, request


def suite_for_head(store, feature_id: str, head: str) -> str | None:
    """The newest suite of `feature_id` sent for the commit `head`, or None (phase 7, T157)."""
    suites = sorted({key.split("/")[1] for key in store.list(f"gate-suite/{feature_id}-") if key.endswith("/request.json")})
    for suite_id in reversed(suites):   # newest first: suite ids start with the time
        if (read_json(store, f"{gate_suite_folder(suite_id)}/request.json") or {}).get("head") == head:
            return suite_id
    return None


def earlier_times(repo: Path) -> tuple[dict, list]:
    """Each test file's seconds in the gate suites this laptop has reported (T100), the newest time for each file, and
    those suites, newest first. Times of other features' suites count: most test files are the same."""
    reports = []
    for path in (Path(repo) / ".sdd" / "coordinator" / "gate-suite").glob("*/*/report.json"):
        try:
            report = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if report.get("files"):
            reports.append(report)
    reports.sort(key=lambda report: report.get("started_at") or "")
    seconds = {item["file"]: item["seconds"] for report in reports for item in report["files"]}
    return seconds, [report["suite"] for report in reversed(reports)]


def send_times(repo: Path, store, folder: str) -> dict | None:
    """Upload the earlier times for the job's balancing sequencer. None when this laptop has none yet."""
    seconds, suites = earlier_times(repo)
    if not seconds:
        return None
    store.put_bytes(f"{folder}/timings.json", json.dumps(seconds, indent=1, sort_keys=True).encode())
    return {"by": "time", "files": len(seconds), "from": suites[:5]}


def split_text(settings: dict, balance: dict | None) -> str:
    if balance:
        return (f"Its shards are balanced by time, from {balance['files']} files' times in earlier suites "
                f"(newest {balance['from'][0]}).")
    if settings.get("balance") == "time":
        return "Its shards are vitest's own split: no earlier suite's times here yet. The next suite balances by time."
    return "Its shards are vitest's own split."


def extra_branch_heads(repo: Path, names: list) -> dict:
    """Each branch the suite's tests read by name (T098), at its head on the laptop. The bundle carries them, and the
    job makes each a local branch, as the laptop's checkout has it. A branch this checkout lacks is refused before
    anything is sent: the tests that read it would fail on the laptop too."""
    heads = {}
    for name in names:
        try:
            heads[name] = run_git(repo, "rev-parse", "--verify", "-q", f"refs/heads/{name}")
        except GitError:
            raise SuiteRefused(f"gate_suite extra_branches names {name}, and this checkout has no branch {name}. "
                               "Fetch it, or take it out of sdd-cloud.yaml.") from None
    return heads


def new_suite_id(feature_id: str) -> str:
    """F-NNN-<UTC time>-<4 hex>, the form of a run id, so a feature's suites sort by when they started."""
    return f"{feature_id}-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%S}-{secrets.token_hex(2)}"


# One task of the job ----------------------------------------------------------------------------------

def run_task(store, work: Path, environ: dict) -> str:
    """The sdd-gate-suite job's work for the task Cloud Run says this is. Returns a line for the log."""
    suite_id = environ["SDD_GATE_SUITE"]
    index, count = int(environ.get("CLOUD_RUN_TASK_INDEX", "0")), int(environ.get("CLOUD_RUN_TASK_COUNT", "1"))
    request = json.loads(store.read(f"{gate_suite_folder(suite_id)}/request.json")[0])
    folder = gate_suite_task_folder(suite_id, index)
    part, shard = task_part(index, request["shards"])
    result = {"suite": suite_id, "task": index, "task_count": count, "part": part, "shard": shard,
              "shards": request["shards"], "commit": request["head"],
              "execution": environ.get("CLOUD_RUN_EXECUTION", "local"),
              "attempt": int(environ.get("CLOUD_RUN_TASK_ATTEMPT", "0")), "started_at": now_text()}
    store.put_bytes(f"{folder}/started.json", json.dumps(result).encode())
    began, log = time.monotonic(), []
    if part == "spare":
        log.append(f"task {index} of {count}: this suite needs {request['shards'] + 1} tasks, so nothing to do\n")
        outcome = {"exit_code": 0}
    else:
        work = Path(work)
        repo, bundle = restore_feature(store, work, request)
        watch = TaskWatch(store, folder, repo, work / "progress.jsonl", began, request.get("deadline_minutes"),
                          credential_values(environ))
        env = keep_only(dict(environ), None)   # spec FR-60: no Claude credential reaches the suite
        env["SDD_GATE_PROGRESS"] = str(watch.progress_file)
        with stop_signal_noted(watch):
            if part == "unit":
                outcome = run_unit_shard(store, folder, request, shard, repo, env, work, log, watch)
            else:
                outcome = run_checks(request, repo, bundle, env, work, log, watch)
    store.put_bytes(f"{folder}/log.txt", redact_text("".join(log), credential_values(environ)).encode())
    result.update(outcome, finished_at=now_text(), seconds=round(time.monotonic() - began), log=f"{folder}/log.txt")
    store.put_bytes(f"{folder}/result.json", json.dumps(result, indent=2).encode())
    return f"task {index} ({describe_part(part, shard, request['shards'])}) of {suite_id}: exit {result['exit_code']}"


def restore_feature(store, work: Path, request: dict) -> tuple[Path, Path]:
    """A checkout of the head commit from the feature's bundle, and the bundle (gitleaks scans it)."""
    work.mkdir(parents=True, exist_ok=True)
    bundle, repo = work / "feature.bundle", work / "feature"
    store.get_file(f"{gate_suite_folder(request['suite'])}/feature.bundle", bundle)
    run_git(work, "clone", "-q", "--branch", request["branch"], str(bundle), str(repo))
    run_git(repo, "checkout", "-q", "--detach", request["head"])
    for name, head in request.get("extra_branches", {}).items():   # T098: as the laptop's checkout has them
        run_git(repo, "branch", "-f", name, head)
    return repo, bundle


def shell(command: str, repo: Path, env: dict, log: list, watch: TaskWatch | None = None) -> int | None:
    """Run one of the suite's commands with bash, keep what it printed, and return its exit code. With a watch (T097),
    the command can be stopped at the task's deadline or by Cloud Run's SIGTERM: then it returns None, and
    `watch.stopped` says why. Meanwhile the watch uploads the task's progress and log while they change."""
    log.append(f"$ {command}\n")
    if watch is None:
        done = subprocess.run(["bash", "-c", command], cwd=repo, env=env, capture_output=True, text=True)
        log.append(done.stdout + done.stderr + f"(exit {done.returncode})\n")
        return done.returncode
    output = watch.progress_file.with_name("command-output.txt")
    with open(output, "w") as printed:
        # Its own process group, so a stop reaches vitest's workers and anything a test started.
        running = subprocess.Popen(["bash", "-c", command], cwd=repo, env=env, stdout=printed,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        code = wait_watched(running, watch, log, output)
    text = output.read_text(errors="replace")
    log.append(text + (f"(exit {code})\n" if code is not None else f"(stopped: {watch.stopped})\n"))
    return code


def wait_watched(running: subprocess.Popen, watch: TaskWatch, log: list, output: Path) -> int | None:
    """Wait for the command, checking every CHECK_SECONDS whether to stop it, and uploading what it has done."""
    while True:
        try:
            return running.wait(timeout=CHECK_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        if watch.should_stop():
            stop_group(running)
            return None
        watch.upload_if_due("".join(log) + output.read_text(errors="replace"))


def stop_group(running: subprocess.Popen) -> None:
    """SIGTERM to the command's process group, then SIGKILL to whatever is left after STOP_GRACE_SECONDS."""
    for signal_number in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(running.pid, signal_number)
        except ProcessLookupError:
            return
        try:
            running.wait(timeout=STOP_GRACE_SECONDS)
            if signal_number == signal.SIGTERM:
                os.killpg(running.pid, signal.SIGKILL)   # the leader is gone; its workers may not be
            return
        except subprocess.TimeoutExpired:
            continue
        except ProcessLookupError:
            return


class TaskWatch:
    """What a task checks while its commands run (T097): its deadline, Cloud Run's stop signal, and when to upload its
    progress and log. A task killed outright (out of memory, or past the job's timeout) runs no code at the end, so
    what it last uploaded is what the report can say about it."""

    def __init__(self, store, folder: str, repo: Path, progress_file: Path, began: float, deadline_minutes,
                 credentials: list):
        self.store, self.folder, self.repo, self.progress_file = store, folder, repo, progress_file
        self.ends_at = None if deadline_minutes is None else began + float(deadline_minutes) * 60
        self.deadline_minutes, self.credentials = deadline_minutes, credentials
        self.signalled = False
        self.stopped: str | None = None      # "deadline" or "SIGTERM", once a command has been stopped
        self.last_upload: float | None = None
        self.uploaded: tuple | None = None
        self.heard: list[str] = []           # one line per upload, kept for the log

    def should_stop(self) -> bool:
        if self.signalled:
            self.stopped = "SIGTERM"
        elif self.ends_at is not None and time.monotonic() >= self.ends_at:
            self.stopped = "deadline"
        return self.stopped is not None

    def progress(self) -> dict:
        return {**read_progress(self.progress_file, self.repo), "at": now_text(), "memory": memory_in_use()}

    def upload_if_due(self, log_text: str) -> None:
        """Upload the progress and the log when they changed since the last upload, at most every UPLOAD_SECONDS.
        The progress is evidence about the run, never part of it: an upload that fails is noted and the run goes on."""
        progress = read_progress(self.progress_file, self.repo)
        state = (json.dumps(progress, sort_keys=True), len(log_text))
        now = time.monotonic()
        if state == self.uploaded or (self.last_upload is not None and now - self.last_upload < UPLOAD_SECONDS):
            return
        progress = {**progress, "at": now_text(), "memory": memory_in_use()}
        line = progress_line(progress)
        print(line, flush=True)   # Cloud Logging keeps it even if the bucket does not
        self.heard.append(line + "\n")
        try:
            self.store.put_bytes(f"{self.folder}/progress.json", json.dumps(progress, indent=2).encode())
            self.store.put_bytes(f"{self.folder}/log.txt",
                                 redact_text(log_text + "".join(self.heard), self.credentials).encode())
        except Exception as error:   # noqa: BLE001 - any failure of an upload must not end the run
            print(f"sdd-cloud gate suite: could not upload progress: {error}", flush=True)
        self.uploaded, self.last_upload = state, now


@contextmanager
def stop_signal_noted(watch: TaskWatch):
    """While the task runs its commands, Cloud Run's SIGTERM is noted, not fatal: the watch then stops the command
    and the task stores what it has. As PID 1 in a container, Python would otherwise ignore SIGTERM altogether."""
    def note(signal_number, frame):
        watch.signalled = True
    previous = signal.signal(signal.SIGTERM, note)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def read_progress(progress_file: Path, repo: Path) -> dict:
    """The progress reporter's lines (vitest_progress.mjs) as {planned, files, running}: the shard's planned files
    (None when the reporter wrote none), each finished file as `files_from_report` gives it, and the files started and
    not finished, with when each started."""
    planned, started, finished = None, {}, {}
    lines = progress_file.read_text(errors="replace").splitlines() if progress_file.exists() else []
    root = Path(repo).resolve()
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:   # a line cut short when the process was killed
            continue
        if event.get("event") == "planned":
            planned = [os.path.relpath(name, root) for name in event["files"]]
        elif event.get("event") == "started":
            started[os.path.relpath(event["file"], root)] = event["at"]
        elif event.get("event") == "finished":
            name = os.path.relpath(event["file"], root)
            failed = ["no test names: the shard ended before vitest's report; see the task's log"] \
                if event["state"] == "failed" else []
            finished[name] = {"file": name, "status": event["state"], "seconds": event["seconds"], "failed": failed}
    running = [{"file": name, "since": at} for name, at in started.items() if name not in finished]
    return {"planned": planned, "files": list(finished.values()), "running": running}


def progress_line(progress: dict) -> str:
    """One line for the log: how far the shard has got, what is running, and the container's memory."""
    planned = progress["planned"]
    counted = f"{len(progress['files'])} of {len(planned)}" if planned is not None else f"{len(progress['files'])}"
    running = ", ".join(item["file"] for item in progress["running"]) or "none"
    return (f"progress at {progress['at']}: {counted} files finished; running: {running}; "
            f"memory: {memory_text(progress.get('memory'))}")


def memory_in_use(cgroup: Path = CGROUP) -> dict | None:
    """The container's memory in GiB from cgroup v2 (used, limit, peak), or None where there is no cgroup v2."""
    def gib(name: str):
        path = cgroup / name
        if not path.exists():
            return None
        value = path.read_text().strip()
        return None if value == "max" else round(int(value) / GIB, 1)
    if not (cgroup / "memory.current").exists():
        return None
    return {"used_gib": gib("memory.current"), "limit_gib": gib("memory.max"), "peak_gib": gib("memory.peak")}


def memory_text(memory: dict | None) -> str:
    if not memory:
        return "not known"
    limit = f" of {memory['limit_gib']} GiB" if memory["limit_gib"] is not None else " GiB"
    peak = f", peak {memory['peak_gib']} GiB" if memory["peak_gib"] is not None else ""
    return f"{memory['used_gib']}{limit}{peak}"


def run_unit_shard(store, folder: str, request: dict, shard: int, repo: Path, env: dict, work: Path, log: list,
                   watch: TaskWatch) -> dict:
    """Install the packages, then run this task's shard. vitest's own report is kept as evidence. Without it (the
    shard was stopped, or vitest died), the progress reporter's lines say which files ran and which did not (T097)."""
    code = shell(request["setup"], repo, env, log, watch)
    if code != 0:
        return {"exit_code": code, "step": "setup", "files": None, **stop_fields(watch)}
    report = work / "report.json"
    command = unit_command(request["unit"], shard, request["shards"], str(report))
    if request.get("balance"):
        command += f" --config {balance_by_time(store, request, repo, work, env)}"
    code = shell(f"{command} --reporter={PROGRESS_REPORTER}", repo, env, log, watch)
    progress = watch.progress()
    log.append("".join(watch.heard))
    if code is None or not report.exists():
        log.append(progress_line(progress) + "\n")
        known = {key: progress[key] for key in ("planned", "files", "running", "memory")}
        return {"exit_code": code, "step": "unit", "vitest_report": False, **known, **stop_fields(watch)}
    store.put_file(f"{folder}/report.json", report)
    return {"exit_code": code, "step": "unit", "vitest_report": True, "files": files_from_report(report, repo),
            "planned": progress["planned"], "running": [], "memory": progress["memory"]}


def balance_by_time(store, request: dict, repo: Path, work: Path, env: dict) -> str:
    """T100: fetch the earlier times for the balancing sequencer and write its configuration into the checkout.
    Returns the configuration's path, relative to the checkout, for `--config`."""
    times = work / "timings.json"
    store.get_file(f"{gate_suite_folder(request['suite'])}/timings.json", times)
    env["SDD_GATE_TIMINGS"] = str(times)
    return str(write_balancing_config(repo).relative_to(repo))


def write_balancing_config(repo: Path) -> Path:
    """The balancing configuration in the checkout's node_modules (ignored by git), importing the repository's own
    configuration when the checkout has one."""
    found = next((name for name in REPOSITORY_CONFIGS if (repo / name).exists()), None)
    line = f'import repositoryConfig from "../../{found}";' if found else "const repositoryConfig = {};"
    target = repo / BALANCED_CONFIG_IN_CHECKOUT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(BALANCED_CONFIG.read_text().replace("\n// REPOSITORY CONFIG\n", f"\n{line}\n", 1))
    return target


def stop_fields(watch: TaskWatch) -> dict:
    """What a result says about a stop: why, and the deadline it had."""
    if watch.stopped is None:
        return {}
    return {"stopped": watch.stopped, "deadline_minutes": watch.deadline_minutes}


def files_from_report(report: Path, repo: Path) -> list[dict]:
    """Each test file in vitest's JSON report: its path in the repository, result, seconds and failed tests."""
    root = Path(repo).resolve()
    return [{"file": os.path.relpath(item["name"], root), "status": item["status"],
             "seconds": round((item["endTime"] - item["startTime"]) / 1000, 1), "failed": failed_tests(item)}
            for item in json.loads(report.read_text())["testResults"]]


def failed_tests(item: dict) -> list[str]:
    """The failed tests' full names. A file that failed before any test ran has only a message."""
    names = [test["fullName"] for test in item.get("assertionResults", []) if test["status"] == "failed"]
    if names or item["status"] != "failed":
        return names
    return [(item.get("message") or "the file failed before any test ran").splitlines()[0]]


def run_checks(request: dict, repo: Path, bundle: Path, env: dict, work: Path, log: list,
               watch: TaskWatch | None = None) -> dict:
    """Spec FR-60: gitleaks over merge base..head, with the merge base's own config so the feature
    cannot change the rules it is checked by; then install the packages and run the browser specs."""
    revisions = f"{request['merge_base']}..{request['head']}"
    scan = work / "scan"
    scan.mkdir()
    rules = scan_config(repo, request["merge_base"], scan)
    findings = [finding.as_dict() for finding in scan_commits(bundle, revisions, rules, scan, {})]
    log.append(f"gitleaks over {revisions}: {len(findings)} finding(s)\n")
    checked = {"gitleaks_range": revisions, "findings": findings, "specs": request["specs"]}
    code = shell(request["setup"], repo, env, log, watch)
    if code != 0:
        return {**checked, "exit_code": code, "step": "setup", **(stop_fields(watch) if watch else {})}
    specs = " ".join(shlex.quote(spec) for spec in request["specs"])
    code = shell(request["browser"].replace("{specs}", specs), repo, env, log, watch)
    return {**checked, "exit_code": code, "step": "browser", **(stop_fields(watch) if watch else {})}


# Joining the results (the laptop) -----------------------------------------------------------------------

def suite_report(store, suite_id: str, now: dt.datetime | None = None) -> dict:
    """Every task's result, joined, with the verdict (spec FR-59) and the evidence (FR-60). `now` decides which tasks
    with no result are still within their time (T099); it is the present unless a test says otherwise."""
    request = read_json(store, f"{gate_suite_folder(suite_id)}/request.json")
    if request is None:
        raise SuiteRefused(f"there is no gate suite {suite_id} in the bucket.")
    shards = request["shards"]
    now = now or dt.datetime.now(dt.timezone.utc)
    began = suite_began(store, suite_id, request)
    tasks = [task_state(store, suite_id, index, request, now, began) for index in range(shards + 1)]
    counts = {task["task_count"] for task in tasks if task.get("task_count")}
    for task in tasks:   # a job with too few tasks never starts the rest: they are not waiting
        if task["state"] == "waiting" and counts and task["task"] >= min(counts):
            task["state"] = "not started"
    files = sorted(({**item, "shard": task["shard"]} for task in tasks for item in task.get("files") or []),
                   key=lambda item: item["file"])
    missing = files_with_no_result(tasks)
    checks = tasks[-1]
    finished = [task["finished_at"] for task in tasks if task["state"] == "reported"]
    return {
        "suite": suite_id, "feature": request["feature"], "branch": request["branch"], "commit": request["head"],
        "merge_base": request["merge_base"], "base_branch": request["base_branch"], "shards": shards,
        "verdict": verdict(tasks, missing), "started_at": began or request["started_at"],
        "last_finished_at": max(finished, default=None),
        "wall_minutes": minutes_between(began or request["started_at"], max(finished, default=None)),
        "tasks": tasks, "files": files, "no_result": missing,
        "known_cloud_failures": known_cloud_failures(files, request),
        "slowest": sorted(files, key=lambda item: -item["seconds"])[:SLOWEST_SHOWN],
        "gitleaks_range": f"{request['merge_base']}..{request['head']}", "findings": checks.get("findings", []),
        "specs": request["specs"], "notes": notes(tasks, shards) + known_but_passed(files, request),
        "train": request.get("train"),
        "try_again_after": max((task["has_until"] for task in tasks if still_running(task)), default=None),
    }


def suite_began(store, suite_id: str, request: dict) -> str | None:
    """When the suite's job was started: when it was sent, or, for a suite that waited in the queue for free vCPU
    (T080), when the dispatcher started it. None while it still waits there."""
    queued = read_json(store, gate_suite_queue_key(suite_id))
    return request["started_at"] if queued is None else queued.get("started_at")


def task_state(store, suite_id: str, index: int, request: dict, now: dt.datetime, began: str | None) -> dict:
    """The task's result, or what is known when it has none: whether it started, and whether it is still within its
    time (T099): `running` (started) or `waiting` (not started yet), until `has_until`. A suite still in the queue
    (`began` None, T080) is waiting with no limit; a person looks again after QUEUED_RECHECK_MINUTES."""
    shards = request["shards"]
    folder = gate_suite_task_folder(suite_id, index)
    result = read_json(store, f"{folder}/result.json")
    if result is not None:
        return {**result, "state": "reported"}
    part, shard = task_part(index, shards)
    started = read_json(store, f"{folder}/started.json")
    progress = read_json(store, f"{folder}/progress.json") if started else None
    if not started and began is None:   # T080: still in the queue
        has_until = (now + dt.timedelta(minutes=QUEUED_RECHECK_MINUTES)).isoformat(timespec="seconds")
    else:
        since = started["started_at"] if started else began
        has_until = (dt.datetime.fromisoformat(since) + dt.timedelta(minutes=time_allowed(request))).isoformat(timespec="seconds")
    within = now < dt.datetime.fromisoformat(has_until)
    state = {"task": index, "part": part, "shard": shard, "shards": shards,
             "state": ("running" if within else "started") if started else ("waiting" if within else "not started"),
             "started_at": (started or {}).get("started_at"), "attempt": (started or {}).get("attempt", 0),
             "task_count": (started or {}).get("task_count"), "has_until": has_until}
    if not started and began is None:   # T080
        state.update(queued=True, minutes_allowed=time_allowed(request))
    if progress:   # what the task last uploaded before it went quiet (T097)
        state.update(planned=progress["planned"], files=progress["files"], running=progress["running"],
                     memory=progress.get("memory"), last_heard_at=progress["at"])
    return state


def time_allowed(request: dict) -> float:
    """Minutes a task has to report, from when it started (T099)."""
    deadline = request.get("deadline_minutes")
    return deadline + STORE_MINUTES if deadline else TASK_TIMEOUT_MINUTES


def still_running(task: dict) -> bool:
    return task["state"] in ("running", "waiting")


def ended_early(task: dict) -> bool:
    """The task's command did not run to its end: it was stopped, or a shard ended without vitest's report (T097).
    Its exit code then says nothing about the tests; its files with no result make the suite incomplete."""
    no_report = task["part"] == "unit" and task.get("step") == "unit" and not task.get("vitest_report",
                                                                                         task.get("files") is not None)
    return bool(task.get("stopped")) or no_report


def known_cloud_failures(files: list, request: dict) -> list:
    """The failed files that the settings name as failing only in the cloud job (T101), each with why. They still
    fail the suite: shown apart so a person reads the other failures first, and runs these on the laptop."""
    why = {item["file"]: item["why"] for item in request.get("known_cloud_failures", [])}
    return [{**item, "why": why[item["file"]]} for item in files if item["status"] == "failed" and item["file"] in why]


def known_but_passed(files: list, request: dict) -> list:
    passed = {item["file"] for item in files if item["status"] == "passed"}
    return [f"{item['file']} is listed as a known cloud failure and passed: take it off known_cloud_failures"
            for item in request.get("known_cloud_failures", []) if item["file"] in passed]


def task_failed(task: dict) -> bool:
    if task.get("findings") or any(item["status"] == "failed" for item in task.get("files") or []):
        return True
    return task["state"] == "reported" and task["exit_code"] != 0 and not ended_early(task)


def verdict(tasks: list[dict], missing: list[dict]) -> str:
    """Spec FR-59: `running` while a task with no result is within its time (T099); then `failed` if anything
    failed, in a task that reported or in what a quiet task last uploaded; otherwise `incomplete` if a task has no
    result, a shard has no file list or ended early, or a file has no result; `passed` only when every task reported
    and nothing failed."""
    reported = [task for task in tasks if task["state"] == "reported"]
    if any(still_running(task) for task in tasks):   # T099: what failed so far is in the report, not yet a verdict
        return "running"
    if any(task_failed(task) for task in tasks):
        return "failed"
    if (len(reported) < len(tasks) or missing or any(ended_early(task) for task in reported)
            or any(task["part"] == "unit" and task.get("files") is None for task in reported)):
        return "incomplete"
    return "passed"


def files_with_no_result(tasks: list[dict]) -> list[dict]:
    """Each shard's planned files that have no result, and whether each was running when the shard stopped or was
    last heard from (T097). A shard that wrote no plan (an older image) adds none: its notes say what is known."""
    missing = []
    for task in tasks:
        if task["part"] != "unit" or not task.get("planned"):
            continue
        done = {item["file"] for item in task.get("files") or []}
        running = {item["file"] for item in task.get("running") or []}
        missing += [{"file": name, "shard": task["shard"], "task": task["task"], "running": name in running}
                    for name in task["planned"] if name not in done]
    return sorted(missing, key=lambda item: item["file"])


def notes(tasks: list[dict], shards: int) -> list[str]:
    """What a person needs to know about tasks that did not report, or a job with too few tasks."""
    lines = []
    for task in tasks:
        name = f"task {task['task']} ({describe_part(task['part'], task['shard'], shards)})"
        retry = " (Cloud Run's retry of it)" if task.get("attempt") else ""
        if task["state"] == "waiting" and task.get("queued"):   # T080
            lines.append(f"{name}: waiting in the queue for free vCPU; it has {task['minutes_allowed']:g} minutes from "
                         "when the dispatcher starts it")
        elif task["state"] == "waiting":
            lines.append(f"{name}: waiting to start; it has until {task['has_until']}")
        elif task["state"] == "not started":
            lines.append(f"{name}: no result: it has not started")
        elif task["state"] == "running":
            lines.append(f"{name}: still running: it started{retry} at {task['started_at']} and has until "
                         f"{task['has_until']}{last_heard(task)}")
        elif task["state"] == "started":
            lines.append(f"{name}: no result: it started{retry} at {task['started_at']} and should have reported by "
                         f"{task['has_until']} (it timed out, was killed, or crashed){last_heard(task)}")
        elif ended_early(task):
            lines.append(f"{name}: {how_it_ended(task)}, so {what_has_no_result(task)}")
        elif task["part"] == "unit" and task.get("files") is None:
            lines.append(f"{name}: no file list: vitest wrote no report (step {task.get('step')}, exit {task['exit_code']})")
    counts = {task["task_count"] for task in tasks if task["state"] == "reported"}
    if counts and min(counts) < shards + 1:
        lines.append(f"the job ran {min(counts)} tasks, and this suite needs {shards + 1}: set gate_suite_shards "
                     f"in the Terraform to {shards}, as in sdd-cloud.yaml")
    return lines


def how_it_ended(task: dict) -> str:
    if task.get("stopped") == "deadline":
        return f"stopped at its deadline, {task['deadline_minutes']:g} minutes after it started"
    if task.get("stopped") == "SIGTERM":
        return "stopped by Cloud Run (SIGTERM: the job's timeout, or the execution was cancelled)"
    killed = ", a kill, most often for memory" if task["exit_code"] in (137, -9) else ""
    return f"vitest ended without its report (exit {task['exit_code']}{killed})"


def where_it_was(task: dict) -> str:
    """How many of the shard's files have no result, and what was running, with the container's memory then."""
    without = len(task["planned"]) - len({item["file"] for item in task.get("files") or []} & set(task["planned"]))
    running = ", ".join(item["file"] for item in task.get("running") or []) or "nothing"
    return (f"{without} of its {len(task['planned'])} files have no result; running then: {running}; "
            f"memory then: {memory_text(task.get('memory'))}")


def what_has_no_result(task: dict) -> str:
    if task.get("planned") is not None:
        return where_it_was(task)
    if task["part"] == "checks":
        return "its browser specs have no result"
    return "its files are not known: vitest wrote no plan (an older image, or a vitest without the reporter hooks)"


def last_heard(task: dict) -> str:
    if not task.get("last_heard_at"):
        return ". It uploaded no progress"
    if task.get("planned") is None:
        return f"; last heard at {task['last_heard_at']}"
    return f"; last heard at {task['last_heard_at']}: {where_it_was(task)}"


def minutes_between(start: str, end: str | None) -> float | None:
    if end is None:
        return None
    return round((dt.datetime.fromisoformat(end) - dt.datetime.fromisoformat(start)).total_seconds() / 60, 1)


# The written report -----------------------------------------------------------------------------------

def report_text(report: dict) -> str:
    """The report as Markdown, for the coordinator and the person at the pr gate."""
    files, shards = report["files"], report["shards"]
    failed = [item for item in files if item["status"] == "failed"]
    known = report.get("known_cloud_failures") or []
    others = [item for item in failed if item["file"] not in {entry["file"] for entry in known}]
    apart = f" ({len(known)} of them a known cloud failure, listed apart)" if known else ""
    checks = report["tasks"][-1]
    wall = "not finished" if report["wall_minutes"] is None else f"{report['wall_minutes']} min"
    lines = [
        f"# Gate suite {report['suite']}: {report['verdict'].upper()}", "",
        f"- **Feature:** {report['feature']}, branch `{report['branch']}` at `{report['commit']}` (the commit tested)",
        f"- **Merge base:** `{report['merge_base']}` on `{report['base_branch']}`",
        *train_lines(report),
        f"- **Started:** {report['started_at']}; **last task finished:** {report['last_finished_at'] or 'none yet'}; "
        f"**wall time:** {wall} (NFR-16: {GOAL_MINUTES} min or less)",
        f"- **Unit and integration suite:** {len(files)} files in {shards} shards: {len(files) - len(failed)} passed, "
        f"{len(failed)} failed{apart}" + (f"; {len(report['no_result'])} more with no result" if report["no_result"] else ""),
        *([f"- **Still running:** try again after {report['try_again_after']}"] if report["try_again_after"] else []),
        f"- **gitleaks** over `{report['gitleaks_range']}`: {len(report['findings'])} finding(s)",
        f"- **Browser specs** ({checks_word(checks)}): {', '.join(report['specs'])}",
    ]
    if report["notes"]:
        lines += ["", "## Notes", ""] + [f"- {note}" for note in report["notes"]]
    lines += ["", "## Tasks", "", "| Task | Part | Result | Seconds | Log |", "|---|---|---|---|---|"]
    lines += [f"| {task['task']} | {describe_part(task['part'], task['shard'], shards)} | {task_word(task)} "
              f"| {task.get('seconds', '')} | {task.get('log', '')} |" for task in report["tasks"]]
    if others:
        lines += ["", "## Failed tests", ""] + [f"- `{item['file']}`: {name}" for item in others for name in item["failed"]]
    if known:
        lines += ["", "## Failed, known to fail only in the cloud job", "",
                  "Named in gate_suite.known_cloud_failures. They still fail the suite: run them on the laptop.", ""]
        lines += [f"- `{item['file']}` ({item['why']}): {name}" for item in known for name in item["failed"]]
    if report["no_result"]:
        lines += ["", "## Files with no result", "",
                  "In a shard that ended early or went quiet (see Notes). Running: it was running then.", ""]
        lines += [f"- `{item['file']}` (shard {item['shard']}): {'running' if item['running'] else 'not started'}"
                  for item in report["no_result"]]
    if report["findings"]:
        lines += ["", "## gitleaks findings", ""] + [f"- {item['rule']} in `{item['file']}` ({item['commit'][:12]})"
                                                     for item in report["findings"]]
    lines += ["", f"## Slowest {len(report['slowest'])} files", "", "| File | Seconds | Shard |", "|---|---|---|"]
    lines += [f"| `{item['file']}` | {item['seconds']} | {item['shard']} |" for item in report["slowest"]]
    lines += ["", "## Every file", "", "| File | Result | Seconds | Shard |", "|---|---|---|---|"]
    lines += [f"| `{item['file']}` | {item['status']} | {item['seconds']} | {item['shard']} |" for item in files]
    lines += ["", "Each task's log is in the state bucket, at the path in the Tasks table, and next to this report as "
                  "task-<n>/log.txt once `--report` has brought it back (with a shard's vitest report, task-<n>/report.json)."]
    return "\n".join(lines) + "\n"


def train_lines(report: dict) -> list:
    """For a train car (FR-63): what the commit tested holds besides the feature."""
    train = report.get("train")
    if not train:
        return []
    earlier = train["features"][:train["car"] - 1]
    on_top = f"on top of {', '.join(earlier)}" if earlier else "with the base merged in"
    return [f"- **Merge train:** {train['train']}, car {train['car']} of {len(train['features'])}: {report['feature']} "
            f"{on_top}. Whether it counts for {report['feature']}'s gate: `sdd-cloud train --report {train['train']}`"]


def task_word(task: dict) -> str:
    if still_running(task):
        return f"{task['state']}, until {task['has_until']}"
    if task["state"] != "reported":
        return f"no result ({task['state']})"
    if task.get("stopped"):
        return f"stopped ({task['stopped']}) at {task['step']}"
    return f"exit {task['exit_code']}" + (f" at {task['step']}" if task["exit_code"] and task.get("step") else "")


def checks_word(checks: dict) -> str:
    if checks["state"] != "reported":
        return task_word(checks)
    if checks.get("stopped"):
        return task_word(checks)
    return f"exit {checks['exit_code']}" if checks.get("step") == "browser" else f"not run: {task_word(checks)}"


def latest_suite(store, feature_id: str) -> str:
    """The feature's newest suite. Suite ids start with the time, so the newest sorts last."""
    suites = sorted({key.split("/")[1] for key in store.list(f"gate-suite/{feature_id}-") if key.endswith("/request.json")})
    if not suites:
        raise SuiteRefused(f"there is no gate suite for {feature_id} in the bucket. Start one: sdd-cloud gate-suite {feature_id}")
    return suites[-1]


def show_report(repo: Path, feature_id: str, suite_id: str | None, store) -> str:
    """Join the suite's results, write the report for the coordinator, and say what it found."""
    suite_id = suite_id or latest_suite(store, feature_id)
    report = suite_report(store, suite_id)
    if report["feature"] != feature_id:
        raise SuiteRefused(f"gate suite {suite_id} is for {report['feature']}, not {feature_id}.")
    folder = Path(repo) / ".sdd" / "coordinator" / "gate-suite" / feature_id / suite_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.json").write_text(json.dumps(report, indent=2))
    (folder / "report.md").write_text(report_text(report))
    fetch_task_files(store, suite_id, report["tasks"], folder)
    failed = [item for item in report["files"] if item["status"] == "failed"]
    lines = [f"gate suite {suite_id}: {report['verdict']} at {report['commit'][:12]} "
             f"({len(report['files'])} files, {len(failed)} failed; {len(report['findings'])} gitleaks finding(s); "
             f"wall time {report['wall_minutes']} min)"]
    lines += [f"  {note}" for note in report["notes"]]
    if report["no_result"]:
        lines.append(f"  {len(report['no_result'])} files have no result: listed in the report")
    lines += [f"  slow: {item['file']} {item['seconds']} s" for item in report["slowest"][:5]]
    lines += [f"report: {folder / 'report.md'}", next_step(report)]
    return "\n".join(lines)


def fetch_task_files(store, suite_id: str, tasks: list, folder: Path) -> None:
    """Each task's files that the bucket holds, into task-<n>/ next to the report, so a failure can be read on the
    laptop (FR-60)."""
    for task in tasks:
        stored = gate_suite_task_folder(suite_id, task["task"])
        for name in TASK_FILES:
            key = f"{stored}/{name}"
            if key in store.list(key):
                target = folder / f"task-{task['task']}" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                store.get_file(key, target)


def next_step(report: dict) -> str:
    feature = report["feature"]
    if report["verdict"] == "running":
        return f"Next, after {report['try_again_after']}: sdd-cloud gate-suite {feature} --report {report['suite']}"
    if report.get("train"):
        return f"Next: whether this counts for {feature}'s pr gate: sdd-cloud train --report {report['train']['train']}"
    if report["verdict"] == "passed":
        return f"Next: cite this report at {feature}'s pr gate; it holds for commit {report['commit'][:12]} only."
    if report["verdict"] == "failed" and only_known_failures(report):
        files = " ".join(item["file"] for item in report["known_cloud_failures"])
        return (f"Next: only known cloud failures failed. Run them on the laptop and cite both reports at {feature}'s "
                f"pr gate: npx vitest run {files}")
    if report["verdict"] == "failed":
        return f"Next: read the failed tests and findings in the report; after the fix, sdd-cloud gate-suite {feature}"
    return f"Next: a task or file has no result past its time (see the notes); start a new suite: sdd-cloud gate-suite {feature}"


def only_known_failures(report: dict) -> bool:
    """Every failure is a known cloud failure: no other failed file, no gitleaks finding, and no failed task step."""
    known = {item["file"] for item in report.get("known_cloud_failures") or []}
    failed = {item["file"] for item in report["files"] if item["status"] == "failed"}
    steps_failed = any(task["state"] == "reported" and task["exit_code"] != 0 and not ended_early(task)
                       and not (task["part"] == "unit" and task.get("files")) for task in report["tasks"])
    return bool(known) and failed == known and not report["findings"] and not steps_failed


def now_text() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
