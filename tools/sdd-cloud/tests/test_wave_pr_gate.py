"""The pr gate in the cloud under wave approvals (phase 7, package P15; spec FR-87; tasks T157).

With the guard passing for the feature's wave (T155), the cloud decides the pr gate as it decides
spec, plan, tasks and convergence. A pr approval also needs:
- the design check passing, for a feature that builds screens (design/screens.yaml names it; the
  check itself is T167's): its `design-check.md` lists no blocking difference;
- the gate suite passing on the feature's head. The coordinator queues the suite, which the
  dispatcher starts (the coordinator's identity may start no job), and records what the decision
  waits for. Once the suite ends, the dispatcher queues the decision again; the coordinator then
  decides on the draft it already wrote, without asking Claude again.
With the switch off, pr is never decided in the cloud.
"""
import datetime as dt
import json
import types

from driver import FEATURE_ID
from fake_cloud_run import FakeJobRunner
from gitrepo import BASE_BRANCH, git
from test_coordinate import feature_at_plan_gate, run_coordinator
from test_gate_suite import gate_suite_settings, laptop_with_feature, write_settings
from test_round_trip import CONFIG
from test_wave_approvals_switch import ALLOWED, TODAY, config_with

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.delegated import CLOUD_GATES, cloud_gates_for, gate_refusal
from sdd_cloud.dispatch import dispatch, queue_entries
from sdd_cloud.gate_suite import SUITE_JOB
from sdd_cloud.layout import decisions_prefix, result_key, suite_wait_key
from sdd_cloud.lease import create_lease, move_lease, read_lease
from sdd_cloud.waves import PrCheck, design_check_refusal, pr_gate_check

NO_BLOCKING_PACK = "# Review pack\n\n## Blocking checks: none\n"
GOVERNED = types.SimpleNamespace(DRAFT=".specify/memory/constitution.md.draft", APPROVALS="governance/approvals")
SLOTS = {"total": 3, "heavy": 2}
SCREENS = "screens: {S-01: design/screens/home.png}\nfeatures: {F-901: [S-01]}\n"


def test_t157_pr_is_decided_in_the_cloud_only_while_wave_approvals_allow_it(tmp_path):
    decided = ("approve", NO_BLOCKING_PACK, [], lambda path: None, GOVERNED)
    on = config_with(tmp_path, "coordination: {mode: delegated, wave_approvals: true}\n")

    assert gate_refusal("pr", *decided) == "the pr gate is never decided in the cloud"
    assert cloud_gates_for(CONFIG, ALLOWED, "W2", TODAY) == CLOUD_GATES   # the switch off
    assert cloud_gates_for(on, {**ALLOWED, "wave_approvals": False}, "W2", TODAY) == CLOUD_GATES
    assert cloud_gates_for(on, ALLOWED, "W3", TODAY) == CLOUD_GATES       # a wave DLG-001 does not name
    assert gate_refusal("pr", *decided, cloud_gates=cloud_gates_for(on, ALLOWED, "W2", TODAY)) is None
    assert gate_refusal("constitution", *decided, cloud_gates=cloud_gates_for(on, ALLOWED, "W2", TODAY)) == (
        "the constitution gate is never decided in the cloud")


def repo_with_screens(tmp_path, check=None):
    repo = tmp_path / "repo"
    (repo / "design").mkdir(parents=True)
    (repo / "design" / "screens.yaml").write_text(SCREENS)
    if check is not None:
        (repo / ".sdd" / "review" / "F-901").mkdir(parents=True)
        (repo / ".sdd" / "review" / "F-901" / "design-check.md").write_text(check)
    return repo


def test_t157_a_screen_building_feature_needs_its_design_check_passed(tmp_path):
    assert design_check_refusal(repo_with_screens(tmp_path / "a"), "F-902") is None   # builds no screen
    assert design_check_refusal(repo_with_screens(tmp_path / "b"), "F-901") == (
        "the design check has not run for F-901, which builds screens S-01")
    blocking = "# Design check\n\n## Blocking differences: 1\n- S-01: missing element: the search box\n"
    assert design_check_refusal(repo_with_screens(tmp_path / "c", blocking), "F-901") == (
        "the design check found blocking differences: .sdd/review/F-901/design-check.md")
    passed = "# Design check\n\n## Blocking differences: none\n- S-01: wrong token (not blocking)\n"
    assert design_check_refusal(repo_with_screens(tmp_path / "d", passed), "F-901") is None


# The gate suite on the feature's head -------------------------------------------------------------

def gate_repo(tmp_path, gate_suite=True):
    """A laptop repository with F-900's branch, and its settings. Returns (repo, inputs, config)."""
    repo, _ = laptop_with_feature(tmp_path)
    config = write_settings(repo, gate_suite_settings(shards=2) if gate_suite else None)
    return repo, {"base_branch": BASE_BRANCH}, config


def check(store, repo, inputs, config):
    return pr_gate_check(store, repo, inputs, config, FEATURE_ID, "run-1", "pr", priority=0)


def end_suite(store, suite_id, failed=False):
    """Every task of the suite reports, as the sdd-gate-suite job's tasks do."""
    request = json.loads(store.read(f"gate-suite/{suite_id}/request.json")[0])
    for index in range(request["shards"] + 1):
        part = "unit" if index < request["shards"] else "checks"
        files = [{"file": f"a{index}.test.ts", "status": "failed" if failed else "passed", "seconds": 1}]
        result = {"suite": suite_id, "task": index, "task_count": request["shards"] + 1, "part": part, "attempt": 0,
                  "shard": index + 1 if part == "unit" else None,
                  "shards": request["shards"], "exit_code": 1 if failed else 0, "step": part,
                  "vitest_report": True, "files": files if part == "unit" else None, "findings": [],
                  "started_at": request["started_at"], "finished_at": request["started_at"]}
        store.put_bytes(f"gate-suite/{suite_id}/task-{index}/result.json", json.dumps(result).encode())


def test_t157_with_no_suite_for_the_head_the_coordinator_queues_one_and_waits(tmp_path):
    repo, inputs, config = gate_repo(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")

    first = check(store, repo, inputs, config)

    head = git(repo, "rev-parse", f"sdd/{FEATURE_ID}")
    wait = json.loads(store.read(suite_wait_key(FEATURE_ID, "run-1", "pr"))[0])
    request = json.loads(store.read(f"gate-suite/{wait['suite']}/request.json")[0])
    assert (request["head"], request["base_branch"], wait["head"]) == (head, BASE_BRANCH, head)
    assert first.refusal is None and first.waiting == (
        f"the gate suite {wait['suite']} is queued for {head[:12]}; the decision follows when it ends")
    (entry,) = [entry for _, _, entry in queue_entries(store)]
    assert (entry["kind"], entry["suite"], entry["feature"], entry["run_id"]) == ("suite", wait["suite"], FEATURE_ID, "run-1")
    assert store.list(decisions_prefix(FEATURE_ID)) == []   # `pull` copies everything there into the owner's log

    again = check(store, repo, inputs, config)   # a second pass while it runs queues nothing more
    assert again.waiting == f"the gate suite {wait['suite']} is still running on {head[:12]}"
    assert len(queue_entries(store)) == 1


def test_t157_a_suite_that_passed_lets_the_decision_go_on_and_one_that_failed_refuses(tmp_path):
    repo, inputs, config = gate_repo(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    check(store, repo, inputs, config)
    suite = json.loads(store.read(suite_wait_key(FEATURE_ID, "run-1", "pr"))[0])["suite"]

    end_suite(store, suite)
    assert check(store, repo, inputs, config) == PrCheck()   # nothing to wait for, nothing refused

    end_suite(store, suite, failed=True)
    head = git(repo, "rev-parse", f"sdd/{FEATURE_ID}")
    assert check(store, repo, inputs, config).refusal == (
        f"the gate suite {suite} failed on {head[:12]}: sdd-cloud gate-suite {FEATURE_ID} --report {suite}")


def test_t157_without_gate_suite_settings_pr_is_refused(tmp_path):
    repo, inputs, config = gate_repo(tmp_path, gate_suite=False)

    outcome = check(FolderObjectStore(tmp_path / "bucket"), repo, inputs, config)

    assert outcome.refusal == "sdd-cloud.yaml has no gate_suite settings, so the gate suite cannot run"


# The dispatcher ------------------------------------------------------------------------------------

def held_at_pr(store, run_id="run-1"):
    """F-900 held in the cloud, its run stopped at the pr gate."""
    lease = create_lease(store, FEATURE_ID, run_id, "heavy", priority=0, started_by="auto-start")
    lease = move_lease(store, lease, "running", execution="sdd-step-heavy-x1", job="sdd-step-heavy", attempt=1)
    move_lease(store, lease, "held")
    store.put_bytes(result_key(FEATURE_ID, run_id), json.dumps({"result": "awaiting", "outputs": "out/run-1"}).encode())
    store.put_bytes("out/run-1/manifest.json", json.dumps({"result_text": "awaiting pr", "detail": "pr"}).encode())


def waiting_on(store, suite_id, started):
    store.put_bytes(f"gate-suite/{suite_id}/request.json", json.dumps(
        {"suite": suite_id, "feature": FEATURE_ID, "branch": f"sdd/{FEATURE_ID}", "head": "1" * 40,
         "merge_base": "0" * 40, "base_branch": BASE_BRANCH, "shards": 1, "specs": [], "deadline_minutes": None,
         "started_at": started.isoformat(timespec="seconds")}).encode())
    store.put_bytes(suite_wait_key(FEATURE_ID, "run-1", "pr"), json.dumps({"suite": suite_id, "head": "1" * 40}).encode())


def one_dispatch(store, runner, now):
    return dispatch(store, runner, SLOTS, coordinate_features=[FEATURE_ID], now=now)


def test_t157_the_dispatcher_starts_a_queued_suite_at_once_without_a_slot(tmp_path):
    repo, inputs, config = gate_repo(tmp_path)
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    held_at_pr(store)
    check(store, repo, inputs, config)
    suite = json.loads(store.read(suite_wait_key(FEATURE_ID, "run-1", "pr"))[0])["suite"]
    for _ in range(SLOTS["total"]):
        runner.add("sdd-step", "running")   # every slot in use

    one_dispatch(store, runner, dt.datetime.now(dt.timezone.utc))

    suite_runs = [run for run in runner.runs if run["job"] == SUITE_JOB]
    assert [run["overrides"]["SDD_GATE_SUITE"] for run in suite_runs] == [suite]
    assert not [entry for _, _, entry in queue_entries(store) if entry["kind"] == "suite"]


def test_t157_once_the_suite_ends_the_dispatcher_queues_the_decision_once(tmp_path):
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    now = dt.datetime.now(dt.timezone.utc)
    held_at_pr(store)
    store.create(f"features/{FEATURE_ID}/drafts/run-1-pr.requested.json", b"{}")   # its draft was queued before
    waiting_on(store, "F-900-suite", started=now)

    one_dispatch(store, runner, now)   # still running: nothing is queued
    assert [run for run in runner.runs if run["overrides"].get("SDD_DECIDE")] == []

    waiting_on(store, "F-900-suite", started=now - dt.timedelta(hours=2))   # past its time: it has ended
    one_dispatch(store, runner, now)
    one_dispatch(store, runner, now)

    decided = [run for run in runner.runs if run["overrides"].get("SDD_DECIDE")]
    assert len(decided) == 1
    assert decided[0]["overrides"] | {"SDD_GATE": "pr", "SDD_JOB_KIND": "coordinate"} == decided[0]["overrides"]


# The coordinator decides on the draft it already wrote ---------------------------------------------

def test_t157_the_decision_runs_again_on_the_existing_draft_without_claude(tmp_path):
    store, run_id = feature_at_plan_gate(tmp_path)
    run_coordinator(tmp_path, run_id)

    done, calls = run_coordinator(tmp_path, run_id, name="decide", SDD_DECIDE="1")

    assert done.returncode == 0, done.stderr
    assert calls == []   # Claude Code is not asked again
    assert "sdd-cloud coordinate: F-900: draft mode, so the decision is the owner's" in done.stdout
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
