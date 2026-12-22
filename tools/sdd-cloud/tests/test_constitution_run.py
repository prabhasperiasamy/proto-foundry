"""The constitution run in the cloud (phase 6, package P5; spec FR-68, SC-12; tasks T121).

The starter queues C-0 with the `constitution` action once G0 is approved (T118). The step job runs
the driver's own `sdd constitution`, which takes no id: the driver has one constitution run. The
run stops at the constitution gate, which only a person decides (delegated mode never approves it,
test_delegated.py). After the owner's `decide`, `run` queues `advance`, which ends
the workflow. The job does not close C-0 or merge it into the base: the driver does that only
outside a job (adapter A2), at the owner's `pull` and `land`. No driver change was needed.
"""
import dataclasses
import io
import json
import subprocess
import sys
import tarfile

from driver import DRIVER, make_sdd_home, run_driver
from gitrepo import git
from test_round_trip import CONFIG, ENTRYPOINT, job_env

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import decide, pull
from sdd_cloud.layout import input_folder, result_key
from sdd_cloud.lease import read_lease
from sdd_cloud.lease_commands import copy_missing_leases
from sdd_cloud.manifest import download_with_manifest
from sdd_cloud.nightly import sync_base
from sdd_cloud.starter import start_pass

C0 = "C-0"
# The constitution needs the project's mission (tools/sdd.py, cmd_constitution). Synthetic text only.
MANIFEST = """\
project:
  mission: A synthetic mission for the sdd-cloud constitution test.
  tech_stack: Python and git.
  standards: Simple code that a person can read.
defaults:
  gate_policy: {medium: [spec, plan, tasks, convergence, pr]}
features:
  - id: F-900
    title: Probe feature
    description: A synthetic probe feature for the sdd-cloud tests.
"""
SETTINGS = dataclasses.replace(CONFIG, auto_start={"enabled": True, "waves": ["W1"], "max_running": 1})


def laptop_before_the_constitution(tmp_path):
    """A repository whose constitution has never run, synced to a folder bucket."""
    home = make_sdd_home(tmp_path / "laptop")
    (home / "features.yml").write_text(MANIFEST)
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "the project's mission")
    (home / ".sdd" / "state" / f"{C0}.json").unlink()
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    return home, store


def in_job(tmp_path, name, run_id):
    """The step job for C-0's run, as Cloud Run would run it, in its own folder. The stand-in Spec Kit
    writes the gate's review pack through the driver, as the real workflow does."""
    (tmp_path / name).mkdir()
    env = job_env(tmp_path / name, tmp_path / "bucket", run_id, SDD_FEATURE=C0, SDD_STUB_DRIVER=str(DRIVER))
    return subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)


def outcome_of(store, run_id):
    result = json.loads(store.read(result_key(C0, run_id))[0])
    return result, json.loads(store.read(f"{result['outputs']}/manifest.json")[0])


def constitution_at_its_gate(tmp_path):
    home, store = laptop_before_the_constitution(tmp_path)
    report = start_pass(store, tmp_path / "starter", "sdd-coordinate-start1", config=SETTINGS, driver=DRIVER)
    run_id = read_lease(store, C0).data["run_id"]
    assert report.started == [f"{C0}: started as run {run_id} (constitution)"]
    stepped = in_job(tmp_path, "step-1", run_id)
    assert stepped.returncode == 0, stepped.stdout + stepped.stderr
    return home, store, run_id


def status_of(home, feature_id):
    rows = json.loads(run_driver(home, "status", "--json").stdout)
    return next((row["status"], row["detail"]) for row in rows if row["id"] == feature_id)


def test_fr68_the_job_runs_sdd_constitution_and_the_run_stops_at_the_constitution_gate(tmp_path):
    home, store, run_id = constitution_at_its_gate(tmp_path)

    result, outcome = outcome_of(store, run_id)
    assert (outcome["action"], outcome["result_text"]) == ("constitution", "awaiting constitution")
    assert read_lease(store, C0).data["state"] == "held"

    pull(home, C0, CONFIG, store, DRIVER)
    assert status_of(home, C0) == ("awaiting", "constitution")
    worktree = home / ".sdd" / "worktrees" / C0
    assert (worktree / ".specify" / "memory" / "constitution.md").is_file()
    assert git(worktree, "rev-parse", "--abbrev-ref", "HEAD") == f"sdd/{C0}"


def test_fr68_after_the_owners_decision_advance_ends_the_run_and_the_job_does_not_close_it(tmp_path):
    home, store, run_id = constitution_at_its_gate(tmp_path)
    copy_missing_leases(home, store)   # what every sdd-cloud command does first (T116), so decide pulls C-0

    said = decide(home, C0, "approve", "constitution", CONFIG, store, DRIVER, environ={})

    assert f"{C0}: approved at the constitution gate" in said
    lease = read_lease(store, C0).data
    inputs = json.loads(store.read(f"{input_folder(C0, lease['run_id'])}/manifest.json")[0])
    assert (lease["state"], inputs["action"], inputs["stage"]) == ("queued", "advance", "finish")

    stepped = in_job(tmp_path, "step-2", lease["run_id"])

    assert stepped.returncode == 0, stepped.stdout + stepped.stderr
    result, outcome = outcome_of(store, lease["run_id"])
    assert outcome["result"] == "done"
    download_with_manifest(store, result["outputs"], tmp_path / "outputs")
    with tarfile.open(tmp_path / "outputs" / "state.tar.gz") as archive:
        names = archive.getnames()
        state = json.load(io.TextIOWrapper(archive.extractfile(next(name for name in names
                                                                     if name.endswith(f"state/{C0}.json")))))
    assert not state.get("closed") and not state.get("merged")   # closing merges into the base: the laptop's
