"""Driver change DR1 (phase 6, spec FR-69, Q20; plan section 19.3; tasks T122). The owner gave it
their OK on 18 Dec 2026 ("DR1 -OK").

Today `sdd merge F-NNN` launches replanning (R-F-NNN) at once, on the laptop. So replanning can run in
the cloud, the change is:
- with SDD_DEFER_REPLAN=1, `sdd merge` (and `sdd mark-merged`) records R-F-NNN as ready instead of
  launching it, and says how to start it;
- a new `sdd replan F-NNN` starts it, as `sdd merge` would have: on the laptop, or in a cloud job,
  which holds the lease (T123);
- without the variable, the driver behaves as today.

The driver is the owner's to change and this session cannot write it, so the change is a patch
(docs/proposals/defer-replan.patch). These tests apply it to a copy of the driver and run that copy
on the probe repository with the stand-in Spec Kit.
"""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from conftest import MODULE_DIR
from driver import FEATURE_ID, REPO_ROOT, make_sdd_home, run_driver
from gitrepo import git

PATCH = MODULE_DIR / "docs" / "proposals" / "defer-replan.patch"
# DR2 (tasks T141) changes lines DR1 added.
DR2_PATCH = MODULE_DIR / "docs" / "proposals" / "defer-wave-replan.patch"
REPLAN = f"R-{FEATURE_ID}"
DEFER = {"SDD_DEFER_REPLAN": "1"}


def patch_applies(*options: str, patch: Path = PATCH, folder: Path = REPO_ROOT) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(patch)], cwd=folder,
                          capture_output=True).returncode == 0


def dr1_found_in(folder: Path) -> bool:
    """True when DR1's patch applies to the driver in `folder`, or is already in it. A later
    proposal (DR2) changes lines DR1 added, so when DR2 is in the driver, it is taken off a copy
    first and DR1 is looked for underneath (tasks T142)."""
    if patch_applies(folder=folder) or patch_applies("--reverse", folder=folder):
        return True
    if not patch_applies("--reverse", patch=DR2_PATCH, folder=folder):
        return False
    with tempfile.TemporaryDirectory() as scratch:
        (Path(scratch) / "tools").mkdir()
        shutil.copyfile(folder / "tools" / "sdd.py", Path(scratch) / "tools" / "sdd.py")
        subprocess.run(["git", "apply", "--reverse", str(DR2_PATCH)], cwd=scratch, check=True)
        return patch_applies("--reverse", folder=Path(scratch))


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    """A copy of the driver's folder with the patch applied (or as it is, once the owner has applied it)."""
    folder = tmp_path_factory.mktemp("driver")
    shutil.copytree(REPO_ROOT / "tools", folder / "tools", ignore=shutil.ignore_patterns("sdd-cloud", "__pycache__"))
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True)
    return folder / "tools" / "sdd.py"


def done_feature(tmp_path, driver):
    """The probe repository with F-900 done: its branch has a commit and its run completed."""
    home = make_sdd_home(tmp_path)
    assert run_driver(home, "start", FEATURE_ID, driver=driver).returncode == 0
    worktree = home / ".sdd" / "worktrees" / FEATURE_ID
    git(worktree, "add", "-A")
    git(worktree, "commit", "-q", "-m", "feat(F-900): probe feature")
    run_state = worktree / ".specify" / "workflows" / "runs" / "stub-run" / "state.json"
    run_state.write_text(json.dumps({"status": "completed", "current_step_id": "finish"}) + "\n")
    assert status(home, driver, FEATURE_ID) == ("done", "ready to merge")
    return home


def status(home, driver, feature_id, **extra):
    rows = json.loads(run_driver(home, "status", "--json", driver=driver, **extra).stdout)
    return next(((row["status"], row["detail"]) for row in rows if row["id"] == feature_id), None)


def state(home, feature_id):
    path = home / ".sdd" / "state" / f"{feature_id}.json"
    return json.loads(path.read_text()) if path.exists() else None


def audit_events(home):
    return [json.loads(line)["event"] for line in (home / ".sdd" / "audit.jsonl").read_text().splitlines()]


def test_dr1_the_patch_applies_to_the_driver_on_this_branch():
    assert dr1_found_in(REPO_ROOT), "the patch neither applies nor is already applied"


def test_t142_dr1_is_found_once_dr2_is_applied_on_top(tmp_path):
    # DR2 changes `sdd replan`, which DR1 added, so with DR2 in the driver DR1's patch matches it
    # neither way. The owner's suite failed here on 19 Dec 2026 after applying DR2.
    (tmp_path / "tools").mkdir()
    shutil.copyfile(REPO_ROOT / "tools" / "sdd.py", tmp_path / "tools" / "sdd.py")
    if patch_applies(patch=DR2_PATCH, folder=tmp_path):
        subprocess.run(["git", "apply", str(DR2_PATCH)], cwd=tmp_path, check=True)

    assert dr1_found_in(tmp_path)


def test_dr1_without_the_variable_merge_starts_replanning_as_today(tmp_path, driver):
    home = done_feature(tmp_path, driver)

    merged = run_driver(home, "merge", FEATURE_ID, driver=driver)

    assert merged.returncode == 0, merged.stdout + merged.stderr
    assert state(home, REPLAN)["run_id"]
    assert status(home, driver, REPLAN) == ("awaiting", "replan")
    assert status(home, driver, FEATURE_ID) == ("replanning", "awaiting replan")


def test_dr1_with_the_variable_merge_records_replanning_as_ready_and_launches_nothing(tmp_path, driver):
    home = done_feature(tmp_path, driver)

    merged = run_driver(home, "merge", FEATURE_ID, driver=driver, **DEFER)

    assert merged.returncode == 0, merged.stdout + merged.stderr
    assert f"sdd replan {FEATURE_ID}" in merged.stdout
    assert state(home, FEATURE_ID)["merged"] is True
    assert "run_id" not in state(home, REPLAN)
    assert not (home / ".sdd" / "worktrees" / REPLAN).exists()
    assert status(home, driver, REPLAN) == ("ready", "")
    assert status(home, driver, FEATURE_ID) == ("replanning", "ready")
    assert "replan_deferred" in audit_events(home)


def test_dr1_sdd_replan_starts_the_deferred_run(tmp_path, driver):
    home = done_feature(tmp_path, driver)
    run_driver(home, "merge", FEATURE_ID, driver=driver, **DEFER)

    started = run_driver(home, "replan", FEATURE_ID, driver=driver)

    assert started.returncode == 0, started.stdout + started.stderr
    assert status(home, driver, REPLAN) == ("awaiting", "replan")
    assert git(home / ".sdd" / "worktrees" / REPLAN, "rev-parse", "--abbrev-ref", "HEAD") == f"sdd/{REPLAN}"
    assert "replan_started" in audit_events(home)


def test_dr1_sdd_replan_runs_in_a_cloud_job_which_holds_the_lease(tmp_path, driver):
    home = done_feature(tmp_path, driver)
    run_driver(home, "merge", FEATURE_ID, driver=driver, **DEFER)
    lease_copy = home / ".sdd" / "cloud" / "leases" / f"{REPLAN}.json"
    lease_copy.parent.mkdir(parents=True)
    lease_copy.write_text(json.dumps({"feature": REPLAN, "state": "running", "run_id": "R-run-1"}))

    on_the_laptop = run_driver(home, "replan", FEATURE_ID, driver=driver)
    in_the_job = run_driver(home, "replan", FEATURE_ID, driver=driver, SDD_CLOUD_JOB="1")

    assert on_the_laptop.returncode != 0 and "held by the cloud" in on_the_laptop.stderr
    assert in_the_job.returncode == 0, in_the_job.stdout + in_the_job.stderr
    assert status(home, driver, REPLAN, SDD_CLOUD_JOB="1") == ("awaiting", "replan")


def test_dr1_sdd_replan_refuses_a_feature_that_is_not_merged(tmp_path, driver):
    home = done_feature(tmp_path, driver)

    refused = run_driver(home, "replan", FEATURE_ID, driver=driver)

    assert refused.returncode != 0 and "not merged" in refused.stderr
    assert state(home, REPLAN) is None


def test_dr1_sdd_replan_refuses_a_run_that_has_already_started(tmp_path, driver):
    home = done_feature(tmp_path, driver)
    run_driver(home, "merge", FEATURE_ID, driver=driver)   # today's merge: replanning started at once

    refused = run_driver(home, "replan", FEATURE_ID, driver=driver)

    assert refused.returncode != 0 and "already started" in refused.stderr
