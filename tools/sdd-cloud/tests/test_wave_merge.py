"""The wave merge: a feature approved at its pr gate goes into its wave's branch (phase 7, package P16;
spec FR-88; tasks T160).

The coordinator queues a `wave-merge` run after a pr approval under wave approvals. The run rebuilds
the wave's newest base from the bucket, lays the feature over it, finishes the feature as `land`
does, brings the wave into the feature's branch with the merge step (FR-61), merges the feature into
the wave branch with `sdd merge` (replanning deferred, so R-F-NNN is ready), and uploads the new wave
base. The base is never touched. If another merge moved the wave meanwhile, it starts again from
the newest wave.

Each test uses the probe repository, the real driver, the stand-in Spec Kit and the folder bucket.
"""
import dataclasses
import json

import pytest
import yaml
from driver import DRIVER, FEATURE_ID, driver_env, make_sdd_home, run_driver
from gitrepo import BASE_BRANCH, TEST_IDENTITY, git
from test_land import at_pr_gate
from test_round_trip import CONFIG, FIXTURES, run_job

from sdd_cloud.actions import wave_merge_choice
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import upload_run_inputs
from sdd_cloud.delegated import queue_next_stage
from sdd_cloud.events import read_events
from sdd_cloud.layout import hold_key, input_folder, result_key
from sdd_cloud.lease import create_lease, move_lease, read_lease
from sdd_cloud.manifest import download_with_manifest
from sdd_cloud.nightly import sync_base
from sdd_cloud.state_archive import FeatureState
from sdd_cloud.wave_merge import merge_into_wave
from sdd_cloud.waves import config_for_wave, read_wave, rebuild_wave_base, save_wave_base, wave_branch

AT = "2026-12-19T02:00:00+00:00"
RUN_ID = f"{FEATURE_ID}-20261219T020000-wm01"
MERGE_STEP = {"never_rewrite": ["governance/"], "generated": [], "approvals": "governance/approvals/", "stop_for": [],
              "numbers": [{"series": "architecture sections", "rule": "integer", "set_in": ["docs/architecture.md"],
                           "set_as": "## {n}.", "written_as": ["architecture §{n}"]}]}


def commit_file(home, name, text, message):
    (home / name).write_text(text)
    git(home, "add", name)
    git(home, "commit", "-q", "-m", message)


def wave_with_feature_at_pr(tmp_path, merge_step=False):
    """W1's branch, made from the base with a commit of its own; F-900 started from it and approved at
    its pr gate; then another commit on the wave, as another feature's merge would leave. The wave's
    base is in the bucket, and so is the repository's base. Returns (laptop repository, bucket)."""
    home = make_sdd_home(tmp_path / "laptop")
    if merge_step:
        settings = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text() + yaml.safe_dump({"merge_step": MERGE_STEP})
        commit_file(home, "sdd-cloud.yaml", settings, "sdd-cloud settings with a merge step")
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    git(home, "checkout", "-q", "-b", wave_branch("W1"))
    commit_file(home, "wave-note.md", "A synthetic note made on the wave branch.\n", "the wave's own commit")
    at_pr_gate(home)   # F-900 starts from the checked-out branch, the wave's
    commit_file(home, "another-feature.md", "Synthetic work another feature merged.\n", "Merge F-901: another feature")
    save_wave_base(home, store, "W1", "2026-12-19T01:00:00+00:00")
    return home, store


def queue_wave_merge(home, store, tmp_path):
    """The run's inputs, as the coordinator uploads them after the pr approval, downloaded as the job does."""
    wave_config = config_for_wave(CONFIG, "W1")
    upload_run_inputs(home, FeatureState(home, FEATURE_ID, CONFIG.worktree_ignored_keep), RUN_ID,
                      wave_merge_choice(wave_config), wave_config, store, "claude-coordinator",
                      f"wip({FEATURE_ID}): pr gate approved by claude-coordinator", identity=list(TEST_IDENTITY))
    return download_with_manifest(store, input_folder(FEATURE_ID, RUN_ID), tmp_path / "job" / "inputs")


def merge(home, store, tmp_path, inputs, work="job"):
    """The wave merge as the step job runs it, in a fresh work folder as each job has."""
    environ = driver_env(home, SDD_STUB_DRIVER=str(DRIVER))
    return merge_into_wave(store, inputs, tmp_path / "job" / "inputs", tmp_path / work, environ, AT,
                           driver_for=lambda repo: DRIVER)


def no_global_git_identity(tmp_path, monkeypatch):
    """Hide this machine's own git identity, which the job's image does not have; and stop git making one
    up from the user and host names, as it cannot in a container."""
    settings = tmp_path / "job-image.gitconfig"
    settings.write_text("[user]\n\tuseConfigOnly = true\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(name, raising=False)


def statuses(repo):
    rows = json.loads(run_driver(repo, "status", "--json").stdout)
    return {row["id"]: (row["status"], row["detail"]) for row in rows}


def test_t160_the_feature_is_merged_into_the_wave_branch_and_the_base_is_untouched(tmp_path):
    home, store = wave_with_feature_at_pr(tmp_path)
    base_before = json.loads(store.read("base/latest.json")[0])["commit"]
    wave_before = read_wave(store, "W1")["commit"]
    inputs = queue_wave_merge(home, store, tmp_path)

    report = merge(home, store, tmp_path, inputs)

    record = read_wave(store, "W1")
    assert record["commit"] != wave_before and record["saved_at"] == AT
    wave = rebuild_wave_base(store, tmp_path / "check", "W1")
    assert git(wave, "log", "-1", "--format=%s") == f"Merge {FEATURE_ID}: Probe feature"
    assert (wave / "wave-note.md").is_file() and (wave / "another-feature.md").is_file()
    assert git(wave, "merge-base", "--is-ancestor", wave_before, "HEAD") == ""   # the wave only moved forward
    assert json.loads(store.read("base/latest.json")[0])["commit"] == base_before   # the base is untouched
    assert git(home, "rev-parse", BASE_BRANCH) == base_before
    found = statuses(wave)
    assert found[f"R-{FEATURE_ID}"] == ("ready", "")   # DR1: its replanning waits for the cloud
    assert found[FEATURE_ID][0] in ("replanning", "closed")
    assert f"{FEATURE_ID}: merged into {wave_branch('W1')}" in report


def test_t160_the_merge_step_brings_the_wave_into_the_feature_first(tmp_path, monkeypatch):
    home, store = wave_with_feature_at_pr(tmp_path, merge_step=True)
    inputs = queue_wave_merge(home, store, tmp_path)
    no_global_git_identity(tmp_path, monkeypatch)   # as in the job's image: the merge step commits in-process

    merge(home, store, tmp_path, inputs)

    wave = rebuild_wave_base(store, tmp_path / "check", "W1")
    subjects = git(wave, "log", "--format=%s").splitlines()
    assert f"Merge {wave_branch('W1')} into sdd/{FEATURE_ID} (sdd-cloud merge-step)" in subjects
    assert subjects[0] == f"Merge {FEATURE_ID}: Probe feature"


def test_t160_when_another_merge_moves_the_wave_meanwhile_it_merges_again_from_the_newest(tmp_path, monkeypatch):
    home, store = wave_with_feature_at_pr(tmp_path)
    inputs = queue_wave_merge(home, store, tmp_path)
    import sdd_cloud.wave_merge as wave_merge
    real_finish = wave_merge.finish_and_merge
    moved = []

    def another_merge_lands_first(repo, *args):
        if not moved:   # the first try: another feature's merge saves a newer wave meanwhile
            git(home, "checkout", "-q", wave_branch("W1"))
            commit_file(home, "third-feature.md", "Synthetic work a third feature merged.\n", "Merge F-902")
            moved.append(save_wave_base(home, store, "W1", "2026-12-19T01:30:00+00:00")["commit"])
        return real_finish(repo, *args)
    monkeypatch.setattr(wave_merge, "finish_and_merge", another_merge_lands_first)

    merge(home, store, tmp_path, inputs)

    wave = rebuild_wave_base(store, tmp_path / "check", "W1")
    assert (wave / "third-feature.md").is_file()   # nothing the other merge saved is lost
    assert git(wave, "merge-base", "--is-ancestor", moved[0], "HEAD") == ""
    assert git(wave, "log", "-1", "--format=%s") == f"Merge {FEATURE_ID}: Probe feature"


def test_t160_the_wave_merge_choice_is_its_own_action_on_the_light_class():
    choice = wave_merge_choice(CONFIG)
    assert (choice.action, choice.stage, choice.stage_class) == ("wave-merge", "wave-merge", "light")


# Through the step job --------------------------------------------------------------------------------

def run_wave_merge_job(home, store, tmp_path):
    queue_wave_merge(home, store, tmp_path)
    create_lease(store, FEATURE_ID, RUN_ID, "light", priority=0, started_by="claude-coordinator")
    (tmp_path / "step").mkdir()
    done = run_job(tmp_path / "step", tmp_path / "bucket", RUN_ID, SDD_STUB_DRIVER=str(DRIVER))
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads(store.read(result_key(FEATURE_ID, RUN_ID))[0])


def test_t160_the_step_job_runs_the_wave_merge_and_lets_the_lease_go(tmp_path):
    home, store = wave_with_feature_at_pr(tmp_path)

    result = run_wave_merge_job(home, store, tmp_path)

    assert result["result"] == "merged"
    assert read_lease(store, FEATURE_ID) is None   # the wave's base in the bucket holds the feature now
    (event,) = [event for event in read_events(store) if event["kind"] == "wave-merged"]
    assert event["details"]["wave"] == wave_branch("W1")


def test_t160_a_stopped_wave_merge_gives_the_feature_back_and_holds_only_it(tmp_path):
    home, store = wave_with_feature_at_pr(tmp_path)
    commit_file(home, "sdd-cloud.yaml", "base_branch: main\n", "settings that do not load")   # on the wave branch
    save_wave_base(home, store, "W1", "2026-12-19T01:40:00+00:00")
    wave_before = read_wave(store, "W1")["commit"]

    result = run_wave_merge_job(home, store, tmp_path)

    assert (result["result"], result["as_sent"]) == ("failed", True)
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    hold = json.loads(store.read(hold_key(FEATURE_ID))[0])
    assert hold["reason"].startswith("wave-merge stopped: sdd-cloud.yaml at the wave's commit does not load")
    assert hold["next"] == f"sdd-cloud pull {FEATURE_ID}, then merge it into {wave_branch('W1')} yourself"
    assert read_wave(store, "W1")["commit"] == wave_before   # the wave is as it was


def test_t160_a_lease_copy_in_the_rebuilt_repository_does_not_stop_the_merge(tmp_path, monkeypatch):
    # The driver's refuse_if_cloud refuses `sdd merge` while .sdd/cloud/leases/F-NNN.json exists, unless
    # it runs in a cloud job (SDD_CLOUD_JOB=1), which is the lease's holder.
    home, store = wave_with_feature_at_pr(tmp_path)
    inputs = queue_wave_merge(home, store, tmp_path)
    import sdd_cloud.wave_merge as wave_merge
    real_lay = wave_merge.lay_feature

    def lay_with_a_lease_copy(repo, *args):
        real_lay(repo, *args)
        copy = repo / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json"
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text(json.dumps({"feature": FEATURE_ID, "state": "running"}))
    monkeypatch.setattr(wave_merge, "lay_feature", lay_with_a_lease_copy)
    real_environment = wave_merge.merge_environment
    monkeypatch.setattr(wave_merge, "merge_environment", lambda *args: {
        key: value for key, value in real_environment(*args).items() if key != "SDD_CLOUD_JOB"})
    with pytest.raises(wave_merge.WaveMergeStopped, match="cloud"):   # outside a job the driver sees the copy
        merge(home, store, tmp_path, inputs, work="refused")
    monkeypatch.setattr(wave_merge, "merge_environment", real_environment)

    merge(home, store, tmp_path, inputs)

    wave = rebuild_wave_base(store, tmp_path / "check", "W1")
    assert git(wave, "log", "-1", "--format=%s") == f"Merge {FEATURE_ID}: Probe feature"


def test_t160_after_a_pr_approval_the_coordinator_queues_the_wave_merge_on_the_wave_branch(tmp_path):
    home, store = wave_with_feature_at_pr(tmp_path)
    held = create_lease(store, FEATURE_ID, RUN_ID, "light", priority=0, started_by="claude-coordinator")
    held = move_lease(store, move_lease(store, held, "running"), "held")   # the pr gate's run ended there
    wave_config = dataclasses.replace(CONFIG, base_branch=wave_branch("W1"))   # as decide_in_cloud sets it

    next_run, choice = queue_next_stage(store, home, wave_config, DRIVER, {"git_identity": list(TEST_IDENTITY)},
                                        FEATURE_ID, RUN_ID, "pr", choice=wave_merge_choice(wave_config))

    inputs = json.loads(store.read(f"{input_folder(FEATURE_ID, next_run)}/manifest.json")[0])
    assert (inputs["action"], inputs["stage"], inputs["base_branch"]) == ("wave-merge", "wave-merge", wave_branch("W1"))
    lease = read_lease(store, FEATURE_ID).data
    assert (lease["state"], lease["run_id"], lease["class"]) == ("queued", next_run, "light")
    (tmp_path / "step").mkdir()
    done = run_job(tmp_path / "step", tmp_path / "bucket", next_run, SDD_STUB_DRIVER=str(DRIVER))
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(store.read(result_key(FEATURE_ID, next_run))[0])["result"] == "merged"
    assert choice.action == "wave-merge"
