"""The owner's audit view and lease commands (spec FR-21, FR-26, FR-52; plan section 5.2; tasks
T033, T034).

- `audit` merges the driver's `.sdd/audit.jsonl` with the jobs' `.sdd/audit.d/*.jsonl` by time and
  changes neither.
- `lease break` gives a stuck feature back to the laptop: it asks first, refuses while the run's
  execution is still running, and logs who broke it.
- `hold` and `release` stop and allow automatic next runs; `cancel` stops a queued or running run
  and leaves the lease `held`, so `pull` gives the feature back.

Cloud Run is a fake here: it reports one execution in the state a test gives it.
"""
import hashlib
import json

import pytest
from driver import DRIVER, FEATURE_ID
from gitrepo import TEST_IDENTITY, git
from test_decide_records import LAPTOP, OWNER, held_at_plan
from test_retry import queued_run
from test_round_trip import CONFIG, EXECUTION, run_job

from sdd_cloud.audit_trail import merged_audit
from sdd_cloud.cli import decide, pull
from sdd_cloud.lease import LeaseError, move_lease, read_lease
from sdd_cloud.lease_commands import break_lease, cancel_run, hold, lift_hold, on_hold

JOB = "sdd-step"
WHO = f"{TEST_IDENTITY[0]} <{TEST_IDENTITY[1]}>"


class FakeCloudRun:
    """Lists one execution of each job, in `state`, and records each cancel."""

    def __init__(self, state):
        self.state = state
        self.cancelled = []

    def executions(self, job):
        return [{"name": f"projects/sdd-test/locations/australia-southeast1/jobs/{job}/executions/{EXECUTION}",
                 "state": self.state}]

    def cancel(self, execution):
        self.cancelled.append(execution)


def yes(question):
    return True


def no(question):
    return False


def running(tmp_path):
    """A run whose execution has taken the lease, as the job does at its step 2."""
    home, store, run_id = queued_run(tmp_path)
    move_lease(store, read_lease(store, FEATURE_ID), "running", execution=EXECUTION, attempt=1, job=JOB)
    return home, store, run_id


def laptop_events(home):
    path = home / ".sdd" / "audit.d" / "laptop.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def given_back(home, store):
    """The laptop holds the feature again: no lease, no lease copy, and its worktree commits."""
    worktree = home / ".sdd" / "worktrees" / FEATURE_ID
    (worktree / "note.md").write_text("A synthetic note.\n")
    git(worktree, "add", "note.md")
    git(worktree, "commit", "-q", "-m", "a local commit")   # the commit guard is gone
    return read_lease(store, FEATURE_ID) is None and not (home / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json").exists()


# audit ----------------------------------------------------------------------------------------

def write_lines(path, events):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(event) + "\n" for event in events))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_fr21_audit_merges_the_local_and_job_trails_by_time_without_changing_them(tmp_path):
    local, job = tmp_path / ".sdd" / "audit.jsonl", tmp_path / ".sdd" / "audit.d" / f"{EXECUTION}.jsonl"
    write_lines(local, [{"at": "2026-12-08T01:00:00+00:00", "event": "started", "feature": FEATURE_ID},
                        {"at": "2026-12-08T03:00:00+00:00", "event": "approved", "feature": FEATURE_ID}])
    write_lines(job, [{"at": "2026-12-08T02:00:00+00:00", "event": "gate", "feature": FEATURE_ID},
                      {"at": "2026-12-08T02:30:00+00:00", "event": "gate", "feature": "F-901"}])
    before = digest(local), digest(job)

    events = merged_audit(tmp_path)

    assert [event["at"][11:16] for event in events] == ["01:00", "02:00", "02:30", "03:00"]
    assert [event["at"][11:16] for event in merged_audit(tmp_path, FEATURE_ID)] == ["01:00", "02:00", "03:00"]
    assert (digest(local), digest(job)) == before


def test_fr21_audit_names_a_line_that_is_not_json(tmp_path):
    job = tmp_path / ".sdd" / "audit.d" / f"{EXECUTION}.jsonl"
    job.parent.mkdir(parents=True)
    job.write_text('{"at": "2026-12-08T02:00:00+00:00", "event": "gate"}\n{"at": "2026-12-08T02:\n')

    with pytest.raises(ValueError, match=f"line 2 of .*{EXECUTION}.jsonl"):
        merged_audit(tmp_path)


# lease break ----------------------------------------------------------------------------------

def test_fr26_lease_break_asks_and_keeps_the_lease_on_no(tmp_path):
    home, store, _ = running(tmp_path)

    report = break_lease(home, FEATURE_ID, store, FakeCloudRun("failed"), no, WHO)

    assert "kept" in report
    assert read_lease(store, FEATURE_ID).data["state"] == "running"
    assert laptop_events(home) == []


def test_fr26_lease_break_refuses_while_the_execution_is_running(tmp_path):
    home, store, _ = running(tmp_path)

    with pytest.raises(LeaseError, match=f"sdd-cloud cancel {FEATURE_ID}"):
        break_lease(home, FEATURE_ID, store, FakeCloudRun("running"), yes, WHO)

    assert read_lease(store, FEATURE_ID).data["state"] == "running"


def test_fr26_lease_break_after_the_execution_ended_gives_the_feature_back_and_logs_who(tmp_path):
    home, store, run_id = running(tmp_path)

    break_lease(home, FEATURE_ID, store, FakeCloudRun("failed"), yes, WHO)

    assert given_back(home, store)
    assert [(event["event"], event["run_id"], event["by"]) for event in laptop_events(home)] == [
        ("lease_broken", run_id, WHO)]
    assert "lease_broken" in [event["event"] for event in merged_audit(home, FEATURE_ID)]


def test_fr26_lease_break_of_a_held_run_keeps_its_outputs_in_the_bucket(tmp_path):
    home, store, run_id = queued_run(tmp_path)
    assert run_job(tmp_path, tmp_path / "bucket", run_id).returncode == 0
    outputs = store.list(f"features/{FEATURE_ID}/runs/{run_id}/")

    break_lease(home, FEATURE_ID, store, FakeCloudRun("succeeded"), yes, WHO)

    assert given_back(home, store)
    assert store.list(f"features/{FEATURE_ID}/runs/{run_id}/") == outputs


def test_fr26_lease_break_refuses_a_queued_lease(tmp_path):
    home, store, _ = queued_run(tmp_path)

    with pytest.raises(LeaseError, match=f"sdd-cloud cancel {FEATURE_ID}"):
        break_lease(home, FEATURE_ID, store, FakeCloudRun("succeeded"), yes, WHO)


def test_fr26_the_job_records_its_job_name_in_the_lease(tmp_path):
    _, store, run_id = queued_run(tmp_path)

    assert run_job(tmp_path, tmp_path / "bucket", run_id, CLOUD_RUN_JOB=JOB).returncode == 0

    assert read_lease(store, FEATURE_ID).data["job"] == JOB


# hold, release and cancel ---------------------------------------------------------------------

def test_fr52_on_hold_decide_queues_nothing_and_release_allows_it_again(tmp_path):
    home, store = held_at_plan(tmp_path)
    hold(home, FEATURE_ID, store, WHO)
    assert on_hold(store, FEATURE_ID)

    report = decide(home, FEATURE_ID, "approve", "plan", CONFIG, store, DRIVER, by=OWNER, environ=LAPTOP)

    assert "on hold" in report
    assert read_lease(store, FEATURE_ID) is None
    lift_hold(home, FEATURE_ID, store, WHO)
    assert not on_hold(store, FEATURE_ID)
    assert [event["event"] for event in laptop_events(home)] == ["hold", "release"]


def test_fr52_cancel_a_queued_run_leaves_the_lease_held_and_pull_gives_the_feature_back(tmp_path):
    home, store, run_id = queued_run(tmp_path)
    cloud_run = FakeCloudRun("succeeded")

    cancel_run(home, FEATURE_ID, store, cloud_run, WHO)

    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    assert cloud_run.cancelled == []   # nothing had started
    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)
    assert "nothing came back" in report
    assert given_back(home, store)


def test_fr52_cancel_a_running_run_cancels_its_execution(tmp_path):
    home, store, run_id = running(tmp_path)
    cloud_run = FakeCloudRun("running")

    cancel_run(home, FEATURE_ID, store, cloud_run, WHO)

    assert cloud_run.cancelled == [cloud_run.executions(JOB)[0]["name"]]
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    assert [(event["event"], event["run_id"]) for event in laptop_events(home)] == [("run_cancelled", run_id)]


def test_fr52_cancel_refuses_when_nothing_is_queued_or_running(tmp_path):
    home, store = held_at_plan(tmp_path)

    with pytest.raises(LeaseError, match=f"sdd-cloud pull {FEATURE_ID}"):
        cancel_run(home, FEATURE_ID, store, FakeCloudRun("succeeded"), WHO)
