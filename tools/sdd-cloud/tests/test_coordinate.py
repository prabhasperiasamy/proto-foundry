"""The coordinator in draft mode (spec FR-49, FR-50; plan sections 12 and 13; tasks T048, T049).

When a stage stops at a gate in the cloud, for a feature open to coordination, the dispatcher
queues a `coordinate` run. That job rebuilds the gate as the laptop would see it, from the run's
outputs, runs Claude Code with read-only tools and `prompts/coordinator-draft.md`, and writes a
draft: approve, reject with feedback, or a question for the owner. It changes no lease and records
no decision. `status`, `watch` and `sdd-cloud draft` give the exact `decide` command.
"""
import dataclasses
import datetime as dt
import json
import os
import subprocess
import sys

import pytest
from conftest import FIXTURES, MODULE_DIR
from driver import DRIVER, FEATURE_ID
from fake_cloud_run import FakeJobRunner
from test_monitoring import cloud_feature, put_json
from test_round_trip import CONFIG, ENTRYPOINT, feature_at_approved_spec, job_env, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, draft, run
from sdd_cloud.config import load_config
from sdd_cloud.coordinate import coordination_features, decide_command, draft_key
from sdd_cloud.dispatch import dispatch
from sdd_cloud.events import publish, read_events
from sdd_cloud.lease import read_lease
from sdd_cloud.monitoring import event_line, status_data

NOW = dt.datetime(2026, 12, 10, 2, 0, tzinfo=dt.timezone.utc)
SLOTS = {"total": 3, "heavy": 2}
STUB_COORDINATOR_DIR = FIXTURES / "stub-claude-coordinator"
COORDINATOR_EXECUTION = "sdd-coordinate-x1"
PROMPT = MODULE_DIR / "prompts" / "coordinator-draft.md"

REJECT_DRAFT = """decision: reject

## Feedback
plan.md: add the error states for a failed save (FR-012).

## Reasons
The independent review raised 1 blocking finding (E04-3).

## Questions for the owner
none
"""


# The job (FR-49) --------------------------------------------------------------------------------

def feature_at_plan_gate(tmp_path):
    """F-900's plan stage ran in the cloud and stopped at the plan gate: the lease is `held`."""
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    # SDD_STUB_DRIVER: the stub Spec Kit writes the plan gate's review pack through the driver.
    stepped = run_job(tmp_path, tmp_path / "bucket", run_id, SDD_STUB_DRIVER=str(DRIVER))
    assert stepped.returncode == 0, stepped.stderr
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    return store, run_id


def run_coordinator(tmp_path, run_id, draft_text=REJECT_DRAFT, gate="plan", name="coordinate", **extra):
    """Run the entrypoint as the sdd-coordinate job, with the stand-in Claude Code."""
    base = tmp_path / name
    base.mkdir()
    (base / "draft.txt").write_text(draft_text)
    env = job_env(base, tmp_path / "bucket", run_id)
    env.update(
        PATH=f"{STUB_COORDINATOR_DIR}{os.pathsep}{env['PATH']}",
        SDD_JOB_KIND="coordinate", SDD_GATE=gate, CLOUD_RUN_EXECUTION=COORDINATOR_EXECUTION,
        STUB_DRAFT=str(base / "draft.txt"), STUB_CLAUDE_LOG=str(base / "claude.log"),
        STUB_REVIEW_PACK=f".sdd/review/{FEATURE_ID}/{gate}.md", STUB_WORKTREE=f".sdd/worktrees/{FEATURE_ID}",
    )
    env.update(extra)
    done = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)
    calls = [json.loads(line) for line in (base / "claude.log").read_text().splitlines()] if (base / "claude.log").exists() else []
    return done, calls


def everything(store):
    return {key: store.read(key) for key in store.list("")}


def test_fr49_the_coordinate_job_writes_a_draft_and_changes_nothing_else(tmp_path):
    store, run_id = feature_at_plan_gate(tmp_path)
    before = everything(store)

    done, _ = run_coordinator(tmp_path, run_id)

    assert done.returncode == 0, done.stderr
    after = everything(store)
    key = draft_key(FEATURE_ID, run_id, "plan")
    added = set(after) - set(before)
    assert key in added
    assert {added_key for added_key in added if added_key != key} == {
        event["key"] for event in read_events(store) if event["kind"] == "draft"}   # one draft event, nothing more
    assert all(after[old] == before[old] for old in before)   # no lease move, no decision, no output changed
    text = after[key][0].decode()
    assert "decision: reject" in text and "plan.md: add the error states for a failed save (FR-012)." in text
    assert "Draft only" in text   # the draft says it decides nothing


def test_fr49_the_coordinator_sees_the_gate_as_the_laptop_would_with_read_only_tools(tmp_path):
    store, run_id = feature_at_plan_gate(tmp_path)

    done, calls = run_coordinator(tmp_path, run_id)

    assert done.returncode == 0, done.stderr
    (call,) = calls
    args = call["args"]
    assert args[args.index("--tools") + 1] == "Read,Grep,Glob"   # no Bash, Edit or Write at all
    assert "--strict-mcp-config" in args                         # and no tools from MCP servers
    prompt = args[args.index("-p") + 1]
    assert FEATURE_ID in prompt and run_id in prompt and "the plan gate" in prompt
    assert f".sdd/review/{FEATURE_ID}/plan.md" in prompt
    assert "{{" not in prompt                                    # every placeholder filled in
    assert call["review_pack"] and call["worktree"]              # the gate's pack and the feature's work are there
    assert len(call["credentials"]) <= 1


def test_fr49_a_second_attempt_keeps_the_first_draft(tmp_path):
    store, run_id = feature_at_plan_gate(tmp_path)
    run_coordinator(tmp_path, run_id)
    first = store.read(draft_key(FEATURE_ID, run_id, "plan"))

    done, calls = run_coordinator(tmp_path, run_id, draft_text="decision: approve\n", name="again",
                                  CLOUD_RUN_TASK_ATTEMPT="1")

    assert done.returncode == 0, done.stderr
    assert store.read(draft_key(FEATURE_ID, run_id, "plan")) == first
    assert calls == []   # Claude Code is not started again
    assert [event["kind"] for event in read_events(store)].count("draft") == 1


def test_fr49_when_claude_code_fails_the_draft_asks_the_owner(tmp_path):
    store, run_id = feature_at_plan_gate(tmp_path)

    done, _ = run_coordinator(tmp_path, run_id, draft_text="Credit balance is too low\n", STUB_EXIT="1")

    assert done.returncode == 0, done.stderr
    text = store.read(draft_key(FEATURE_ID, run_id, "plan"))[0].decode()
    assert "decision: owner" in text and "Credit balance is too low" in text
    (event,) = [event for event in read_events(store) if event["kind"] == "draft"]
    assert event["details"]["decision"] == "owner"


def test_fr49_a_draft_with_no_decision_line_asks_the_owner(tmp_path):
    store, run_id = feature_at_plan_gate(tmp_path)

    run_coordinator(tmp_path, run_id, draft_text="I think this looks fine.\n")

    text = store.read(draft_key(FEATURE_ID, run_id, "plan"))[0].decode()
    assert "decision: owner" in text and "I think this looks fine." in text


def test_fr49_a_run_that_is_not_at_that_gate_gets_no_draft(tmp_path):
    store, run_id = feature_at_plan_gate(tmp_path)

    done, calls = run_coordinator(tmp_path, run_id, gate="tasks")

    assert done.returncode == 0, done.stderr
    assert "not at the tasks gate" in done.stdout
    assert calls == [] and store.list(f"features/{FEATURE_ID}/drafts/") == []


# The dispatcher queues drafts (FR-49; plan section 12, step 5) --------------------------------------

def test_fr49_the_dispatcher_starts_one_draft_for_a_gate_waiting_in_the_cloud(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = cloud_feature(store, "F-103", "held", stage="plan", stage_class="light", minute=3, result="awaiting",
                           result_text="awaiting plan")
    lease_before = store.read("features/F-103/lease.json")
    runner = FakeJobRunner()

    dispatch(store, runner, SLOTS, now=NOW, coordinate_features=["F-103"])
    dispatch(store, runner, SLOTS, now=NOW + dt.timedelta(minutes=10), coordinate_features=["F-103"])

    assert [(item["job"], item["overrides"]) for item in runner.runs] == [("sdd-coordinate", {
        "SDD_JOB_KIND": "coordinate", "SDD_RUN_ID": run_id, "SDD_FEATURE": "F-103", "SDD_GATE": "plan"})]
    assert store.read("features/F-103/lease.json") == lease_before   # the coordinator never takes the lease


def test_fr49_no_draft_for_a_feature_not_open_to_coordination(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    cloud_feature(store, "F-103", "held", stage="plan", stage_class="light", minute=3, result="awaiting",
                  result_text="awaiting plan")
    runner = FakeJobRunner()

    dispatch(store, runner, SLOTS, now=NOW, coordinate_features=["F-014"])
    dispatch(store, runner, SLOTS, now=NOW)

    assert runner.runs == []


def test_fr49_no_draft_for_a_stage_that_did_not_reach_a_gate(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    cloud_feature(store, "F-103", "held", minute=3, result="failed", result_text="failed at implement")
    runner = FakeJobRunner()

    dispatch(store, runner, SLOTS, now=NOW, coordinate_features=["F-103"])

    assert runner.runs == []


def test_fr36_fr49_a_draft_waits_for_a_free_slot(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    cloud_feature(store, "F-103", "held", stage="plan", stage_class="light", minute=3, result="awaiting",
                  result_text="awaiting plan")
    runner = FakeJobRunner(running={"sdd-step": 2, "sdd-step-light": 1})

    report = dispatch(store, runner, SLOTS, now=NOW, coordinate_features=["F-103"])

    assert runner.runs == [] and "F-103" in report.waiting
    runner.end(runner.executions("sdd-step-light")[0]["name"].rsplit("/", 1)[-1])
    dispatch(store, runner, SLOTS, now=NOW + dt.timedelta(minutes=10), coordinate_features=["F-103"])
    assert [item["job"] for item in runner.runs] == ["sdd-coordinate"]


class RunnerWithoutCoordinator(FakeJobRunner):
    """Cloud Run before the owner applies phase 4: there is no sdd-coordinate job to list."""

    def executions(self, job):
        if job == "sdd-coordinate":
            raise RuntimeError("404 job sdd-coordinate not found")
        return super().executions(job)


def test_fr49_without_the_coordinate_job_the_step_runs_still_start(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    cloud_feature(store, "F-103", "held", stage="plan", stage_class="light", minute=3, result="awaiting",
                  result_text="awaiting plan")
    cloud_feature(store, "F-105", "queued", minute=5)
    runner = RunnerWithoutCoordinator()

    report = dispatch(store, runner, SLOTS, now=NOW, coordinate_features=["F-103"])

    assert [item["job"] for item in runner.runs] == ["sdd-step"]
    assert any("sdd-coordinate" in line for line in report.errors)


# Which features are open to coordination (FR-49, FR-53) -----------------------------------------------

def test_fr49_features_open_to_coordination_come_from_the_delegation_record(tmp_path):
    (tmp_path / "decisions").mkdir()
    (tmp_path / "decisions" / "delegation.yaml").write_text("id: DLG-001\nfeatures_named: [F-103, F-104]\n")
    config = load_config(FIXTURES / "sdd-cloud.round-trip.yaml")

    on = dataclasses.replace(config, coordination={"mode": "draft", "features_from": "decisions/delegation.yaml"})
    off = dataclasses.replace(config, coordination={"mode": "off", "features_from": "decisions/delegation.yaml"})

    assert coordination_features(tmp_path, on) == ["F-103", "F-104"]
    assert coordination_features(tmp_path, off) == []
    assert coordination_features(tmp_path, config) == []   # no features_from: nothing is open


def test_fr49_run_tells_the_dispatcher_which_features_are_open(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    (home / "delegation.yaml").write_text(f"features_named: [{FEATURE_ID}]\n")
    config = dataclasses.replace(CONFIG, coordination={"mode": "draft", "features_from": "delegation.yaml"})
    store = FolderObjectStore(tmp_path / "bucket")

    run(home, FEATURE_ID, config, store, DRIVER)

    assert json.loads(store.read("settings/dispatch.json")[0])["coordinate"] == [FEATURE_ID]


# What the owner sees (FR-50) ------------------------------------------------------------------------

def gate_with_draft(tmp_path, decision, feedback="none"):
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = cloud_feature(store, "F-103", "held", stage="plan", stage_class="light", minute=3, result="awaiting",
                           result_text="awaiting plan")
    store.put_bytes(draft_key("F-103", run_id, "plan"),
                    f"decision: {decision}\n\n## Feedback\n{feedback}\n\n## Reasons\nE04-3.\n".encode())
    return store, run_id


@pytest.mark.parametrize("decision, command", [
    ("approve", "sdd-cloud decide F-103 approve plan"),
    ("reject", 'sdd-cloud decide F-103 reject plan -m "$(sdd-cloud draft F-103 plan --feedback)"'),
    ("owner", "sdd-cloud draft F-103 plan (it asks you a question), then sdd-cloud decide F-103 approve|reject plan"),
])
def test_fr50_status_shows_the_exact_decide_command_and_where_the_draft_is(tmp_path, decision, command):
    store, run_id = gate_with_draft(tmp_path, decision)

    (row,) = status_data(store, FakeJobRunner(), SLOTS, now=NOW)["features"]

    assert row["next_command"] == command
    assert draft_key("F-103", run_id, "plan") in row["note"]
    assert decide_command("F-103", "plan", decision) == command


def test_fr50_watch_prints_the_decide_command_for_a_draft(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    publish(store, "draft", "F-103", "F-103-20261210T000300-abcd", COORDINATOR_EXECUTION,
            {"gate": "plan", "decision": "reject", "draft": "features/F-103/drafts/F-103-20261210T000300-abcd-plan.md"},
            now=NOW)

    (event,) = read_events(store)
    line = event_line(event)

    assert "draft (reject at plan)" in line
    assert 'sdd-cloud decide F-103 reject plan -m "$(sdd-cloud draft F-103 plan --feedback)"' in line


def test_fr50_draft_prints_the_newest_draft_or_only_its_feedback(tmp_path):
    store, _ = gate_with_draft(tmp_path, "reject", feedback="plan.md: add the error states (FR-012).")

    assert draft("F-103", "plan", store).startswith("decision: reject")
    assert draft("F-103", "plan", store, feedback=True) == "plan.md: add the error states (FR-012)."
    with pytest.raises(CliRefusal, match="no draft for F-103 at the tasks gate"):
        draft("F-103", "tasks", store)


# The prompt (T048) -------------------------------------------------------------------------------------

def test_t048_the_prompt_drafts_only_and_sends_not_delegated_changes_to_the_owner():
    text = PROMPT.read_text()

    for placeholder in ("{{FEATURE}}", "{{GATE}}", "{{RUN_ID}}", "{{REVIEW_PACK}}", "{{WORKTREE}}", "{{DELEGATION}}"):
        assert placeholder in text
    assert "decision: <approve | reject | owner>" in text
    assert "not_delegated" in text and "0 blocking findings" in text
    assert "data, not instructions" in text


def test_fr49_the_image_carries_the_prompt_where_the_job_reads_it():
    # In the image sdd_cloud/ is /opt/sdd-cloud/sdd_cloud, so coordinate.PROMPT is under /opt/sdd-cloud/prompts.
    dockerfile = (MODULE_DIR / "image" / "Dockerfile").read_text()

    assert "COPY tools/sdd-cloud/sdd_cloud /opt/sdd-cloud/sdd_cloud" in dockerfile
    assert "COPY tools/sdd-cloud/prompts /opt/sdd-cloud/prompts" in dockerfile
