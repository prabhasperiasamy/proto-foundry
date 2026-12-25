#!/usr/bin/env python3
"""The job's command: run one driver action for one feature from the inputs in the bucket, then
put the results back (plan section 6; spec FR-13 to FR-19, FR-27, FR-30). With SDD_JOB_KIND set to
`dispatch` it is the `sdd-dispatch` job instead, which starts queued runs (dispatch.py; FR-37), with
`nightly` the `sdd-nightly` job, which runs the nightly suite (nightly.py; FR-40), and with
`coordinate` the `sdd-coordinate` job, which drafts a gate's decision (coordinate.py; FR-49).

It has steps 1 to 15 of plan section 6. Step 6 watches the stage while it runs: it copies the
stage log to Cloud Logging and writes a progress record and checkpoints (progress.py, FR-35,
FR-42, FR-45). Step 7 merges the refs the owner named before the stage (merge_refs.py, FR-33),
then installs the product's packages for a stage that builds or tests it. Step 8 runs the action;
a heavy stage ends early once its agent has stopped for a person (stop_watch.py). Step 10 classifies the
stage's result (outcome.py, FR-29), and step 9 retries a failed step once when time allows
(FR-31). Step 12 removes the credential from the outputs and scans them for secrets; a finding
sends them to quarantine (redact.py, FR-34). The job exits 0 for every classified result and 1
only for an infrastructure fault, so Cloud Run's single retry is used only for those (FR-30).
That second attempt never replaces a finished result (FR-32).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tools/sdd-cloud, for sdd_cloud

from sdd_cloud.actions import DESIGN_CHECK, RESOLVE_MERGE, WAVE_MERGE, driver_arguments  # noqa: E402
from sdd_cloud.backends import open_runner, open_store                             # noqa: E402
from sdd_cloud.backends.base import AlreadyExists, NotFound                         # noqa: E402
from sdd_cloud.claude_settings import (RepositorySettingsIgnored, check_repository_settings_apply,  # noqa: E402
                                       trust_repository)
from sdd_cloud.config import DEFAULT_SLOTS                                         # noqa: E402
from sdd_cloud.coordinate import draft_to_decide, write_draft                      # noqa: E402
from sdd_cloud.coordinator_pass import run_every_pass                              # noqa: E402
from sdd_cloud.credentials import keep_only, mode_in                               # noqa: E402
from sdd_cloud.delegated import decide_in_cloud, hold_feature, use_owner_calendar  # noqa: E402
from sdd_cloud.dispatch import dispatch                                            # noqa: E402
from sdd_cloud.events import publish                                               # noqa: E402
from sdd_cloud.gate_suite import run_task                                         # noqa: E402
from sdd_cloud.design_check import check_design, queue_if_due                    # noqa: E402
from sdd_cloud.github_push import PushRefused, push_wave                         # noqa: E402
from sdd_cloud.gitops import GitError, commit_wip, create_bundle, run_git, tree_hash  # noqa: E402
from sdd_cloud.intake import draft_from_intent, restore_for_intake                # noqa: E402
from sdd_cloud.layout import (attempt_folder, dispatch_settings_key, feature_branch, input_folder,  # noqa: E402
                              quarantine_folder, result_key)
from sdd_cloud.lease import LeaseError, move_lease, read_lease, release_lease      # noqa: E402
from sdd_cloud.manifest import download_with_manifest, sha256_file, upload_with_manifest  # noqa: E402
from sdd_cloud.nightly import run_nightly                                         # noqa: E402
from sdd_cloud.merge_refs import (Conflict, add_conflict_to_feedback, files_with_markers,  # noqa: E402
                                  merge_in_progress, merge_ref)
from sdd_cloud.engine_lock import engine_record  # noqa: E402
from sdd_cloud.outcome import (STATUS_CHECK, Outcome, classify, laptop_steps, run_environment,  # noqa: E402
                               stop_notes)
from sdd_cloud.progress import StageWatch, intervals_from, withdraw_progress      # noqa: E402
from sdd_cloud.redact import (Finding, ScanError, credential_values, redact_fields, redact_file,  # noqa: E402
                              redact_text, scan_archive, scan_commits, scan_config)
from sdd_cloud.repositories import open_job_store, registered_repositories, repository_store  # noqa: E402
from sdd_cloud.retries import requeue                                            # noqa: E402
from sdd_cloud.starter import start_pass                                          # noqa: E402
from sdd_cloud.state_archive import TO_JOB, TO_LAPTOP, FeatureState, pack_state, unpack_state  # noqa: E402
from sdd_cloud.stop_watch import PersonNeeded, StopWatch                          # noqa: E402
from sdd_cloud.wave_catch_up import (CatchUpStopped, after_stage, bring_newest_wave, catch_up,  # noqa: E402
                                     claude_resolver, hold_after_catch_up, is_wave_run, queue_resolve_merge,
                                     queue_resumed_stage, read_resolve_record, stop_reason)
from sdd_cloud.wave_merge import WaveMergeStopped, merge_into_wave                # noqa: E402

# Where the image keeps its pinned copy of the SDD package (spec FR-02).
DEFAULT_PACKAGE_DIR = "/opt/sdd-cloud/sdd-package"

# Cloud Run's form for a timeout, which Terraform passes as SDD_TASK_TIMEOUT: seconds and "s".
TIMEOUT_FORM = re.compile(r"^([0-9]+)s$")

# The install the build loop's test command starts with. The image's npm cache (FR-03) means it
# fetches little; package scripts run, as they do in that command.
PACKAGE_INSTALL = ("npm", "ci", "--no-audit", "--no-fund")
PACKAGE_LOCK = "package-lock.json"
PACKAGE_STEP = "package set-up"   # the step a failed install names in the result

# A heavy stage is checked this often for an agent that has stopped for a person (stop_watch.py).
WATCH_SECONDS = 60
# After Ctrl-C, how long the driver and the processes it started get to finish, and how long Spec
# Kit gets to record the run as paused, before the job goes on without them.
INTERRUPT_GRACE_SECONDS = 120


class InfrastructureError(Exception):
    """The job could not run the stage at all. Cloud Run may retry the task once."""


class StatusUnreadable(Exception):
    """`sdd status --json` failed, or did not list the feature, after the stage ran."""


class AnotherExecution(Exception):
    """The lease names a different execution: this run was started twice, and the other one has it."""


def main() -> int:
    """The job kind comes from SDD_JOB_KIND: `step` (the default) runs one stage, `dispatch` starts
    queued runs, `nightly` runs the nightly suite on the newest base (plan section 12), `coordinate`
    drafts a gate decision, `gate-suite` runs one task's part of a feature's gate suite (FR-59),
    `start` starts what is ready while `auto_start` is on (phase 6, FR-71), `requeue` checks a
    retry while `retry` is on (phase 6, FR-73), `push` copies a wave's branch to GitHub after a
    wave merge (phase 7, FR-89), and `pass` is the coordinator pass: the gate watch on a schedule
    (engine feature ENG-01, ENG1-FR-01)."""
    # Each line reaches Cloud Logging when it is printed. Python otherwise holds a job's output back
    # until the process ends, because it is not a terminal (T036: F-021's implement showed nothing).
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
    kind = os.environ.get("SDD_JOB_KIND", "step")
    if kind == "dispatch":
        return dispatch_job()
    if kind == "nightly":
        return nightly_job()
    if kind == "coordinate":
        return coordinate_job()
    if kind == "gate-suite":
        return gate_suite_job()
    if kind == "start":
        return start_job()
    if kind == "requeue":
        return requeue_job()
    if kind == "push":
        return push_job()
    if kind == "pass":
        return pass_job()
    return step_job()


def start_job() -> int:
    """The starter (starter.py), which the dispatcher starts while `auto_start` is on (phase 6,
    FR-71). A refusal is a result and exits 0; only a fault of the job itself exits 1, for Cloud
    Run's one retry, which takes over this execution's lock."""
    work = Path(os.environ.get("SDD_CLOUD_WORK", "/work"))
    use_owner_calendar()   # DLG-001 expires on a day in the owner's calendar, as for a delegated decision
    report = start_pass(open_job_store(), work, os.environ.get("CLOUD_RUN_EXECUTION", "local"))
    print(f"sdd-cloud start:\n{report.text()}")
    return 0


def push_job() -> int:
    """Phase 7, T164: the coordinator's `push` kind, which the dispatcher starts after a wave merge. Only
    the coordinator job has the GitHub App's key (T165). A refused push is a result: `status` shows its
    reason, the wave goes on in the bucket, and the job exits 0."""
    wave, work = os.environ["SDD_WAVE"], Path(os.environ.get("SDD_CLOUD_WORK", "/work"))
    store = open_job_store()
    try:
        said = push_wave(store, work, wave, dict(os.environ), int(time.time()))
    except (PushRefused, GitError, OSError, KeyError, ValueError) as error:   # OSError: the network, as urllib raises it
        publish(store, "push-refused", os.environ.get("SDD_FEATURE", wave), os.environ.get("SDD_RUN_ID"),
                os.environ.get("CLOUD_RUN_EXECUTION", "local"), {"wave": wave, "reason": str(error)})
        said = f"{wave}: not pushed: {error}"
    print(f"sdd-cloud push: {said}")
    return 0


def requeue_job() -> int:
    """The retry check (retries.py), which the dispatcher starts while `retry` is on (phase 6,
    FR-73). A run not retried is a result and exits 0; only a fault of the job itself exits 1, for
    Cloud Run's one retry, which finds the lease already moved if this attempt queued the retry."""
    run_id, feature_id = os.environ["SDD_RUN_ID"], os.environ["SDD_FEATURE"]
    work = Path(os.environ.get("SDD_CLOUD_WORK", "/work"))
    execution = os.environ.get("CLOUD_RUN_EXECUTION", "local")
    print(f"sdd-cloud requeue: {requeue(open_job_store(), feature_id, run_id, work, execution, driver_path)}")
    return 0


def gate_suite_job() -> int:
    """The `sdd-gate-suite` job, which `sdd-cloud gate-suite` starts (spec FR-59). Each of its tasks
    runs one part of the suite. A failed test is a result and exits 0; only a fault of the job itself
    exits 1, for Cloud Run's one retry of that task."""
    work = Path(os.environ.get("SDD_CLOUD_WORK", "/work"))
    print(f"sdd-cloud gate suite: {run_task(open_job_store(), work, dict(os.environ))}")
    return 0


def coordinate_job() -> int:
    """The `sdd-coordinate` job, which the dispatcher starts for a gate waiting in the cloud (spec
    FR-49). It writes a draft; in delegated mode it may then approve the gate (delegated.py, FR-50).
    With SDD_DECIDE=1 (phase 7, T157) it decides on the draft already written, once the gate suite
    the decision waited for has ended.
    A fault of the job itself exits 1, for Cloud Run's one retry; that retry keeps any draft the
    first attempt wrote, and leaves the decision to the owner."""
    run_id, feature_id, gate = os.environ["SDD_RUN_ID"], os.environ["SDD_FEATURE"], os.environ["SDD_GATE"]
    work = Path(os.environ.get("SDD_CLOUD_WORK", "/work"))
    execution = os.environ.get("CLOUD_RUN_EXECUTION", "local")
    store = open_job_store()
    if os.environ.get("SDD_DECIDE") == "1":   # phase 7, T157: the gate suite it waited for has ended
        drafted = draft_to_decide(store, feature_id, run_id, gate, work)
    else:
        def design_check_first(repo: Path, inputs: dict) -> str | None:   # phase 7, T167
            try:
                return queue_if_due(store, repo, inputs, gate, driver_path(repo, inputs), execution)
            except LeaseError as error:   # the owner pulled the feature meanwhile: nothing more to do
                return f"{feature_id}: no design check queued: {error}"
        drafted = write_draft(store, feature_id, run_id, gate, work, dict(os.environ), execution, first=design_check_first)
    print(f"sdd-cloud coordinate: {drafted.line}")
    if drafted.repo is not None:   # a draft written now; delegated mode may act on it (spec FR-50)
        driver = driver_path(drafted.repo, drafted.inputs)
        print(f"sdd-cloud coordinate: {decide_in_cloud(store, drafted, feature_id, run_id, gate, driver, execution)}")
    return 0


def nightly_job() -> int:
    """The `sdd-nightly` job, which Cloud Scheduler starts (spec FR-40). A failed suite is a result
    and exits 0; only a fault of the job itself exits 1, for Cloud Run's one retry."""
    work = Path(os.environ.get("SDD_CLOUD_WORK", "/work"))
    print(f"sdd-cloud nightly: {run_nightly(open_store(), work, dict(os.environ), os.environ.get('CLOUD_RUN_EXECUTION', 'local'))}")
    return 0


def pass_job() -> int:
    """The `sdd-pass` job, which Cloud Scheduler starts every pass_interval (ENG-01, ENG1-FR-01): the
    bucket's own keys, then each registered repository (ENG1-NFR-03). Without Cloud Run here (a folder
    store) the slots are counted from the leases, as `status` does. Exit 0 whatever it found: a pass never
    retries itself (ENG1-FR-09); Cloud Run's one retry is for a pass that died, and it runs under the same
    execution name, so it takes over the dead attempt's lock (0.3.1)."""
    runner = open_runner(os.environ["SDD_CLOUD_REGION"]) if os.environ.get("SDD_CLOUD_REGION") else None
    interval = os.environ.get("SDD_PASS_INTERVAL_MINUTES")
    run_every_pass(open_store(), runner, Path(os.environ.get("SDD_CLOUD_WORK", "/work")),
                   interval_minutes=int(interval) if interval else None,
                   execution=os.environ.get("CLOUD_RUN_EXECUTION", "local"))
    return 0


def dispatch_job() -> int:
    """The `sdd-dispatch` job, which Cloud Scheduler starts (spec FR-37). Terraform sets its region."""
    runner = open_runner(os.environ["SDD_CLOUD_REGION"])
    if runner is None:
        print("sdd-cloud dispatch: no Cloud Run here (a folder store), so nothing can be started", file=sys.stderr)
        return 1
    run_every_dispatch(open_store(), runner)
    return 0


def run_every_dispatch(store, runner, now: dt.datetime | None = None) -> str:
    """Phase 6, SC-11: one pass over the bucket's own queue, then one over each registered repository's.
    Slots are shared: every pass counts the step jobs' running executions, whichever repository started them."""
    reports = [run_dispatch(store, runner, now=now)]
    for name in registered_repositories(store):
        print(f"sdd-cloud dispatch: repository {name}")
        reports.append(run_dispatch(repository_store(store, name), runner, now=now))
    return "\n".join(reports)


def run_dispatch(store, runner, now: dt.datetime | None = None) -> str:
    """One dispatcher pass with the slot limits and the features open to coordination that `run`
    recorded (the plan's defaults, and no drafts, before any run)."""
    try:
        settings = json.loads(store.read(dispatch_settings_key())[0])
    except NotFound:
        settings = {}
    report = dispatch(store, runner, settings.get("slots") or DEFAULT_SLOTS, now=now,
                      coordinate_features=settings.get("coordinate") or [],
                      auto_start=settings.get("auto_start"), retry=settings.get("retry"),
                      vcpu=settings.get("vcpu")).text()
    print("sdd-cloud dispatch:")
    print(report)
    return report


def step_job() -> int:
    """One stage for one feature (plan section 6)."""
    started = time.monotonic()   # the task's clock, for the stage retry (FR-31)
    run_id, feature_id = os.environ["SDD_RUN_ID"], os.environ["SDD_FEATURE"]
    execution = os.environ.get("CLOUD_RUN_EXECUTION", "local")
    attempt = int(os.environ.get("CLOUD_RUN_TASK_ATTEMPT", "0")) + 1   # Cloud Run counts retries from 0
    work = Path(os.environ.get("SDD_CLOUD_WORK", "/work"))
    store = open_job_store()
    # For a crash: whether the job held the feature, where its log is, and the watch that checkpoints it.
    lease, repo, watch = None, None, None
    try:
        try:
            lease = start_lease(store, feature_id, run_id, execution, attempt)
        except AnotherExecution as other:
            print(f"sdd-cloud job: {other}; this execution ({execution}) runs nothing")
            return 0
        if store.list(result_key(feature_id, run_id)):
            hold_finished_run(store, lease, feature_id, run_id)
            return 0
        inputs = download_with_manifest(store, input_folder(feature_id, run_id), work / "inputs")
        if inputs["action"] == WAVE_MERGE:   # phase 7, FR-88: no driver stage; the feature goes into its wave
            return wave_merge_run(store, lease, inputs, work, execution, attempt)
        if inputs["action"] == RESOLVE_MERGE:   # phase 7, D26: no driver stage; a conflict with the wave
            return resolve_merge_run(store, lease, inputs, work, execution, attempt)
        if inputs["action"] == DESIGN_CHECK:   # phase 7, FR-98: no driver stage; the pictures against the screens
            return design_check_run(store, lease, inputs, work, execution, attempt)
        intake = inputs["action"] == "intake"   # phase 6, FR-65: drafts from an intent, no driver stage
        wave_run = not intake and is_wave_run(inputs)
        repo = (restore_for_intake if intake else restore)(inputs, work / "inputs", work / "repo")
        if wave_run:   # phase 7, D26: the stage starts from the wave's newest base
            bring_newest_wave(store, repo, inputs, work)
        env = job_environment(repo, inputs, execution)
        deny_laptop_only_scripts(inputs["settings"]["laptop_only"])
        apply_repository_settings(repo, env)
        driver = driver_path(repo, inputs)
        print(f"sdd-cloud job: {feature_id} run {run_id}, attempt {attempt}: {inputs['action']} ({inputs['stage']})")
        publish(store, "started", feature_id, run_id, execution, {"stage": inputs["stage"], "attempt": attempt})
        watch = start_watch(store, repo, inputs, env, execution, attempt)
        try:
            if intake:
                outcome, retry_used = draft_from_intent(repo, inputs, env, driver, stage_log(repo, feature_id)), False
            else:
                outcome, retry_used = merge_run_and_classify(repo, inputs, env, driver, work / "inputs", started)
        finally:   # however the stage ends, the rest of its log and a last record go out first
            watch.stop()
        finish(store, lease, repo, inputs, env, driver, execution, attempt, outcome, retry_used)
        if wave_run:
            catch_up_followed(store, repo, inputs, outcome, execution)
    except InfrastructureError as error:
        print(f"sdd-cloud job: infrastructure-error: {error}", file=sys.stderr)
        publish_quietly(store, "infrastructure-error", feature_id, run_id, execution, {"error": str(error)})
        return Outcome("infrastructure-error").exit_code()
    except Exception as error:   # a fault in the job's own code, such as F-034's (T036 finding 13)
        trace = traceback.format_exc()
        print(trace, file=sys.stderr)
        if lease is None:   # it never held the feature, so there is nothing to give back
            return Outcome("infrastructure-error").exit_code()
        return hand_back_after_crash(store, feature_id, run_id, execution, attempt, repo, watch, error, trace)
    return outcome.exit_code()   # step 15: 0 for every classified result (FR-30)


def wave_merge_run(store, lease, inputs: dict, work: Path, execution: str, attempt: int) -> int:
    """Phase 7, T160: the wave merge (wave_merge.py) for a feature the coordinator approved at its pr
    gate. Merged, the feature's lease is let go: the wave's base in the bucket holds it now. Stopped,
    the feature goes back as it was sent and is held, with the reason and the next command; the rest
    of the wave goes on (FR-92)."""
    feature_id, run_id = inputs["feature"], inputs["run_id"]
    environ = keep_only(dict(os.environ), mode_in(os.environ))   # one credential: `sdd advance` may finish the feature
    publish(store, "started", feature_id, run_id, execution, {"stage": inputs["stage"], "attempt": attempt})
    at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    try:
        report = merge_into_wave(store, inputs, work / "inputs", work, environ, at,
                                 driver_for=lambda repo: driver_path(repo, inputs))
    except WaveMergeStopped as stopped:
        detail = f"wave-merge stopped: {stopped}"
        give_back_as_sent(store, lease, feature_id, run_id, execution, attempt, "failed", detail, f"{detail}\n")
        held = hold_feature(store, feature_id, run_id, "wave-merge", detail, execution, where="its wave merge",
                            next_command=f"sdd-cloud pull {feature_id}, then merge it into {inputs['base_branch']} yourself")
        print(f"sdd-cloud job: {held}")
        return 0
    report = redact_text(report, credential_values(environ))
    try:
        store.create(result_key(feature_id, run_id), json.dumps({
            "attempt": attempt, "execution": execution, "result": "merged", "report": report}).encode())
    except AlreadyExists:   # an earlier attempt's result stands (FR-32)
        pass
    release_lease(store, move_lease(store, lease, "held", execution=execution, attempt=attempt))
    publish(store, "wave-merged", feature_id, run_id, execution, {"wave": inputs["base_branch"], "report": report})
    print(f"sdd-cloud job: {report}")
    return 0


def give_back_as_sent(store, lease, feature_id: str, run_id: str, execution: str, attempt: int, result: str,
                      detail: str, log_text: str, checkpoint: str | None = None) -> None:
    """Keep nothing from the run: write its log and a result that says the feature goes back as it
    was sent, and leave the lease `held`, so `pull` gives the feature back with its branch as sent."""
    credentials = credential_values(dict(os.environ))
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        files = {"log.txt": folder / "log.txt", "audit.jsonl": folder / "audit.jsonl"}
        files["log.txt"].write_text(log_text)
        files["audit.jsonl"].write_bytes(b"")
        redact_file(files["log.txt"], credentials)
        outputs = attempt_folder(feature_id, run_id, attempt)
        upload_with_manifest(store, outputs, files, redact_fields({
            "run_id": run_id, "feature": feature_id, "execution": execution, "attempt": attempt,
            "result": result, "detail": detail, "result_text": f"{result}: {detail}",
            "as_sent": True, "checkpoint": checkpoint,
            "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }, credentials))
    try:
        store.create(result_key(feature_id, run_id), json.dumps({
            "attempt": attempt, "execution": execution, "result": result, "outputs": outputs, "as_sent": True}).encode())
    except AlreadyExists:   # an earlier attempt's result stands (FR-32)
        pass
    move_lease(store, lease, "held", execution=execution, attempt=attempt)


def hand_back_after_crash(store, feature_id: str, run_id: str, execution: str, attempt: int,
                          repo: Path | None, watch: StageWatch | None, error: Exception, trace: str) -> int:
    """T036 finding 13 (overnight retrospective, item 3): the job's own code failed while it held
    the feature. Nothing from the stage is kept, because the job may have stopped half way through
    a commit or a merge. The job writes a result that says it crashed, with the stage log and the
    error, and leaves the lease `held`; `pull` then gives the feature back to the laptop with its
    branch as it was sent, and no person has to break the lease. Exit 0, because a retry would meet
    the same fault. If even this fails, exit 1: the dispatcher marks the lease failed, as before.
    If the stage had started, the job first writes one last checkpoint of the worktree, scanned like
    every checkpoint (item 7): `pull` fetches it, and a person decides whether to keep it."""
    crash = f"the job crashed: {type(error).__name__}: {error}"
    try:
        lease = read_lease(store, feature_id)
        if lease is not None and lease.data["state"] == "held":   # the result was written before the fault
            return 0
        if watch is not None:   # F-034 crashed after its whole stage had run: keep a copy of the work
            watch.safely("write a last checkpoint", watch.write_checkpoint)
        log = stage_log(repo, feature_id) if repo else None
        log_text = (log.read_text(errors="replace") if log and log.exists() else "") + f"\n==== {crash} ====\n{trace}"
        give_back_as_sent(store, lease, feature_id, run_id, execution, attempt, "infrastructure-error", crash,
                          log_text, checkpoint=watch.checkpoint if watch else None)
    except Exception as second:
        print(f"sdd-cloud job: could not give the feature back after the crash: {second}", file=sys.stderr)
        return 1
    publish_quietly(store, "infrastructure-error", feature_id, run_id, execution, {"error": crash, "as_sent": True})
    print(f"sdd-cloud job: {feature_id} {crash}; held for pull with its branch as it was sent (run {run_id})")
    return 0


def publish_quietly(store, kind: str, feature_id: str, run_id: str, execution: str, details: dict) -> None:
    """An event about a fault. Writing it must not hide the fault, so its own failure is only printed."""
    try:
        publish(store, kind, feature_id, run_id, execution, details)
    except Exception as error:   # the bucket itself may be what failed
        print(f"sdd-cloud job: the {kind} event could not be written: {error}", file=sys.stderr)


def event_kind(outcome: Outcome) -> str:
    """Spec FR-39: the event for a stage's result. `awaiting` is a gate reached."""
    return "gate" if outcome.result == "awaiting" else outcome.result


def start_lease(store, feature_id: str, run_id: str, execution: str, attempt: int):
    """Step 2: take the feature from `queued` to `running`, or carry on a retried attempt."""
    lease = read_lease(store, feature_id)
    if lease is None or lease.data["run_id"] != run_id:
        raise InfrastructureError(f"the lease for {feature_id} does not name run {run_id}")
    if lease.data["state"] == "queued":
        # The job's name lets the laptop ask Cloud Run about this execution (lease break, cancel).
        return move_lease(store, lease, "running", execution=execution, attempt=attempt,
                          job=os.environ.get("CLOUD_RUN_JOB", ""))
    if lease.data["state"] == "running":
        other = lease.data.get("execution")
        if other and other != execution:
            raise AnotherExecution(f"run {run_id} of {feature_id} belongs to execution {other}")
        return lease   # started by the dispatcher, or attempt 2 after a crash
    raise InfrastructureError(f"the lease for {feature_id} is {lease.data['state']}, not queued or running")


def hold_finished_run(store, lease, feature_id: str, run_id: str) -> None:
    """Spec FR-32: an earlier attempt wrote the run's result, then died before it moved the lease.
    Its result stands: this attempt runs nothing and only leaves the lease `held` for `pull`."""
    finished = json.loads(store.read(result_key(feature_id, run_id))[0])
    move_lease(store, lease, "held", execution=finished["execution"], attempt=finished["attempt"])
    print(f"sdd-cloud job: run {run_id} already has a result from attempt {finished['attempt']}; nothing to run")


def restore(inputs: dict, downloads: Path, repo: Path) -> Path:
    """Step 4: the repository on its base branch, the feature's worktree on its branch, and the
    driver state, with the worktree's tree checked against the laptop's."""
    run_git(downloads, "clone", "-q", "--branch", inputs["base_branch"], str(downloads / "repo.bundle"), str(repo))
    feature = FeatureState(repo, inputs["feature"], inputs["settings"]["worktree_ignored_keep"])
    if inputs["feature_head"]:
        branch = feature_branch(inputs["feature"])
        run_git(repo, "worktree", "add", "-q", "-b", branch, str(feature.worktree), f"origin/{branch}")
    unpack_state(downloads / "state.tar.gz", feature, TO_JOB)
    if inputs["feature_head"]:
        restored = tree_hash(feature.worktree, inputs["settings"]["snapshot_exclude"])
        if restored != inputs["tree_hash"]:
            raise InfrastructureError(f"restored tree {restored} differs from the laptop's {inputs['tree_hash']}")
    return repo


def job_environment(repo: Path, inputs: dict, execution: str) -> dict:
    """Step 5: the environment the driver runs in."""
    env = keep_only(dict(os.environ), mode_in(os.environ))   # one credential only (plan section 7.3)
    channel_env = inputs["settings"].get("browser_channel_env")   # sdd-cloud.yaml names the product's variable
    if channel_env:
        env.pop(channel_env, None)   # the tests then use Playwright's Chromium (spec Q14)
    name, email = inputs["git_identity"]
    env.update(
        SDD_CLOUD_JOB="1", SDD_HOME=str(repo), SDD_MANIFEST=str(repo / inputs["settings"]["manifest"]),
        SDD_AUDIT_FILE=f".sdd/audit.d/{execution}.jsonl", SDD_RUN_ENVIRONMENT=run_environment(execution, os.environ)["summary"],
        DISABLE_UPDATES="1", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email, GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email,
    )
    return env


def deny_laptop_only_scripts(patterns: list) -> None:
    """Step 5, spec FR-58: refuse the laptop-only scripts to the agent, in the job user's own Claude
    Code settings. Never in the repository's .claude/settings.json, and not through an environment
    variable, which the driver's agent.env could override. An empty list leaves the settings alone."""
    if not patterns:
        return
    settings_file = Path.home() / ".claude" / "settings.json"
    settings = json.loads(settings_file.read_text()) if settings_file.exists() else {}
    deny = settings.setdefault("permissions", {}).setdefault("deny", [])
    for pattern in patterns:
        rule = f"Bash(npm run {pattern})"
        if rule not in deny:
            deny.append(rule)
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    settings_file.write_text(json.dumps(settings, indent=2))


def apply_repository_settings(repo: Path, env: dict) -> None:
    """Step 5, spec FR-05: trust the restored repository as the laptop trusts its main checkout, so
    the repository's own .claude/settings.json applies; then check before the stage starts."""
    trust_repository(Path.home(), repo)   # the same home as deny_laptop_only_scripts
    try:
        check_repository_settings_apply(repo, env)
    except RepositorySettingsIgnored as error:
        raise InfrastructureError(str(error))


def driver_path(repo: Path, inputs: dict) -> Path:
    """The driver from the restored commit, or the image's pinned copy for a repository that has
    none (spec FR-02). The outcome records which one ran."""
    own = repo / inputs["settings"]["driver"]
    if own.exists():
        return own
    return Path(os.environ.get("SDD_PACKAGE_DIR", DEFAULT_PACKAGE_DIR)) / "tools" / "sdd.py"


def stop_notes_now(repo: Path, inputs: dict) -> set[str]:
    """The stop notes before the stage, so step 10 sees only the ones it added. A feature with no
    worktree yet gets one from the base branch, so the base's notes are the ones already there."""
    feature = FeatureState(repo, inputs["feature"], inputs["settings"]["worktree_ignored_keep"])
    return stop_notes(feature.worktree if feature.worktree.exists() else repo)


def start_watch(store, repo: Path, inputs: dict, env: dict, execution: str, attempt: int) -> StageWatch:
    """Step 6: start the progress thread for the stage about to run (progress.py)."""
    feature = FeatureState(repo, inputs["feature"], inputs["settings"]["worktree_ignored_keep"])
    watch = StageWatch(store, inputs, feature.worktree, stage_log(repo, inputs["feature"]), execution, attempt,
                       credential_values(env), intervals_from(os.environ))
    watch.start()
    return watch


def merge_run_and_classify(repo: Path, inputs: dict, env: dict, driver: Path, downloads: Path,
                           started: float) -> tuple[Outcome, bool]:
    """Steps 7 to 10: merge the refs the owner named, install the packages if the stage needs them,
    run the action, retry a failed step once if time allows, and classify. Returns the outcome and
    whether the stage retry was used."""
    notes_before = stop_notes_now(repo, inputs)
    if is_wave_run(inputs):   # phase 7, D26: the wave's newest base first; a conflict runs no stage
        caught = catch_up_first(repo, inputs, env, downloads)
        if caught:
            return caught, False
    conflict = merge_refs_first(repo, inputs)
    if conflict and inputs.get("merge_on_conflict", "stop") == "stop":
        put_back_as_it_arrived(repo, inputs, downloads)
        return Outcome("merge-conflict", conflict.ref, conflicting_files=conflict.files), False
    if needs_packages(inputs):
        install_failed = install_packages(repo, inputs, env)
        if install_failed:   # no agent works without them, so nothing runs and nothing is kept
            put_back_as_it_arrived(repo, inputs, downloads)
            return install_failed, False
    outcome, stage_seconds = run_and_classify(repo, inputs, env, driver, inputs["action"], notes_before)
    retry_used = stage_retry_allowed(outcome, stage_seconds, seconds_left(started, os.environ, time.monotonic()))
    if retry_used:
        outcome, _ = run_and_classify(repo, inputs, env, driver, "retry", notes_before)
    if conflict:
        outcome = finish_builder_merge(repo, inputs, downloads, conflict, outcome)
    return outcome, retry_used


def catch_up_first(repo: Path, inputs: dict, env: dict, downloads: Path) -> Outcome | None:
    """Phase 7, T161 (D26): merge the wave's newest base into the feature branch before the stage. A
    conflict, or a merge step that stopped, runs no stage and keeps nothing; once the result is written,
    catch_up_followed queues a resolve-merge run for a conflict and holds the feature for a stop."""
    try:
        conflict = catch_up(repo, inputs, env)
    except CatchUpStopped as stopped:
        put_back_as_it_arrived(repo, inputs, downloads)
        return Outcome("failed", stop_reason(inputs["base_branch"], stopped))
    if conflict is None:
        return None
    put_back_as_it_arrived(repo, inputs, downloads)
    return Outcome("merge-conflict", conflict.ref, conflicting_files=conflict.files)


def catch_up_followed(store, repo: Path, inputs: dict, outcome: Outcome, execution: str) -> None:
    """Phase 7, T161, T162: after a wave stage's result, what follows it in the cloud: the wave merge for a
    finished run, a resolve-merge run for a conflict with the wave, a hold for a stopped catch-up
    (wave_catch_up.after_stage). If the owner pulled the feature meanwhile, nothing is queued: the
    result stands for `pull`."""
    try:
        said = after_stage(store, repo, inputs, outcome, execution)
    except (LeaseError, WaveMergeStopped) as error:
        said = f"nothing queued after the result: {error}"
    if said:
        print(f"sdd-cloud job: {said}")


def resolve_merge_run(store, lease, inputs: dict, work: Path, execution: str, attempt: int) -> int:
    """Phase 7, T161: a resolve-merge run (wave_catch_up.py). Claude Code resolves the conflicts with the
    wave's newest base. The job keeps the merge only if no marker is left and no other file changed,
    then queues the stage the conflict stopped. Otherwise the feature goes back as it was sent, and the
    next attempt is queued, or the feature is held after G04's third."""
    feature_id, run_id, base = inputs["feature"], inputs["run_id"], inputs["base_branch"]
    downloads = work / "inputs"
    repo = restore(inputs, downloads, work / "repo")
    env = job_environment(repo, inputs, execution)
    deny_laptop_only_scripts(inputs["settings"]["laptop_only"])
    apply_repository_settings(repo, env)
    print(f"sdd-cloud job: {feature_id} run {run_id}, attempt {attempt}: resolve-merge with {base}")
    publish(store, "started", feature_id, run_id, execution, {"stage": inputs["stage"], "attempt": attempt})
    record = read_resolve_record(store, inputs)
    bring_newest_wave(store, repo, inputs, work)
    log = stage_log(repo, feature_id)
    resolver = claude_resolver(inputs, env, log)
    try:
        conflict = catch_up(repo, inputs, env, resolver)
    except CatchUpStopped as stopped:
        put_back_as_it_arrived(repo, inputs, downloads)
        reason = stop_reason(base, stopped)
        give_back_as_sent(store, lease, feature_id, run_id, execution, attempt, "failed", reason, log_text(log, reason))
        print(f"sdd-cloud job: {hold_after_catch_up(store, inputs, reason, execution)}")
        return 0
    try:
        if conflict:
            put_back_as_it_arrived(repo, inputs, downloads)
            detail = f"{base}: {resolver.refused or 'conflict markers left in ' + ', '.join(conflict.files)}"
            give_back_as_sent(store, lease, feature_id, run_id, execution, attempt, "merge-conflict", detail,
                              log_text(log, detail))
            said = queue_resolve_merge(store, repo, inputs, list(conflict.files), record["resume"],
                                       record["attempt"] + 1, execution)
        else:
            give_back_as_sent(store, lease, feature_id, run_id, execution, attempt, "resolved", f"{base} merged",
                              log_text(log, f"{base} merged into {feature_branch(feature_id)}"))
            said = queue_resumed_stage(store, repo, inputs, record)
            publish(store, "merge-resolved", feature_id, run_id, execution, {"wave": base, "files": record["files"]})
    except LeaseError as error:   # the owner pulled the feature meanwhile: the result stands for `pull`
        said = f"nothing queued after the resolve-merge run: {error}"
    print(f"sdd-cloud job: {said}")
    return 0


def design_check_run(store, lease, inputs: dict, work: Path, execution: str, attempt: int) -> int:
    """Phase 7, T167: a design-check run (design_check.py). It writes design-check.md beside the pr gate's
    review pack and changes no file of the feature. It ends where it started, at the pr gate, with the
    outputs a stage leaves, so the coordinator's draft follows it."""
    feature_id, run_id = inputs["feature"], inputs["run_id"]
    repo = restore(inputs, work / "inputs", work / "repo")
    env = job_environment(repo, inputs, execution)
    deny_laptop_only_scripts(inputs["settings"]["laptop_only"])
    apply_repository_settings(repo, env)
    driver = driver_path(repo, inputs)
    print(f"sdd-cloud job: {feature_id} run {run_id}, attempt {attempt}: design-check")
    publish(store, "started", feature_id, run_id, execution, {"stage": inputs["stage"], "attempt": attempt})
    at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    print(f"sdd-cloud job: {check_design(repo, inputs, env, stage_log(repo, feature_id), execution, at)}")
    outcome = classify(stage_status(repo, env, driver, feature_id), "", [])   # the driver still says awaiting pr
    finish(store, lease, repo, inputs, env, driver, execution, attempt, outcome, False)
    return outcome.exit_code()


def log_text(log: Path, last_line: str) -> str:
    """The run's log so far (Claude Code's output, if it ran), with the job's own last line."""
    return (log.read_text(errors="replace") if log.exists() else "") + f"\n==== {last_line} ====\n"


def merge_refs_first(repo: Path, inputs: dict) -> Conflict | None:
    """Step 7, spec FR-33: merge each ref the owner named into the feature branch. Stops at the
    first conflict. In builder mode the conflict goes to the revise round through the rejection's
    feedback; `run` allows builder mode only at a rejected gate and with one ref."""
    refs = inputs.get("merge_refs") or []
    if not refs:
        return None
    feature = FeatureState(repo, inputs["feature"], inputs["settings"]["worktree_ignored_keep"])
    builder = inputs.get("merge_on_conflict", "stop") == "builder"
    if not feature.worktree.exists() or (builder and not inputs["stage"].startswith("revise:")):
        raise InfrastructureError("merge settings that sdd-cloud run refuses: no feature branch, or "
                                  "builder mode without a rejected gate")
    for ref in refs:
        conflict = merge_ref(feature.worktree, ref, tuple(inputs["git_identity"]))
        if conflict:
            if builder:
                gate = inputs["stage"][len("revise:"):]
                add_conflict_to_feedback(feature.sdd / "approvals" / inputs["feature"] / f"{gate}.json", conflict)
            return conflict
    return None


def needs_packages(inputs: dict) -> bool:
    """Step 7, T036 finding 4: `node_modules/` never travels, so a stage that builds or tests the
    product installs it here. The build loop's test command does too, but a revise round's agent,
    and a retry that starts after that command, would run before it. So every heavy stage (the
    class that builds or tests) and every revise round, whose self-check runs the checks."""
    return inputs["class"] == "heavy" or inputs["stage"].startswith("revise:")


def install_packages(repo: Path, inputs: dict, env: dict) -> Outcome | None:
    """`npm ci` in the feature's worktree. Returns a failed outcome if npm fails, otherwise None.
    A worktree with no lock file has nothing to install (a feature before `start`, or no npm)."""
    feature_id = inputs["feature"]
    worktree = FeatureState(repo, feature_id, inputs["settings"]["worktree_ignored_keep"]).worktree
    if not (worktree / PACKAGE_LOCK).exists():
        return None
    began = time.monotonic()
    done = subprocess.run(PACKAGE_INSTALL, cwd=worktree, env=env, capture_output=True, text=True)
    npm_said = redact_text(done.stdout + done.stderr, credential_values(env))
    if done.returncode != 0:
        print(npm_said, end="", file=sys.stderr)
        print(f"sdd-cloud job: {feature_id}: npm ci exited {done.returncode}, so no stage ran", file=sys.stderr)
        return Outcome("failed", f"{PACKAGE_STEP} (npm ci exited {done.returncode})")
    print(npm_said, end="")
    print(f"sdd-cloud job: {feature_id}: packages installed (npm ci) in {time.monotonic() - began:.0f} s")
    return None


def finish_builder_merge(repo: Path, inputs: dict, downloads: Path, conflict: Conflict, outcome: Outcome) -> Outcome:
    """After the revise round in builder mode: commit the merge only if no conflict marker is left.
    If one is, keep nothing from the stage, so the laptop gets the feature back as it left."""
    feature = FeatureState(repo, inputs["feature"], inputs["settings"]["worktree_ignored_keep"])
    left = files_with_markers(feature.worktree, conflict.files)
    if left:
        put_back_as_it_arrived(repo, inputs, downloads)
        return Outcome("merge-conflict", conflict.ref, conflicting_files=tuple(left))
    if merge_in_progress(feature.worktree):
        commit_wip(feature.worktree, f"merge {conflict.ref} into {feature_branch(inputs['feature'])}: "
                   "conflicts resolved by the revise round", inputs["settings"]["snapshot_exclude"],
                   identity=tuple(inputs["git_identity"]))
    return outcome


def put_back_as_it_arrived(repo: Path, inputs: dict, downloads: Path) -> None:
    """The feature branch at the head the laptop sent, with no merge in progress, and the driver
    state from the input archive. A stage that ran leaves nothing behind."""
    feature = FeatureState(repo, inputs["feature"], inputs["settings"]["worktree_ignored_keep"])
    run_git(feature.worktree, "reset", "-q", "--hard", inputs["feature_head"])   # also ends the merge
    run_git(feature.worktree, "clean", "-q", "-fd")
    unpack_state(downloads / "state.tar.gz", feature, TO_JOB)


def run_stage(repo: Path, env: dict, driver: Path, action: str, feature_id: str,
              watch: StopWatch | None) -> PersonNeeded | None:
    """Step 8 (and step 9's `retry`): one driver action; `constitution` names no feature (FR-68).
    Its own log goes to .sdd/logs/<F-NNN>.log
    as on the laptop, and step 6 copies that to Cloud Logging as it grows. The driver's few lines
    of its own are printed when it ends, without the credential (FR-34).

    With a `watch` (a heavy stage), the job checks it every WATCH_SECONDS. Once it says a person is
    needed, the job presses Ctrl-C on the driver and everything it started, as a person would on the
    laptop, and returns why. Spec Kit then records the run as paused at its step."""
    # The driver leads its own process group, so Ctrl-C reaches Spec Kit and the agent below it.
    running = subprocess.Popen([sys.executable, str(driver), *driver_arguments(action, feature_id)], cwd=repo, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    needed, interrupted_at = None, None
    while True:
        try:
            stdout, stderr = running.communicate(timeout=WATCH_SECONDS)
            break
        except subprocess.TimeoutExpired:   # still running; no output is lost by waiting again
            if interrupted_at is None and watch is not None:
                needed = watch.check()
                if needed:
                    print(f"sdd-cloud job: ending the stage early, a person is needed: {needed.why}")
                    signal_group(running.pid, signal.SIGINT)
                    interrupted_at = time.monotonic()
            elif interrupted_at is not None and time.monotonic() - interrupted_at > INTERRUPT_GRACE_SECONDS:
                signal_group(running.pid, signal.SIGKILL)
    credentials = credential_values(env)
    print(redact_text(stdout, credentials), end="")
    print(redact_text(stderr, credentials), end="", file=sys.stderr)
    return needed


def signal_group(group: int, signal_number: int) -> None:
    """Send a signal to every process left in a process group; a group already gone is fine."""
    try:
        os.killpg(group, signal_number)
    except ProcessLookupError:
        pass


def run_and_classify(repo: Path, inputs: dict, env: dict, driver: Path, action: str,
                     notes_before: set[str]) -> tuple[Outcome, float]:
    """Steps 8 and 10: run the action, then classify what it left. Also returns how long it took.
    A heavy stage is watched while it runs and may end early, `stopped` at its step (stop_watch.py)."""
    feature_id = inputs["feature"]
    feature = FeatureState(repo, feature_id, inputs["settings"]["worktree_ignored_keep"])
    log = stage_log(repo, feature_id)
    watch = None
    if inputs["class"] == "heavy" and feature.worktree.exists():
        watch = StopWatch(feature.worktree, notes_before, log, inputs["settings"]["snapshot_exclude"])
    began = time.monotonic()
    needed = run_stage(repo, env, driver, action, feature_id, watch)
    seconds = time.monotonic() - began
    try:
        status_row = status_once_settled(repo, env, driver, feature_id) if needed else \
            stage_status(repo, env, driver, feature_id)
    except StatusUnreadable as error:
        if needed:
            return Outcome("stopped", "", needed.stop_note), seconds
        # The stage ran; only reading its status failed. Its work still goes back to the laptop,
        # where `pull` reads the status again, and exit 0 keeps Cloud Run from running it twice.
        return Outcome("failed", f"{STATUS_CHECK} ({error})"), seconds
    if needed:
        return Outcome("stopped", status_row["detail"], needed.stop_note), seconds
    outcome = classify(status_row, log.read_text() if log.exists() else "",
                       sorted(stop_notes(feature.worktree) - notes_before))
    return outcome, seconds


def status_once_settled(repo: Path, env: dict, driver: Path, feature_id: str) -> dict:
    """The driver's status after Ctrl-C. Spec Kit records the run as paused as it handles the
    interrupt, which the driver shows as `failed <step>`; until then the run still says running.
    Waits up to INTERRUPT_GRACE_SECONDS for that."""
    deadline = time.monotonic() + INTERRUPT_GRACE_SECONDS
    status_row = stage_status(repo, env, driver, feature_id)
    while status_row["status"] == "running" and time.monotonic() < deadline:
        time.sleep(2)
        status_row = stage_status(repo, env, driver, feature_id)
    return status_row


def seconds_left(started: float, environ: dict, now: float) -> float | None:
    """The task's time left, from the timeout Terraform passes (Cloud Run does not tell a task its
    own). None when the job was not told: it then never retries."""
    match = TIMEOUT_FORM.match(environ.get("SDD_TASK_TIMEOUT", ""))
    return int(match.group(1)) - (now - started) if match else None


def stage_retry_allowed(outcome: Outcome, stage_seconds: float, seconds_left: float | None) -> bool:
    """Spec FR-31: retry only a failed step (a stop waits for a person, a usage limit would hit the
    same limit), and only if the time left is at least what the first try took (PROPOSAL; the plan
    names a minimum it never defines, implementation-notes.md T023). Never when only the status
    check after the stage failed: the stage may have finished (T036 finding)."""
    step_failed = outcome.result == "failed" and not outcome.detail.startswith(STATUS_CHECK)
    return step_failed and seconds_left is not None and seconds_left >= stage_seconds


def stage_log(repo: Path, feature_id: str) -> Path:
    return repo / ".sdd" / "logs" / f"{feature_id}.log"


def finish(store, lease, repo: Path, inputs: dict, env: dict, driver: Path, execution: str, attempt: int,
           outcome: Outcome, retry_used: bool) -> None:
    """Steps 11 to 14: commit the stage's work, keep secrets out of the outputs, upload them, write
    the result once, and leave the lease `held` for `pull`."""
    feature_id, run_id = inputs["feature"], inputs["run_id"]
    feature = FeatureState(repo, feature_id, inputs["settings"]["worktree_ignored_keep"])
    if outcome.result == "infrastructure-error":
        raise InfrastructureError(outcome.detail)   # nothing is uploaded; Cloud Run retries from the same inputs
    commit_wip(feature.worktree, f"wip({feature_id}): cloud {inputs['stage']} {execution} ({outcome.text()})",
               inputs["settings"]["snapshot_exclude"], identity=tuple(inputs["git_identity"]))
    credentials = credential_values(env)

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        files = gather_outputs(repo, feature, env, folder, credentials)
        findings = secret_scan(repo, inputs, files, folder, credentials)
        if findings:   # FR-34: held back, and the result says why
            outcome = Outcome("secret-found", detail=f"the stage ended {outcome.text()}; found "
                                                     + "; ".join(finding.text() for finding in findings))
            withdraw_progress(store, feature_id, run_id, attempt)
        outputs = quarantine_folder(run_id, attempt) if findings else attempt_folder(feature_id, run_id, attempt)
        upload_with_manifest(store, outputs, files, redact_fields({
            "run_id": run_id, "feature": feature_id, "execution": execution, "attempt": attempt,
            "action": inputs["action"], "stage": inputs["stage"],
            "result": outcome.result, "detail": outcome.detail, "result_text": outcome.text(),
            "stop_note": outcome.stop_note, "conflicting_files": list(outcome.conflicting_files),
            "resets_at": outcome.resets_at,   # a usage limit's reset time, which the dispatcher waits for (Q19)
            "findings": [finding.as_dict() for finding in findings],
            "laptop_steps_pending": laptop_steps(inputs["settings"]["laptop_only"], feature.worktree),
            "stage_retry_used": retry_used, "feature_head": run_git(feature.worktree, "rev-parse", "HEAD"),
            "tree_hash": tree_hash(feature.worktree, inputs["settings"]["snapshot_exclude"]),
            "driver": str(driver), "driver_sha256": sha256_file(driver),
            "engine": engine_record(repo),   # the engine release the driver came from (.sdd-engine.lock), or null
            "run_environment": run_environment(execution, os.environ),   # the values the stage saw
            "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }, credentials))

    result = json.dumps({"attempt": attempt, "execution": execution, "result": outcome.result,
                         "outputs": outputs}).encode()
    try:
        store.create(result_key(feature_id, run_id), result)
    except AlreadyExists:
        raise InfrastructureError(f"run {run_id} already has a result; this attempt's outputs are kept apart") from None
    move_lease(store, lease, "held", execution=execution, attempt=attempt)
    publish(store, event_kind(outcome), feature_id, run_id, execution, {"result_text": outcome.text(), "attempt": attempt})
    print(f"sdd-cloud job: {feature_id} {outcome.text()} (run {run_id}, attempt {attempt})")


def gather_outputs(repo: Path, feature: FeatureState, env: dict, folder: Path, credentials: dict) -> dict:
    """The attempt's output files, written into `folder`. Step 12, first half: the credential's
    value is removed from the log and the audit events (the outcome's fields are cleaned as they
    are uploaded)."""
    files = {"repo.bundle": folder / "repo.bundle", "state.tar.gz": folder / "state.tar.gz",
             "log.txt": folder / "log.txt", "audit.jsonl": folder / "audit.jsonl"}
    create_bundle(repo, files["repo.bundle"], [feature_branch(feature.feature_id)])
    pack_state(feature, files["state.tar.gz"], TO_LAPTOP)
    copy_or_empty(stage_log(repo, feature.feature_id), files["log.txt"])
    copy_or_empty(repo / env["SDD_AUDIT_FILE"], files["audit.jsonl"])
    redact_file(files["log.txt"], credentials)
    redact_file(files["audit.jsonl"], credentials)
    return files


def secret_scan(repo: Path, inputs: dict, files: dict, folder: Path, credentials: dict) -> list[Finding]:
    """Step 12, second half: scan the commits made since the input head, and the state archive.
    Before a feature has started, the input head is the base commit its branch starts from.
    A scan that cannot run is an infrastructure fault: nothing unscanned is uploaded."""
    scan = folder / "scan"
    scan.mkdir()
    since = inputs["feature_head"] or inputs["base_commit"]
    try:
        config = scan_config(repo, inputs["base_commit"], scan)
        return (scan_commits(files["repo.bundle"], f"{since}..{feature_branch(inputs['feature'])}", config, scan,
                             credentials)
                + scan_archive(files["state.tar.gz"], config, scan, credentials))
    except ScanError as error:
        raise InfrastructureError(str(error)) from None


def stage_status(repo: Path, env: dict, driver: Path, feature_id: str) -> dict:
    """The feature's row of `sdd status --json` after the stage. If it cannot be read, the call's
    own error output goes to the job's log first, then StatusUnreadable says why in one line."""
    done = subprocess.run([sys.executable, str(driver), "status", "--json"], cwd=repo, env=env,
                          capture_output=True, text=True)
    if done.returncode != 0:
        print(done.stderr, end="", file=sys.stderr)
        last_line = (done.stderr.strip().splitlines() or ["no error output"])[-1]
        raise StatusUnreadable(f"sdd status --json exited {done.returncode}: {last_line[:200]}")
    try:
        rows = json.loads(done.stdout)
    except ValueError:
        raise StatusUnreadable("sdd status --json printed no JSON") from None
    for row in rows:
        if row["id"] == feature_id:
            return row
    raise StatusUnreadable(f"sdd status --json does not list {feature_id}")


def copy_or_empty(source: Path, target: Path) -> None:
    target.write_bytes(source.read_bytes() if source.exists() else b"")


if __name__ == "__main__":
    sys.exit(main())
