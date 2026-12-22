"""Replanning in the cloud (phase 6, package P5; spec FR-69; tasks T123).

`sdd-cloud land F-NNN` merges with SDD_DEFER_REPLAN=1 (T127), so the driver records R-F-NNN as ready
instead of launching it (driver change DR1, applied by the owner as 7c0a0c5eff4). Then each starter
pass, with automatic starts on, starts each ready replanning run before any ready feature, within
`max_running` and the free slots, unless the owner put it (or the feature it follows) on hold. The
step job runs the driver's `sdd replan F-NNN`, which takes the feature's id, not R-F-NNN's. The run
stops at its gate like any other; closing it merges into the base, which stays the owner's (A2).

DLG-001 is not asked: replanning follows the owner's own `land` of the feature (ASSUMPTION, plan
section 19.1, which starts R-* "after land" with no other condition).
"""
import dataclasses
import json
import subprocess
import sys

from driver import DRIVER, make_sdd_home, run_driver
from gitrepo import git
from test_round_trip import CONFIG, ENTRYPOINT, job_env

from sdd_cloud.actions import driver_arguments
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull
from sdd_cloud.dispatch import queue_entries
from sdd_cloud.layout import hold_key, input_folder, result_key
from sdd_cloud.lease import read_lease
from sdd_cloud.lease_commands import copy_missing_leases
from sdd_cloud.nightly import sync_base
from sdd_cloud.starter import start_pass

MANIFEST = """\
defaults:
  gate_policy: {medium: [spec, plan, tasks, convergence, pr]}
waves:
  - {id: W1, name: First wave}
features:
  - {id: F-901, title: First probe, wave: W1, description: A synthetic probe feature.}
  - {id: F-902, title: Second probe, wave: W1, description: A synthetic probe feature.}
"""
DELEGATION = "governance/decisions/agent-delegation.yaml"
MERGED, READY = "F-901", "F-902"
REPLAN = f"R-{MERGED}"


def settings(max_running=3):
    return dataclasses.replace(CONFIG, auto_start={"enabled": True, "waves": ["W1"], "max_running": max_running})


def laptop_after_a_land(tmp_path):
    """F-901 merged with replanning deferred, as `land` leaves it; F-902 ready and named by DLG-001.
    The base and the driver state are synced to a folder bucket."""
    home = make_sdd_home(tmp_path / "laptop")
    (home / "features.yml").write_text(MANIFEST)
    record = home / DELEGATION
    record.parent.mkdir(parents=True)
    record.write_text(f'id: DLG-001\ndelegate_github: claude-coordinator\nexpires: "2099-12-31"\n'
                      f'features_named: ["{MERGED}", "{READY}"]\nwaves_named: []\n')
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "one wave and DLG-001")
    assert run_driver(home, "start", MERGED).returncode == 0
    worktree = home / ".sdd" / "worktrees" / MERGED
    git(worktree, "add", "-A")
    git(worktree, "commit", "-q", "-m", f"feat({MERGED}): first probe")
    run_state = worktree / ".specify" / "workflows" / "runs" / "stub-run" / "state.json"
    run_state.write_text(json.dumps({"status": "completed", "current_step_id": "finish"}) + "\n")
    merged = run_driver(home, "merge", MERGED, SDD_DEFER_REPLAN="1")
    assert merged.returncode == 0, merged.stdout + merged.stderr
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    return home, store


def one_pass(tmp_path, store, config, name="starter"):
    return start_pass(store, tmp_path / name, "sdd-coordinate-start1", config=config, driver=DRIVER)


def queued(store):
    return [entry["feature"] for _, _, entry in queue_entries(store)]


def status_of(home, feature_id):
    rows = json.loads(run_driver(home, "status", "--json").stdout)
    return next((row["status"], row["detail"]) for row in rows if row["id"] == feature_id)


def test_dr1_sdd_replan_takes_the_features_id():
    assert driver_arguments("replan", REPLAN) == ["replan", MERGED]


def test_fr69_the_starter_starts_the_waiting_replanning_first(tmp_path):
    home, store = laptop_after_a_land(tmp_path)
    assert status_of(home, REPLAN) == ("ready", "")

    report = one_pass(tmp_path, store, settings())

    lease = read_lease(store, REPLAN).data
    inputs = json.loads(store.read(f"{input_folder(REPLAN, lease['run_id'])}/manifest.json")[0])
    assert (inputs["action"], inputs["stage"], lease["class"]) == ("replan", "replan", "light")
    assert report.started[0] == f"{REPLAN}: started as run {lease['run_id']} (replan)"   # first
    assert sorted(queued(store)) == [READY, REPLAN]


def test_sc14_replanning_counts_against_max_running(tmp_path):
    _, store = laptop_after_a_land(tmp_path)

    report = one_pass(tmp_path, store, settings(max_running=1))

    assert queued(store) == [REPLAN]
    assert any(line.startswith(f"{READY}: not started:") and "max_running" in line for line in report.not_started)


def test_fr52_replanning_on_hold_is_not_started(tmp_path):
    _, store = laptop_after_a_land(tmp_path)
    store.put_bytes(hold_key(MERGED), json.dumps({"by": "owner", "at": "2026-12-18T04:00:00+00:00"}).encode())

    report = one_pass(tmp_path, store, settings())

    assert REPLAN not in queued(store)
    assert f"{REPLAN}: not started: {MERGED} is on hold (allow it with: sdd-cloud release {MERGED})." in report.not_started


def test_fr69_the_job_runs_sdd_replan_and_the_run_stops_at_the_replan_gate(tmp_path):
    home, store = laptop_after_a_land(tmp_path)
    one_pass(tmp_path, store, settings())
    run_id = read_lease(store, REPLAN).data["run_id"]
    (tmp_path / "step").mkdir()
    env = job_env(tmp_path / "step", tmp_path / "bucket", run_id, SDD_FEATURE=REPLAN)

    job = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)

    assert job.returncode == 0, job.stdout + job.stderr
    result = json.loads(store.read(result_key(REPLAN, run_id))[0])
    outcome = json.loads(store.read(f"{result['outputs']}/manifest.json")[0])
    assert (outcome["action"], outcome["result_text"]) == ("replan", "awaiting replan")
    copy_missing_leases(home, store)
    pull(home, REPLAN, CONFIG, store, DRIVER)
    assert status_of(home, REPLAN) == ("awaiting", "replan")
    assert git(home / ".sdd" / "worktrees" / REPLAN, "rev-parse", "--abbrev-ref", "HEAD") == f"sdd/{REPLAN}"
