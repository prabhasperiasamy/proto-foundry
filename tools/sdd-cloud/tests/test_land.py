"""`sdd-cloud land F-NNN` (phase 6, package P7; spec FR-74, Q15: B; tasks T127).

Once the owner has approved a feature's pr gate and the feature is back on the laptop, `land` merges
it into the base with the driver's `sdd merge` (replanning deferred, DR1), shows what the push would
send and asks y/N, pushes the base, and uploads the base bundle and the driver state, as `sync-base`
does. The constitution run (C-0) and a replanning run (R-F-NNN) land the same way at their own last
gate; the driver merges them in `sdd advance`.

Each test uses a laptop repository whose base has a local bare repository as its remote, the real
driver, the stand-in Spec Kit and the folder bucket. No yes, no push; no push, no upload.
"""
import json

import pytest
from driver import DRIVER, FEATURE_ID, driver_env, make_sdd_home, run_driver
from gitrepo import BASE_BRANCH, TEST_IDENTITY, git
from test_constitution_run import MANIFEST as MANIFEST_WITH_MISSION
from test_round_trip import CONFIG

from sdd_cloud.agent_context import AGENT_SESSION_VARIABLE
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.land import LandRefused, land
from sdd_cloud.lease import create_lease

REMOTE = "origin"
REPLAN = f"R-{FEATURE_ID}"
MERGE_SUBJECT = f"Merge {FEATURE_ID}: Probe feature"


def laptop_with_remote(tmp_path):
    """The probe repository, its base pushed to a bare remote, and an empty folder bucket."""
    home = make_sdd_home(tmp_path / "laptop")
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", BASE_BRANCH, str(remote))
    git(home, "remote", "add", REMOTE, str(remote))
    git(home, "push", "-q", "-u", REMOTE, BASE_BRANCH)
    return home, remote, FolderObjectStore(tmp_path / "bucket")


def owner_terminal(home):
    """The environment of the owner's own terminal: no agent session; the stand-in Spec Kit, whose
    last step runs the driver's `finish` as the real workflow does."""
    env = driver_env(home, SDD_STUB_DRIVER=str(DRIVER))
    env.pop(AGENT_SESSION_VARIABLE, None)
    return env


def at_pr_gate(home, approve=True):
    """F-900 at its pr gate, approved by a person unless `approve` is False."""
    assert run_driver(home, "start", FEATURE_ID).returncode == 0
    run_state = home / ".sdd" / "worktrees" / FEATURE_ID / ".specify" / "workflows" / "runs" / "stub-run" / "state.json"
    run_state.write_text(json.dumps({"status": "failed", "current_step_id": "gate-pr"}) + "\n")
    if approve:
        approved = run_driver(home, "approve", FEATURE_ID, "pr")
        assert approved.returncode == 0, approved.stdout + approved.stderr
    assert status(home, FEATURE_ID) == (("approved", "pr") if approve else ("awaiting", "pr"))


def status(home, run_id):
    rows = json.loads(run_driver(home, "status", "--json").stdout)
    return next(((row["status"], row["detail"]) for row in rows if row["id"] == run_id), None)


def head(repo):
    return git(repo, "rev-parse", BASE_BRANCH)


def answering(answer):
    """A confirm that records each question and gives `answer`."""
    asked = []

    def confirm(question):
        asked.append(question)
        return answer
    confirm.asked = asked
    return confirm


def test_fr74_land_merges_pushes_and_uploads_a_feature_approved_at_its_pr_gate(tmp_path):
    home, remote, store = laptop_with_remote(tmp_path)
    at_pr_gate(home)
    confirm = answering(True)

    report = land(home, FEATURE_ID, CONFIG, store, DRIVER, confirm, environ=owner_terminal(home))

    new_base = head(home)
    assert git(home, "log", "-1", "--format=%s", BASE_BRANCH) == MERGE_SUBJECT
    assert head(remote) == new_base
    assert MERGE_SUBJECT in confirm.asked[0] and f"git push {REMOTE} {BASE_BRANCH}" in confirm.asked[0]
    assert store.list(f"base/{new_base}.bundle")
    assert json.loads(store.read("base/latest.json")[0])["commit"] == new_base
    assert json.loads(store.read("state/latest.json")[0])["commit"] == new_base
    # DR1: the replanning waits for the cloud, so nothing launched it on the laptop.
    assert status(home, REPLAN) == ("ready", "")
    assert not (home / ".sdd" / "worktrees" / REPLAN).exists()
    assert f"pushed to {REMOTE}" in report


def test_fr74_without_a_yes_nothing_is_pushed_or_uploaded(tmp_path):
    home, remote, store = laptop_with_remote(tmp_path)
    at_pr_gate(home)
    before = head(remote)

    report = land(home, FEATURE_ID, CONFIG, store, DRIVER, answering(False), environ=owner_terminal(home))

    assert head(remote) == before
    assert store.list("base/") == [] and store.list("state/") == []
    assert git(home, "log", "-1", "--format=%s", BASE_BRANCH) == MERGE_SUBJECT   # the merge stays on the laptop
    assert f"git push {REMOTE} {BASE_BRANCH}" in report and "sdd-cloud sync-base" in report


def test_fr74_nothing_is_uploaded_when_the_push_fails(tmp_path):
    home, remote, store = laptop_with_remote(tmp_path)
    at_pr_gate(home)
    other = tmp_path / "other-clone"   # someone else pushed to the base first
    git(tmp_path, "clone", "-q", str(remote), str(other))
    git(other, "-c", f"user.name={TEST_IDENTITY[0]}", "-c", f"user.email={TEST_IDENTITY[1]}",
        "commit", "-q", "--allow-empty", "-m", "another change on the base")
    git(other, "push", "-q", REMOTE, BASE_BRANCH)

    with pytest.raises(LandRefused, match="Nothing was uploaded") as refusal:
        land(home, FEATURE_ID, CONFIG, store, DRIVER, answering(True), environ=owner_terminal(home))

    assert head(remote) == head(other)
    assert store.list("base/") == [] and store.list("state/") == []
    assert "sdd-cloud sync-base" in str(refusal.value)


def test_fr74_land_refuses_while_the_cloud_holds_the_feature(tmp_path):
    home, remote, store = laptop_with_remote(tmp_path)
    at_pr_gate(home)
    create_lease(store, FEATURE_ID, f"{FEATURE_ID}-20261219T000000-abcd", "light", 0, "owner")
    before = head(home)

    with pytest.raises(LandRefused, match=f"sdd-cloud pull {FEATURE_ID}"):
        land(home, FEATURE_ID, CONFIG, store, DRIVER, answering(True), environ=owner_terminal(home))

    assert head(home) == before and status(home, FEATURE_ID) == ("approved", "pr")


def test_fr74_a_run_already_merged_on_this_laptop_is_pushed_and_uploaded(tmp_path):
    # T139: another driver command can merge a finished C-0 or R-F-NNN first (its reconcile), and
    # an earlier land may have stopped at the question. land then goes on from the push.
    home, remote, store = laptop_with_remote(tmp_path)
    at_pr_gate(home)
    land(home, FEATURE_ID, CONFIG, store, DRIVER, answering(False), environ=owner_terminal(home))
    merged = head(home)

    report = land(home, FEATURE_ID, CONFIG, store, DRIVER, answering(True), environ=owner_terminal(home))

    assert head(home) == merged and head(remote) == merged   # no second merge
    assert json.loads(store.read("base/latest.json")[0])["commit"] == merged
    assert f"{FEATURE_ID}: already merged into {BASE_BRANCH} on this laptop; pushed to {REMOTE}." in report


def test_fr74_land_refuses_a_feature_whose_pr_gate_is_not_approved(tmp_path):
    home, remote, store = laptop_with_remote(tmp_path)
    at_pr_gate(home, approve=False)
    before = head(home)

    with pytest.raises(LandRefused, match="awaiting pr"):
        land(home, FEATURE_ID, CONFIG, store, DRIVER, answering(True), environ=owner_terminal(home))

    assert head(home) == before and store.list("base/") == []


def test_fr74_land_refuses_in_an_agent_session(tmp_path):
    home, remote, store = laptop_with_remote(tmp_path)
    at_pr_gate(home)
    before = head(home)
    agent = {**owner_terminal(home), AGENT_SESSION_VARIABLE: "1"}

    with pytest.raises(LandRefused, match="your own terminal"):
        land(home, FEATURE_ID, CONFIG, store, DRIVER, answering(True), environ=agent)

    assert head(home) == before and status(home, FEATURE_ID) == ("approved", "pr")


def test_fr74_a_replanning_run_lands_the_same_way(tmp_path):
    home, remote, store = laptop_with_remote(tmp_path)
    at_pr_gate(home)
    land(home, FEATURE_ID, CONFIG, store, DRIVER, answering(True), environ=owner_terminal(home))
    assert run_driver(home, "replan", FEATURE_ID).returncode == 0   # in the cloud, the starter's run (T123)
    assert run_driver(home, "approve", REPLAN, "replan").returncode == 0

    land(home, REPLAN, CONFIG, store, DRIVER, answering(True), environ=owner_terminal(home))

    assert status(home, REPLAN) == ("closed", "") and status(home, FEATURE_ID) == ("closed", "")
    assert git(home, "log", "-1", "--format=%s", BASE_BRANCH).startswith(f"Merge {REPLAN}")
    assert head(remote) == head(home)
    assert json.loads(store.read("state/latest.json")[0])["commit"] == head(home)


def test_fr74_the_constitution_run_lands_the_same_way(tmp_path):
    home, remote, store = laptop_with_remote(tmp_path)
    (home / "features.yml").write_text(MANIFEST_WITH_MISSION)
    git(home, "commit", "-q", "-am", "the project's mission")
    git(home, "push", "-q", REMOTE, BASE_BRANCH)
    (home / ".sdd" / "state" / "C-0.json").unlink()
    assert run_driver(home, "constitution").returncode == 0   # in the cloud, the starter's run (T121)
    assert run_driver(home, "approve", "C-0", "constitution").returncode == 0

    land(home, "C-0", CONFIG, store, DRIVER, answering(True), environ=owner_terminal(home))

    assert status(home, "C-0") == ("closed", "")
    assert (home / ".specify" / "memory" / "constitution.md").exists()
    assert head(remote) == head(home)
    assert json.loads(store.read("base/latest.json")[0])["commit"] == head(home)
