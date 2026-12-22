"""The product's packages in the job's worktree before a stage that builds or tests (T036 finding 4;
plan section 5.3).

`node_modules/` never travels to the job. The build loop's test command starts with `npm ci`, so a
build round's later agents find the packages. A revise round has no such step before its agent: in
F-021's pr-gate revise round (run F-021-20261209T112210-fa1b) the agent found no `node_modules`,
and `npm test` stopped at "vitest: not found". The job now runs `npm ci` in the feature's worktree
before every revise round and every heavy stage. If that fails, no stage runs and the feature goes
back exactly as it left, with the reason in the result.

The stand-in package is a local folder named vitest whose command prints a version, so `npm ci` and
`npx vitest --version` run with npm offline and its cache in the test's folder. The stub Spec Kit's
SDD_STUB_AGENT_COMMAND stands in for the agent running that command in the worktree.
"""
import json
import os
import shutil
import subprocess

import pytest
from driver import DRIVER, FEATURE_ID
from gitrepo import git
from test_merge_refs import feature_rejected_at_spec, status_of
from test_outcome import load_entrypoint
from test_round_trip import CONFIG, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull, run
from sdd_cloud.layout import attempt_folder

pytestmark = pytest.mark.skipif(shutil.which("npm") is None, reason="needs npm, as the job image has")

STAND_IN_VERSION = "0.0.0-stand-in"


def npm_offline(tmp_path):
    """npm settings that keep a test off the network and out of the person's own npm cache."""
    return {"npm_config_offline": "true", "npm_config_cache": str(tmp_path / "npm-cache"),
            "npm_config_update_notifier": "false"}


def add_packages(worktree, tmp_path):
    """Commit a package.json whose one dependency is the local stand-in named vitest, its lock file,
    and the product's rule that git ignores node_modules/."""
    stand_in = worktree / "stand-ins" / "vitest"
    stand_in.mkdir(parents=True)
    (stand_in / "package.json").write_text(json.dumps(
        {"name": "vitest", "version": STAND_IN_VERSION, "bin": {"vitest": "cli.js"}}))
    (stand_in / "cli.js").write_text(f"#!/usr/bin/env node\nconsole.log('vitest/{STAND_IN_VERSION}');\n")
    (stand_in / "cli.js").chmod(0o755)
    (worktree / "package.json").write_text(json.dumps(
        {"name": "probe", "version": "1.0.0", "private": True,
         "devDependencies": {"vitest": "file:stand-ins/vitest"}}, indent=2) + "\n")
    lock = subprocess.run(["npm", "install", "--package-lock-only", "--no-audit", "--no-fund"], cwd=worktree,
                          env={**os.environ, **npm_offline(tmp_path)}, capture_output=True, text=True)
    assert lock.returncode == 0, lock.stderr
    (worktree / ".gitignore").write_text("node_modules/\n")
    git(worktree, "add", "package.json", "package-lock.json", "stand-ins", ".gitignore")
    git(worktree, "commit", "-q", "-m", "packages for the probe feature")



def send_revise_round(tmp_path, home):
    """`run` for the revise round, then the job with the stand-in agent command. Returns the store,
    the feature head sent, the attempt's outcome and the agent command's log (None if it never ran)."""
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    head_sent = git(home / ".sdd" / "worktrees" / FEATURE_ID, "rev-parse", "HEAD")
    agent_log = tmp_path / "agent.log"
    job = run_job(tmp_path, tmp_path / "bucket", run_id, SDD_STUB_AGENT_COMMAND="npx vitest --version",
                  SDD_STUB_AGENT_LOG=str(agent_log), **npm_offline(tmp_path))
    assert job.returncode == 0, job.stdout + job.stderr
    outcome = json.loads(store.read(f"{attempt_folder(FEATURE_ID, run_id, 1)}/manifest.json")[0])
    return store, head_sent, outcome, (agent_log.read_text() if agent_log.exists() else None), job


def test_t036_a_revise_round_can_run_the_products_test_tool_in_the_job(tmp_path):
    home, worktree = feature_rejected_at_spec(tmp_path / "cloud")
    add_packages(worktree, tmp_path)

    store, _, outcome, agent_log, job = send_revise_round(tmp_path, home)
    pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert agent_log is not None and agent_log.startswith("exit 0\n"), agent_log
    assert f"vitest/{STAND_IN_VERSION}" in agent_log
    assert f"{FEATURE_ID}: packages installed (npm ci)" in job.stdout
    assert outcome["result"] == "awaiting"
    assert not (worktree / "node_modules").exists()          # node_modules never travels back


def test_t036_a_failed_install_runs_no_stage_and_the_feature_comes_back_as_it_left(tmp_path):
    home, worktree = feature_rejected_at_spec(tmp_path / "cloud")
    add_packages(worktree, tmp_path)
    package = json.loads((worktree / "package.json").read_text())
    package["devDependencies"]["missing-from-the-lock"] = "file:stand-ins/vitest"   # out of step with the lock
    (worktree / "package.json").write_text(json.dumps(package, indent=2) + "\n")
    git(worktree, "commit", "-q", "-am", "package.json out of step with its lock")

    store, head_sent, outcome, agent_log, job = send_revise_round(tmp_path, home)
    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert (outcome["result"], outcome["detail"]) == ("failed", "package set-up (npm ci exited 1)")
    assert "failed at package set-up" in report
    assert agent_log is None                                   # the agent never started
    assert git(worktree, "rev-parse", "HEAD") == head_sent      # the feature came back as it left
    assert status_of(home) == "rejected spec"
    assert "npm ci" in job.stderr                               # npm's own reason is in the job log


@pytest.mark.parametrize("stage_class, stage, installs", [
    ("heavy", "implement", True),
    ("heavy", "retry:fix", True),          # a retry can start after the test command's npm ci
    ("heavy", "revise:pr", True),
    ("light", "revise:spec", True),        # every revise round: its self-check runs the checks
    ("light", "plan", False),
    ("light", "retry:specify", False),
])
def test_t036_which_stages_get_the_packages(stage_class, stage, installs):
    assert load_entrypoint().needs_packages({"class": stage_class, "stage": stage}) is installs
