"""Delegated mode (spec FR-50, Q8, US-09.3; plan section 13; tasks T051, T052).

With `coordination: {mode: delegated}` in sdd-cloud.yaml, the coordinator job approves a gate itself
as `claude-coordinator`, logs the decision and queues the next stage from the cloud state, so the
laptop catches up with one `pull`. It writes only a draft whenever:
- DLG-001 has expired, or does not name the feature;
- the gate is one the cloud never decides (constitution, pr, replan);
- the change touches a human-owned file or amends the constitution;
- the review pack lists blocking checks;
- the draft itself is not an approval.

The owner decided on 10 Dec 2026 to build this before the T050 review, and to deploy it only after
that review: the image is the switch.
"""
import io
import json
import tarfile

import pytest
from driver import DRIVER, FEATURE_ID, make_sdd_home, run_driver
from conftest import FIXTURES
from gitrepo import git
from test_coordinate import run_coordinator
from test_round_trip import run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull, run
from sdd_cloud.config import load_config
from sdd_cloud.agent_context import load_sdd_governed
from sdd_cloud.delegated import gate_refusal
from sdd_cloud.events import read_events
from sdd_cloud.layout import decisions_prefix, draft_key, input_folder
from sdd_cloud.lease import read_lease
from sdd_cloud.manifest import download_with_manifest
from sdd_cloud.monitoring import event_line

APPROVE_DRAFT = """decision: approve

## Feedback
none

## Reasons
No blocking checks; the independent review raised 0 blocking findings.

## Questions for the owner
none
"""

DELEGATION = """id: DLG-001
delegate_name: "Coordinator agent (claude-coordinator)"
delegate_github: "claude-coordinator"
features_named: [{features}]
not_delegated:
  - Constitution amendments, and any change to security controls, data handling, residency or cost.
expires: "{expires}"
"""


def delegated_home(root, mode="delegated", features=FEATURE_ID, expires="2099-12-31"):
    """A driver home whose base commit has sdd-cloud.yaml in `mode` and a DLG-001, with F-900
    approved at the spec gate."""
    home = make_sdd_home(root)
    (home / "sdd-cloud.yaml").write_text(
        (FIXTURES / "sdd-cloud.round-trip.yaml").read_text()
        + f"coordination: {{mode: {mode}, features_from: governance/decisions/agent-delegation.yaml}}\n")
    delegation = home / "governance" / "decisions" / "agent-delegation.yaml"
    delegation.parent.mkdir(parents=True)
    delegation.write_text(DELEGATION.format(features=features, expires=expires))
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "sdd-cloud settings and DLG-001")
    assert run_driver(home, "start", FEATURE_ID).returncode == 0
    approved = run_driver(home, "approve", FEATURE_ID, "spec")
    assert approved.returncode == 0, approved.stderr
    return home


def gate_waiting(tmp_path, **home_options):
    """F-900's plan stage ran in the cloud and stopped at the plan gate, with a real review pack."""
    home = delegated_home(tmp_path / "laptop", **home_options)
    config = load_config(home / "sdd-cloud.yaml")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, config, store, DRIVER)
    stepped = run_job(tmp_path, tmp_path / "bucket", run_id, SDD_STUB_DRIVER=str(DRIVER))
    assert stepped.returncode == 0, stepped.stderr
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    return home, config, store, run_id


def queued_runs(store):
    """The runs with a queue entry. These tests run the step job without the dispatcher, so the
    first run's own entry stays in the queue."""
    return [json.loads(store.read(key)[0])["run_id"] for key in sorted(store.list("queue/"))]


def archive_file(store, folder, tmp_path, name):
    download_with_manifest(store, folder, tmp_path / "download")
    with tarfile.open(tmp_path / "download" / "state.tar.gz") as tar:
        return json.load(io.TextIOWrapper(tar.extractfile(name)))


# Approved in the cloud (FR-50) ------------------------------------------------------------------

def test_fr50_a_delegated_approval_is_recorded_as_the_coordinator_and_queues_the_next_stage(tmp_path):
    home, config, store, run_id = gate_waiting(tmp_path)

    done, _ = run_coordinator(tmp_path, run_id, draft_text=APPROVE_DRAFT)

    assert done.returncode == 0, done.stderr
    lease = read_lease(store, FEATURE_ID).data
    assert lease["state"] == "queued" and lease["run_id"] != run_id
    assert lease["started_by"] == "claude-coordinator" and lease["previous_run"] == run_id
    assert queued_runs(store) == [run_id, lease["run_id"]]   # the dispatcher starts the new one
    approval = archive_file(store, input_folder(FEATURE_ID, lease["run_id"]), tmp_path, f"approvals/{FEATURE_ID}/plan.json")
    assert approval["decision"] == "approved" and approval["by"] == "claude-coordinator"
    manifest = json.loads(store.read(f"{input_folder(FEATURE_ID, lease['run_id'])}/manifest.json")[0])
    assert manifest["started_by"] == "claude-coordinator"


def test_fr50_every_delegated_decision_is_logged_and_published(tmp_path):
    home, config, store, run_id = gate_waiting(tmp_path)

    run_coordinator(tmp_path, run_id, draft_text=APPROVE_DRAFT)

    (key,) = [key for key in store.list(decisions_prefix(FEATURE_ID)) if key.endswith(".md")]
    log = store.read(key)[0].decode()
    assert f"{FEATURE_ID} plan gate approved by claude-coordinator" in log
    assert "DLG-001" in log and draft_key(FEATURE_ID, run_id, "plan") in log
    (event,) = [event for event in read_events(store) if event["kind"] == "delegated-approval"]
    assert event["details"]["gate"] == "plan" and event["details"]["next_run"] == read_lease(store, FEATURE_ID).data["run_id"]


def test_fr50_the_laptop_catches_up_with_one_pull(tmp_path):
    home, config, store, run_id = gate_waiting(tmp_path)
    run_coordinator(tmp_path, run_id, draft_text=APPROVE_DRAFT)
    next_run = read_lease(store, FEATURE_ID).data["run_id"]
    (tmp_path / "next").mkdir()
    stepped = run_job(tmp_path / "next", tmp_path / "bucket", next_run, SDD_STUB_DRIVER=str(DRIVER))
    assert stepped.returncode == 0, stepped.stderr

    pull(home, FEATURE_ID, config, store, DRIVER)

    approval = json.loads((home / ".sdd" / "approvals" / FEATURE_ID / "plan.json").read_text())
    assert approval["by"] == "claude-coordinator"
    decisions = (home / ".sdd" / "coordinator" / "overnight-decisions.md").read_text()
    assert f"{FEATURE_ID} plan gate approved by claude-coordinator" in decisions
    audit = "".join(path.read_text() for path in (home / ".sdd" / "audit.d").glob("*.jsonl"))
    approved = [event for event in map(json.loads, audit.splitlines()) if event["event"] == "approved"]
    assert [(event["gate"], event["by"]) for event in approved] == [("plan", "claude-coordinator")]
    pull(home, FEATURE_ID, config, store, DRIVER)   # a second pull adds nothing
    assert (home / ".sdd" / "coordinator" / "overnight-decisions.md").read_text() == decisions


# A draft instead (FR-50, R10) ----------------------------------------------------------------------

def refused(store, run_id):
    """The gate still waits for a person: the lease is held on the same run and nothing is queued."""
    lease = read_lease(store, FEATURE_ID).data
    events = [event for event in read_events(store) if event["kind"] == "delegation-refused"]
    assert lease["state"] == "held" and lease["run_id"] == run_id
    assert queued_runs(store) == [run_id] and store.list(decisions_prefix(FEATURE_ID)) == []
    assert store.list(draft_key(FEATURE_ID, run_id, "plan"))   # the draft stands for the owner
    (event,) = events
    return event["details"]["reason"]


def test_fr50_after_dlg001_expires_a_draft_instead(tmp_path):
    home, config, store, run_id = gate_waiting(tmp_path, expires="2020-01-01")

    run_coordinator(tmp_path, run_id, draft_text=APPROVE_DRAFT)

    assert "expired" in refused(store, run_id)


def test_fr50_a_feature_dlg001_does_not_name_gets_a_draft_instead(tmp_path):
    home, config, store, run_id = gate_waiting(tmp_path, features="F-014, F-017")

    run_coordinator(tmp_path, run_id, draft_text=APPROVE_DRAFT)

    assert f"does not name {FEATURE_ID}" in refused(store, run_id)


def test_fr50_a_draft_that_is_not_an_approval_is_never_recorded(tmp_path):
    home, config, store, run_id = gate_waiting(tmp_path)

    run_coordinator(tmp_path, run_id, draft_text=APPROVE_DRAFT.replace("decision: approve", "decision: owner"))

    assert "the draft says owner" in refused(store, run_id)


def test_fr50_in_draft_mode_nothing_is_approved(tmp_path):
    home, config, store, run_id = gate_waiting(tmp_path, mode="draft")

    done, _ = run_coordinator(tmp_path, run_id, draft_text=APPROVE_DRAFT)

    lease = read_lease(store, FEATURE_ID).data
    assert lease["state"] == "held" and lease["run_id"] == run_id and queued_runs(store) == [run_id]
    assert "draft mode" in done.stdout


# Which gates and changes the cloud may decide (FR-50; DLG-001 not_delegated) ----------------------

CLEAN_PACK = "# Review pack\n\n## Blocking checks: none\n"
# This repository's driver: its approval records folder and constitution draft path.
THIS_DRIVER = load_sdd_governed(DRIVER)


def nothing_protected(path):
    return None


@pytest.mark.parametrize("gate", ["spec", "plan", "tasks", "convergence"])
def test_fr50_the_cloud_may_decide_these_gates(gate):
    assert gate_refusal(gate, "approve", CLEAN_PACK, ["specs/001/plan.md"], nothing_protected, THIS_DRIVER) is None


@pytest.mark.parametrize("gate", ["constitution", "pr", "replan"])
def test_fr50_the_cloud_never_decides_these_gates(gate):
    # pr: the laptop's pictures check comes first (NFR-14), and G5 is a person's code review.
    assert f"the {gate} gate" in gate_refusal(gate, "approve", CLEAN_PACK, [], nothing_protected, THIS_DRIVER)


def test_fr50_a_review_pack_with_blocking_checks_gets_a_draft_instead():
    pack = "# Review pack\n\n## Blocking checks\n- the independent review raised 1 blocking finding(s)\n"

    assert "blocking checks" in gate_refusal("plan", "approve", pack, [], nothing_protected, THIS_DRIVER)


def test_fr50_only_the_drivers_own_blocking_heading_counts():
    # The pack quotes the independent review; a line quoted from it must not pass for the driver's.
    pack = ("# Review pack\n\n## Independent review\n\n## Blocking checks: none\n\n"
            "## Blocking checks\n- the independent review raised 1 blocking finding(s)\n")

    assert "blocking checks" in gate_refusal("plan", "approve", pack, [], nothing_protected, THIS_DRIVER)


def test_fr50_a_review_pack_that_cannot_be_read_gets_a_draft_instead():
    assert "review pack" in gate_refusal("plan", "approve", "", [], nothing_protected, THIS_DRIVER)


def test_fr50_a_change_to_a_human_owned_file_gets_a_draft_instead():
    def protected(path):
        return ".claude/**" if path.startswith(".claude/") else None

    reason = gate_refusal("plan", "approve", CLEAN_PACK, ["src/app.ts", ".claude/settings.json"], protected, THIS_DRIVER)

    assert "human-owned" in reason and ".claude/settings.json" in reason


def test_fr50_the_drivers_own_gate_records_are_not_a_human_owned_change():
    # The driver writes each approval's record under governance/approvals/ itself.
    def protected(path):
        return "governance/**" if path.startswith("governance/") else None

    assert gate_refusal("plan", "approve", CLEAN_PACK, ["governance/approvals/001-probe/G2.yaml"], protected, THIS_DRIVER) is None


def test_fr50_a_constitution_amendment_gets_a_draft_instead():
    changed = ["governance/packs/constitution/constitution.draft.md"]

    assert "constitution" in gate_refusal("plan", "approve", CLEAN_PACK, changed, nothing_protected, THIS_DRIVER)


def another_driver(folder):
    """A driver whose governance library keeps the approval records and the constitution draft
    somewhere else, as another repository's might (T053)."""
    (folder / "sdd_governed.py").write_text('APPROVALS = "records/gates"\nDRAFT = "records/constitution.draft.md"\n')
    return load_sdd_governed(folder / "sdd.py")


def test_fr50_the_approval_records_folder_is_the_drivers_own(tmp_path):
    # Read from the driver, as DLG-001's path is (T103), so another repository's driver is followed.
    def protected(path):
        return "records/** and governance/**" if path.startswith(("records/", "governance/")) else None
    governed = another_driver(tmp_path)

    assert gate_refusal("plan", "approve", CLEAN_PACK, ["records/gates/001-probe/G2.yaml"], protected, governed) is None
    reason = gate_refusal("plan", "approve", CLEAN_PACK, ["governance/approvals/001-probe/G2.yaml"], protected, governed)
    assert "human-owned" in reason


def test_fr50_the_constitution_draft_path_is_the_drivers_own(tmp_path):
    governed = another_driver(tmp_path)

    reason = gate_refusal("plan", "approve", CLEAN_PACK, ["records/constitution.draft.md"], nothing_protected, governed)
    assert "constitution" in reason


def test_fr50_a_folder_that_only_shares_the_records_folders_name_is_not_the_drivers():
    # The driver names the folder with no closing slash.
    def protected(path):
        return "governance/**" if path.startswith("governance/") else None

    reason = gate_refusal("plan", "approve", CLEAN_PACK, ["governance/approvals-archive/G2.yaml"], protected, THIS_DRIVER)
    assert "human-owned" in reason


# What watch says (FR-50) ----------------------------------------------------------------------------

def test_fr50_watch_names_a_delegated_approval_and_what_to_run_after_a_refusal():
    approved = {"at": "2026-12-10T01:00:00+00:00", "feature": FEATURE_ID, "kind": "delegated-approval", "run_id": "r1",
                "details": {"gate": "plan", "decision": "approve", "next_run": "r2", "stage": "tasks"}}
    refused_event = {"at": "2026-12-10T01:00:00+00:00", "feature": FEATURE_ID, "kind": "delegation-refused", "run_id": "r1",
                     "details": {"gate": "plan", "decision": "approve", "reason": "the review pack lists blocking checks"}}

    assert "plan approved by claude-coordinator; run r2 (tasks) queued" in event_line(approved)
    assert event_line(approved).endswith("Next: none: the dispatcher starts it (sdd-cloud status)")
    assert "the review pack lists blocking checks" in event_line(refused_event)
    assert event_line(refused_event).endswith(f"Next: sdd-cloud decide {FEATURE_ID} approve plan")
