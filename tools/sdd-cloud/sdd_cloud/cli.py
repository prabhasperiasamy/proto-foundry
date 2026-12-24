"""The laptop side of sdd-cloud: `run` sends a feature's next stage to the cloud and `pull` brings
the finished stage back (plan section 4; spec FR-13 to FR-20, FR-27). `decide` records a gate
decision and sends the next stage, and `records` commits the owner's records (plan section 13; spec
FR-46 to FR-48). `audit`, `lease break`, `cancel`, `hold` and `release` are the owner's trail and
lease commands (audit_trail.py, lease_commands.py; spec FR-21, FR-26, FR-52). `pictures check` is
the laptop picture check at the pr gate (pictures.py; spec NFR-14). `image build` is the owner's
image build (image_build.py; tasks T064). `peek` and `logs` show a stage while it runs in the cloud
(progress.py, cloud_logs.py; spec FR-35, FR-42, FR-45). `land` merges an approved feature, pushes the
base after asking, and sends it to the cloud (land.py; spec FR-74).

`run` queues the stage and `send` (behind the `run` and `decide` commands) then makes one
dispatcher pass, so it starts at once if a slot is free (dispatch.py; spec FR-36, FR-37).

Ownership moves to the cloud at `run` (the lease is created) and back at `pull` (the lease is
deleted). Between the two, the driver shows the feature as `cloud` and refuses to change it, and
the commit guard refuses commits in its worktree (commit_guard.py).
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

from sdd_cloud.actions import ActionRefused, choose_action, intake_choice, ready_features, row_for
from sdd_cloud.agent_context import delegation_refusal, in_agent_session, load_sdd_governed
from sdd_cloud.audit_trail import AuditReadError, log_owner_event, merged_audit
from sdd_cloud.backends import open_runner
from sdd_cloud.commit_guard import set_commit_guard, worktree_settings_on
from sdd_cloud.config import CloudConfig, ConfigError, load_config
from sdd_cloud.vcpu import budget_of
from sdd_cloud.coordinate import coordination_features, draft_feedback, newest_draft
from sdd_cloud.dispatch import dispatch as dispatch_queue, enqueue, save_dispatch_settings
from sdd_cloud.gate_suite import SuiteRefused, show_report, start_suite
from sdd_cloud.repositories import open_repository_store
from sdd_cloud.gitops import (GitRefusal, commit_wip, create_bundle, fast_forward, fetch_from_bundle, run_git,
                              tree_hash)
from sdd_cloud.backends.base import NotFound
from sdd_cloud.cloud_logs import LogsRefused, logs, read_with_gcloud
from sdd_cloud.layout import (attempt_folder, checkpoint_key, decisions_prefix,
                              feature_branch, input_folder, local_lease_copy, peek_ref, progress_key, result_key)
from sdd_cloud.image_build import ImageBuildRefusal, build_image
from sdd_cloud.intake import (INTAKE_PREFIX, INTENT_NAME, folder_report, intent_problems, new_intake_id,
                              prepare_folder, pull_report)
from sdd_cloud.land import LandRefused, land
from sdd_cloud.lease import LeaseError, create_lease, read_lease, release_lease
from sdd_cloud.lease_commands import (break_lease, cancel_run, copy_missing_leases, give_back_to_laptop, hold,
                                      lift_hold, on_hold)
from sdd_cloud.manifest import download_with_manifest, upload_with_manifest
from sdd_cloud.merge_refs import MERGE_MODES
from sdd_cloud.merge_step import MergeStepStopped, merge_step
from sdd_cloud.onboard import onboard_text
from sdd_cloud.monitoring import all_leases, read_json, status_data, status_text, watch
from sdd_cloud.nightly import pull_nightly, sync_base
from sdd_cloud.engine_lock import engine_drift
from sdd_cloud.pictures import PicturesRefused, check_pictures, pictures_reminder
from sdd_cloud.progress import CHECKPOINT_REF, progress_text
from sdd_cloud.state_archive import TO_JOB, TO_LAPTOP, FeatureState, pack_state, unpack_state
from sdd_cloud.train import TrainRefused, start_train, train_report

SDD_CLOUD_VERSION = "0.1.0"


class CliRefusal(Exception):
    """The command cannot go ahead. The message says what to do instead."""


def driver_status(repo: Path, config: CloudConfig, driver: Path) -> list[dict]:
    """`sdd status --json` for this repository."""
    env = {**os.environ, "SDD_HOME": str(repo), "SDD_MANIFEST": str(Path(repo) / config.manifest)}
    done = subprocess.run([sys.executable, str(driver), "status", "--json"], cwd=repo, env=env,
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise CliRefusal(f"sdd status failed:\n{done.stderr}")
    return json.loads(done.stdout)


def new_run_id(feature_id: str) -> str:
    """F-NNN-<UTC time>-<4 hex>. The hex only separates two runs started in the same second."""
    return f"{feature_id}-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%S}-{secrets.token_hex(2)}"


def refuse_dirty_driver_inputs(repo: Path, config: CloudConfig) -> None:
    """Spec FR-15: the job runs the driver from the committed base, so an unsaved change to the
    driver's inputs on the laptop would silently not travel."""
    dirty = run_git(repo, "status", "--porcelain", "--", *config.driver_inputs)
    if dirty:
        raise CliRefusal(f"The main checkout has uncommitted changes under driver_inputs:\n{dirty}\n"
                         "The job would not see them. Commit them on the base branch first.")


def refuse_engine_drift(repo: Path) -> None:
    """The engine (proposal step 4): a product installed by tools/sdd_engine.py carries .sdd-engine.lock.
    An engine file that differs from it, and is not a recorded local patch, means the job would run an
    engine no release describes. Without a lock, nothing is compared."""
    drift = engine_drift(repo)
    if drift:
        raise CliRefusal("The main checkout's engine files differ from .sdd-engine.lock:\n  " + "\n  ".join(drift)
                         + "\nRun sdd-engine check; then upgrade from an engine checkout, or record each file under "
                         "local_patches in the lock.")


def git_identity(repo: Path) -> list[str]:
    """The laptop's git name and email, so the job's commits carry the same author."""
    return [run_git(repo, "config", "user.name"), run_git(repo, "config", "user.email")]


def refuse_merge_settings(repo: Path, feature: FeatureState, choice, merge_refs: list, on_conflict: str) -> None:
    """Spec FR-33, US-06: each ref is a local branch the bundle can carry, the feature has a branch
    to merge into, and builder mode, which hands a conflict to the revise round, needs a rejected
    gate and one ref (one merge can be in progress at a time)."""
    if on_conflict not in MERGE_MODES:
        raise CliRefusal(f"--on-conflict is {' or '.join(MERGE_MODES)}, not {on_conflict}.")
    if not merge_refs:
        return
    if not feature.worktree.exists():
        raise CliRefusal(f"{feature.feature_id} has not started: there is no feature branch to merge into yet.")
    for ref in merge_refs:
        known = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/heads/{ref}"], cwd=repo,
                               capture_output=True, text=True)
        if known.returncode != 0:
            raise CliRefusal(f"{ref} is not a local branch. Name a branch of this repository to merge.")
    if on_conflict == "builder":
        if choice.action != "advance" or not choice.stage.startswith("revise:"):
            raise CliRefusal("--on-conflict builder needs a rejected gate: the revise round resolves the conflict. "
                             f"{feature.feature_id}'s next stage is {choice.stage}.")
        if len(merge_refs) > 1:
            raise CliRefusal("--on-conflict builder takes one ref: one merge can be in progress at a time.")


# A run's priority (spec FR-36): higher starts first. PROPOSAL: 0 to 999, 0 by default.
PRIORITY_RANGE = range(0, 1000)


def run(repo: Path, feature_id: str, config: CloudConfig, store, driver: Path, started_by: str = "owner",
        merge_refs: list | tuple = (), on_conflict: str = "stop", priority: int = 0) -> str:
    """Send the feature's next stage to the cloud, first merging `merge_refs` into its branch in
    the job (spec FR-33). The run is queued for the dispatcher (spec FR-36). Returns the run ID."""
    repo = Path(repo)
    merge_refs = list(merge_refs)
    if priority not in PRIORITY_RANGE:
        raise CliRefusal(f"--priority must be a whole number from 0 to 999, not {priority}.")
    choice = choose_action(row_for(driver_status(repo, config, driver), feature_id), config)
    feature = FeatureState(repo, feature_id, config.worktree_ignored_keep)
    refuse_merge_settings(repo, feature, choice, merge_refs, on_conflict)
    refuse_dirty_driver_inputs(repo, config)
    refuse_engine_drift(repo)
    if read_lease(store, feature_id):
        raise CliRefusal(f"{feature_id} already has a lease: the cloud holds it.")
    if feature.worktree.exists() and not worktree_settings_on(repo):
        raise CliRefusal("per-worktree git settings are off in this repository, so the commit guard cannot be set "
                         "on the feature's worktree (spec FR-25). Turn them on once with: "
                         "git config extensions.worktreeConfig true")

    run_id = new_run_id(feature_id)
    upload_run_inputs(repo, feature, run_id, choice, config, store, started_by,
                      f"wip({feature_id}): local changes before cloud run {run_id}", merge_refs, on_conflict)
    sync_base(repo, config, store)   # the nightly suite's base, once per base commit (spec FR-40)
    lease = create_lease(store, feature_id, run_id, choice.stage_class, priority=priority, started_by=started_by)
    enqueue(store, lease.data)
    keep_local_lease_copy(repo, feature_id, lease.data)
    if feature.worktree.exists():   # before `start`, the laptop has no worktree yet
        set_commit_guard(feature.worktree)
    return run_id


def keep_local_lease_copy(repo: Path, feature_id: str, lease_data: dict) -> None:
    """The laptop's copy of a lease it has just taken (adapter A3), so that the next command does not
    report it as one the cloud started."""
    copy = local_lease_copy(repo, feature_id)
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_text(json.dumps(lease_data, indent=2))


def run_settings(config: CloudConfig) -> dict:
    """The repository settings a job needs, recorded in each run's input manifest."""
    return {"driver": config.driver, "manifest": config.manifest, "snapshot_exclude": config.snapshot_exclude,
            "worktree_ignored_keep": config.worktree_ignored_keep, "laptop_only": config.laptop_only,
            "wave_approvals": bool(config.coordination.get("wave_approvals", False)),   # phase 7, FR-84
            "browser_channel_env": config.browser_channel_env}   # the engine: the job removes this variable (Q14)


def upload_run_inputs(repo: Path, feature: FeatureState, run_id: str, choice, config: CloudConfig, store,
                      started_by: str, title: str, merge_refs: list | tuple = (), on_conflict: str = "stop",
                      identity: list | None = None) -> None:
    """Commit the worktree's changes as `title`, then upload the run's inputs: the bundle, the driver
    state and the manifest the job checks them against (spec FR-13 to FR-17). `run` on the laptop
    uses its own git identity; the coordinator job (delegated.py) passes the run's `identity`."""
    feature_id = feature.feature_id
    branches = [config.base_branch]
    feature_head = None
    if feature.worktree.exists():
        commit_wip(feature.worktree, title, config.snapshot_exclude, identity=tuple(identity) if identity else None)
        branches.append(feature_branch(feature_id))
        feature_head = run_git(feature.worktree, "rev-parse", "HEAD")

    branches += [ref for ref in merge_refs if ref not in branches]   # the job merges them from the bundle

    with tempfile.TemporaryDirectory() as folder:
        bundle, archive = Path(folder) / "repo.bundle", Path(folder) / "state.tar.gz"
        create_bundle(repo, bundle, branches)
        pack_state(feature, archive, TO_JOB)
        upload_with_manifest(store, input_folder(feature_id, run_id), {"repo.bundle": bundle, "state.tar.gz": archive}, {
            "run_id": run_id, "feature": feature_id, "action": choice.action, "stage": choice.stage,
            "class": choice.stage_class, "base_branch": config.base_branch,
            "base_commit": run_git(repo, "rev-parse", config.base_branch), "feature_head": feature_head,
            "tree_hash": tree_hash(feature.worktree, config.snapshot_exclude) if feature_head else None,
            "merge_refs": list(merge_refs), "merge_on_conflict": on_conflict,
            "started_by": started_by, "git_identity": identity or git_identity(repo),
            "sdd_cloud_version": SDD_CLOUD_VERSION, "settings": run_settings(config),
        })


def send(repo: Path, feature_id: str, config: CloudConfig, store, driver: Path, runner, started_by: str = "owner",
         merge_refs: list | tuple = (), on_conflict: str = "stop", priority: int = 0) -> str:
    """`run`, then one dispatcher pass, so the run starts now if a slot is free (spec FR-37).
    Without Cloud Run here (`runner` is None) the run stays queued for the scheduled dispatcher.
    Returns a short report."""
    run_id = run(repo, feature_id, config, store, driver, started_by=started_by, merge_refs=merge_refs,
                 on_conflict=on_conflict, priority=priority)
    lines = [f"{feature_id}: queued as run {run_id}. Bring it back with: sdd-cloud pull {feature_id}"]
    return "\n".join(lines + [dispatch_now(repo, config, store, runner)])


def dispatch_now(repo: Path, config: CloudConfig, store, runner) -> str:
    """One dispatcher pass, so a queued run starts now if a slot is free (spec FR-37). Without Cloud
    Run here (`runner` is None) the run waits for the scheduled dispatcher."""
    if runner is None:
        return "No Cloud Run here, so the run stays queued until the scheduled dispatcher starts it."
    return dispatch_queue(store, runner, config.slots, coordinate_features=coordination_features(repo, config),
                          auto_start=config.auto_start, retry=config.retry).text()


def intake(repo: Path, intent: Path, config: CloudConfig, store, runner) -> str:
    """Spec FR-64, FR-66, FR-78 to FR-81: send an intent file, or an intake folder, to the cloud,
    where an intake run drafts the baseline, features.yml, the DLG-001 change and a G0 pack (T125).
    Everything is copied first, so what is checked is what is sent. Anything that fails a check is
    refused with every reason, and nothing is sent (intake.py, intake_files.py). Returns a short report."""
    repo, intent = Path(repo), Path(intent)
    if not intent.exists():
        raise CliRefusal(f"no intent file at {intent}, and no intake folder.")
    refuse_dirty_driver_inputs(repo, config)   # the job checks the drafted features.yml with the base's driver
    refuse_engine_drift(repo)
    base_commit = run_git(repo, "rev-parse", config.base_branch)
    intake_id = new_intake_id()
    run_id, choice = new_run_id(intake_id), intake_choice(config)
    with tempfile.TemporaryDirectory() as folder:
        sent, problems = files_to_send(repo, intent, Path(folder), base_commit)
        if problems:
            raise CliRefusal(f"{intent} is not sent:\n" + "\n".join(f"- {problem}" for problem in problems))
        upload_intake_inputs(repo, sent, intake_id, run_id, choice, config, store, base_commit)
        sent_line = [folder_report(sent)] if intent.is_dir() else []
    lease = create_lease(store, intake_id, run_id, choice.stage_class, priority=0, started_by="owner")
    enqueue(store, lease.data)
    save_dispatch_settings(repo, config, store)   # an intake may be a new repository's first run
    keep_local_lease_copy(repo, intake_id, lease.data)
    lines = [f"{intake_id}: queued as run {run_id}. Its drafts come back with: sdd-cloud pull {intake_id}"]
    return "\n".join(lines + sent_line + [dispatch_now(repo, config, store, runner)])


def files_to_send(repo: Path, intent: Path, staging: Path, base_commit: str) -> tuple[dict[str, Path], list[str]]:
    """The intake's files by their names in the run's inputs, and every reason they may not be sent."""
    if intent.is_dir():
        return prepare_folder(intent, staging, repo, base_commit)
    sent = staging / INTENT_NAME
    shutil.copyfile(intent, sent)
    return {INTENT_NAME: sent}, intent_problems(sent, repo, base_commit)


def upload_intake_inputs(repo: Path, sent: dict[str, Path], intake_id: str, run_id: str, choice, config: CloudConfig,
                         store, base_commit: str) -> None:
    """The intake run's inputs: the base branch as a bundle, the intent (with an intake folder's other
    files), and the manifest the job checks them against (spec FR-13). The manifest has
    upload_run_inputs' fields; an intake has no worktree, driver state or merges, so those are empty."""
    with tempfile.TemporaryDirectory() as folder:
        bundle = Path(folder) / "repo.bundle"
        create_bundle(repo, bundle, [config.base_branch])
        upload_with_manifest(store, input_folder(intake_id, run_id), {"repo.bundle": bundle, **sent}, {
            "run_id": run_id, "feature": intake_id, "action": choice.action, "stage": choice.stage,
            "class": choice.stage_class, "base_branch": config.base_branch, "base_commit": base_commit,
            "feature_head": None, "tree_hash": None, "merge_refs": [], "merge_on_conflict": "stop",
            "started_by": "owner", "git_identity": git_identity(repo), "sdd_cloud_version": SDD_CLOUD_VERSION,
            # Its outputs are its drafts and its log: no git-ignored file travels back (T125).
            "settings": {**run_settings(config), "worktree_ignored_keep": []},
        })


def draft(feature_id: str, gate: str, store, feedback: bool = False) -> str:
    """The coordinator's newest draft for the feature's gate, or only its feedback, which
    `decide ... reject -m` passes to the builder (spec FR-50)."""
    found = newest_draft(store, feature_id, gate)
    if found is None:
        raise CliRefusal(f"no draft for {feature_id} at the {gate} gate. Drafts come only for features open to "
                         "coordination, once their gate waits in the cloud (sdd-cloud status).")
    return draft_feedback(found[1]) if feedback else found[1]


def run_ready(repo: Path, config: CloudConfig, store, driver: Path, runner) -> str:
    """Spec FR-56: queue every feature `sdd status` shows as ready and that is not on hold, with
    `run`'s own checks for each; then one dispatcher pass. A feature a check refuses is skipped
    with the reason, and the others are still queued. Returns what was queued and skipped."""
    lines, queued = [], 0
    for feature_id in ready_features(driver_status(repo, config, driver)):
        if on_hold(store, feature_id):   # spec FR-52
            lines.append(f"{feature_id}: skipped: on hold (allow it with: sdd-cloud release {feature_id})")
            continue
        try:
            run_id = run(repo, feature_id, config, store, driver)
        except (CliRefusal, ActionRefused, LeaseError, GitRefusal) as refusal:
            lines.append(f"{feature_id}: skipped: {refusal}")
            continue
        lines.append(f"{feature_id}: queued as run {run_id}")
        queued += 1
    if not lines:
        return "nothing is ready to queue: sdd status shows no ready feature."
    if queued and runner is not None:
        lines.append(dispatch_queue(store, runner, config.slots,
                                    coordinate_features=coordination_features(repo, config),
                                    auto_start=config.auto_start, retry=config.retry).text())
    return "\n".join(lines)


def pull(repo: Path, feature_id: str, config: CloudConfig, store, driver: Path) -> str:
    """Bring a finished stage back: fast-forward the branch, restore the driver state, keep the log
    and audit events, and give the feature back to the laptop. Returns a short report."""
    repo = Path(repo)
    copy = local_lease_copy(repo, feature_id)
    lease = read_lease(store, feature_id)
    if lease is None and not copy.exists():
        return f"{feature_id}: already pulled. Nothing changed."
    if lease is None:
        raise CliRefusal(f"{feature_id}: the lease is gone from the bucket but {copy} is still here. "
                         "Check sdd-cloud status before removing it.")
    state, run_id = lease.data["state"], lease.data["run_id"]
    if state != "held":
        raise CliRefusal(f"{feature_id} is {state} in the cloud (run {run_id}). Pull it once it is held.")

    if not store.list(result_key(feature_id, run_id)):   # cancelled before it wrote a result (FR-52)
        give_back_to_laptop(repo, feature_id)
        release_lease(store, lease)
        return (f"{feature_id}: nothing came back from run {run_id}: it was cancelled before it wrote a result. "
                "The laptop holds the feature again, with its branch as it was sent.")
    result = json.loads(store.read(result_key(feature_id, run_id))[0])
    if result.get("result") == "secret-found":   # spec FR-34: the outputs stay in quarantine
        raise CliRefusal(f"{feature_id}: run {run_id} found a secret, so its outputs are held in "
                         f"{result['outputs']}/ and nothing was pulled. Its manifest.json there names each "
                         "finding. Nothing on this laptop changed. If a person judges every finding not a "
                         f"secret: sdd-cloud release-quarantine {feature_id} --reason \"...\". Otherwise the "
                         f"feature stays with the cloud until: sdd-cloud lease break {feature_id}")
    if result.get("as_sent"):   # T036 finding 13: the job crashed and kept nothing from the stage
        return give_back_after_crash(repo, feature_id, config, store, lease, run_id, result)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        outputs = download_with_manifest(store, attempt_folder(feature_id, run_id, result["attempt"]), folder)
        return bring_back(repo, feature_id, config, store, driver, lease, outputs, folder)


def pull_at_pr_gate(repo: Path, config: CloudConfig, store, driver: Path) -> str:
    """Phase 6, FR-75: pull every feature the cloud holds at its pr gate, before the owner's pr review
    (G5). Each report is pull's own, which names the pictures check for a feature that changes
    screens (NFR-14). One that cannot be pulled does not stop the others; the refusal lists it."""
    waiting = sorted(lease.data["feature"] for lease in all_leases(store) if held_at_pr_gate(store, lease.data))
    if not waiting:
        return "no feature is waiting at its pr gate in the cloud."
    reports, refused = [], []
    for feature_id in waiting:
        try:
            reports.append(pull(repo, feature_id, config, store, driver))
        except (CliRefusal, LeaseError, RuntimeError) as refusal:
            refused.append(f"{feature_id}: not pulled: {refusal}")
    if refused:
        raise CliRefusal("\n\n".join(reports + refused))
    return "\n\n".join(reports)


def held_at_pr_gate(store, lease: dict) -> bool:
    """True when the lease is held and its run stopped at the pr gate. The result names only
    `awaiting`; the gate is in the outputs' manifest, as `status` reads it (monitoring.held_row)."""
    result = read_json(store, result_key(lease["feature"], lease["run_id"]))
    if lease["state"] != "held" or result is None or result["result"] != "awaiting":
        return False
    manifest = read_json(store, f"{result['outputs']}/manifest.json") or {}
    return manifest.get("detail") == "pr"


def bring_back(repo: Path, feature_id: str, config: CloudConfig, store, driver: Path, lease, outputs: dict,
               folder: Path) -> str:
    """Take a run's downloaded outputs onto the laptop: fast-forward the branch, restore the driver
    state, keep the log, audit events and coordinator decisions, and give the feature back. Returns
    `pull`'s report. Used by `pull` and by `release-quarantine`."""
    feature = FeatureState(repo, feature_id, config.worktree_ignored_keep)
    bring_back_branch(repo, feature, folder / "repo.bundle", config)
    unpack_state(folder / "state.tar.gz", feature, TO_LAPTOP)
    keep_log_and_audit(repo, feature_id, outputs, folder)
    keep_coordinator_decisions(repo, feature_id, store)

    give_back_to_laptop(repo, feature_id)
    if lease is not None:   # none after a lease break
        release_lease(store, lease)
    if feature_id.startswith(INTAKE_PREFIX):   # phase 6, FR-67: the driver has no row for an intake
        return pull_report(feature_id, outputs.get("result_text", "not recorded"), feature.worktree, repo, config,
                           load_sdd_governed(driver))
    row = row_for(driver_status(repo, config, driver), feature_id)
    # Printed only: the review pack already states the environment, and pull never edits a pack (R17).
    environment = outputs.get("run_environment", {})
    lines = [
        f"{feature_id}: {row['status']} {row['detail']}".strip(),
        f"result: {outputs.get('result_text', 'not recorded')}",
        f"run environment: {environment.get('summary', 'not recorded')}",
    ]
    if outputs.get("engine"):   # the engine release the job's driver came from (.sdd-engine.lock)
        lines.append(f"engine: {outputs['engine']['version']} ({outputs['engine']['commit'][:12]})")
    if outputs.get("conflicting_files"):
        lines.append(f"conflicting files: {', '.join(outputs['conflicting_files'])}")
    reminder = pictures_reminder(row, feature.worktree, config.base_branch, feature_id)   # spec NFR-14
    if reminder:
        lines.append(reminder)
    if outputs.get("laptop_steps_pending"):   # spec FR-58
        lines.append("laptop steps pending (run these on the laptop before deciding the gate):")
        lines += [f"  {command}" for command in outputs["laptop_steps_pending"]]
    return "\n".join(lines)


def release_quarantine(repo: Path, feature_id: str, config: CloudConfig, store, driver: Path, confirm, who: str,
                       reason: str, run_id: str | None = None) -> str:
    """Phase 2 finding 2 (overnight retrospective, item 4): a person has checked a `secret-found`
    result's findings and judged none of them a secret. Shows the findings, asks first (with no
    terminal to ask, such as an agent or a script, the answer is no), then brings the held outputs
    back as `pull` does and records who released them and why. FR-34 holds them until then.
    After a lease break there is no lease to name the run, so `run_id` names it (F-040 and F-035,
    11 Dec 2026): the branch moves only by fast-forward, and the run's driver state replaces the
    laptop's."""
    if not reason.strip():
        raise CliRefusal('Say why the findings are not secrets: --reason "..."')
    repo = Path(repo)
    lease = read_lease(store, feature_id)
    run_id, result = quarantined_result(store, feature_id, lease, run_id)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        outputs = download_with_manifest(store, result["outputs"], folder)
        findings = [f"{found['rule']} in {found['file']}" + (f" (commit {found['commit'][:12]})" if found.get("commit") else "")
                    for found in outputs.get("findings", [])]
        broken = ("Its lease was broken, so the laptop's driver state for the feature is replaced by the run's.\n"
                  if lease is None else "")
        question = (f"Release run {run_id} of {feature_id} from quarantine? Its findings:\n"
                    + "".join(f"  - {finding}\n" for finding in findings)
                    + broken + "Only if none of them is a secret. [y/N] ")
        if not confirm(question):
            return f"{feature_id}: still held in quarantine (run {run_id}). Nothing changed."
        report = bring_back(repo, feature_id, config, store, driver, lease, outputs, folder)
    log_owner_event(repo, "quarantine_released", feature_id, run_id=run_id, by=who, reason=reason, findings=findings,
                    after_lease_break=lease is None)
    return f"{feature_id}: run {run_id} released from quarantine by {who}.\n{report}"


def quarantined_result(store, feature_id: str, lease, run_id: str | None) -> tuple[str, dict]:
    """The run to release and its `secret-found` result. With a lease, the lease names the run and
    must be held; with none (broken), the person names it."""
    if lease is not None:
        if lease.data["state"] != "held":
            raise CliRefusal(f"{feature_id} is {lease.data['state']}: only a held result can be released from quarantine.")
        if run_id and run_id != lease.data["run_id"]:
            raise CliRefusal(f"{feature_id}'s lease is for run {lease.data['run_id']}, not {run_id}.")
        run_id = lease.data["run_id"]
    elif not run_id:
        raise CliRefusal(f"{feature_id} is not in the cloud. If its lease was broken after a secret-found result, "
                         "name the run: --run <run id>")
    if not store.list(result_key(feature_id, run_id)):
        raise CliRefusal(f"{feature_id}: run {run_id} has no result, so nothing is in quarantine. Use: sdd-cloud pull {feature_id}")
    result = json.loads(store.read(result_key(feature_id, run_id))[0])
    if result.get("result") != "secret-found":
        raise CliRefusal(f"{feature_id}: run {run_id} is not held in quarantine. Use: sdd-cloud pull {feature_id}")
    return run_id, result


def give_back_after_crash(repo: Path, feature_id: str, config: CloudConfig, store, lease, run_id: str,
                          result: dict) -> str:
    """The job's own code failed during the run (T036 finding 13). Its outputs hold only the log,
    which ends with the error; the laptop's branch and driver state stay as they were sent. If the
    job left a checkpoint (item 7), it is fetched into the peek ref, as `peek` does, and the report
    names the command that keeps it: the work up to the crash, which a person may want."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        outputs = download_with_manifest(store, result["outputs"], folder)
        keep_log_and_audit(repo, feature_id, outputs, folder)
    give_back_to_laptop(repo, feature_id)
    release_lease(store, lease)
    lines = [f"{feature_id}: run {run_id} crashed in the cloud ({outputs['detail']}). Nothing came back from "
             "its stage: the laptop holds the feature again, with its branch as it was sent. The job's log, "
             f"ending with the error, is at the end of .sdd/logs/{feature_id}.log."]
    key = checkpoint_key(feature_id, run_id, result["attempt"])
    if store.list(key):
        worktree = FeatureState(repo, feature_id, config.worktree_ignored_keep).worktree.relative_to(repo)
        lines.append(fetch_checkpoint(repo, feature_id, store, key))
        lines.append("To keep the stage's work up to that checkpoint, before the next run: "
                     f"git -C {worktree} merge --ff-only {peek_ref(feature_id)}")
    return "\n".join(lines)


def peek(repo: Path, feature_id: str, store, now: dt.datetime | None = None) -> str:
    """Spec FR-35, FR-45: how far the cloud's stage has got. Prints the newest progress record and
    fetches the newest checkpoint into peek_ref, a ref that is not a branch. Changes no branch, no
    worktree and no driver state."""
    lease = read_lease(store, feature_id)
    if lease is None:
        raise CliRefusal(f"{feature_id} is not in the cloud: the laptop holds it, so sdd status shows its progress.")
    state, run_id, attempt = lease.data["state"], lease.data["run_id"], lease.data.get("attempt")
    if state == "queued" or not attempt:
        return f"{feature_id} is {state} (run {run_id}): the stage has not started, so there is no progress yet."
    now = now or dt.datetime.now(dt.timezone.utc)
    lines = [f"{feature_id}: {state}, run {run_id}, attempt {attempt}, execution {lease.data.get('execution')}"]
    try:
        record = json.loads(store.read(progress_key(feature_id, run_id, attempt))[0])
        lines.append(progress_text(record, now))
    except NotFound:
        lines.append("no progress record yet: the job writes its first in the stage's first minute "
                     "(a job image built before 9 Dec 2026 writes none)")
    lines.append(fetch_checkpoint(repo, feature_id, store, checkpoint_key(feature_id, run_id, attempt)))
    if state == "held":
        lines.append(f"the stage has ended. Bring it back with: sdd-cloud pull {feature_id}")
    return "\n".join(lines)


def fetch_checkpoint(repo: Path, feature_id: str, store, key: str) -> str:
    """Fetch the checkpoint bundle at `key` into peek_ref and say how to read it."""
    if not store.list(key):
        return "no checkpoint yet: the first comes about 15 minutes into the stage"
    ref = peek_ref(feature_id)
    with tempfile.TemporaryDirectory() as folder:
        bundle = Path(folder) / "checkpoint.bundle"
        store.get_file(key, bundle)
        run_git(repo, "fetch", "-q", str(bundle), f"+{CHECKPOINT_REF}:{ref}")
    commit = run_git(repo, "rev-parse", "--short=12", ref)
    return (f"checkpoint {commit} fetched into {ref}. What changed since the run was sent: "
            f"git diff --stat {feature_branch(feature_id)} {ref}")


VERDICT_DONE = {"approve": "approved", "reject": "rejected"}


def decide(repo: Path, feature_id: str, verdict: str, gate: str, config: CloudConfig, store, driver: Path,
           message: str | None = None, by: str | None = None, no_run: bool = False, environ=None,
           runner=None, accept_blocking: bool = False) -> str:
    """Spec FR-46: record a gate decision on the laptop through `sdd approve` or `sdd reject`, with
    `--by`, `-m` and `--accept-blocking` passed on unchanged, pulling the stage back first if the
    cloud holds it; then queue the next stage unless `no_run`. Spec FR-47: in a Claude Code session,
    only the coordinator within DLG-001, checked before anything changes. Returns a short report."""
    repo = Path(repo)
    environ = os.environ if environ is None else environ
    if accept_blocking and verdict != "approve":
        raise CliRefusal("--accept-blocking is for an approval only")
    if in_agent_session(environ):
        refusal = delegation_refusal(repo, driver, feature_id, gate, by, manifest=repo / config.manifest)
        if refusal:
            raise CliRefusal(refusal)
        if accept_blocking and not message:   # DLG-001: "after recording a written decision for each"
            raise CliRefusal('approving past blocking checks needs the written decision for each: -m "..."')
    if verdict == "reject" and not message:
        raise CliRefusal('a rejection needs feedback: -m "what to change"')

    report = []
    if local_lease_copy(repo, feature_id).exists():
        report.append(pull(repo, feature_id, config, store, driver))
    command = ([verdict, feature_id, gate] + (["-m", message] if message else []) + (["--by", by] if by else [])
               + (["--accept-blocking"] if accept_blocking else []))
    if driver_command(repo, config, driver, command) != 0:
        raise CliRefusal(f"sdd {verdict} refused {feature_id} at the {gate} gate (its message is above). "
                         "Nothing was queued.")
    report.append(f"{feature_id}: {VERDICT_DONE[verdict]} at the {gate} gate")
    if no_run:
        return "\n".join(report)
    if on_hold(store, feature_id):   # spec FR-52: the owner stopped automatic next runs
        report.append(f"{feature_id} is on hold, so the next stage was not queued. Allow it with: "
                      f"sdd-cloud release {feature_id}, then sdd-cloud run {feature_id}")
    else:
        report.append(send(repo, feature_id, config, store, driver, runner, started_by=by or "owner"))
    return "\n".join(report)


def driver_command(repo: Path, config: CloudConfig, driver: Path, args: list) -> int:
    """Run one driver command for this repository. Its output goes straight to the terminal, so the
    owner sees its messages and any question it asks."""
    env = {**os.environ, "SDD_HOME": str(repo), "SDD_MANIFEST": str(Path(repo) / config.manifest)}
    return subprocess.run([sys.executable, str(driver), *args], cwd=repo, env=env).returncode


def records(repo: Path, feature_id: str, files: list, config: CloudConfig, environ=None) -> str:
    """Spec FR-48: put the owner's record files into the feature's worktree at the `records`
    destinations in sdd-cloud.yaml, and commit only them, under the laptop's git identity. Refused
    in a Claude Code session and while the cloud holds the feature; every file is checked before
    any is placed."""
    repo = Path(repo)
    environ = os.environ if environ is None else environ
    if in_agent_session(environ):
        raise CliRefusal("records are the owner's: run sdd-cloud records from your own terminal, "
                         "not from a Claude Code session.")
    if local_lease_copy(repo, feature_id).exists():
        raise CliRefusal(f"{feature_id} is held by the cloud. Bring it back first: sdd-cloud pull {feature_id}")
    worktree = FeatureState(repo, feature_id, config.worktree_ignored_keep).worktree
    if not worktree.exists():
        raise CliRefusal(f"{feature_id} has not started: there is no worktree to put records in.")

    placed = [(Path(file), record_place(Path(file), config.records)) for file in files]
    for source, place in placed:
        (worktree / place).parent.mkdir(parents=True, exist_ok=True)
        (worktree / place).write_bytes(source.read_bytes())
    paths = [str(place) for _, place in placed]
    run_git(worktree, "add", "--", *paths)
    if not run_git(worktree, "status", "--porcelain", "--", *paths):
        return f"{feature_id}: those records are already committed. Nothing changed."
    names = ", ".join(source.name for source, _ in placed)
    run_git(worktree, "commit", "-q", "-m", f"chore({feature_id}): product owner records {names}", "--", *paths)
    return f"{feature_id}: committed {names}"


def record_place(source: Path, rules: list) -> PurePosixPath:
    """Where a record goes in the worktree: the folder of the first `records` rule whose `match`
    fits its name. Refused if the file is missing, no rule fits, or the folder leaves the worktree."""
    if not source.is_file():
        raise CliRefusal(f"{source} is not a file.")
    folder = next((rule["to"] for rule in rules if fnmatch.fnmatchcase(source.name, rule["match"])), None)
    if folder is None:
        raise CliRefusal(f"{source.name} matches no `records` destination in sdd-cloud.yaml. Nothing was placed.")
    place = PurePosixPath(folder) / source.name
    if place.is_absolute() or ".." in place.parts:
        raise CliRefusal(f"the `records` destination {folder} leaves the worktree. Nothing was placed.")
    return place


def main(argv: list[str]) -> int:
    """Every sdd-cloud command, from anywhere in the repository. A refusal prints its reason and
    returns 1."""
    args = command_line().parse_args(argv)
    name = " ".join(filter(None, [args.command, getattr(args, "image_command", None),
                                  getattr(args, "lease_command", None), getattr(args, "pictures_command", None),
                                  getattr(args, "wave_command", None)]))
    repo = Path(run_git(Path.cwd(), "rev-parse", "--show-toplevel"))
    try:
        report = dispatch(args, repo, load_config(repo / "sdd-cloud.yaml"))
        if report:   # image build prints as it goes, and an empty audit has nothing to show
            print(report)
    except (CliRefusal, ActionRefused, LeaseError, GitRefusal, RuntimeError, ConfigError,
            ImageBuildRefusal, AuditReadError, PicturesRefused, LogsRefused, SuiteRefused,
            MergeStepStopped, TrainRefused, LandRefused) as refusal:
        print(f"sdd-cloud {name}: {refusal}", file=sys.stderr)
        return 1
    return 0


def dispatch(args, repo: Path, config: CloudConfig) -> str:
    """Run the chosen command and return what to print."""
    if args.command == "image":
        build_image(repo, config, os.environ, dry_run=args.dry_run, tfvars_file=args.tfvars)
        return ""
    if args.command == "records":
        return records(repo, args.feature_id, args.files, config)
    if args.command == "audit":
        return "\n".join(json.dumps(event) for event in merged_audit(repo, args.feature_id))
    if args.command == "pictures":
        return check_pictures(repo, args.feature_id, config, scripts=args.scripts)
    if args.command == "merge-step":   # on the laptop only: no bucket, no job
        return merge_step(repo, args.feature_id, config)
    if args.command == "onboard":      # before any bucket exists: the owner's commands, from the settings
        return onboard_text(repo, config, os.environ)
    store, driver = open_repository_store(config), repo / config.driver   # phase 6, SC-11: its prefix if set
    for feature_id in copy_missing_leases(repo, store):   # phase 6, FR-72: before any other step
        # On stderr, so the output of status --json stays JSON.
        print(f"{feature_id}: the cloud started it, so this laptop now shows it as cloud "
              f"(sdd-cloud status {feature_id}).", file=sys.stderr)
    if args.command == "train" and args.report is not None:
        statuses = {row["id"]: row for row in driver_status(repo, config, driver)}
        return train_report(repo, args.report or None, config, store, statuses)
    if args.command == "train":
        return start_train(repo, args.feature_ids, config, store, open_runner(config.region))
    name, email = git_identity(repo)
    who = f"{name} <{email}>"   # logged by the lease commands (FR-26: who broke a lease)
    if args.command == "run" and args.ready:
        if args.feature_id:
            raise CliRefusal("run takes a feature or --ready, not both.")
        return run_ready(repo, config, store, driver, open_runner(config.region))
    if args.command == "run":
        if not args.feature_id:
            raise CliRefusal("run needs a feature (run F-NNN), or --ready for every ready feature.")
        return send(repo, args.feature_id, config, store, driver, open_runner(config.region),
                    merge_refs=args.merge_refs, on_conflict=args.on_conflict, priority=args.priority)
    if args.command == "intake":
        return intake(repo, Path(args.intent), config, store, open_runner(config.region))
    if args.command == "pull" and args.nightly:
        return pull_nightly(repo, store)
    if args.command == "pull" and args.at_pr_gate:
        if args.feature_id:
            raise CliRefusal("pull takes a feature or --at-pr-gate, not both.")
        return pull_at_pr_gate(repo, config, store, driver)
    if args.command == "pull":
        if not args.feature_id:
            raise CliRefusal("pull needs a feature (pull F-NNN), --at-pr-gate for every feature at its pr gate, "
                             "or --nightly for the nightly results.")
        return pull(repo, args.feature_id, config, store, driver)
    if args.command == "sync-base":
        return sync_base(repo, config, store)
    if args.command == "land":   # a person only: ask() says no without a terminal
        return land(repo, args.run_id, config, store, driver, ask)
    if args.command == "wave":   # phase 7, P19: the owner's two acts per wave; ask() says no without a terminal
        from sdd_cloud.wave_acts import approve_start, land_wave, reject_wave   # here: wave_acts uses this module's pull
        if args.wave_command == "land":
            return land_wave(repo, args.wave, args.message, config, store, driver, ask)
        if args.wave_command == "reject":
            return reject_wave(repo, args.wave, args.features, args.message, config, store, driver, ask)
        return approve_start(repo, args.wave, args.message, config, store, driver, ask, intake_id=args.intake)
    if args.command == "gate-suite" and args.report is not None:
        return show_report(repo, args.feature_id, args.report or None, store)
    if args.command == "gate-suite":
        return start_suite(repo, args.feature_id, config, store, open_runner(config.region))
    if args.command == "draft":
        return draft(args.feature_id, args.gate, store, feedback=args.feedback)
    if args.command == "peek":
        return peek(repo, args.feature_id, store)
    if args.command == "logs":
        project = os.environ.get("SDD_CLOUD_PROJECT")
        if not project:
            raise CliRefusal("No project: set SDD_CLOUD_PROJECT.")
        return logs(args.feature_id, store, config.region, project, read_with_gcloud, follow=args.follow,
                    out=lambda line: print(line, flush=True), execution=args.execution)
    if args.command == "status":
        data = status_data(store, open_runner(config.region), config.slots, vcpu=budget_of(config))
        return json.dumps(data, indent=2) if args.json else status_text(data)
    if args.command == "watch":
        print("watching the bucket's events (Ctrl-C stops)", flush=True)
        watch(store, out=lambda line: print(line, flush=True))
        return ""
    if args.command == "decide":
        return decide(repo, args.feature_id, args.verdict, args.gate, config, store, driver,
                      message=args.message, by=args.by, no_run=args.no_run,
                      runner=None if args.no_run else open_runner(config.region),
                      accept_blocking=args.accept_blocking)
    if args.command == "hold":
        return hold(repo, args.feature_id, store, who)
    if args.command == "release":
        return lift_hold(repo, args.feature_id, store, who)
    if args.command == "cancel":
        return cancel_run(repo, args.feature_id, store, open_runner(config.region), who)
    if args.command == "release-quarantine":   # a person only: ask() says no without a terminal
        return release_quarantine(repo, args.feature_id, config, store, driver, ask, who, args.reason, args.run)
    return break_lease(repo, args.feature_id, store, open_runner(config.region), ask, who)   # lease break


def ask(question: str) -> bool:
    """A yes typed by a person. With no terminal to ask (an agent, a script) the answer is no."""
    return sys.stdin.isatty() and input(question).strip().lower().startswith("y")


def command_line() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sdd-cloud", description="Run SDD feature stages as cloud jobs.")
    commands = parser.add_subparsers(dest="command", required=True)
    run_command = commands.add_parser("run", help="send the feature's next stage to the cloud")
    run_command.add_argument("feature_id", nargs="?")
    run_command.add_argument("--ready", action="store_true",
                             help="queue every feature sdd status shows as ready and not on hold")
    run_command.add_argument("--merge", action="append", default=[], metavar="BRANCH", dest="merge_refs",
                             help="merge this branch into the feature branch before the stage (repeatable)")
    run_command.add_argument("--on-conflict", choices=MERGE_MODES, default="stop",
                             help="stop (default): run no stage; builder: at a rejected gate, the revise round "
                                  "resolves the conflict")
    run_command.add_argument("--priority", type=int, default=0,
                             help="0 to 999 (default 0); a higher priority starts first when slots are short")
    commands.add_parser("intake", help="send an intent file, or an intake folder with intent.md at its top, to the "
                        "cloud, where an intake run drafts the baseline, features.yml, the DLG-001 change and a G0 "
                        "pack").add_argument("intent")
    pull_command = commands.add_parser("pull", help="bring a finished stage back")
    pull_command.add_argument("feature_id", nargs="?")
    pull_command.add_argument("--nightly", action="store_true",
                              help="copy the nightly results to .sdd/coordinator/nightly/ instead")
    pull_command.add_argument("--at-pr-gate", action="store_true",
                              help="pull every feature the cloud holds at its pr gate, each with the pictures "
                                   "check reminder")
    commands.add_parser("sync-base", help="upload the base branch for the nightly suite")
    commands.add_parser("onboard", help="the owner's commands for putting this product in the cloud, filled in from "
                                        "sdd-cloud.yaml; opens no bucket (docs/onboarding.md)")
    commands.add_parser("land", help="merge a feature approved at its pr gate (or C-0, R-F-NNN) into the base, "
                        "push the base after asking, and send it to the cloud").add_argument("run_id", metavar="F-NNN")
    gate_suite = commands.add_parser("gate-suite", help="run the feature's full test suite in parallel shards, "
                                     "gitleaks and its browser specs, on its branch head (spec FR-59)")
    gate_suite.add_argument("feature_id")
    gate_suite.add_argument("--report", nargs="?", const="", metavar="SUITE_ID",
                            help="join a suite's results into .sdd/coordinator/gate-suite/ (default: the newest suite)")
    commands.add_parser("merge-step", help="merge the base into the feature's branch on the laptop, after "
                        "renumbering what both took since their merge base (spec FR-61)").add_argument("feature_id")
    train_command = commands.add_parser("train", help="a merge train: each feature on top of the ones before it, on "
                                        "throwaway branches, with a gate suite on each at once (spec FR-63)")
    train_command.add_argument("feature_ids", nargs="*", metavar="F-NNN", help="in the order they would merge")
    train_command.add_argument("--report", nargs="?", const="", metavar="TRAIN",
                               help="each car's verdict, and whether it counts for its feature's gate "
                                    "(default: the newest train)")
    draft_command = commands.add_parser("draft", help="the coordinator's draft decision for a gate")
    draft_command.add_argument("feature_id")
    draft_command.add_argument("gate")
    draft_command.add_argument("--feedback", action="store_true",
                               help="only the feedback, for: decide F-NNN reject <gate> -m \"$(...)\"")
    commands.add_parser("peek", help="how far the cloud's stage has got: its progress record, and its newest "
                                     "checkpoint in a ref that is not a branch").add_argument("feature_id")
    logs_command = commands.add_parser("logs", help="the stage's log: Cloud Logging while it runs, the bucket after")
    logs_command.add_argument("feature_id")
    logs_command.add_argument("--follow", action="store_true", help="keep reading until the stage ends")
    logs_command.add_argument("--execution", help="read Cloud Logging for this execution instead")
    status_command = commands.add_parser("status", help="every feature in the cloud, what needs action first, "
                                                        "and the slots in use")
    status_command.add_argument("--json", action="store_true", help="the same data as JSON")
    commands.add_parser("watch", help="print each event as it arrives, with the next command")
    decide_command = commands.add_parser("decide", help="record a gate decision on the laptop, then send the next "
                                                        "stage (pulls first if needed)")
    decide_command.add_argument("feature_id")
    decide_command.add_argument("verdict", choices=tuple(VERDICT_DONE))
    decide_command.add_argument("gate")
    decide_command.add_argument("-m", "--message", help="the approval's comment, or the rejection's feedback")
    decide_command.add_argument("--by", help="your GitHub login, passed to sdd approve or sdd reject")
    decide_command.add_argument("--no-run", action="store_true", help="record the decision only")
    decide_command.add_argument("--accept-blocking", action="store_true", help="approve although the review "
                                "pack lists blocking checks, as sdd approve --accept-blocking")
    records_command = commands.add_parser("records", help="put owner records into the feature's worktree and "
                                                          "commit them")
    records_command.add_argument("feature_id")
    records_command.add_argument("files", nargs="+")
    commands.add_parser("audit", help="the driver's and the jobs' audit events, merged by time"
                        ).add_argument("feature_id", nargs="?")
    lease = commands.add_parser("lease", help="the feature's lease").add_subparsers(dest="lease_command", required=True)
    lease.add_parser("break", help="give a stuck feature back to the laptop (asks first)").add_argument("feature_id")
    commands.add_parser("hold", help="no automatic next run for the feature").add_argument("feature_id")
    commands.add_parser("release", help="allow automatic next runs again").add_argument("feature_id")
    commands.add_parser("cancel", help="cancel a queued or running run; pull then gives the feature back"
                        ).add_argument("feature_id")
    released = commands.add_parser("release-quarantine", help="bring back a secret-found result a person "
                                   "has judged a false positive (asks first)")
    released.add_argument("feature_id")
    released.add_argument("--reason", required=True, help="why none of the findings is a secret")
    released.add_argument("--run", help="the run to release, when its lease was already broken")
    pictures = commands.add_parser("pictures", help="screen pictures").add_subparsers(dest="pictures_command",
                                                                                     required=True)
    check = pictures.add_parser("check", help="at the pr gate: take the feature's pictures again on the laptop and "
                                              "compare them with the cloud's")
    check.add_argument("feature_id")
    check.add_argument("--script", action="append", dest="scripts", metavar="NAME",
                       help="run only this package.json script (repeatable); default: every test:e2e:shots-* script")
    wave = commands.add_parser("wave", help="the owner's two approvals of a wave (phase 7)").add_subparsers(
        dest="wave_command", required=True)
    start = wave.add_parser("approve-start", help="approve a wave's start: for the first, bring the intake's drafts "
                            "into place, record G0, adopt the constitution; name the wave in DLG-001, commit, push "
                            "after asking, and make sdd/W<n>")
    start.add_argument("wave", metavar="W<n>")
    start.add_argument("-m", "--message", required=True, help="your words for the approval, kept in the commit and the audit trail")
    start.add_argument("--intake", metavar="I-<id>", help="the intake to bring in, when more than one waits or it is "
                       "already on this laptop")
    landing = wave.add_parser("land", help="approve a wave's end: bring back sdd/W<n>, run the pictures check, show "
                              "the end pack, merge into the base and push after asking, and write the next start pack")
    landing.add_argument("wave", metavar="W<n>")
    landing.add_argument("-m", "--message", required=True, help="your words for the approval, kept in the merge "
                         "commit and the audit trail")
    rejecting = wave.add_parser("reject", help="answer a wave's end with what to change: each named feature gets a "
                                "revise feature in the same wave, and the wave stays open until each is merged")
    rejecting.add_argument("wave", metavar="W<n>")
    rejecting.add_argument("features", nargs="+", metavar="F-NNN", help="the merged features to revise")
    rejecting.add_argument("-m", "--message", required=True, help="what to change, in your words: the revise "
                           "features' description, kept in the commit and the audit trail")
    image = commands.add_parser("image", help="the job image").add_subparsers(dest="image_command", required=True)
    build = image.add_parser("build", help="build the image in Cloud Build, set its digest in owner.tfvars and "
                                           "run terraform plan; you apply")
    build.add_argument("--tfvars", default=None, metavar="FILE",
                       help="the Terraform values file to read and update, when it is not this checkout's "
                            "tools/sdd-cloud/terraform/owner.tfvars (a build from the engine root names the "
                            "foundry's file)")
    build.add_argument("--dry-run", action="store_true", help="print each command; run and write nothing")
    return parser


def bring_back_branch(repo: Path, feature: FeatureState, bundle: Path, config: CloudConfig) -> None:
    """Fetch the cloud's feature branch and move the laptop's branch to it, only by fast-forward."""
    branch = feature_branch(feature.feature_id)
    cloud_ref = f"refs/remotes/cloud/{feature.feature_id}"
    fetch_from_bundle(repo, bundle, branch, cloud_ref)
    if feature.worktree.exists():
        fast_forward(feature.worktree, cloud_ref, config.snapshot_exclude)
    else:
        run_git(repo, "worktree", "add", "-q", "-b", branch, str(feature.worktree), cloud_ref)


def keep_coordinator_decisions(repo: Path, feature_id: str, store) -> None:
    """Add each decision the coordinator job made in the cloud (delegated mode, spec FR-50) to the
    laptop's decision log, once: each entry starts with a line naming its object. Its audit events
    become one file in `.sdd/audit.d/`, which the driver merges when it reads the trail."""
    log = Path(repo) / ".sdd" / "coordinator" / "overnight-decisions.md"
    kept = log.read_text() if log.exists() else ""
    for key in sorted(store.list(decisions_prefix(feature_id))):
        entry = store.read(key)[0].decode()
        if key.endswith(".audit.jsonl"):
            audit = Path(repo) / ".sdd" / "audit.d" / f"coordinator-{PurePosixPath(key).name}"
            audit.parent.mkdir(parents=True, exist_ok=True)
            audit.write_text(entry)
        elif entry.splitlines()[0] not in kept:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a") as out:
                out.write(entry)
            kept += entry


def keep_log_and_audit(repo: Path, feature_id: str, outputs: dict, folder: Path) -> None:
    """Append the job's driver log under a header naming the execution, and keep its audit events
    as their own file, which the driver merges when it reads the trail (adapter A1)."""
    execution = outputs["execution"]
    logs = Path(repo) / ".sdd" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    with open(logs / f"{feature_id}.log", "a") as log:
        log.write(f"\n==== cloud execution {execution} (run {outputs['run_id']}, attempt {outputs['attempt']}) ====\n")
        log.write((folder / "log.txt").read_text())
    audit = Path(repo) / ".sdd" / "audit.d"
    audit.mkdir(parents=True, exist_ok=True)
    (audit / f"{execution}.jsonl").write_bytes((folder / "audit.jsonl").read_bytes())
