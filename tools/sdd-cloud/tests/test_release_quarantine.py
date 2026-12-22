"""Releasing a quarantined result after a person has checked its findings (phase 2 finding 2; the
coordinator's overnight retrospective of 11 Dec 2026, item 4).

A `secret-found` result keeps the stage's outputs in quarantine. Before this command, a false positive
had two ways out, both poor: `lease break` dropped the stage's work, and fetching the bundle by hand
failed with "couldn't find remote ref HEAD", because the bundle holds only the feature branch.
`sdd-cloud release-quarantine F-NNN --reason "..."` asks a person first, brings the outputs back as
`pull` does, and records who released them and why.
"""
import json

import pytest
from driver import DRIVER, FEATURE_ID
from gitrepo import git
from test_redact import stage_writes, synthetic_credential
from test_retry import queued_run
from test_round_trip import CONFIG, run_job

from sdd_cloud.cli import CliRefusal, driver_status, pull, release_quarantine, row_for
from sdd_cloud.gitops import GitRefusal
from sdd_cloud.lease import read_lease
from sdd_cloud.lease_commands import break_lease

NOTES = "specs/001-probe-feature/notes.md"
PERSON = "Test Owner <owner@example.invalid>"
REASON = "a synthetic test value, checked by hand: not a secret"


def quarantined_run(tmp_path):
    """A run whose stage wrote the job's own synthetic credential into a file, so the job's scan
    held its outputs in quarantine. Stands for a finding a person has judged harmless."""
    home, store, run_id = queued_run(tmp_path)
    value = synthetic_credential()
    job = run_job(tmp_path, tmp_path / "bucket", run_id, ANTHROPIC_API_KEY=value,
                  SDD_STUB_EXTRA_FILES=stage_writes(tmp_path, {NOTES: f"{value}\n"}))
    assert job.returncode == 0, job.stdout + job.stderr
    return home, store, run_id


def laptop_trail(home):
    lines = []
    for trail in (home / ".sdd" / "audit.d").glob("*.jsonl"):
        lines += [json.loads(line) for line in trail.read_text().splitlines() if line.strip()]
    return lines


def test_a_person_releases_a_quarantined_result_and_the_stage_comes_back(tmp_path):
    home, store, run_id = quarantined_run(tmp_path)
    asked = []

    report = release_quarantine(home, FEATURE_ID, CONFIG, store, DRIVER,
                                confirm=lambda question: asked.append(question) or True, who=PERSON, reason=REASON)

    assert "claude-credential" in asked[0] and NOTES in asked[0]   # the person sees each finding first
    worktree = home / ".sdd" / "worktrees" / FEATURE_ID
    assert (worktree / NOTES).exists()   # the stage's work came back
    assert git(worktree, "rev-parse", "HEAD") == git(home, "rev-parse", f"refs/remotes/cloud/{FEATURE_ID}")
    assert read_lease(store, FEATURE_ID) is None
    assert not (home / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json").exists()
    released = [event for event in laptop_trail(home) if event["event"] == "quarantine_released"]
    assert released and released[0]["by"] == PERSON and released[0]["reason"] == REASON
    assert released[0]["run_id"] == run_id
    assert "released from quarantine" in report


def test_an_answer_that_is_not_yes_changes_nothing(tmp_path):
    home, store, run_id = quarantined_run(tmp_path)

    report = release_quarantine(home, FEATURE_ID, CONFIG, store, DRIVER, confirm=lambda question: False,
                                who=PERSON, reason=REASON)

    assert "still held" in report
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    assert not (home / ".sdd" / "worktrees" / FEATURE_ID / NOTES).exists()
    assert not [event for event in laptop_trail(home) if event["event"] == "quarantine_released"]


def test_a_release_needs_a_reason(tmp_path):
    home, store, _ = quarantined_run(tmp_path)

    with pytest.raises(CliRefusal, match="--reason"):
        release_quarantine(home, FEATURE_ID, CONFIG, store, DRIVER, confirm=lambda question: True,
                           who=PERSON, reason="  ")


# After a lease break (F-040 and F-035, 11 Dec 2026) ------------------------------------------------
# The owner broke both leases and fast-forwarded the branches by hand from the quarantined bundles, so
# only the driver state was missing. `--run` names the run when there is no lease left to name it.

def broken_and_fast_forwarded(tmp_path, home, store, run_id):
    """What the owner did by hand: break the lease, then fetch the quarantined bundle and
    fast-forward the feature branch to it."""
    break_lease(home, FEATURE_ID, store, None, lambda question: True, PERSON)
    bundle = tmp_path / "quarantined.bundle"
    store.get_file(f"quarantine/{run_id}/attempt-1/repo.bundle", bundle)
    worktree = home / ".sdd" / "worktrees" / FEATURE_ID
    git(home, "fetch", "-q", str(bundle), f"+refs/heads/sdd/{FEATURE_ID}:refs/remotes/by-hand/{FEATURE_ID}")
    git(worktree, "merge", "-q", "--ff-only", f"refs/remotes/by-hand/{FEATURE_ID}")
    return worktree


def driver_status_of(home):
    """What `sdd status` says about the feature, from the laptop's driver state."""
    row = row_for(driver_status(home, CONFIG, DRIVER), FEATURE_ID)
    return f"{row['status']} {row['detail']}"


def test_after_a_lease_break_the_run_named_brings_back_its_driver_state(tmp_path):
    home, store, run_id = quarantined_run(tmp_path)
    worktree = broken_and_fast_forwarded(tmp_path, home, store, run_id)
    head, status_before = git(worktree, "rev-parse", "HEAD"), driver_status_of(home)
    asked = []

    report = release_quarantine(home, FEATURE_ID, CONFIG, store, DRIVER,
                                confirm=lambda question: asked.append(question) or True, who=PERSON, reason=REASON,
                                run_id=run_id)

    assert "lease was broken" in asked[0]
    assert "awaiting plan" not in status_before                  # the state as it was sent
    assert driver_status_of(home) == "awaiting plan" and "awaiting plan" in report   # the run's state
    assert git(worktree, "rev-parse", "HEAD") == head             # the branch was already there
    released = [event for event in laptop_trail(home) if event["event"] == "quarantine_released"]
    assert released[0]["run_id"] == run_id and released[0]["after_lease_break"] is True


def test_after_a_lease_break_the_run_must_be_named(tmp_path):
    home, store, run_id = quarantined_run(tmp_path)
    break_lease(home, FEATURE_ID, store, None, lambda question: True, PERSON)

    with pytest.raises(CliRefusal, match="--run"):
        release_quarantine(home, FEATURE_ID, CONFIG, store, DRIVER, confirm=lambda question: True,
                           who=PERSON, reason=REASON)


def test_after_a_lease_break_a_laptop_commit_stops_it_before_the_state_changes(tmp_path):
    home, store, run_id = quarantined_run(tmp_path)
    worktree = broken_and_fast_forwarded(tmp_path, home, store, run_id)
    (worktree / "laptop-only.md").write_text("made on the laptop after the break\n")
    git(worktree, "add", "laptop-only.md")
    git(worktree, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "laptop work")
    status_before = driver_status_of(home)

    with pytest.raises(GitRefusal, match="moved since the upload"):
        release_quarantine(home, FEATURE_ID, CONFIG, store, DRIVER, confirm=lambda question: True,
                           who=PERSON, reason=REASON, run_id=run_id)
    assert driver_status_of(home) == status_before


def test_a_run_that_is_not_the_lease_run_is_refused(tmp_path):
    home, store, run_id = quarantined_run(tmp_path)

    with pytest.raises(CliRefusal, match="not F-900-other-run"):
        release_quarantine(home, FEATURE_ID, CONFIG, store, DRIVER, confirm=lambda question: True,
                           who=PERSON, reason=REASON, run_id="F-900-other-run")


def test_a_result_that_is_not_in_quarantine_is_pulled_instead(tmp_path):
    home, store, run_id = queued_run(tmp_path)
    assert run_job(tmp_path, tmp_path / "bucket", run_id).returncode == 0

    with pytest.raises(CliRefusal, match="sdd-cloud pull"):
        release_quarantine(home, FEATURE_ID, CONFIG, store, DRIVER, confirm=lambda question: True,
                           who=PERSON, reason=REASON)
    assert "awaiting" in pull(home, FEATURE_ID, CONFIG, store, DRIVER)
