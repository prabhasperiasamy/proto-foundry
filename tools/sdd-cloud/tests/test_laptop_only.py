"""Laptop-only scripts (spec FR-58, Q13, R18; plan section 6, step 5; tasks T061, T062).

A script listed under `laptop_only` in sdd-cloud.yaml is refused to the agent in a job by a deny
rule in the job user's own Claude Code settings, never in the repository's `.claude/settings.json`.
The outcome lists each matching script as a laptop step pending, and `pull` prints the command, to
run on the laptop before the gate is decided.

Since 8 Dec 2026 the product's list is empty (the owner accepted cloud pictures, Q13); these tests
keep the mechanism working for when a script is listed again.
"""
import dataclasses
import json

from driver import DRIVER, FEATURE_ID
from test_retry import attempt_outcome
from test_round_trip import CONFIG, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull, run

PATTERN = "test:e2e:shots-*"
PACKAGE_JSON = {"name": "probe", "private": True, "scripts": {
    "test": "vitest run", "test:e2e:shots-after": "playwright test --grep @shots",
    "test:e2e:shots-before": "playwright test --grep @shots"}}
PENDING = ["npm run test:e2e:shots-after", "npm run test:e2e:shots-before"]


def sent_with(tmp_path, laptop_only):
    """A feature whose worktree has a package.json with two matching scripts, sent to the cloud with
    `laptop_only` set, and the job run once. Returns (home, store, run_id, job)."""
    home, worktree = feature_at_approved_spec(tmp_path / "cloud")
    (worktree / "package.json").write_text(json.dumps(PACKAGE_JSON, indent=2) + "\n")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, dataclasses.replace(CONFIG, laptop_only=laptop_only), store, DRIVER)
    job = run_job(tmp_path, tmp_path / "bucket", run_id)
    assert job.returncode == 0, job.stdout + job.stderr
    return home, store, run_id


def user_settings(tmp_path):
    """The job user's own Claude Code settings (run_job sets HOME to job-user)."""
    path = tmp_path / "job-user" / ".claude" / "settings.json"
    return json.loads(path.read_text()) if path.exists() else None


def test_fr58_each_laptop_only_script_is_denied_in_the_user_settings_only(tmp_path):
    sent_with(tmp_path, [PATTERN])

    assert user_settings(tmp_path)["permissions"]["deny"] == [f"Bash(npm run {PATTERN})"]
    restored = tmp_path / "job-work" / "repo"
    assert not (restored / ".claude" / "settings.json").exists()
    assert not (restored / ".sdd" / "worktrees" / FEATURE_ID / ".claude" / "settings.json").exists()


def test_fr58_an_empty_list_writes_no_rule_and_leaves_nothing_pending(tmp_path):
    home, store, run_id = sent_with(tmp_path, [])

    assert user_settings(tmp_path) is None
    assert attempt_outcome(store, run_id)["laptop_steps_pending"] == []
    assert "laptop steps" not in pull(home, FEATURE_ID, CONFIG, store, DRIVER)


def test_fr58_the_outcome_lists_each_matching_script_as_a_laptop_step_pending(tmp_path):
    _, store, run_id = sent_with(tmp_path, [PATTERN])

    assert attempt_outcome(store, run_id)["laptop_steps_pending"] == PENDING


def test_fr58_pull_prints_the_command_for_each_laptop_step(tmp_path):
    home, store, _ = sent_with(tmp_path, [PATTERN])

    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert "laptop steps pending (run these on the laptop before deciding the gate):" in report
    for command in PENDING:
        assert f"  {command}" in report.splitlines()
