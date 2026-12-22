"""Delegated mode: the coordinator job approves a gate itself (spec FR-50, Q8, US-09.3, R10; plan
section 13; tasks T051, T052).

After the coordinator job writes a draft (coordinate.py), and only when sdd-cloud.yaml at the run's
base commit says `coordination: {mode: delegated}`, this module:

1. checks that DLG-001 allows the decision: it names `claude-coordinator` and the feature and has
   not expired, by the owner's calendar (the same rule the driver and `decide` use);
2. checks that the cloud may take it: the draft is an approval, the gate is spec, plan, tasks or
   convergence, the review pack lists no blocking checks, the change touches no human-owned file
   and amends no constitution, and the owner has not put the feature on hold. Under wave approvals
   (phase 7, FR-87), pr too, once the design check and the gate suite on the feature's head have
   passed; while the suite is queued or running, the decision waits (waves.pr_gate_check);
3. approves through the driver, `sdd approve F-NNN <gate> --by claude-coordinator`, in the gate
   the job rebuilt;
4. queues the next stage from there: new inputs, the lease moved `held` -> `queued` on the new run
   (naming the previous run), and a queue entry for the dispatcher;
5. logs the decision in the bucket, which `pull` adds to `.sdd/coordinator/overnight-decisions.md`,
   and publishes a `delegated-approval` event.

Whenever a check fails, nothing is approved: the draft stands for the owner, with a
`delegation-refused` event that says why. The cloud never rejects a gate; a reject draft waits
for a person.

Under wave approvals (phase 7, FR-87, FR-92; T158) nothing waits for a person between a wave's two
approvals. A failure a revise round can fix is rejected by the coordinator, with the draft's
feedback, and the revise round is queued. The third failed attempt at one gate (G04), and every stop
the rules keep a person's, holds the feature instead, with its reason and the next command. Only
that feature stops: the rest of the wave goes on (settle_in_wave).
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from sdd_cloud.actions import REPLAN_PREFIX, ActionRefused, choose_action, row_for, wave_merge_choice
from sdd_cloud.agent_context import COORDINATOR, delegation_refusal, delegation_text, feature_waves, load_sdd_governed
from sdd_cloud.backends.base import AlreadyExists
from sdd_cloud.cli import CliRefusal, driver_status, new_run_id, upload_run_inputs
from sdd_cloud.config import ConfigError, load_config
from sdd_cloud.coordinate import Drafted, draft_feedback
from sdd_cloud.dispatch import enqueue
from sdd_cloud.events import publish
from sdd_cloud.github_push import PushRefused, push_after_gate
from sdd_cloud.gitops import run_git
from sdd_cloud.layout import decision_audit_key, decision_key, decisions_prefix, feature_branch, held_key, hold_key, rejection_key
from sdd_cloud.lease import LeaseError, move_lease, read_lease
from sdd_cloud.lease_commands import on_hold
from sdd_cloud.redact import credential_values, redact_text
from sdd_cloud.state_archive import FeatureState
from sdd_cloud.waves import pr_gate_check

# The gates the cloud may approve. Never constitution (DLG-001 does not delegate amendments),
# never pr (the laptop's pictures check comes first, NFR-14, and G5 is a person's code review),
# never replan (it does not run in the cloud).
CLOUD_GATES = ("spec", "plan", "tasks", "convergence")
# Phase 7, FR-87, FR-90: under wave approvals, also pr, after the design check and the gate suite
# (T157), and replan (T159): the owner's end approval of the wave is the person's review, and the
# pictures check runs at `wave land` (D27).
WAVE_GATES = ("pr", "replan")
# Phase 7, G04: a gate that fails this many times holds its feature for a person.
G04_LIMIT = 3
# The refusals a revise round can fix: under wave approvals the coordinator rejects for these and
# holds the feature for every other one (wave_outcome).
REVISABLE = ("the draft says reject", "the review pack lists blocking checks",
             "the design check found blocking differences")
# DLG-001's dates are the owner's. The job's clock is UTC, up to 11 hours behind Sydney.
OWNER_TIMEZONE = "Australia/Sydney"
# The driver's review pack says this when nothing blocks (tools/sdd.py build_pack).
NO_BLOCKING_CHECKS = "## Blocking checks: none"


def gate_refusal(gate: str, decision: str | None, review_pack: str, changed: list, protected_by,
                 governed, cloud_gates: tuple = CLOUD_GATES) -> str | None:
    """Why the cloud may not approve this gate, or None. `protected_by(path)` names the rule that
    makes a path human-owned, or returns None. `governed` is the driver's governance library
    (sdd_governed.py): it names the folder of approval records and the constitution draft's path,
    so another repository's driver is followed as DLG-001's path is (T103). `cloud_gates` are the
    gates the cloud may decide for this feature (cloud_gates_for)."""
    if decision != "approve":
        return f"the draft says {decision}"
    if gate not in cloud_gates:
        return f"the {gate} gate is never decided in the cloud"
    if not review_pack:
        return "the review pack could not be read"
    # The driver writes its blocking heading last; earlier ones are quoted from the review.
    headings = [line.strip() for line in review_pack.splitlines() if line.startswith("## Blocking checks")]
    if not headings or headings[-1] != NO_BLOCKING_CHECKS:
        return "the review pack lists blocking checks"
    if governed.DRAFT in changed:
        return "the change amends the constitution"
    # The driver writes each approval's record itself, so those are not a human-owned change. The
    # driver names the folder with no closing slash; the slash keeps out a folder that only starts
    # with the same name.
    approval_records = governed.APPROVALS.rstrip("/") + "/"
    owned = [path for path in changed if not path.startswith(approval_records) and protected_by(path)]
    if owned:
        return f"the change touches human-owned files: {', '.join(owned)}"
    return None


def wave_approvals_refusal(record: dict, today: dt.date) -> str | None:
    """Phase 7, FR-84: why DLG-001 does not allow two approvals per wave today, or None. `record`
    is DLG-001 as the driver reads it (delegation_record). It must say `wave_approvals: true`, name
    claude-coordinator, and not be past `expires`; the last day counts, as in the driver
    (sdd_governed.delegated_agent). `today` is the owner's day (use_owner_calendar)."""
    if record.get("wave_approvals") is not True:
        return ("DLG-001 does not allow wave approvals: the owner applies "
                "tools/sdd-cloud/docs/proposals/dlg-001-wave-approvals.patch first")
    if record.get("delegate_github") != COORDINATOR:
        return f"DLG-001 does not name {COORDINATOR}"
    try:
        expires = dt.date.fromisoformat(str(record.get("expires")))
    except ValueError:
        return f"DLG-001's expires date ({record.get('expires')}) cannot be read"
    if today > expires:
        return f"DLG-001 expired on {expires}: the owner renews it"
    return None


def wave_refusal(config, record: dict, wave: str, today: dt.date) -> str | None:
    """Phase 7, FR-84: why the orchestrator may not act for `wave` between its two approvals, or
    None. Every part B action asks this first: the switch in sdd-cloud.yaml, then DLG-001, then
    the wave named in `waves_named`, which the owner's start approval adds."""
    if not config.coordination.get("wave_approvals"):
        return "wave approvals are off in sdd-cloud.yaml (coordination.wave_approvals)"
    reason = wave_approvals_refusal(record, today)
    if reason:
        return reason
    if wave not in (record.get("waves_named") or []):
        return f"{wave} is not in DLG-001's waves_named: the owner's start approval names it"
    return None


def cloud_gates_for(config, record: dict, wave: str | None, today: dt.date) -> tuple:
    """The gates the cloud may decide for a feature of `wave`: the wave gates too, while the guard
    allows wave approvals for that wave (FR-84, FR-87)."""
    if wave and wave_refusal(config, record, wave, today) is None:
        return CLOUD_GATES + WAVE_GATES
    return CLOUD_GATES


def decide_in_cloud(store, drafted: Drafted, feature_id: str, run_id: str, gate: str, driver: Path,
                    execution: str) -> str:
    """Steps 1 to 5 of the module docstring, after a draft. Returns a line for the job's log."""
    repo, inputs = drafted.repo, drafted.inputs
    config = repository_config(repo)
    if config is None or config.coordination.get("mode") != "delegated":
        return f"{feature_id}: draft mode, so the decision is the owner's"
    # The run's own base: under wave approvals the wave's branch (T156), which the gate was rebuilt on.
    config = dataclasses.replace(config, base_branch=inputs["base_branch"])
    use_owner_calendar()
    cloud_gates = feature_cloud_gates(repo, config, driver, feature_id)
    reason = refusal(store, repo, inputs, config, driver, feature_id, gate, drafted.decision, cloud_gates)
    if reason is None and gate == "pr":   # phase 7, FR-87: the design check and the gate suite first
        lease = read_lease(store, feature_id)
        check = pr_gate_check(store, repo, inputs, config, feature_id, run_id, gate, lease.data["priority"])
        if check.waiting:
            publish(store, "decision-waiting", feature_id, run_id, execution, {"gate": gate, "reason": check.waiting})
            return f"{feature_id}: the {gate} decision waits: {check.waiting}"
        reason = check.refusal
    if reason and cloud_gates != CLOUD_GATES and not on_hold(store, feature_id):
        return settle_in_wave(store, drafted, config, driver, feature_id, run_id, gate, reason, execution)
    if reason is None:
        reason = approve(repo, config, driver, feature_id, gate, drafted.key, execution)
    next_run = None
    if reason is None:
        try:
            # Phase 7, FR-88: under wave approvals a pr approval is followed by the wave merge (T160).
            wave_merge = wave_merge_choice(config) if gate == "pr" and cloud_gates != CLOUD_GATES else None
            next_run, choice = queue_next_stage(store, repo, config, driver, inputs, feature_id, run_id, gate,
                                                choice=wave_merge)
        except (ActionRefused, CliRefusal, LeaseError) as error:
            reason = f"approved in the job's copy, but the next stage could not be queued ({error})"
    if reason:
        publish(store, "delegation-refused", feature_id, run_id, execution,
                {"gate": gate, "decision": drafted.decision, "reason": reason})
        return f"{feature_id}: not approved in the cloud: {reason}. The draft stands for the owner."
    key = log_decision(store, repo, driver, feature_id, run_id, gate, drafted.key, next_run, choice, execution)
    publish(store, "delegated-approval", feature_id, run_id, execution,
            {"gate": gate, "decision": "approve", "next_run": next_run, "stage": choice.stage, "log": key})
    pushed = push_quietly(store, repo, config, feature_id, run_id, execution) if cloud_gates != CLOUD_GATES else ""
    return f"{feature_id}: approved the {gate} gate as {COORDINATOR}; queued run {next_run} ({choice.stage}){pushed}"


def push_quietly(store, repo: Path, config, feature_id: str, run_id: str, execution: str) -> str:
    """Phase 7, T164 (FR-89): after a gate approved under wave approvals, a copy of the feature's branch
    for the owner to follow. A refused push never undoes the decision: `status` shows its reason."""
    try:
        said = push_after_gate(repo, config, feature_branch(feature_id), dict(os.environ),
                               int(dt.datetime.now(dt.timezone.utc).timestamp()))
    except (PushRefused, OSError, KeyError, ValueError) as error:   # OSError: the network, as urllib raises it
        publish(store, "push-refused", feature_id, run_id, execution,
                {"branch": feature_branch(feature_id), "reason": str(error)})
        return f"; not pushed: {error}"
    return f"; {said}"


def repository_config(repo: Path):
    """sdd-cloud.yaml at the run's base commit, or None (no file, or one that does not load)."""
    path = Path(repo) / "sdd-cloud.yaml"
    if not path.is_file():
        return None
    try:
        return load_config(path)
    except ConfigError:
        return None


def owner_today() -> dt.date:
    """Today by the owner's calendar, which DLG-001's dates use."""
    return dt.datetime.now(ZoneInfo(OWNER_TIMEZONE)).date()


def use_owner_calendar() -> None:
    """So `date.today()`, in the driver's DLG-001 rule and in the driver itself, is the owner's day."""
    os.environ["TZ"] = OWNER_TIMEZONE
    time.tzset()


def feature_cloud_gates(repo: Path, config, driver: Path, feature_id: str) -> tuple:
    """The gates the cloud may decide for this run, from its wave and DLG-001 at the base."""
    wave = run_wave(Path(repo) / config.manifest, feature_id)
    return cloud_gates_for(config, delegation_record(repo, driver), wave, owner_today())


def run_wave(manifest: Path, run_for: str) -> str | None:
    """The wave a run belongs to: a feature's own; for a replanning run, the wave it follows, R-W<n>
    itself or R-F-NNN's feature's (T159). None for the constitution run."""
    followed = run_for.removeprefix(REPLAN_PREFIX)
    waves = feature_waves(manifest)
    if followed in waves:
        return waves[followed]
    return followed if followed != run_for and followed in set(waves.values()) else None


def refusal(store, repo: Path, inputs: dict, config, driver: Path, feature_id: str, gate: str,
            decision: str | None, cloud_gates: tuple = CLOUD_GATES) -> str | None:
    """Steps 1 and 2."""
    if on_hold(store, feature_id):
        return f"the owner put {feature_id} on hold, so no next stage starts by itself"
    # A replanning run follows a feature or a wave, so DLG-001 names it through them: under wave
    # approvals the guard has already checked DLG-001 for that wave (cloud_gates, T159).
    named = None if gate == "replan" and gate in cloud_gates else delegation_refusal(
        repo, driver, feature_id, gate, COORDINATOR, manifest=Path(repo) / config.manifest)
    return (named
            or gate_refusal(gate, decision, review_pack(repo, feature_id, gate),
                            changed_files(repo, inputs, feature_id), protected_rule(repo),
                            load_sdd_governed(driver), cloud_gates))


def review_pack(repo: Path, feature_id: str, gate: str) -> str:
    pack = Path(repo) / ".sdd" / "review" / feature_id / f"{gate}.md"
    return pack.read_text() if pack.is_file() else ""


def changed_files(repo: Path, inputs: dict, feature_id: str) -> list[str]:
    """Every file the feature branch changed since it left the base branch."""
    names = run_git(repo, "diff", "--name-only", f"{inputs['base_branch']}...{feature_branch(feature_id)}")
    return [name for name in names.splitlines() if name]


def protected_rule(repo: Path):
    """The repository's own list of human-owned paths, from the base branch: the same list its
    hooks and CI use. A repository without one protects nothing here."""
    module_file = Path(repo) / ".claude" / "hooks" / "protected_paths.py"
    if not module_file.is_file():
        return lambda path: None
    spec = importlib.util.spec_from_file_location("protected_paths", module_file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.protected_by


def approve(repo: Path, config, driver: Path, feature_id: str, gate: str, draft: str, execution: str) -> str | None:
    """Step 3: the driver records the approval, as `decide --by claude-coordinator` does on the
    laptop. Returns None, or why the driver refused."""
    name = delegation_record(repo, driver).get("delegate_name") or COORDINATOR
    done = subprocess.run([sys.executable, str(driver), "approve", feature_id, gate, "--by", COORDINATOR,
                           "--name", name, "-m", f"Approved in the cloud by the coordinator job under DLG-001. Draft: {draft}"],
                          cwd=repo, env=driver_env(repo, config, execution), capture_output=True, text=True)
    return driver_refusal(done, "approval")


def driver_env(repo: Path, config, execution: str) -> dict:
    """The driver's environment in the rebuilt gate: the cloud job's, with this job's audit file."""
    return {**os.environ, "SDD_HOME": str(repo), "SDD_MANIFEST": str(Path(repo) / config.manifest),
            "SDD_CLOUD_JOB": "1", "SDD_AUDIT_FILE": audit_file(execution)}


def driver_refusal(done: subprocess.CompletedProcess, what: str) -> str | None:
    if done.returncode == 0:
        return None
    said = (done.stderr or done.stdout).strip().splitlines()
    return f"the driver refused the {what}: {said[-1] if said else f'exit {done.returncode}'}"


def audit_file(execution: str) -> str:
    """Where the driver writes this job's audit events, relative to the repository (adapter A1)."""
    return f".sdd/audit.d/{execution}.jsonl"


def queue_next_stage(store, repo: Path, config, driver: Path, inputs: dict, feature_id: str, run_id: str,
                     gate: str, decided: str = "approved", choice=None):
    """Step 4. The lease moves only if it is still `held` on this run, so a feature the owner pulled
    meanwhile is never taken back. `choice` is the next run's action when it is not the driver's
    next stage: the wave merge after a pr approval under wave approvals (T160)."""
    choice = choice or choose_action(row_for(driver_status(repo, config, driver), feature_id), config)
    next_run = new_run_id(feature_id)
    queue_run(store, repo, config, inputs, feature_id, run_id, choice, next_run,
              f"wip({feature_id}): {gate} gate {decided} by {COORDINATOR} in the cloud before run {next_run}")
    return next_run, choice


def queue_run(store, repo: Path, config, inputs: dict, feature_id: str, run_id: str, choice, next_run: str,
              title: str) -> None:
    """Queue `next_run` (`choice`) as the coordinator, after `run_id`, whose lease must still be `held`:
    upload its inputs from `repo`, move the lease and add the queue entry. A delegated decision does it,
    and the step job after a conflict with the wave (T161)."""
    lease = read_lease(store, feature_id)
    if lease is None or lease.data["run_id"] != run_id or lease.data["state"] != "held":
        raise LeaseError(f"{feature_id} changed while the coordinator decided (it was pulled or broken)")
    feature = FeatureState(repo, feature_id, config.worktree_ignored_keep)
    upload_run_inputs(repo, feature, next_run, choice, config, store, COORDINATOR, title, identity=inputs["git_identity"])
    # The lease as read above: if the owner pulled or broke it since, this move is refused.
    moved = move_lease(store, lease, "queued", run_id=next_run, started_by=COORDINATOR, previous_run=run_id,
                       execution=None, job=None, attempt=0, **{"class": choice.stage_class})
    enqueue(store, moved.data)


def delegation_record(repo: Path, driver: Path) -> dict:
    """DLG-001 as the driver reads it (T103), or {} if there is none."""
    text = delegation_text(repo, load_sdd_governed(driver))
    return (yaml.safe_load(text) or {}) if text else {}


def log_decision(store, repo: Path, driver: Path, feature_id: str, run_id: str, gate: str, draft: str,
                 next_run: str, choice, execution: str) -> str:
    """Step 5: one entry in the form `pull` adds to `.sdd/coordinator/overnight-decisions.md`. Its
    first line names the object, so `pull` adds it once."""
    key = decision_key(feature_id, run_id, gate)
    at = dt.datetime.now(ZoneInfo(OWNER_TIMEZONE))
    expires = delegation_record(repo, driver).get("expires")
    entry = (f"<!-- {key} -->\n"
             f"## {at:%Y-%m-%d %H:%M} ({OWNER_TIMEZONE}): {feature_id} {gate} gate approved by {COORDINATOR} (cloud)\n\n"
             f"- Under DLG-001, which names {feature_id} and expires {expires}.\n"
             "- The review pack listed no blocking checks, and the change touches no human-owned file.\n"
             f"- Draft: {draft}.\n"
             f"- Next stage queued: run {next_run}, {choice.stage} ({choice.stage_class}).\n"
             f"- Decided by the coordinator job, execution {execution}, after run {run_id}.\n\n")
    events = Path(repo) / audit_file(execution)
    audit = redact_text(events.read_text(), credential_values(dict(os.environ))) if events.is_file() else ""
    for name, body in ((decision_audit_key(feature_id, run_id, gate), audit), (key, entry)):
        try:
            store.create(name, body.encode())
        except AlreadyExists:
            pass   # an earlier attempt logged it
    return key


# Between a wave's two approvals (phase 7, FR-87, FR-92; T158) ---------------------------------------

def wave_outcome(reason: str, gate: str) -> str:
    """`reject` for a failure a revise round can fix, `hold` for a stop the rules keep a person's. A
    replan gate always holds: the driver approves a clean one by itself, so one that waits is blocked,
    most often by a constitution amendment, which stays the owner's (FR-86; T159)."""
    if gate == "replan":
        return "hold"
    failed_suite = reason.startswith("the gate suite ") and " failed on " in reason
    return "reject" if reason.startswith(REVISABLE) or failed_suite else "hold"


def settle_in_wave(store, drafted: Drafted, config, driver: Path, feature_id: str, run_id: str, gate: str,
                   reason: str, execution: str) -> str:
    """Reject and queue the revise round, or, at the G04 limit or for a stop, hold the feature."""
    attempt = failed_attempts(store, feature_id, gate) + 1
    outcome = wave_outcome(reason, gate)
    if outcome == "reject" and attempt < G04_LIMIT:
        return reject_and_revise(store, drafted, config, driver, feature_id, run_id, gate, reason, attempt, execution)
    if outcome == "reject":
        reason = f"the {gate} gate failed {G04_LIMIT} times (G04); the last: {reason}"
    return hold_feature(store, feature_id, run_id, gate, reason, execution)


def failed_attempts(store, feature_id: str, gate: str) -> int:
    """The gate's earlier rejections in the cloud, from the decision log."""
    return sum(1 for key in store.list(decisions_prefix(feature_id)) if key.endswith(f"-{gate}-rejected.md"))


def reject_and_revise(store, drafted: Drafted, config, driver: Path, feature_id: str, run_id: str, gate: str,
                      reason: str, attempt: int, execution: str) -> str:
    """The driver records the rejection with the feedback, then the revise round is queued as the
    next stage. If either is refused, the feature is held instead."""
    repo, inputs = drafted.repo, drafted.inputs
    feedback = rejection_feedback(store.read(drafted.key)[0].decode(), reason)
    done = subprocess.run([sys.executable, str(driver), "reject", feature_id, gate, "--by", COORDINATOR, "-m", feedback],
                          cwd=repo, env=driver_env(repo, config, execution), capture_output=True, text=True)
    refused = driver_refusal(done, "rejection")
    if refused:
        return hold_feature(store, feature_id, run_id, gate, refused, execution)
    try:
        next_run, choice = queue_next_stage(store, repo, config, driver, inputs, feature_id, run_id, gate, "rejected")
    except (ActionRefused, CliRefusal, LeaseError) as error:
        return hold_feature(store, feature_id, run_id, gate,
                            f"rejected in the job's copy, but the revise round could not be queued ({error})", execution)
    key = log_rejection(store, repo, feature_id, run_id, gate, reason, feedback, next_run, choice, attempt, execution)
    publish(store, "delegated-rejection", feature_id, run_id, execution,
            {"gate": gate, "reason": reason, "next_run": next_run, "stage": choice.stage, "attempt": attempt, "log": key})
    return (f"{feature_id}: rejected the {gate} gate as {COORDINATOR} ({reason}); queued run {next_run} "
            f"({choice.stage}), failed attempt {attempt} of {G04_LIMIT}")


def rejection_feedback(draft: str, reason: str) -> str:
    """What the revise round reads: the draft's feedback, and what the coordinator found if the draft
    itself did not ask for the rejection."""
    parts = [draft_feedback(draft)] if draft_feedback(draft) not in ("", "none") else []
    if reason != "the draft says reject" or not parts:
        parts.append(f"The coordinator found: {reason}.")
    return "\n\n".join(parts)


def log_rejection(store, repo: Path, feature_id: str, run_id: str, gate: str, reason: str, feedback: str,
                  next_run: str, choice, attempt: int, execution: str) -> str:
    """The rejection's entry for the owner's decision log, in the form log_decision writes."""
    key = rejection_key(feature_id, run_id, gate)
    at = dt.datetime.now(ZoneInfo(OWNER_TIMEZONE))
    entry = (f"<!-- {key} -->\n"
             f"## {at:%Y-%m-%d %H:%M} ({OWNER_TIMEZONE}): {feature_id} {gate} gate rejected by {COORDINATOR} "
             "(cloud, wave approvals)\n\n"
             f"- Why: {reason}.\n"
             f"- Feedback for the revise round: {feedback.replace(chr(10), ' ')}\n"
             f"- Revise round queued: run {next_run}, {choice.stage} ({choice.stage_class}).\n"
             f"- This is failed attempt {attempt} of {G04_LIMIT} (G04) at this gate; the third holds the feature.\n"
             f"- Decided by the coordinator job, execution {execution}, after run {run_id}.\n\n")
    events = Path(repo) / audit_file(execution)
    audit = redact_text(events.read_text(), credential_values(dict(os.environ))) if events.is_file() else ""
    for name, body in ((decision_audit_key(feature_id, run_id, gate), audit), (key, entry)):
        try:
            store.create(name, body.encode())
        except AlreadyExists:
            pass   # an earlier attempt logged it
    return key


def hold_feature(store, feature_id: str, run_id: str, gate: str, reason: str, execution: str,
                 where: str | None = None, next_command: str | None = None) -> str:
    """FR-92, SC-19: hold only this feature, with its reason and the next command. The starter starts
    nothing for it, the features that depend on it wait, and the rest of the wave goes on. The end pack
    lists it (T162). A hold that is not at a gate (a wave merge, T160; a resolve-merge run, T161) names
    `gate` as its step, says `where` it stopped, and gives its own next command."""
    where = where or f"the {gate} gate"
    next_command = next_command or f"sdd-cloud pull {feature_id}, then decide the {gate} gate yourself"
    at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    store.put_bytes(hold_key(feature_id), json.dumps({"by": COORDINATOR, "at": at, "gate": gate, "where": where,
                                                      "run_id": run_id, "reason": reason,
                                                      "next": next_command}).encode())
    key = held_key(feature_id, run_id, gate)
    local = dt.datetime.now(ZoneInfo(OWNER_TIMEZONE))
    entry = (f"<!-- {key} -->\n"
             f"## {local:%Y-%m-%d %H:%M} ({OWNER_TIMEZONE}): {feature_id} held by {COORDINATOR} at {where} "
             "(cloud, wave approvals)\n\n"
             f"- Why: {reason}.\n"
             f"- Next: {next_command}.\n"
             "- Only this feature stops: features that depend on it wait, and the rest of the wave goes on.\n"
             f"- Decided by the coordinator job, execution {execution}, after run {run_id}.\n\n")
    try:
        store.create(key, entry.encode())
    except AlreadyExists:
        pass   # an earlier attempt logged it
    publish(store, "feature-held", feature_id, run_id, execution, {"gate": gate, "reason": reason, "next": next_command})
    return f"{feature_id}: held at {where}: {reason}. Next: {next_command}"
