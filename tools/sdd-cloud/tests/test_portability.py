"""Portability (spec FR-53, SC-09; tasks T053): the round trip on a small synthetic sample repository
that has its own sdd-cloud.yaml, with no change to sdd-cloud's code.

The sample (fixtures/sample-repo/) differs from this repository in every value its sdd-cloud.yaml
holds: the base branch is `trunk`, the driver is at `ops/sdd/sdd.py`, the manifest at
`plan/features.yaml`, and the region is australia-southeast2. The driver is this repository's,
copied in when the test makes the sample: sdd-cloud drives any repository through the driver's
commands, wherever the driver is.

The proof is the twin of test_round_trip.py: a stage sent to the "cloud" and pulled back leaves the
same worktree and the same `sdd status` as the same stage run locally.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import FIXTURES
from driver import FEATURE_ID, REPO_ROOT, STUB_SPECIFY_DIR
from gitrepo import TEST_IDENTITY, git
from test_round_trip import EXECUTION, LAPTOP_EDIT, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, pull, run
from sdd_cloud.config import load_config
from sdd_cloud.gitops import tree_hash
from sdd_cloud.lease import read_lease

SAMPLE = FIXTURES / "sample-repo"
SAMPLE_CONFIG = load_config(SAMPLE / "sdd-cloud.yaml")
DRIVER_FILES = ("sdd.py", "sdd_governed.py", "agent_stage.py", "sdd_seed_record.py")   # the driver and what it imports
# What the sample's git ignores. __pycache__/ as a real repository ignores it (this one does): the
# driver's bytecode is never one of its inputs (T136 finding).
IGNORED = ".sdd/\n.specify/feature.json\n.specify/workflows/runs/\n.sdd-verify/\nout/\n__pycache__/\n"


def make_sample(root: Path) -> Path:
    """The sample as a git repository on its base branch, with the driver where its settings say."""
    home = root / "sample"
    shutil.copytree(SAMPLE, home)
    driver_folder = home / Path(SAMPLE_CONFIG.driver).parent
    driver_folder.mkdir(parents=True)
    for name in DRIVER_FILES:
        shutil.copy(REPO_ROOT / "tools" / name, driver_folder / name)
    (home / ".gitignore").write_text(IGNORED)
    git(home, "init", "-q", "-b", SAMPLE_CONFIG.base_branch)
    git(home, "config", "user.name", TEST_IDENTITY[0])
    git(home, "config", "user.email", TEST_IDENTITY[1])
    git(home, "config", "extensions.worktreeConfig", "true")
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "sample repository")
    (home / ".sdd" / "state").mkdir(parents=True)
    (home / ".sdd" / "state" / "C-0.json").write_text(json.dumps({"id": "C-0", "closed": True, "merged": True}))
    return home


def sample_driver(home: Path, *args: str) -> subprocess.CompletedProcess:
    """`sdd <args>` with the sample's own driver and manifest, and the stub Spec Kit."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("SDD_")}
    env.update(SDD_HOME=str(home), SDD_MANIFEST=str(home / SAMPLE_CONFIG.manifest),
               PATH=f"{STUB_SPECIFY_DIR}{os.pathsep}{env['PATH']}")
    # As in a person's terminal, the driver writes bytecode beside the modules it imports, so the test
    # gives the same answer whatever the runner's environment says (T136 finding).
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    return subprocess.run([sys.executable, str(home / SAMPLE_CONFIG.driver), *args], cwd=home,
                          capture_output=True, text=True, env=env)


def sample_at_approved_spec(root: Path) -> tuple[Path, Path]:
    """A sample whose F-900 is approved at the spec gate, with an uncommitted edit in its worktree."""
    home = make_sample(root)
    started = sample_driver(home, "start", FEATURE_ID)
    assert started.returncode == 0, started.stderr
    approved = sample_driver(home, "approve", FEATURE_ID, "spec")
    assert approved.returncode == 0, approved.stderr
    worktree = home / ".sdd" / "worktrees" / FEATURE_ID
    (worktree / "specs" / "001-probe-feature" / "spec.md").write_text(LAPTOP_EDIT)
    return home, worktree


def status_row(home: Path) -> dict:
    rows = json.loads(sample_driver(home, "status", "--json").stdout)
    return next(row for row in rows if row["id"] == FEATURE_ID)


def test_sc09_the_sample_differs_from_this_repository_in_every_repository_value():
    ours = load_config(REPO_ROOT / "sdd-cloud.yaml")

    for key in ("base_branch", "driver", "manifest", "region", "driver_inputs", "snapshot_exclude"):
        assert getattr(SAMPLE_CONFIG, key) != getattr(ours, key), key


def test_sc09_a_stage_sent_from_the_sample_comes_back_as_if_run_locally(tmp_path):
    home, worktree = sample_at_approved_spec(tmp_path / "cloud")
    twin, twin_worktree = sample_at_approved_spec(tmp_path / "twin")
    bucket = tmp_path / "bucket"
    store = FolderObjectStore(bucket)
    no_pinned_driver = tmp_path / "image-without-a-driver"   # so the job can only use the sample's own
    no_pinned_driver.mkdir()

    run_id = run(home, FEATURE_ID, SAMPLE_CONFIG, store, home / SAMPLE_CONFIG.driver)

    inputs = json.loads(store.read(f"features/{FEATURE_ID}/runs/{run_id}/input/manifest.json")[0])
    assert inputs["base_branch"] == "trunk"
    assert inputs["settings"]["driver"] == "ops/sdd/sdd.py"
    assert inputs["settings"]["manifest"] == "plan/features.yaml"

    job = run_job(tmp_path, bucket, run_id, SDD_PACKAGE_DIR=str(no_pinned_driver))

    assert job.returncode == 0, job.stdout + job.stderr
    result = json.loads(store.read(f"features/{FEATURE_ID}/runs/{run_id}/result.json")[0])
    outcome = json.loads(store.read(f"{result['outputs']}/manifest.json")[0])
    assert outcome["driver"].endswith("/repo/ops/sdd/sdd.py"), outcome["driver"]   # spec FR-02: which driver ran

    report = pull(home, FEATURE_ID, SAMPLE_CONFIG, store, home / SAMPLE_CONFIG.driver)

    assert read_lease(store, FEATURE_ID) is None
    assert f"cloud execution {EXECUTION}" in (home / ".sdd" / "logs" / f"{FEATURE_ID}.log").read_text()
    assert "awaiting plan" in report
    assert sample_driver(twin, "advance", FEATURE_ID).returncode == 0
    assert tree_hash(worktree, SAMPLE_CONFIG.snapshot_exclude) == tree_hash(twin_worktree, SAMPLE_CONFIG.snapshot_exclude)
    assert status_row(home) == status_row(twin)


def test_fr15_run_refuses_an_unsaved_change_to_the_samples_own_manifest(tmp_path):
    home, _ = sample_at_approved_spec(tmp_path)
    manifest = home / SAMPLE_CONFIG.manifest
    manifest.write_text(manifest.read_text() + "# an unsaved change\n")

    with pytest.raises(CliRefusal, match="plan/features.yaml"):
        run(home, FEATURE_ID, SAMPLE_CONFIG, FolderObjectStore(tmp_path / "bucket"), home / SAMPLE_CONFIG.driver)
