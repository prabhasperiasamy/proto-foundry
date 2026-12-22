"""`sdd-cloud decide ... --accept-blocking` (the coordinator's overnight retrospective of 11 Dec 2026,
item 5a; owner OK forwarded at about 05:00).

`sdd approve` refuses a reviewed gate whose pack lists blocking checks unless it is given
`--accept-blocking`; `decide` had no way to pass it on. It now passes it to an approval unchanged. In a
Claude Code session the coordinator must also give `-m`: DLG-001 lets it approve past blocking
findings only "after recording a written decision for each".
"""
import pytest
from driver import DRIVER, FEATURE_ID
from test_decide_records import AGENT_SESSION, COORDINATOR, LAPTOP, OWNER, write_delegation
from test_round_trip import CONFIG, feature_at_approved_spec

import sdd_cloud.cli as cli
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, decide

WRITTEN_DECISION = "Blocking check 2 is the known seed record gap; WVR-SEED-01 covers it."


@pytest.fixture
def driver_calls(monkeypatch):
    """The arguments each driver command would get; every command succeeds."""
    calls = []
    monkeypatch.setattr(cli, "driver_command", lambda repo, config, driver, args: calls.append(args) or 0)
    return calls


def laptop_feature(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    return home, FolderObjectStore(tmp_path / "bucket")


def test_accept_blocking_is_passed_to_the_approval(tmp_path, driver_calls):
    home, store = laptop_feature(tmp_path)

    decide(home, FEATURE_ID, "approve", "spec", CONFIG, store, DRIVER, by=OWNER, no_run=True,
           environ=LAPTOP, accept_blocking=True)

    assert driver_calls == [["approve", FEATURE_ID, "spec", "--by", OWNER, "--accept-blocking"]]


def test_without_it_the_approval_is_unchanged(tmp_path, driver_calls):
    home, store = laptop_feature(tmp_path)

    decide(home, FEATURE_ID, "approve", "spec", CONFIG, store, DRIVER, by=OWNER, no_run=True, environ=LAPTOP)

    assert driver_calls == [["approve", FEATURE_ID, "spec", "--by", OWNER]]


def test_accept_blocking_is_for_an_approval_only(tmp_path, driver_calls):
    home, store = laptop_feature(tmp_path)

    with pytest.raises(CliRefusal, match="approval"):
        decide(home, FEATURE_ID, "reject", "spec", CONFIG, store, DRIVER, message="Name the owner.", by=OWNER,
               no_run=True, environ=LAPTOP, accept_blocking=True)
    assert driver_calls == []


def test_the_coordinator_needs_a_written_decision_to_accept_blocking_checks(tmp_path, driver_calls):
    home, store = laptop_feature(tmp_path)
    write_delegation(home)

    with pytest.raises(CliRefusal, match="-m"):
        decide(home, FEATURE_ID, "approve", "plan", CONFIG, store, DRIVER, by=COORDINATOR, no_run=True,
               environ=AGENT_SESSION, accept_blocking=True)
    assert driver_calls == []

    decide(home, FEATURE_ID, "approve", "plan", CONFIG, store, DRIVER, message=WRITTEN_DECISION, by=COORDINATOR,
           no_run=True, environ=AGENT_SESSION, accept_blocking=True)

    assert driver_calls == [["approve", FEATURE_ID, "plan", "-m", WRITTEN_DECISION, "--by", COORDINATOR,
                             "--accept-blocking"]]
