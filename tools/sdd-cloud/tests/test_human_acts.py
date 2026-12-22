"""The cloud never records a human act (phase 6, SC-12; spec FR-64; tasks T130).

Five acts stay with people (FR-64), each with its rule:
1. G0, the baseline approval;
2. the constitution gate (DLG-001 `not_delegated`);
3. naming features in DLG-001, a human-owned file;
4. the pr review, G5, after the pictures check (NFR-14);
5. merge and push (DLG-001 `not_delegated`).

One test for each:
- Acts 1 and 3: an intake run whose Claude writes the G0 approval or DLG-001 itself keeps nothing.
- Acts 2 and 4: in delegated mode, even with DLG-001 naming the run, the coordinator job turns an
  approve draft at the constitution or pr gate into a draft for the owner. Nothing is approved or
  queued.
- Act 5: every coordinator kind (coordinate, start, requeue), and the step job that finishes a
  feature after its pr gate, runs with a git that records each command. None is a merge or a push.
"""
import json
import os
import shutil

import pytest
from conftest import FIXTURES
from driver import DRIVER, FEATURE_ID, STUB_SPECIFY_DIR, make_sdd_home, run_driver
from gitrepo import git
from test_constitution_run import C0, MANIFEST as MANIFEST_WITH_MISSION, SETTINGS, in_job as constitution_job
from test_coordinate import STUB_COORDINATOR_DIR, run_coordinator
from test_delegated import APPROVE_DRAFT, DELEGATION, gate_waiting, queued_runs
from test_intake_job import claude_writes, files_on_the_branch, good_drafts, outcome_of, run_intake_job, sent_intake
from test_retries import failed_in_cloud, in_job as kind_job
from test_round_trip import CONFIG, STUB_CLAUDE_DIR, run_job
from test_starter import laptop as starter_laptop, one_pass, settings as starter_settings

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.events import read_events
from sdd_cloud.lease import read_lease
from sdd_cloud.nightly import sync_base
from sdd_cloud.starter import start_pass

GIT_RECORDER = FIXTURES / "git-recorder"
needs_gitleaks = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")


# Acts 1 and 3: G0 and DLG-001 ------------------------------------------------------------------

@needs_gitleaks
@pytest.mark.parametrize("path, text", [
    ("governance/approvals/project/G0.yaml", "gate: G0\ndecision: approved\n"),        # act 1
    ("governance/decisions/agent-delegation.yaml", "id: DLG-001\nfeatures_named: [F-900]\n"),   # act 3
], ids=["act-1-g0", "act-3-dlg001"])
def test_sc12_an_intake_that_records_g0_or_names_features_itself_keeps_nothing(tmp_path, path, text):
    store, intake_id, run_id = sent_intake(tmp_path)

    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, good_drafts(), {path: text}))

    result, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == f"failed at drafts-only ({path} changed)"
    base = git(tmp_path / "laptop" / "home", "rev-parse", "HEAD")
    assert files_on_the_branch(tmp_path, store, result, intake_id, base) == []


# Acts 2 and 4: the constitution and pr gates ---------------------------------------------------

def delegated_settings(home, named):
    """sdd-cloud.yaml in delegated mode and a DLG-001 that names `named`, committed at the base."""
    (home / "sdd-cloud.yaml").write_text(
        (FIXTURES / "sdd-cloud.round-trip.yaml").read_text()
        + "coordination: {mode: delegated, features_from: governance/decisions/agent-delegation.yaml}\n")
    record = home / "governance" / "decisions" / "agent-delegation.yaml"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(DELEGATION.format(features=named, expires="2099-12-31"))


def constitution_at_its_gate(tmp_path):
    """C-0 ran in the cloud to its gate, in delegated mode, with DLG-001 naming C-0."""
    home = make_sdd_home(tmp_path / "laptop")
    (home / "features.yml").write_text(MANIFEST_WITH_MISSION)
    delegated_settings(home, named=C0)
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "the mission, delegated mode and DLG-001")
    (home / ".sdd" / "state" / f"{C0}.json").unlink()
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    start_pass(store, tmp_path / "starter", "sdd-coordinate-start1", config=SETTINGS, driver=DRIVER)
    run_id = read_lease(store, C0).data["run_id"]
    stepped = constitution_job(tmp_path, "step-1", run_id)
    assert stepped.returncode == 0, stepped.stdout + stepped.stderr
    return store, run_id


def pr_gate_waiting(tmp_path):
    """F-900 ran in the cloud to its pr gate, in delegated mode, with DLG-001 naming F-900."""
    home = make_sdd_home(tmp_path / "laptop")
    delegated_settings(home, named=FEATURE_ID)
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "delegated mode and DLG-001")
    approved_at(home, "convergence")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    stepped = run_job(tmp_path, tmp_path / "bucket", run_id, SDD_STUB_DRIVER=str(DRIVER))
    assert stepped.returncode == 0, stepped.stdout + stepped.stderr
    return store, run_id


def approved_at(home, gate):
    """F-900 started, its run state moved to `gate`, and the gate approved by a person."""
    assert run_driver(home, "start", FEATURE_ID).returncode == 0
    run_state = home / ".sdd" / "worktrees" / FEATURE_ID / ".specify" / "workflows" / "runs" / "stub-run" / "state.json"
    run_state.write_text(json.dumps({"status": "failed", "current_step_id": f"gate-{gate}"}) + "\n")
    approved = run_driver(home, "approve", FEATURE_ID, gate)
    assert approved.returncode == 0, approved.stdout + approved.stderr


@pytest.mark.parametrize("run_for, gate, waiting", [
    (C0, "constitution", constitution_at_its_gate),   # act 2
    (FEATURE_ID, "pr", pr_gate_waiting),               # act 4
], ids=["act-2-constitution", "act-4-pr"])
def test_sc12_the_coordinator_never_approves_the_constitution_or_pr_gate(tmp_path, run_for, gate, waiting):
    store, run_id = waiting(tmp_path)

    done, _ = run_coordinator(tmp_path, run_id, draft_text=APPROVE_DRAFT, gate=gate, SDD_FEATURE=run_for,
                              STUB_REVIEW_PACK=f".sdd/review/{run_for}/{gate}.md",
                              STUB_WORKTREE=f".sdd/worktrees/{run_for}")

    assert done.returncode == 0, done.stdout + done.stderr
    lease = read_lease(store, run_for).data
    assert (lease["state"], lease["run_id"]) == ("held", run_id)
    assert queued_runs(store) == [run_id]   # only the run's own entry: nothing new was queued
    refused = [event for event in read_events(store) if event["kind"] == "delegation-refused"]
    assert [event["feature"] for event in refused] == [run_for]
    assert f"the {gate} gate" in refused[0]["details"]["reason"]


# Act 5: merge and push ------------------------------------------------------------------------

def recording_git(tmp_path, name):
    """The settings that put the recording git first, and the file it records to."""
    record = tmp_path / f"git-{name}.jsonl"
    record.touch()
    path = os.pathsep.join(str(folder) for folder in
                           (GIT_RECORDER, STUB_COORDINATOR_DIR, STUB_SPECIFY_DIR, STUB_CLAUDE_DIR))
    return record, {"PATH": f"{path}{os.pathsep}{os.environ['PATH']}", "GIT_RECORD": str(record),
                    "GIT_REAL": shutil.which("git")}


def git_commands(record):
    """The git subcommand of each recorded command line, after git's own options."""
    commands = []
    for line in record.read_text().splitlines():
        words = json.loads(line)
        while words and words[0].startswith("-"):
            option = words.pop(0)
            if option in ("-C", "-c"):
                words.pop(0)
        commands.append(words[0] if words else "")
    return commands


def test_sc12_act_5_no_coordinator_kind_and_no_finishing_step_merges_or_pushes(tmp_path, monkeypatch):
    commands = {}

    # coordinate, in delegated mode: it approves the plan gate and queues the next stage.
    home, _, store, run_id = gate_waiting(tmp_path / "coordinate")
    record, recording = recording_git(tmp_path, "coordinate")
    done, _ = run_coordinator(tmp_path / "coordinate", run_id, draft_text=APPROVE_DRAFT, **recording)
    assert done.returncode == 0, done.stdout + done.stderr
    assert read_lease(store, FEATURE_ID).data["state"] == "queued"   # it did act
    commands["coordinate"] = git_commands(record)

    # requeue: it sends a failed step again.
    store, run_id, _ = failed_in_cloud(tmp_path / "requeue", failures=1)
    record, recording = recording_git(tmp_path, "requeue")
    checked = kind_job(tmp_path / "requeue", "requeue-1", run_id, "requeue", **recording)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert read_lease(store, FEATURE_ID).data["state"] == "queued"
    commands["requeue"] = git_commands(record)

    # step: the run after the owner approved the pr gate, which finishes the feature.
    finishing = tmp_path / "finish"
    home = make_sdd_home(finishing / "laptop")
    approved_at(home, "pr")
    store = FolderObjectStore(finishing / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    record, recording = recording_git(tmp_path, "finish")
    stepped = run_job(finishing, finishing / "bucket", run_id, SDD_STUB_DRIVER=str(DRIVER), **recording)
    assert stepped.returncode == 0, stepped.stdout + stepped.stderr
    commands["finish"] = git_commands(record)

    # start: it starts the ready features. It runs in this process, so the recording git goes on its PATH.
    _, store = starter_laptop(tmp_path / "start")
    record, recording = recording_git(tmp_path, "start")
    for name, value in recording.items():
        monkeypatch.setenv(name, value)
    report = one_pass(tmp_path / "start", store, starter_settings())
    assert report.started
    commands["start"] = git_commands(record)

    assert all(commands.values()), commands   # each ran git, so the recording worked
    assert {kind: sorted({"merge", "push"} & set(used)) for kind, used in commands.items()} == {
        "coordinate": [], "requeue": [], "finish": [], "start": []}
