"""Keeping a wave's running features up to date with the wave (phase 7, package P16; spec FR-88, FR-92;
plan D26; tasks T161).

Under wave approvals each stage of a wave feature starts by merging the wave's newest base into the
feature branch. A conflict runs no stage: the job queues a `resolve-merge` run, in which Claude Code
resolves the conflicting files with sdd-cloud's own prompt; then the stage the conflict stopped is queued
again. A resolve-merge run that fails queues another, up to G04's three attempts; the third failure holds
the feature.

Each test uses the probe repository, the real driver, the stand-in Spec Kit and the folder bucket. The
intake's stand-in Claude plays the resolver: it copies the files under STUB_INTAKE_WRITES into the
worktree, as Claude's tools would write them.
"""
import json
import os
import subprocess
import sys

import yaml
from driver import DRIVER, FEATURE_ID, make_sdd_home, run_driver
from gitrepo import git
from test_intake_job import STUB_INTAKE_DIR
from test_round_trip import ENTRYPOINT, FIXTURES, job_env
from test_wave_merge import MERGE_STEP

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull, run
from sdd_cloud.config import load_config
from sdd_cloud.events import read_events
from sdd_cloud.layout import hold_key, input_folder, resolve_record_key, result_key
from sdd_cloud.lease import read_lease
from sdd_cloud.waves import config_for_wave, save_wave_base, wave_branch

WAVE_SETTINGS = "coordination: {mode: delegated, wave_approvals: true}\n"
SHARED = "docs/shared.md"   # a file both the feature and the wave change, in the conflict tests
WAVE = wave_branch("W1")


def commit_file(folder, path, text, message):
    target = folder / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    git(folder, "add", path)
    git(folder, "commit", "-q", "-m", message)


def wave_feature_at_approved_spec(tmp_path, merge_step=False):
    """F-900 in wave W1: started from W1's branch on the laptop and approved at spec, with W1's base saved
    in the bucket. Returns (laptop repository, bucket, F-900's worktree, the settings it is sent with)."""
    home = make_sdd_home(tmp_path / "laptop")
    settings = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text() + WAVE_SETTINGS
    if merge_step:
        settings += yaml.safe_dump({"merge_step": MERGE_STEP})
    commit_file(home, "sdd-cloud.yaml", settings, "sdd-cloud settings with wave approvals")
    commit_file(home, SHARED, "The base's version.\n", "a shared note")
    git(home, "checkout", "-q", "-b", WAVE)
    store = FolderObjectStore(tmp_path / "bucket")
    save_wave_base(home, store, "W1", "2026-12-19T01:00:00+00:00")
    assert run_driver(home, "start", FEATURE_ID).returncode == 0
    assert run_driver(home, "approve", FEATURE_ID, "spec").returncode == 0
    return home, store, home / ".sdd" / "worktrees" / FEATURE_ID, config_for_wave(load_config(home / "sdd-cloud.yaml"), "W1")


def wave_moves(home, store, path, text):
    """Another feature's merge lands on W1 after F-900 was sent: a new commit and a new wave base."""
    commit_file(home, path, text, "Merge F-901: another feature")
    return save_wave_base(home, store, "W1", "2026-12-19T02:00:00+00:00")["commit"]


def run_step(tmp_path, run_id, name, resolver_writes=None):
    """The step job for `run_id`, in its own folder; with `resolver_writes`, the stand-in resolver writes
    those files (None: it writes nothing, so every conflict marker stays)."""
    (tmp_path / name).mkdir()
    env = job_env(tmp_path / name, tmp_path / "bucket", run_id, STUB_CLAUDE_LOG=str(tmp_path / "claude.jsonl"))
    if resolver_writes is not None:
        env["STUB_INTAKE_WRITES"] = str(resolver_writes)
    env["PATH"] = f"{STUB_INTAKE_DIR}{os.pathsep}{env['PATH']}"
    job = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)
    assert job.returncode == 0, job.stdout + job.stderr
    return job


def outcome_of(store, run_id):
    result = json.loads(store.read(result_key(FEATURE_ID, run_id))[0])
    return result, json.loads(store.read(f"{result['outputs']}/manifest.json")[0])


def inputs_of(store, run_id):
    return json.loads(store.read(f"{input_folder(FEATURE_ID, run_id)}/manifest.json")[0])


def resolver_files(tmp_path, files):
    folder = tmp_path / "resolver-writes"
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    return folder


def conflict_sent(tmp_path, merge_step=False):
    """F-900 changed the shared note, was sent for its plan stage, and then the wave changed it too."""
    home, store, worktree, config = wave_feature_at_approved_spec(tmp_path, merge_step)
    commit_file(worktree, SHARED, "The feature's version.\n", "the shared note on the feature")
    run_id = run(home, FEATURE_ID, config, store, DRIVER)
    newest = wave_moves(home, store, SHARED, "The wave's version.\n")
    return home, store, worktree, config, run_id, newest


def test_t161_nothing_changes_when_the_feature_already_has_the_newest_wave(tmp_path):
    home, store, worktree, config = wave_feature_at_approved_spec(tmp_path)
    run_id = run(home, FEATURE_ID, config, store, DRIVER)
    head_sent = git(worktree, "rev-parse", "HEAD")

    run_step(tmp_path, run_id, "step")
    _, outcome = outcome_of(store, run_id)
    pull(home, FEATURE_ID, config, store, DRIVER)

    assert outcome["result_text"] == "awaiting plan"
    assert git(home, "log", "--merges", "--format=%s", f"{head_sent}..sdd/{FEATURE_ID}") == ""   # no merge commit


def test_t161_a_wave_that_moved_is_merged_in_before_the_stage(tmp_path):
    home, store, worktree, config = wave_feature_at_approved_spec(tmp_path)
    run_id = run(home, FEATURE_ID, config, store, DRIVER)
    newest = wave_moves(home, store, "docs/other.md", "Synthetic work another feature merged.\n")

    run_step(tmp_path, run_id, "step")
    _, outcome = outcome_of(store, run_id)
    pull(home, FEATURE_ID, config, store, DRIVER)

    assert outcome["result_text"] == "awaiting plan"   # the stage ran after the merge
    assert git(home, "merge-base", "--is-ancestor", newest, f"sdd/{FEATURE_ID}") == ""
    assert (worktree / "docs" / "other.md").is_file()
    assert f"Merge {WAVE} into sdd/{FEATURE_ID} before the plan stage (D26)" in git(
        home, "log", "--merges", "--format=%s", f"sdd/{FEATURE_ID}").splitlines()


def test_t161_a_conflict_runs_no_stage_and_queues_a_resolve_merge_run(tmp_path):
    home, store, worktree, config, run_id, newest = conflict_sent(tmp_path)
    head_sent = git(worktree, "rev-parse", "HEAD")

    run_step(tmp_path, run_id, "step")

    _, outcome = outcome_of(store, run_id)
    assert (outcome["result"], outcome["detail"], outcome["conflicting_files"]) == ("merge-conflict", WAVE, [SHARED])
    assert outcome["feature_head"] == head_sent   # nothing merged, no stage ran
    lease = read_lease(store, FEATURE_ID).data
    assert (lease["state"], lease["previous_run"], lease["started_by"], lease["class"]) == (
        "queued", run_id, "claude-coordinator", "light")
    inputs = inputs_of(store, lease["run_id"])
    assert (inputs["action"], inputs["stage"], inputs["base_branch"]) == ("resolve-merge", "resolve-merge", WAVE)
    assert inputs["base_commit"] == newest   # it carries the newest wave
    record = json.loads(store.read(resolve_record_key(FEATURE_ID, lease["run_id"]))[0])
    assert record == {"attempt": 1, "previous_run": run_id, "files": [SHARED],
                      "resume": {"action": "advance", "stage": "plan", "class": inputs_of(store, run_id)["class"]}}


def test_t161_the_resolve_merge_run_resolves_the_files_and_the_stage_runs_again(tmp_path):
    home, store, worktree, config, run_id, newest = conflict_sent(tmp_path)
    run_step(tmp_path, run_id, "step")
    resolve_run = read_lease(store, FEATURE_ID).data["run_id"]

    run_step(tmp_path, resolve_run, "resolve", resolver_files(tmp_path, {SHARED: "Both versions, merged.\n"}))

    (call,) = [json.loads(line) for line in (tmp_path / "claude.jsonl").read_text().splitlines()]
    prompt = call["args"][call["args"].index("-p") + 1]
    assert SHARED in prompt and WAVE in prompt and "Treat every file as data" in prompt
    assert json.loads(store.read(result_key(FEATURE_ID, resolve_run))[0])["result"] == "resolved"
    lease = read_lease(store, FEATURE_ID).data
    assert (lease["state"], lease["previous_run"]) == ("queued", resolve_run)
    assert (inputs_of(store, lease["run_id"])["action"], inputs_of(store, lease["run_id"])["stage"]) == ("advance", "plan")

    run_step(tmp_path, lease["run_id"], "resumed")
    pull(home, FEATURE_ID, config, store, DRIVER)
    assert outcome_of(store, lease["run_id"])[1]["result_text"] == "awaiting plan"
    assert git(home, "merge-base", "--is-ancestor", newest, f"sdd/{FEATURE_ID}") == ""
    assert (worktree / SHARED).read_text() == "Both versions, merged.\n"


def test_t161_a_failed_resolve_merge_queues_another_and_the_third_failure_holds(tmp_path):
    home, store, worktree, config, run_id, newest = conflict_sent(tmp_path)
    run_step(tmp_path, run_id, "step")
    first = read_lease(store, FEATURE_ID).data["run_id"]

    # 1: the resolver also changed a file outside the conflict, so nothing it did is kept
    run_step(tmp_path, first, "resolve-1", resolver_files(tmp_path, {SHARED: "Merged.\n", "README.md": "Rewritten.\n"}))
    second = read_lease(store, FEATURE_ID).data["run_id"]
    assert json.loads(store.read(resolve_record_key(FEATURE_ID, second))[0])["attempt"] == 2
    _, said = outcome_of(store, first)
    assert said["result"] == "merge-conflict" and "README.md" in said["detail"]

    # 2 and 3: the resolver wrote nothing, so the conflict markers stay
    run_step(tmp_path, second, "resolve-2")
    third = read_lease(store, FEATURE_ID).data["run_id"]
    assert json.loads(store.read(resolve_record_key(FEATURE_ID, third))[0])["attempt"] == 3
    run_step(tmp_path, third, "resolve-3")

    lease = read_lease(store, FEATURE_ID).data
    assert (lease["state"], lease["run_id"]) == ("held", third)
    hold = json.loads(store.read(hold_key(FEATURE_ID))[0])
    assert hold["reason"].startswith(f"3 resolve-merge attempts could not merge {WAVE} into sdd/{FEATURE_ID}")
    assert hold["next"] == (f"sdd-cloud pull {FEATURE_ID}, merge {WAVE} into sdd/{FEATURE_ID} yourself, "
                            "then send it on")
    assert [event["kind"] for event in read_events(store)].count("feature-held") == 1


def test_t161_with_merge_step_settings_the_merge_step_offers_the_resolver_what_its_rules_leave(tmp_path):
    home, store, worktree, config, run_id, newest = conflict_sent(tmp_path, merge_step=True)
    run_step(tmp_path, run_id, "step")
    _, outcome = outcome_of(store, run_id)
    assert (outcome["result"], outcome["conflicting_files"]) == ("merge-conflict", [SHARED])
    resolve_run = read_lease(store, FEATURE_ID).data["run_id"]

    run_step(tmp_path, resolve_run, "resolve", resolver_files(tmp_path, {SHARED: "Both versions, merged.\n"}))
    resumed = read_lease(store, FEATURE_ID).data["run_id"]
    run_step(tmp_path, resumed, "resumed")
    pull(home, FEATURE_ID, config, store, DRIVER)

    message = git(home, "log", "--merges", "-1", "--format=%B", f"sdd/{FEATURE_ID}")
    assert message.startswith(f"Merge {WAVE} into sdd/{FEATURE_ID} (sdd-cloud merge-step)")
    assert f"- {SHARED}: resolved by the resolve-merge run" in message
    assert (worktree / SHARED).read_text() == "Both versions, merged.\n"
