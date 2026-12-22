"""`sdd-cloud pull --at-pr-gate` (phase 6, package P8; spec FR-75, NFR-14; tasks T128).

The owner's pr review (G5) is a human act. Before it, every feature the cloud holds at its pr gate
comes back to the laptop in one command, each with `pull`'s report, which names the pictures check
for a feature that changes screens. A feature held at any other gate, or still running, stays in
the cloud.

Each test runs the job's entrypoint against the folder bucket with the stand-in Spec Kit, as
test_round_trip.py does.
"""
import json

import pytest

from driver import DRIVER, FEATURE_ID, make_sdd_home, run_driver
from gitrepo import git
from test_round_trip import CONFIG, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, pull_at_pr_gate, run
from sdd_cloud.lease import read_lease

SECOND = "F-901"
TWO_FEATURES = """\
defaults:
  gate_policy: {medium: [spec, plan, tasks, convergence, pr]}
features:
  - id: F-900
    title: Probe feature
    description: A synthetic probe feature for the sdd-cloud tests.
  - id: F-901
    title: Second probe feature
    description: A second synthetic probe feature for the sdd-cloud tests.
"""


def laptop_with_two_features(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")
    (home / "features.yml").write_text(TWO_FEATURES)
    git(home, "commit", "-q", "-am", "a second probe feature")
    return home


def approved_at_convergence(home, feature_id):
    """The feature started, then its run state moved to the convergence gate, approved by a person."""
    assert run_driver(home, "start", feature_id).returncode == 0
    run_state = home / ".sdd" / "worktrees" / feature_id / ".specify" / "workflows" / "runs" / "stub-run" / "state.json"
    run_state.write_text(json.dumps({"status": "failed", "current_step_id": "gate-convergence"}) + "\n")
    approved = run_driver(home, "approve", feature_id, "convergence")
    assert approved.returncode == 0, approved.stdout + approved.stderr


def to_the_cloud(tmp_path, home, store, feature_id, **job_settings):
    """`run`, then the job, which stops at the feature's next gate and holds it."""
    run_id = run(home, feature_id, CONFIG, store, DRIVER)
    job = run_job(tmp_path / feature_id, tmp_path / "bucket", run_id, SDD_FEATURE=feature_id, **job_settings)
    assert job.returncode == 0, job.stdout + job.stderr
    assert read_lease(store, feature_id).data["state"] == "held"


def pictures_folder(tmp_path):
    """Files the stand-in agent leaves in the worktree: one picture of a screen."""
    folder = tmp_path / "agent-files"
    (folder / "specs" / "001-probe-feature" / "evidence").mkdir(parents=True)
    # A PNG signature is enough: the reminder looks only at which PNG files the feature changed.
    (folder / "specs" / "001-probe-feature" / "evidence" / "home.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    return folder


def test_fr75_every_feature_at_its_pr_gate_comes_back_with_the_pictures_reminder(tmp_path):
    home = laptop_with_two_features(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    for feature_id in (FEATURE_ID, SECOND):
        approved_at_convergence(home, feature_id)
    (tmp_path / FEATURE_ID).mkdir()
    (tmp_path / SECOND).mkdir()
    to_the_cloud(tmp_path, home, store, FEATURE_ID, SDD_STUB_EXTRA_FILES=str(pictures_folder(tmp_path)))
    to_the_cloud(tmp_path, home, store, SECOND)

    report = pull_at_pr_gate(home, CONFIG, store, DRIVER)

    assert read_lease(store, FEATURE_ID) is None and read_lease(store, SECOND) is None
    assert f"{FEATURE_ID}: awaiting pr" in report and f"{SECOND}: awaiting pr" in report
    assert f"sdd-cloud pictures check {FEATURE_ID}" in report
    assert f"sdd-cloud pictures check {SECOND}" not in report   # it changes no screen


def test_fr75_a_feature_that_cannot_be_pulled_does_not_stop_the_others(tmp_path):
    home = laptop_with_two_features(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    for feature_id in (FEATURE_ID, SECOND):
        approved_at_convergence(home, feature_id)
        (tmp_path / feature_id).mkdir()
        to_the_cloud(tmp_path, home, store, feature_id)
    # An uncommitted file on the laptop that the fast-forward would overwrite (gitops.fast_forward).
    (home / ".sdd" / "worktrees" / FEATURE_ID / "notes-on-the-laptop.md").write_text("Unsaved notes.\n")

    with pytest.raises(CliRefusal) as refusal:
        pull_at_pr_gate(home, CONFIG, store, DRIVER)

    assert f"{FEATURE_ID}: not pulled" in str(refusal.value) and f"{SECOND}: awaiting pr" in str(refusal.value)
    assert read_lease(store, FEATURE_ID).data["state"] == "held" and read_lease(store, SECOND) is None


def test_fr75_a_feature_held_at_another_gate_stays_in_the_cloud(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    (tmp_path / FEATURE_ID).mkdir()
    to_the_cloud(tmp_path, home, store, FEATURE_ID)

    report = pull_at_pr_gate(home, CONFIG, store, DRIVER)

    assert "no feature is waiting at its pr gate" in report
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
