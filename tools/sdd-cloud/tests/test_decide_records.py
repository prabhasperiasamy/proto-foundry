"""`decide` and `records` (spec FR-46, FR-47, FR-48; plan sections 7.2 and 13; tasks T031, T032).

`decide` records a gate decision on the laptop through `sdd approve` or `sdd reject`, pulling the
stage back first if the cloud holds it, and then queues the next stage. In a Claude Code session it
accepts only the coordinator, within the product owner's delegation DLG-001.

`records` puts the owner's record files into the feature's worktree and commits them, never while
the cloud holds the feature and never from a Claude Code session.

Claude Code marks the shells it starts with CLAUDECODE=1 (implementation-notes.md T031). These
tests are themselves often run from a Claude Code session, so each passes the environment to check.
"""
import dataclasses
import datetime as dt
import json

import pytest
from driver import DRIVER, FEATURE_ID
from gitrepo import TEST_IDENTITY, git
from test_round_trip import CONFIG, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, decide, pull, records, run
from sdd_cloud.lease import read_lease

LAPTOP = {}                      # a terminal on the laptop
AGENT_SESSION = {"CLAUDECODE": "1"}
OWNER = "owner-login"            # a synthetic GitHub login
COORDINATOR = "claude-coordinator"
RECORDS_CONFIG = dataclasses.replace(CONFIG, records=[
    {"match": "directory-review-GEN-*.yaml", "to": "records/directory/"},
    {"match": "change-records-review-GEN-*.yaml", "to": "records/changes/"}])


def held_at_plan(tmp_path):
    """F-900's plan stage ran in the cloud and is waiting for its pull. Returns (home, store)."""
    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    job = run_job(tmp_path, tmp_path / "bucket", run_id)
    assert job.returncode == 0, job.stdout + job.stderr
    return home, store


def decision(home, gate):
    path = home / ".sdd" / "approvals" / FEATURE_ID / f"{gate}.json"
    return json.loads(path.read_text()) if path.exists() else None


def write_delegation(home, features=(FEATURE_ID,), days_left=30, commit=True):
    """A synthetic DLG-001 naming the coordinator, the features and an expiry `days_left` from today. Committed on the
    base, because the driver reads DLG-001 as committed at the main checkout's HEAD (sdd_governed.delegation_on_base,
    the owner's patch of 11 Dec 2026), never from a working copy."""
    expires = (dt.date.today() + dt.timedelta(days=days_left)).isoformat()
    path = home / "governance" / "decisions" / "agent-delegation.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'id: DLG-001\ndelegate_github: "{COORDINATOR}"\n'
                    f'features_named: [{", ".join(features)}]\nexpires: "{expires}"\n')
    if commit:
        git(home, "add", str(path))
        git(home, "commit", "-q", "-m", "DLG-001 (synthetic, for the test)")


# decide ---------------------------------------------------------------------------------------

def test_fr46_decide_pulls_first_records_the_approval_and_queues_the_next_stage(tmp_path):
    home, store = held_at_plan(tmp_path)

    report = decide(home, FEATURE_ID, "approve", "plan", CONFIG, store, DRIVER, by=OWNER, environ=LAPTOP)

    assert "cloud execution" in (home / ".sdd" / "logs" / f"{FEATURE_ID}.log").read_text()   # pulled
    assert (decision(home, "plan")["decision"], decision(home, "plan")["by"]) == ("approved", OWNER)
    lease = read_lease(store, FEATURE_ID)
    assert lease.data["state"] == "queued"
    assert lease.data["run_id"] in report
    assert (home / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json").exists()


def test_fr46_decide_passes_the_rejection_on_unchanged_and_no_run_queues_nothing(tmp_path):
    home, store = held_at_plan(tmp_path)
    pull(home, FEATURE_ID, CONFIG, store, DRIVER)   # already pulled: decide does not pull again

    decide(home, FEATURE_ID, "reject", "plan", CONFIG, store, DRIVER, message="Name the owner of each step.",
           by=OWNER, no_run=True, environ=LAPTOP)

    recorded = decision(home, "plan")
    assert (recorded["decision"], recorded["by"], recorded["comment"]) == (
        "rejected", OWNER, "Name the owner of each step.")
    assert read_lease(store, FEATURE_ID) is None


def test_fr47_in_an_agent_session_only_the_coordinator_may_decide(tmp_path):
    home, store = held_at_plan(tmp_path)
    write_delegation(home)

    with pytest.raises(CliRefusal, match=COORDINATOR):
        decide(home, FEATURE_ID, "approve", "plan", CONFIG, store, DRIVER, by=OWNER, environ=AGENT_SESSION)

    assert decision(home, "plan") is None
    assert read_lease(store, FEATURE_ID).data["state"] == "held"   # refused before the pull


def test_fr47_the_coordinator_may_decide_a_named_feature_while_dlg_001_lasts(tmp_path):
    home, store = held_at_plan(tmp_path)
    write_delegation(home)

    decide(home, FEATURE_ID, "approve", "plan", CONFIG, store, DRIVER, by=COORDINATOR, no_run=True,
           environ=AGENT_SESSION)

    assert decision(home, "plan")["by"] == COORDINATOR


@pytest.mark.parametrize("features, days_left, reason", [
    (("F-901",), 30, "does not name F-900"),
    ((FEATURE_ID,), -1, "expired"),
])
def test_fr47_the_coordinator_is_refused_outside_dlg_001(tmp_path, features, days_left, reason):
    home, store = held_at_plan(tmp_path)
    write_delegation(home, features, days_left)

    with pytest.raises(CliRefusal, match=reason):
        decide(home, FEATURE_ID, "approve", "plan", CONFIG, store, DRIVER, by=COORDINATOR, environ=AGENT_SESSION)

    assert decision(home, "plan") is None


def test_fr47_the_features_dlg_001_names_are_read_where_the_driver_reads_dlg_001(tmp_path):
    # T103: the driver reads DLG-001 at the main checkout's HEAD; sdd-cloud's own check of the features it names must
    # read the same copy, so an uncommitted edit naming F-900 does not delegate F-900.
    home, store = held_at_plan(tmp_path)
    write_delegation(home, ("F-901",))
    write_delegation(home, (FEATURE_ID,), commit=False)

    with pytest.raises(CliRefusal, match="does not name F-900"):
        decide(home, FEATURE_ID, "approve", "plan", CONFIG, store, DRIVER, by=COORDINATOR, environ=AGENT_SESSION)

    assert decision(home, "plan") is None


def test_fr47_the_coordinator_is_refused_without_dlg_001(tmp_path):
    home, store = held_at_plan(tmp_path)

    with pytest.raises(CliRefusal, match="DLG-001"):
        decide(home, FEATURE_ID, "approve", "plan", CONFIG, store, DRIVER, by=COORDINATOR, environ=AGENT_SESSION)


def test_fr47_a_gate_dlg_001_does_not_delegate_is_refused(tmp_path):
    from sdd_cloud.agent_context import delegation_refusal
    home, _ = feature_at_approved_spec(tmp_path)
    write_delegation(home)

    assert "constitution" in delegation_refusal(home, DRIVER, FEATURE_ID, "constitution", COORDINATOR, manifest=home / "features.yml")
    assert delegation_refusal(home, DRIVER, FEATURE_ID, "plan", COORDINATOR, manifest=home / "features.yml") is None


# records --------------------------------------------------------------------------------------

def owner_files(tmp_path, *names):
    folder = tmp_path / "owner-records"
    folder.mkdir(exist_ok=True)
    for name in names:
        (folder / name).write_text(f"# {name}\nreviewer: Test Person\nresult: synthetic\n")
    return [folder / name for name in names]


def test_fr48_records_places_each_file_by_its_destination_in_one_commit(tmp_path):
    home, worktree = feature_at_approved_spec(tmp_path)   # leaves a laptop edit uncommitted in spec.md
    files = owner_files(tmp_path, "directory-review-GEN-001.yaml", "change-records-review-GEN-001.yaml")
    head = git(worktree, "rev-parse", "HEAD")

    records(home, FEATURE_ID, files, RECORDS_CONFIG, environ=LAPTOP)

    assert git(worktree, "rev-list", "--count", f"{head}..HEAD") == "1"
    assert git(worktree, "log", "-1", "--format=%s") == (
        f"chore({FEATURE_ID}): product owner records directory-review-GEN-001.yaml, "
        "change-records-review-GEN-001.yaml")
    assert git(worktree, "log", "-1", "--format=%an <%ae>") == f"{TEST_IDENTITY[0]} <{TEST_IDENTITY[1]}>"
    assert sorted(git(worktree, "show", "--name-only", "--format=", "HEAD").splitlines()) == [
        "records/changes/change-records-review-GEN-001.yaml", "records/directory/directory-review-GEN-001.yaml"]
    # The laptop's own edit is left alone (the stub's spec is untracked, so list untracked files one by one).
    assert "specs/001-probe-feature/spec.md" in git(worktree, "status", "--porcelain", "--untracked-files=all")


def test_fr48_records_refuses_while_the_cloud_holds_the_feature(tmp_path):
    home, _ = held_at_plan(tmp_path)

    with pytest.raises(CliRefusal, match=f"sdd-cloud pull {FEATURE_ID}"):
        records(home, FEATURE_ID, owner_files(tmp_path, "directory-review-GEN-001.yaml"), RECORDS_CONFIG,
                environ=LAPTOP)


def test_fr48_records_refuses_in_an_agent_session(tmp_path):
    home, worktree = feature_at_approved_spec(tmp_path)
    head = git(worktree, "rev-parse", "HEAD")

    with pytest.raises(CliRefusal, match="Claude Code session"):
        records(home, FEATURE_ID, owner_files(tmp_path, "directory-review-GEN-001.yaml"), RECORDS_CONFIG,
                environ=AGENT_SESSION)

    assert git(worktree, "rev-parse", "HEAD") == head


def test_fr48_records_refuses_a_file_with_no_destination_and_places_nothing(tmp_path):
    home, worktree = feature_at_approved_spec(tmp_path)
    files = owner_files(tmp_path, "directory-review-GEN-001.yaml", "notes.txt")

    with pytest.raises(CliRefusal, match="notes.txt"):
        records(home, FEATURE_ID, files, RECORDS_CONFIG, environ=LAPTOP)

    assert not (worktree / "records").exists()
