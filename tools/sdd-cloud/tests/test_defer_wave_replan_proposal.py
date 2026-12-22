"""Driver change DR2 (phase 6, spec FR-69; tasks T141). The owner gave it their OK on 19 Dec 2026
("Yes, change it"), to the question whether to change the driver so that landing a wave's last
replanning does not start R-W<n> on the laptop.

Today, when the last feature of a wave closes, `reconcile()` launches the wave's replanning (R-W<n>)
at once, on the laptop. `sdd-cloud land R-F-NNN` closes that feature, so the laptop ran an agent.
DR1 deferred R-F-NNN; DR2 defers R-W<n> the same way:
- with SDD_DEFER_REPLAN=1, the wave's closing records R-W<n> as ready instead of launching it, and
  says how to start it;
- `sdd replan W<n>` starts it, on the laptop or in a cloud job, which holds the lease; the starter
  sends it to the cloud like R-F-NNN;
- without the variable, the driver behaves as today.

The driver is the owner's to change and this session cannot write it, so the change is a patch
(docs/proposals/defer-wave-replan.patch). These tests apply it to a copy of the driver and run that
copy, on the probe repository and through the phase 6 flow, with the stand-in Spec Kit.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import MODULE_DIR
from driver import FEATURE_ID, REPO_ROOT, run_driver
from gitrepo import BASE_BRANCH, git
from test_defer_replan_proposal import DEFER, audit_events, done_feature, state, status
from test_phase6_end_to_end import REPLAN, Flow, to_the_first_replanning

from sdd_cloud.cli import decide, pull
from sdd_cloud.lease_commands import copy_missing_leases

PATCH = MODULE_DIR / "docs" / "proposals" / "defer-wave-replan.patch"
WAVE = "W1"
WAVE_REPLAN = f"R-{WAVE}"


def patch_applies(*options: str) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=REPO_ROOT,
                          capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    """A copy of the driver's folder with the patch applied (or as it is, once the owner has applied it)."""
    folder = tmp_path_factory.mktemp("driver")
    shutil.copytree(REPO_ROOT / "tools", folder / "tools", ignore=shutil.ignore_patterns("sdd-cloud", "__pycache__"))
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True)
    return folder / "tools" / "sdd.py"


def complete(home, run):
    """The run's workflow reached its end, as its `finish` step leaves it."""
    recorded = state(home, run)
    run_state = Path(recorded["worktree"]) / ".specify" / "workflows" / "runs" / recorded["run_id"] / "state.json"
    run_state.write_text(json.dumps({"status": "completed", "current_step_id": "finish"}) + "\n")


def last_replanning_finished(tmp_path, driver):
    """The probe repository's one feature, F-900 (wave W1), merged and its replanning finished, so
    closing R-F-900 closes the wave's last feature."""
    home = done_feature(tmp_path, driver)
    assert run_driver(home, "merge", FEATURE_ID, driver=driver, **DEFER).returncode == 0
    assert run_driver(home, "replan", FEATURE_ID, driver=driver).returncode == 0
    complete(home, f"R-{FEATURE_ID}")
    return home


def test_dr2_the_patch_applies_to_the_driver_on_this_branch():
    assert patch_applies() or patch_applies("--reverse"), "the patch neither applies nor is already applied"


def test_dr2_without_the_variable_closing_the_last_feature_starts_the_wave_replanning_as_today(tmp_path, driver):
    home = last_replanning_finished(tmp_path, driver)

    closed = run_driver(home, "advance", f"R-{FEATURE_ID}", driver=driver)

    assert closed.returncode == 0, closed.stdout + closed.stderr
    assert state(home, WAVE_REPLAN)["run_id"]
    assert status(home, driver, WAVE_REPLAN) == ("awaiting", "replan")


def test_dr2_with_the_variable_closing_the_last_feature_records_the_wave_replanning_as_ready(tmp_path, driver):
    home = last_replanning_finished(tmp_path, driver)

    closed = run_driver(home, "advance", f"R-{FEATURE_ID}", driver=driver, **DEFER)

    assert closed.returncode == 0, closed.stdout + closed.stderr
    assert f"sdd replan {WAVE}" in closed.stdout
    assert status(home, driver, FEATURE_ID) == ("closed", "")
    assert "run_id" not in state(home, WAVE_REPLAN)
    assert not (home / ".sdd" / "worktrees" / WAVE_REPLAN).exists()
    assert status(home, driver, WAVE_REPLAN) == ("ready", "")
    assert not (state(home, WAVE) or {}).get("closed")   # the wave closes when its replanning does
    assert "wave_replan_deferred" in audit_events(home)


def test_dr2_a_later_command_without_the_variable_does_not_start_it_on_the_laptop(tmp_path, driver):
    home = last_replanning_finished(tmp_path, driver)
    run_driver(home, "advance", f"R-{FEATURE_ID}", driver=driver, **DEFER)

    run_driver(home, "advance", driver=driver)

    assert "run_id" not in state(home, WAVE_REPLAN)
    assert "wave_replan_started" not in audit_events(home)


def test_dr2_sdd_replan_starts_the_deferred_wave_replanning(tmp_path, driver):
    home = last_replanning_finished(tmp_path, driver)
    run_driver(home, "advance", f"R-{FEATURE_ID}", driver=driver, **DEFER)

    started = run_driver(home, "replan", WAVE, driver=driver)

    assert started.returncode == 0, started.stdout + started.stderr
    assert status(home, driver, WAVE_REPLAN) == ("awaiting", "replan")
    worktree = home / ".sdd" / "worktrees" / WAVE_REPLAN
    assert git(worktree, "rev-parse", "--abbrev-ref", "HEAD") == f"sdd/{WAVE_REPLAN}"
    assert "wave_replan_started" in audit_events(home)


def test_dr2_sdd_replan_runs_in_a_cloud_job_which_holds_the_lease(tmp_path, driver):
    home = last_replanning_finished(tmp_path, driver)
    run_driver(home, "advance", f"R-{FEATURE_ID}", driver=driver, **DEFER)
    lease_copy = home / ".sdd" / "cloud" / "leases" / f"{WAVE_REPLAN}.json"
    lease_copy.parent.mkdir(parents=True, exist_ok=True)
    lease_copy.write_text(json.dumps({"feature": WAVE_REPLAN, "state": "running", "run_id": "R-W1-run-1"}))

    on_the_laptop = run_driver(home, "replan", WAVE, driver=driver)
    in_the_job = run_driver(home, "replan", WAVE, driver=driver, SDD_CLOUD_JOB="1")

    assert on_the_laptop.returncode != 0 and "held by the cloud" in on_the_laptop.stderr
    assert in_the_job.returncode == 0, in_the_job.stdout + in_the_job.stderr
    assert status(home, driver, WAVE_REPLAN, SDD_CLOUD_JOB="1") == ("awaiting", "replan")


def test_dr2_sdd_replan_refuses_a_wave_whose_features_are_not_all_closed(tmp_path, driver):
    home = done_feature(tmp_path, driver)

    refused = run_driver(home, "replan", WAVE, driver=driver)

    assert refused.returncode != 0 and "not closed" in refused.stderr
    assert state(home, WAVE_REPLAN) is None


def test_dr2_closing_the_wave_replanning_closes_the_wave(tmp_path, driver):
    home = last_replanning_finished(tmp_path, driver)
    run_driver(home, "advance", f"R-{FEATURE_ID}", driver=driver, **DEFER)
    run_driver(home, "replan", WAVE, driver=driver)
    complete(home, WAVE_REPLAN)

    closed = run_driver(home, "advance", WAVE_REPLAN, driver=driver, **DEFER)

    assert closed.returncode == 0, closed.stdout + closed.stderr
    assert status(home, driver, WAVE_REPLAN) == ("closed", "")
    assert state(home, WAVE)["closed"] is True


def test_dr2_phase6_landing_the_last_replanning_sends_the_wave_replanning_to_the_cloud(tmp_path, driver):
    """The phase 6 flow (test_phase6_end_to_end.py) on the patched driver, on from R-F-900 finished:
    the owner lands it, the starter sends R-W1 to the cloud, it stops at its gate, which is the
    owner's (the wave workflow's gate is manual), and the owner approves and lands it. The laptop
    never starts a stage."""
    flow = Flow(tmp_path, driver=driver)
    home, store = flow.home, flow.store
    to_the_first_replanning(flow)

    pull(home, REPLAN, flow.config, store, driver)
    flow.land(REPLAN)   # closes W1's last feature
    rows = {row["id"]: row for row in json.loads(run_driver(home, "status", "--json", driver=driver).stdout)}
    assert rows[WAVE_REPLAN]["status"] == "ready" and not (home / ".sdd" / "worktrees" / WAVE_REPLAN).exists()

    assert [line.split(":")[0] for line in flow.starter().started] == [WAVE_REPLAN]
    assert flow.step(WAVE_REPLAN) == "awaiting replan"
    copy_missing_leases(home, store)
    decide(home, WAVE_REPLAN, "approve", "replan", flow.config, store, driver, environ={})
    assert flow.step(WAVE_REPLAN) == "done"
    pull(home, WAVE_REPLAN, flow.config, store, driver)
    flow.land(WAVE_REPLAN)

    assert state(home, WAVE)["closed"] is True
    laptop_trail = audit_events(home)
    assert "wave_replan_deferred" in laptop_trail and "wave_replan_started" not in laptop_trail
    assert "start" not in laptop_trail   # no stage started on the laptop
    assert git(flow.remote, "rev-parse", BASE_BRANCH) == git(home, "rev-parse", BASE_BRANCH)
