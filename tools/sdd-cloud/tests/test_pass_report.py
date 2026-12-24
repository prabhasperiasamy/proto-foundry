"""The pending report as a pure function over the bucket's records (ENG-01; spec ENG1-FR-03 to ENG1-FR-07;
tasks ENG1-T001 to ENG1-T006).

The rows come from `status_data`'s needs-action rows, so a command here is the one `status` prints. What the
report adds: since when a thing waits (the lease's history), who it waits for, which rows come from the
laptop's snapshot, which laptop steps remain at a pr gate, and which gates are overdue.
"""
import datetime as dt
import json

from fake_cloud_run import FakeJobRunner
from test_monitoring import NOW, SLOTS, busy_bucket, cloud_feature, put_json

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.events import publish
from sdd_cloud.layout import hold_key
from sdd_cloud.lease import read_lease
from sdd_cloud.monitoring import status_data
from sdd_cloud.pass_report import overdue, pending_rows, render_markdown, suite_wanted

DRAFT = {"mode": "draft", "features_from": None, "wave_approvals": False}
DELEGATED = {**DRAFT, "mode": "delegated"}
WAVES = {**DELEGATED, "wave_approvals": True}


def rows_of(store, coordination=DRAFT, snapshot=None, runner=None):
    data = status_data(store, runner or FakeJobRunner(), SLOTS, now=NOW)
    return {row["feature"]: row for row in pending_rows(data["features"], store, NOW, coordination, snapshot)}


# ENG1-FR-03, ENG1-FR-04: the rows and what they say ------------------------------------------------------

def test_eng1_fr03_a_held_gate_row_says_since_when_from_the_lease_history(tmp_path):
    store = busy_bucket(tmp_path)

    row = rows_of(store)["F-103"]

    held_at = read_lease(store, "F-103").data["history"][-1]
    assert held_at["to"] == "held" and row["since"] == held_at["at"]
    assert (row["kind"], row["gate"], row["minutes"], row["source"]) == ("gate", "plan", 56, "cloud")
    assert row["command"] == "sdd-cloud pull F-103"   # the command status prints, not a new wording


def test_eng1_fr03_only_what_needs_action_is_in_the_report(tmp_path):
    rows = rows_of(busy_bucket(tmp_path))

    assert set(rows) == {"F-101", "F-102", "F-103"}   # not the running or queued features


def test_eng1_fr03_a_failed_lease_a_secret_and_a_retry_limit_wait_for_a_person(tmp_path):
    store = busy_bucket(tmp_path)
    cloud_feature(store, "F-107", "held", minute=7, result="failed", result_text="failed: the build step")
    run_id = read_lease(store, "F-107").data["run_id"]
    publish(store, "retry-limit", "F-107", run_id, "sdd-coordinate-1", {"reason": "3 retries"})

    rows = rows_of(store)

    assert (rows["F-101"]["kind"], rows["F-101"]["waits_for"]) == ("failed", "person")
    assert (rows["F-102"]["kind"], rows["F-102"]["waits_for"]) == ("secret", "person")
    assert (rows["F-107"]["kind"], rows["F-107"]["waits_for"]) == ("retry-limit", "person")
    assert "not sent again" in rows["F-107"]["note"]


def test_eng1_fr03_who_a_gate_waits_for_follows_the_coordination_mode(tmp_path):
    store = busy_bucket(tmp_path)                                   # F-103 waits at plan
    cloud_feature(store, "F-108", "held", minute=8, result="awaiting", result_text="awaiting pr")

    assert rows_of(store, DRAFT)["F-103"]["waits_for"] == "owner"
    assert rows_of(store, DELEGATED)["F-103"]["waits_for"] == "delegation"
    assert rows_of(store, DELEGATED)["F-108"]["waits_for"] == "owner"       # pr is the owner's outside waves
    assert rows_of(store, WAVES)["F-108"]["waits_for"] == "delegation"      # and the cloud's under them


def test_eng1_fr03_a_gate_the_delegation_refused_or_left_to_the_owner_waits_for_the_owner(tmp_path):
    store = busy_bucket(tmp_path)
    run_id = read_lease(store, "F-103").data["run_id"]
    publish(store, "delegation-refused", "F-103", run_id, "sdd-coordinate-1", {"gate": "plan", "decision": "approve"})

    assert rows_of(store, DELEGATED)["F-103"]["waits_for"] == "owner"

    store = busy_bucket(tmp_path / "two")
    run_id = read_lease(store, "F-103").data["run_id"]
    publish(store, "draft", "F-103", run_id, "sdd-coordinate-1", {"gate": "plan", "decision": "owner"})

    assert rows_of(store, DELEGATED)["F-103"]["waits_for"] == "owner"


def test_eng1_fr03_rows_from_the_snapshot_say_so_and_leave_out_features_the_cloud_holds(tmp_path):
    store = busy_bucket(tmp_path)
    snapshot = {"commit": "abc123def456789", "at": "2026-12-10T01:30:00+00:00", "rows": [
        {"id": "F-103", "status": "awaiting", "detail": "plan"},    # the cloud holds it: the cloud row wins
        {"id": "F-110", "status": "awaiting", "detail": "pr"},      # pulled to the laptop, waiting there
        {"id": "F-111", "status": "failed", "detail": "implement"},
        {"id": "F-112", "status": "ready", "detail": ""}]}

    rows = rows_of(store, DRAFT, snapshot)

    assert rows["F-103"]["source"] == "cloud"
    assert (rows["F-110"]["kind"], rows["F-110"]["gate"], rows["F-110"]["source"]) == ("gate", "pr", "snapshot")
    assert rows["F-110"]["since"] == snapshot["at"] and rows["F-110"]["minutes"] == 30
    assert rows["F-110"]["waits_for"] == "owner" and "laptop" in rows["F-110"]["command"]
    assert rows["F-111"]["kind"] == "failed" and "F-112" not in rows


def test_eng1_fr03_a_feature_the_owner_put_on_hold_is_marked(tmp_path):
    store = busy_bucket(tmp_path)
    put_json(store, hold_key("F-103"), {"by": "owner"})

    rows = rows_of(store)

    assert rows["F-103"]["on_hold"] is True and rows["F-101"]["on_hold"] is False


def test_eng1_fr07_a_pr_gate_lists_the_laptop_steps_that_remain(tmp_path):
    store = busy_bucket(tmp_path)
    cloud_feature(store, "F-108", "held", minute=8, result="awaiting", result_text="awaiting pr")

    outside = rows_of(store, DELEGATED)
    assert outside["F-103"]["laptop_steps"] == []
    assert [step.split(":")[0] for step in outside["F-108"]["laptop_steps"]] == ["pictures check", "decide"]
    assert "sdd-cloud pictures check F-108" in outside["F-108"]["laptop_steps"][0]

    under_waves = rows_of(store, WAVES)
    assert [step.split(":")[0] for step in under_waves["F-108"]["laptop_steps"]] == ["wave end approval"]


def test_eng1_fr04_the_markdown_lists_overdue_rows_first_then_the_rest_with_the_commands(tmp_path):
    store = busy_bucket(tmp_path)
    rows = list(rows_of(store).values())
    report = {"at": NOW.isoformat(), "interval_minutes": 15, "snapshot": None, "rows": rows,
              "overdue": ["F-103"], "suites_queued": [], "warnings": ["no snapshot in the bucket"]}

    text = render_markdown(report)

    lines = text.splitlines()
    first_feature = next(line for line in lines if line.startswith("| F-"))
    assert first_feature.startswith("| F-103") and "OVERDUE" in first_feature
    assert "sdd-cloud lease break F-101" in text and "no snapshot in the bucket" in text
    assert "15 minutes" in text


# ENG1-FR-05: overdue gates ---------------------------------------------------------------------------------

def gate_rows(minutes_waited, on_hold=False, waits_for="delegation"):
    return [{"feature": "F-103", "kind": "gate", "gate": "plan", "waits_for": waits_for, "minutes": minutes_waited,
             "on_hold": on_hold, "source": "cloud", "command": "sdd-cloud pull F-103"}]


def test_eng1_fr05_a_gate_waiting_longer_than_the_threshold_is_overdue():
    assert [row["feature"] for row in overdue(gate_rows(31), 30)] == ["F-103"]
    assert overdue(gate_rows(30), 30) == []
    assert overdue(gate_rows(29), 30) == []


def test_eng1_fr05_a_threshold_of_zero_turns_the_incident_off():
    assert overdue(gate_rows(500), 0) == []


def test_eng1_fr05_the_owners_own_gate_is_overdue_too_and_says_whose_wait_it_is():
    rows = overdue(gate_rows(45, waits_for="owner"), 30)
    assert len(rows) == 1 and rows[0]["waits_for"] == "owner"


def test_eng1_fr05_a_held_feature_a_failed_lease_and_a_snapshot_row_are_never_overdue():
    assert overdue(gate_rows(500, on_hold=True), 30) == []
    failed = [{**gate_rows(500)[0], "kind": "failed"}]
    assert overdue(failed, 30) == []
    snapshot_row = [{**gate_rows(500)[0], "source": "snapshot"}]   # its age is the snapshot's, not the gate's
    assert overdue(snapshot_row, 30) == []


# ENG1-FR-06: the gate suite at the pr gate, outside wave approvals -------------------------------------

def pr_row(**changes):
    return {"feature": "F-108", "kind": "gate", "gate": "pr", "source": "cloud", "on_hold": False, **changes}


def test_eng1_fr06_a_feature_held_at_pr_with_suite_settings_wants_a_suite():
    assert [row["feature"] for row in suite_wanted([pr_row(), gate_rows(10)[0]], True, False)] == ["F-108"]


def test_eng1_fr06_no_suite_without_settings_under_wave_approvals_on_hold_or_from_the_snapshot():
    assert suite_wanted([pr_row()], False, False) == []
    assert suite_wanted([pr_row()], True, True) == []
    assert suite_wanted([pr_row(on_hold=True)], True, False) == []
    assert suite_wanted([pr_row(source="snapshot")], True, False) == []


def test_eng1_fr04_the_json_report_round_trips(tmp_path):
    rows = list(rows_of(busy_bucket(tmp_path)).values())
    assert json.loads(json.dumps(rows)) == rows   # plain values only: the report is written as JSON
