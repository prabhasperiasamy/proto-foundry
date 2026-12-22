"""Round trip without the cloud: `run` on the laptop, the job's entrypoint, then `pull`, with the
folder backend and the stub agent (spec FR-13 to FR-19, FR-27, SC-01; plan sections 4 and 6;
tasks T017).

The proof is a twin: the same stub stage run locally must leave the same worktree tree and the
same `sdd status` as the stage that went to the "cloud" and came back.
"""
import json
import os
import subprocess
import sys

import pytest
from conftest import FIXTURES
from driver import DRIVER, FEATURE_ID, REPO_ROOT, STUB_SPECIFY_DIR, make_sdd_home, run_driver
from gitrepo import git

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, pull, run
from sdd_cloud.config import load_config
from sdd_cloud.gitops import tree_hash
from sdd_cloud.lease import read_lease

CONFIG = load_config(FIXTURES / "sdd-cloud.round-trip.yaml")
ENTRYPOINT = REPO_ROOT / "tools" / "sdd-cloud" / "job" / "entrypoint.py"
STUB_CLAUDE_DIR = FIXTURES / "stub-claude"     # the job's settings check starts Claude Code once (T067)
EXECUTION = "sdd-step-abc12"
LAPTOP_EDIT = "# Probe feature spec\n\nEdited on the laptop before the cloud run.\n"


def feature_at_approved_spec(root):
    """A home whose F-900 is approved at the spec gate, with an uncommitted edit in its worktree."""
    home = make_sdd_home(root)
    assert run_driver(home, "start", FEATURE_ID).returncode == 0
    approved = run_driver(home, "approve", FEATURE_ID, "spec")
    assert approved.returncode == 0, approved.stderr
    worktree = home / ".sdd" / "worktrees" / FEATURE_ID
    (worktree / "specs" / "001-probe-feature" / "spec.md").write_text(LAPTOP_EDIT)
    return home, worktree


def status_row(home):
    rows = json.loads(run_driver(home, "status", "--json").stdout)
    return next(row for row in rows if row["id"] == FEATURE_ID)


def run_job(tmp_path, bucket, run_id, **extra):
    """Run the job's entrypoint as Cloud Run would, against the folder bucket. `extra` adds
    environment variables (test_outcome.py sets SDD_STUB_DRIVER so the stub writes a real pack)."""
    return subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True,
                          env=job_env(tmp_path, bucket, run_id, **extra))


def job_env(tmp_path, bucket, run_id, **extra):
    """The environment Cloud Run gives the job, with the folder bucket and the stub Spec Kit."""
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SDD_", "CLOUD_RUN_"))}
    env.update(
        PATH=f"{STUB_SPECIFY_DIR}{os.pathsep}{STUB_CLAUDE_DIR}{os.pathsep}{env['PATH']}",
        HOME=str(tmp_path / "job-user"),          # the job's own user settings, never the real ones
        SDD_RUN_ID=run_id, SDD_FEATURE=FEATURE_ID, SDD_JOB_KIND="step",
        CLOUD_RUN_EXECUTION=EXECUTION, CLOUD_RUN_TASK_ATTEMPT="0",
        SDD_CLOUD_FOLDER=str(bucket), SDD_CLOUD_WORK=str(tmp_path / "job-work"),
        SDD_PACKAGE_DIR=str(REPO_ROOT),           # the test repository has no driver of its own
    )
    env.update(extra)
    (tmp_path / "job-user").mkdir()
    return env


def test_fr15_run_refuses_a_dirty_main_checkout_under_driver_inputs(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path)
    (home / "features.yml").write_text((home / "features.yml").read_text() + "# an unsaved change\n")

    with pytest.raises(CliRefusal, match="features.yml"):
        run(home, FEATURE_ID, CONFIG, FolderObjectStore(tmp_path / "bucket"), DRIVER)


def test_sc01_a_stage_run_in_the_cloud_comes_back_as_if_run_locally(tmp_path):
    home, worktree = feature_at_approved_spec(tmp_path / "cloud")
    twin, twin_worktree = feature_at_approved_spec(tmp_path / "twin")
    bucket = tmp_path / "bucket"
    store = FolderObjectStore(bucket)

    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert git(worktree, "status", "--porcelain") == ""
    assert f"local changes before cloud run {run_id}" in git(worktree, "log", "-1", "--format=%s")
    assert store.list(f"features/{FEATURE_ID}/runs/{run_id}/input/manifest.json")
    assert read_lease(store, FEATURE_ID).data["state"] == "queued"
    assert (home / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json").exists()

    job = run_job(tmp_path, bucket, run_id)

    assert job.returncode == 0, job.stdout + job.stderr
    # Spec FR-05 (T067): the job trusts the repository it restored, and nothing else, so the
    # repository's own Claude Code settings apply as on the laptop.
    trusted = json.loads((tmp_path / "job-user" / ".claude.json").read_text())["projects"]
    assert trusted == {str(tmp_path / "job-work" / "repo"): {"hasTrustDialogAccepted": True}}
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    assert store.list(f"features/{FEATURE_ID}/runs/{run_id}/result.json")

    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert read_lease(store, FEATURE_ID) is None
    assert not (home / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json").exists()
    assert f"cloud execution {EXECUTION}" in (home / ".sdd" / "logs" / f"{FEATURE_ID}.log").read_text()
    assert (home / ".sdd" / "audit.d" / f"{EXECUTION}.jsonl").read_text().strip()
    assert "awaiting plan" in report

    assert run_driver(twin, "advance", FEATURE_ID).returncode == 0
    assert tree_hash(worktree, CONFIG.snapshot_exclude) == tree_hash(twin_worktree, CONFIG.snapshot_exclude)
    assert status_row(home) == status_row(twin)

    assert "already pulled" in pull(home, FEATURE_ID, CONFIG, store, DRIVER)
