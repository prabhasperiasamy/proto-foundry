"""Rejects and holds between a wave's two approvals (phase 7, package P15; spec FR-87, FR-92, SC-19;
tasks T158).

Under wave approvals nothing waits for a person between the two approvals:
- a failure a revise round can fix (the draft says reject, the review pack lists blocking checks,
  the gate suite failed, the design check found blocking differences) becomes a reject by the
  coordinator, with the draft's feedback, and the revise round is queued;
- the third failed attempt at one gate (G04), and every stop the rules keep a person's (a human-owned
  file, the constitution, a draft that asks the owner), holds the feature instead, with its reason and
  the next command. Only that feature stops: its dependants wait, and the rest of the wave goes on.
"""
import json

from driver import DRIVER, FEATURE_ID, make_sdd_home, run_driver
from conftest import FIXTURES
from gitrepo import BASE_BRANCH, git
from test_coordinate import REJECT_DRAFT, run_coordinator
from test_delegated import DELEGATION, archive_file, queued_runs
from test_round_trip import run_job
from test_starter import line_for, one_pass
from test_wave_base import laptop_with_wave, waves_on

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.config import load_config
from sdd_cloud.delegated import G04_LIMIT, wave_outcome
from sdd_cloud.events import read_events
from sdd_cloud.layout import decisions_prefix, hold_key, input_folder, rejection_key
from sdd_cloud.lease import read_lease
from sdd_cloud.waves import save_wave_base, wave_branch

WAVE_SETTINGS = "coordination: {mode: delegated, features_from: governance/decisions/agent-delegation.yaml, wave_approvals: true}\n"


def wave_gate_waiting(tmp_path):
    """F-900 (wave W1) under wave approvals: its plan stage ran in the cloud and stopped at the plan gate."""
    home = make_sdd_home(tmp_path / "laptop")
    (home / "sdd-cloud.yaml").write_text((FIXTURES / "sdd-cloud.round-trip.yaml").read_text() + WAVE_SETTINGS)
    record = home / "governance" / "decisions" / "agent-delegation.yaml"
    record.parent.mkdir(parents=True)
    record.write_text(DELEGATION.format(features="", expires="2099-12-31") + "wave_approvals: true\nwaves_named: [W1]\n")
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "sdd-cloud settings and DLG-001 with wave approvals")
    assert run_driver(home, "start", FEATURE_ID).returncode == 0
    assert run_driver(home, "approve", FEATURE_ID, "spec").returncode == 0
    config = load_config(home / "sdd-cloud.yaml")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, config, store, DRIVER)
    stepped = run_job(tmp_path, tmp_path / "bucket", run_id, SDD_STUB_DRIVER=str(DRIVER))
    assert stepped.returncode == 0, stepped.stderr
    return store, run_id


def test_t158_failures_a_revise_round_can_fix_are_rejected_and_stops_hold():
    for reason in ("the draft says reject", "the review pack lists blocking checks",
                   "the gate suite F-900-20261219T010000-ab12 failed on 0123456789ab: sdd-cloud gate-suite ...",
                   "the design check found blocking differences: .sdd/review/F-901/design-check.md"):
        assert wave_outcome(reason, "plan") == "reject", reason
    for reason in ("the draft says owner", "the change touches human-owned files: AGENTS.md",
                   "the change amends the constitution", "the driver refused the approval: no pending gate",
                   "the review pack could not be read"):
        assert wave_outcome(reason, "plan") == "hold", reason
    assert G04_LIMIT == 3


def test_t158_a_reject_draft_is_decided_and_queues_the_revise_round(tmp_path):
    store, run_id = wave_gate_waiting(tmp_path)

    done, _ = run_coordinator(tmp_path, run_id, draft_text=REJECT_DRAFT)

    assert done.returncode == 0, done.stderr
    lease = read_lease(store, FEATURE_ID).data
    assert (lease["state"], lease["previous_run"], lease["started_by"]) == ("queued", run_id, "claude-coordinator")
    inputs = json.loads(store.read(f"{input_folder(FEATURE_ID, lease['run_id'])}/manifest.json")[0])
    assert inputs["stage"] == "revise:plan"
    rejection = archive_file(store, input_folder(FEATURE_ID, lease["run_id"]), tmp_path, f"approvals/{FEATURE_ID}/plan.json")
    assert (rejection["decision"], rejection["by"]) == ("rejected", "claude-coordinator")
    assert "add the error states for a failed save" in rejection["comment"]
    log = store.read(rejection_key(FEATURE_ID, run_id, "plan"))[0].decode()
    assert f"{FEATURE_ID} plan gate rejected by claude-coordinator" in log and "failed attempt 1 of 3 (G04)" in log
    (event,) = [event for event in read_events(store) if event["kind"] == "delegated-rejection"]
    assert event["details"]["next_run"] == lease["run_id"]


def test_t158_the_third_failed_attempt_at_one_gate_holds_the_feature(tmp_path):
    store, run_id = wave_gate_waiting(tmp_path)
    for earlier in (f"{FEATURE_ID}-20261218T010000-aaaa", f"{FEATURE_ID}-20261218T020000-bbbb"):
        store.put_bytes(rejection_key(FEATURE_ID, earlier, "plan"), f"<!-- {earlier} -->\nan earlier rejection\n".encode())

    run_coordinator(tmp_path, run_id, draft_text=REJECT_DRAFT)

    lease = read_lease(store, FEATURE_ID).data
    assert (lease["state"], lease["run_id"]) == ("held", run_id) and queued_runs(store) == [run_id]
    hold = json.loads(store.read(hold_key(FEATURE_ID))[0])
    assert hold["by"] == "claude-coordinator"
    assert hold["reason"] == "the plan gate failed 3 times (G04); the last: the draft says reject"
    assert hold["next"] == f"sdd-cloud pull {FEATURE_ID}, then decide the plan gate yourself"
    (held_log,) = [key for key in store.list(decisions_prefix(FEATURE_ID)) if key.endswith("-plan-held.md")]
    assert "held by claude-coordinator" in store.read(held_log)[0].decode()
    assert [event["kind"] for event in read_events(store)].count("feature-held") == 1


def test_t158_a_held_feature_stops_alone_its_dependants_wait_and_the_rest_goes_on(tmp_path):
    home, store, _ = laptop_with_wave(tmp_path)
    git(home, "checkout", "-q", wave_branch("W1"))   # F-903 depends on F-901, on the wave branch
    manifest = (home / "features.yml").read_text().replace(
        "{id: F-903, title: Third probe, wave: W1,", "{id: F-903, title: Third probe, wave: W1, depends_on: [F-901],")
    (home / "features.yml").write_text(manifest)
    git(home, "commit", "-q", "-am", "F-903 depends on F-901")
    git(home, "checkout", "-q", BASE_BRANCH)
    save_wave_base(home, store, "W1", "2026-12-19T00:30:00+00:00")
    store.put_bytes(hold_key("F-901"), json.dumps({"by": "claude-coordinator", "reason": "a synthetic stop"}).encode())

    report = one_pass(tmp_path, store, waves_on())

    assert sorted(entry for entry in queued_feature_ids(store)) == ["F-902"]
    assert line_for(report.not_started, "F-901") == "F-901: not started: it is on hold (allow it with: sdd-cloud release F-901)."
    assert not [line for line in report.started + report.not_started if line.startswith("F-903:")]   # not ready: it waits


def queued_feature_ids(store):
    return [json.loads(store.read(key)[0])["feature"] for key in store.list("queue/")]
