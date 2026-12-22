"""The end of a wave's build (phase 7, package P16; spec FR-90, FR-92, SC-19; tasks T162).

Under wave approvals the starter works from each wave's own driver state:
- each feature's replanning (R-F-NNN) that a wave merge left ready starts from the wave's base;
- R-W<n>, the wave's replanning, starts once every feature of the wave is closed or held. A held
  feature does not stop the wave (FR-92): the driver records R-W<n> only once every feature is closed
  (DR2), so with a held feature sdd-cloud records it the same way in the run's copy of the state;
- when R-W<n> starts, the end pack goes to the bucket: each feature as merged or held, with a held
  feature's reason and next command, and the wave's assumptions (FR-91).

The wave's driver state here is written as the driver writes it (tools/sdd.py): a feature merged with
its replanning ready (DR1), and a feature closed once its replanning is merged.
"""
import json

from driver import DRIVER, FEATURE_ID, driver_env, run_driver
from gitrepo import BASE_BRANCH, TEST_IDENTITY, git
from test_delegated import archive_file
from test_round_trip import CONFIG, run_job
from test_starter import line_for, one_pass, queued_runs
from test_wave_base import AT, inputs_of, laptop_with_wave, waves_on
from test_wave_merge import RUN_ID, merge, queue_wave_merge, statuses, wave_with_feature_at_pr

from sdd_cloud.actions import wave_merge_choice
from sdd_cloud.cli import upload_run_inputs
from sdd_cloud.delegated import hold_feature
from sdd_cloud.layout import input_folder, result_key, wave_end_pack_key
from sdd_cloud.lease import create_lease, move_lease, read_lease
from sdd_cloud.manifest import download_with_manifest
from sdd_cloud.outcome import Outcome
from sdd_cloud.state_archive import FeatureState
from sdd_cloud.wave_catch_up import after_stage
from sdd_cloud.wave_merge import merge_into_wave
from sdd_cloud.waves import config_for_wave, rebuild_wave_base, save_wave_base, wave_branch

MERGED = {"merged": True, "merged_at": AT}
CLOSED = {"merged": True, "merged_at": AT, "closed": True, "closed_at": AT}
HOLD_REASON = "the plan gate failed 3 times (G04): the review pack lists blocking checks"
ASSUMPTION_LINE = "- ASSUMPTION: a synthetic stakeholder list has at most 50 entries (the most restrictive option)."


def replanning_ready(feature_id):
    """R-F-NNN as `sdd merge` records it under SDD_DEFER_REPLAN=1 (DR1): no run yet."""
    return {"id": f"R-{feature_id}", "title": f"Replanning after {feature_id}", "origin": feature_id}


def wave_with(tmp_path, states, holds=()):
    """The starter tests' laptop with W1 started, then W1's driver state as `states` gives it, `holds`
    held by the coordinator, and a spec on the wave branch with one assumption; saved as W1's base."""
    home, store, _ = laptop_with_wave(tmp_path)
    git(home, "checkout", "-q", wave_branch("W1"))
    spec = home / "specs" / "901-first-probe" / "spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(f"# First probe\n\n{ASSUMPTION_LINE}\n")
    git(home, "add", "specs")
    git(home, "commit", "-q", "-m", "Merge F-901: First probe")
    for name, state in states.items():
        (home / ".sdd" / "state" / f"{name}.json").write_text(json.dumps(state))
    for feature_id in holds:
        hold_feature(store, feature_id, f"{feature_id}-20261219T030000-ab12", "plan", HOLD_REASON, "sdd-coordinate-x1")
    save_wave_base(home, store, "W1", AT)
    git(home, "checkout", "-q", BASE_BRANCH)
    return home, store


def test_t162_a_merged_feature_s_replanning_starts_from_the_wave(tmp_path):
    _, store = wave_with(tmp_path, {"F-901": MERGED, "R-F-901": replanning_ready("F-901")})

    one_pass(tmp_path, store, waves_on(waves=()))

    assert queued_runs(store) == ["F-902", "F-903", "R-F-901"]
    inputs = inputs_of(store, "R-F-901")
    assert (inputs["action"], inputs["stage"], inputs["base_branch"]) == ("replan", "replan", wave_branch("W1"))


def test_t162_a_held_feature_counts_as_done_and_r_w1_starts(tmp_path):
    _, store = wave_with(tmp_path, {"F-901": CLOSED, "F-902": CLOSED}, holds=["F-903"])

    report = one_pass(tmp_path, store, waves_on(waves=()))

    assert queued_runs(store) == ["R-W1"]
    assert "on hold" in line_for(report.not_started, "F-903")
    inputs = inputs_of(store, "R-W1")
    assert (inputs["action"], inputs["stage"], inputs["base_branch"]) == ("replan", "replan", wave_branch("W1"))
    record = archive_file(store, input_folder("R-W1", inputs["run_id"]), tmp_path, "state/R-W1.json")
    assert record == {"id": "R-W1", "title": "Wave W1 replanning", "origin": "W1"}   # as the driver's DR2 writes it


def test_t162_the_job_runs_r_w1_although_a_feature_is_held(tmp_path):
    _, store = wave_with(tmp_path, {"F-901": CLOSED, "F-902": CLOSED}, holds=["F-903"])
    one_pass(tmp_path, store, waves_on(waves=()))
    run_id = read_lease(store, "R-W1").data["run_id"]

    done = run_job(tmp_path, tmp_path / "bucket", run_id, SDD_FEATURE="R-W1", SDD_STUB_DRIVER=str(DRIVER))

    assert done.returncode == 0, done.stdout + done.stderr
    result = json.loads(store.read(result_key("R-W1", run_id))[0])

    assert result["result"] in ("awaiting", "done"), result   # `sdd replan W1` was accepted and ran


def test_t162_the_end_pack_lists_the_held_feature_with_its_reason_and_next_command(tmp_path):
    _, store = wave_with(tmp_path, {"F-901": CLOSED, "F-902": CLOSED}, holds=["F-903"])

    one_pass(tmp_path, store, waves_on(waves=()))

    pack = store.read(wave_end_pack_key("W1"))[0].decode()
    assert pack.startswith("Ready for review\n\n# Wave W1 end pack")
    assert "| F-901 | First probe | merged and closed |" in pack
    assert (f"| F-903 | Third probe | held at the plan gate: {HOLD_REASON} | "
            "sdd-cloud pull F-903, then decide the plan gate yourself |") in pack
    assert "- specs/901-first-probe/spec.md:3: ASSUMPTION: a synthetic stakeholder list" in pack
    run_id = read_lease(store, "R-W1").data["run_id"]
    assert f"R-W1 started as run {run_id}" in pack


def test_t162_r_w1_waits_while_a_feature_is_neither_closed_nor_held(tmp_path):
    _, store = wave_with(tmp_path, {"F-901": CLOSED, "F-902": CLOSED, "F-903": MERGED,
                                    "R-F-903": replanning_ready("F-903")})

    report = one_pass(tmp_path, store, waves_on(waves=()))

    assert queued_runs(store) == ["R-F-903"]
    assert line_for(report.not_started, "R-W1") == "R-W1: not started: it waits for F-903 (replanning)."
    assert not store.list(wave_end_pack_key("W1"))


# A replanning run goes into the wave too ---------------------------------------------------------

def test_t162_the_wave_merge_closes_a_replanning_run_into_the_wave(tmp_path):
    home, store = wave_with_feature_at_pr(tmp_path)
    merge(home, store, tmp_path, queue_wave_merge(home, store, tmp_path))   # F-900 into W1; R-F-900 is ready
    wave = rebuild_wave_base(store, tmp_path / "replanned", "W1")
    git(wave, "config", "user.name", TEST_IDENTITY[0])
    git(wave, "config", "user.email", TEST_IDENTITY[1])
    assert run_driver(wave, "replan", FEATURE_ID, SDD_DEFER_REPLAN="1").returncode == 0
    assert run_driver(wave, "approve", f"R-{FEATURE_ID}", "replan").returncode == 0   # its gate, decided
    replan_run = f"R-{FEATURE_ID}-20261219T040000-rp01"
    wave_config = config_for_wave(CONFIG, "W1")
    upload_run_inputs(wave, FeatureState(wave, f"R-{FEATURE_ID}", CONFIG.worktree_ignored_keep), replan_run,
                      wave_merge_choice(wave_config), wave_config, store, "claude-coordinator",
                      f"wip(R-{FEATURE_ID}): replan gate approved", identity=list(TEST_IDENTITY))
    job = tmp_path / "replan-job"
    inputs = download_with_manifest(store, input_folder(f"R-{FEATURE_ID}", replan_run), job / "inputs")

    merge_into_wave(store, inputs, job / "inputs", job, driver_env(home), AT, driver_for=lambda repo: DRIVER)

    found = statuses(rebuild_wave_base(store, tmp_path / "check", "W1"))
    assert found[f"R-{FEATURE_ID}"][0] == "closed" and found[FEATURE_ID][0] == "closed"


def test_t162_a_wave_run_the_driver_finished_is_queued_for_the_wave_merge(tmp_path):
    home, store = wave_with_feature_at_pr(tmp_path, merge_step=True)   # with its sdd-cloud.yaml, as every repository has
    inputs = {**queue_wave_merge(home, store, tmp_path), "action": "advance", "stage": "finish"}
    held = create_lease(store, FEATURE_ID, RUN_ID, "light", priority=0, started_by="claude-coordinator")
    move_lease(store, move_lease(store, held, "running"), "held")

    said = after_stage(store, home, inputs, Outcome("done"), "sdd-step-x1")

    lease = read_lease(store, FEATURE_ID).data
    assert (lease["state"], lease["previous_run"]) == ("queued", RUN_ID)
    assert inputs_of_run(store, FEATURE_ID, lease["run_id"])["action"] == "wave-merge"
    assert said == f"{FEATURE_ID}: finished; queued wave merge run {lease['run_id']}"


def inputs_of_run(store, run_for, run_id):
    return json.loads(store.read(f"{input_folder(run_for, run_id)}/manifest.json")[0])
