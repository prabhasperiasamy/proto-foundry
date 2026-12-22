"""The design check before a screen-building feature's pr gate (phase 7, package P18; spec FR-98, FR-87;
tasks T167).

Under wave approvals the cloud decides the pr gate. For a feature that design/screens.yaml names, the
coordinator first queues a light design-check run instead of drafting. That run compares the pictures
the feature's own screenshot script took (the PNG files its commits changed) with its sample screens,
through Claude Code with read tools only, and writes `design-check.md` beside the gate's review pack:
the commit it checked, each difference by class, and whether it blocks. Which classes block is fixed in
code. No pictures at all is a blocking difference the job records without asking Claude. The pr draft
follows the run, and is not held up again for the same commit.

Claude Code is the coordinator's stand-in, which prints a given answer and records each call.
"""
import io
import json
import os
import subprocess
import sys
import tarfile

from driver import DRIVER, FEATURE_ID, make_sdd_home
from conftest import FIXTURES
from gitrepo import git
from test_coordinate import STUB_COORDINATOR_DIR, run_coordinator
from test_delegated import DELEGATION
from test_pull_at_pr_gate import approved_at_convergence, pictures_folder
from test_round_trip import ENTRYPOINT, job_env, run_job
from test_wave_rejects import WAVE_SETTINGS

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.config import load_config
from sdd_cloud.delegated import wave_outcome
from sdd_cloud.design_check import Difference, read_answer
from sdd_cloud.events import read_events
from sdd_cloud.layout import draft_key, input_folder, result_key
from sdd_cloud.lease import read_lease
from sdd_cloud.manifest import download_with_manifest
from sdd_cloud.waves import design_check_refusal

SCREENS = "screens: {S-01: design/screens/home.png}\nfeatures: {F-900: [S-01]}\n"
PICTURE = ".sdd/worktrees/F-900/specs/001-probe-feature/evidence/home.png"
APPROVE_DRAFT = """decision: approve

## Feedback
none

## Reasons
The review pack lists no blocking checks.

## Questions for the owner
none
"""
TABLE = "| Screen | Picture | Class | What differs |\n|---|---|---|---|\n"
TWO_DIFFERENCES = (TABLE + f"| S-01 | {PICTURE} | Missing element | The search box above the list is not there. |\n"
                   f"| S-01 | {PICTURE} | other | The heading wraps one word earlier. |\n")


def wave_feature_at_pr(tmp_path, screens=SCREENS, pictures=True):
    """F-900 (wave W1) under wave approvals, named in design/screens.yaml: its convergence round ran in the
    cloud and stopped at the pr gate. With `pictures`, the stand-in agent took one picture of a screen."""
    home = make_sdd_home(tmp_path / "laptop")
    (home / "sdd-cloud.yaml").write_text((FIXTURES / "sdd-cloud.round-trip.yaml").read_text() + WAVE_SETTINGS)
    record = home / "governance" / "decisions" / "agent-delegation.yaml"
    record.parent.mkdir(parents=True)
    record.write_text(DELEGATION.format(features="", expires="2099-12-31") + "wave_approvals: true\nwaves_named: [W1]\n")
    (home / "design" / "screens").mkdir(parents=True)
    (home / "design" / "screens.yaml").write_text(screens)
    (home / "design" / "screens" / "home.png").write_bytes(b"\x89PNG\r\n\x1a\n")   # a synthetic sample screen
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "sdd-cloud settings, DLG-001 with wave approvals, and one sample screen")
    approved_at_convergence(home, FEATURE_ID)
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, load_config(home / "sdd-cloud.yaml"), store, DRIVER)
    extra = {"SDD_STUB_EXTRA_FILES": str(pictures_folder(tmp_path))} if pictures else {}
    (tmp_path / "stage").mkdir()
    stepped = run_job(tmp_path / "stage", tmp_path / "bucket", run_id, SDD_STUB_DRIVER=str(DRIVER), **extra)
    assert stepped.returncode == 0, stepped.stdout + stepped.stderr
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    return store, run_id


def run_design_check(tmp_path, run_id, answer=TABLE, exit_code="0", name="check"):
    """The step job for the queued design-check run, with the stand-in Claude Code giving `answer`.
    Returns (the finished process, the calls that were not the job's settings check)."""
    base = tmp_path / name
    base.mkdir()
    (base / "answer.txt").write_text(answer)
    env = job_env(base, tmp_path / "bucket", run_id, STUB_DRAFT=str(base / "answer.txt"), STUB_EXIT=exit_code,
                  STUB_CLAUDE_LOG=str(base / "claude.log"))
    env["PATH"] = f"{STUB_COORDINATOR_DIR}{os.pathsep}{env['PATH']}"
    done = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)
    log = base / "claude.log"
    calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return done, [call for call in calls if "settings check" not in call["args"]]


def queued_check(tmp_path, store, run_id):
    """The pr draft the dispatcher asks for, which queues the design check. Returns the new run's ID."""
    done, calls = run_coordinator(tmp_path, run_id, draft_text=APPROVE_DRAFT, gate="pr", name="draft-pr")
    assert done.returncode == 0, done.stderr
    return read_lease(store, FEATURE_ID).data["run_id"], done, calls


def outputs_of(store, run_id, tmp_path):
    """The run's outcome manifest, and its design-check.md from the state archive it uploaded."""
    result = json.loads(store.read(result_key(FEATURE_ID, run_id))[0])
    manifest = download_with_manifest(store, result["outputs"], tmp_path / f"outputs-{run_id}")
    with tarfile.open(tmp_path / f"outputs-{run_id}" / "state.tar.gz") as tar:
        check = io.TextIOWrapper(tar.extractfile(f"review/{FEATURE_ID}/design-check.md")).read()
    return result, manifest, check


def unpacked(tmp_path, check):
    """A folder with design/screens.yaml and the given design-check.md where the pr decision reads them."""
    repo = tmp_path / "unpacked"
    (repo / ".sdd" / "review" / FEATURE_ID).mkdir(parents=True)
    (repo / ".sdd" / "review" / FEATURE_ID / "design-check.md").write_text(check)
    (repo / "design").mkdir()
    (repo / "design" / "screens.yaml").write_text(SCREENS)
    return repo


def test_t167_a_pr_draft_waits_for_the_design_check_which_the_coordinator_queues_first(tmp_path):
    store, run_id = wave_feature_at_pr(tmp_path)

    check_run, done, calls = queued_check(tmp_path, store, run_id)

    assert calls == []   # no draft yet: the check comes first
    assert store.list(draft_key(FEATURE_ID, run_id, "pr")) == []
    lease = read_lease(store, FEATURE_ID).data
    assert (lease["state"], lease["previous_run"], lease["class"]) == ("queued", run_id, "light")
    inputs = json.loads(store.read(f"{input_folder(FEATURE_ID, check_run)}/manifest.json")[0])
    assert (inputs["action"], inputs["stage"]) == ("design-check", "design-check")
    assert (f"sdd-cloud coordinate: {FEATURE_ID}: the design check comes before the pr draft; "
            f"queued run {check_run} (screens S-01)") in done.stdout
    (event,) = [event for event in read_events(store) if event["kind"] == "design-check-queued"]
    assert event["details"] == {"run": check_run, "screens": ["S-01"]}


def test_t167_the_run_writes_each_difference_by_class_and_only_named_classes_block(tmp_path):
    store, run_id = wave_feature_at_pr(tmp_path)
    check_run, _, _ = queued_check(tmp_path, store, run_id)

    done, calls = run_design_check(tmp_path, check_run, answer=TWO_DIFFERENCES)

    assert done.returncode == 0, done.stdout + done.stderr
    (call,) = calls
    assert call["args"][call["args"].index("--tools") + 1] == "Read,Grep,Glob"   # read tools only
    prompt = call["args"][call["args"].index("-p") + 1]
    assert "- S-01: `design/screens/home.png`" in prompt and f"- `{PICTURE}`" in prompt
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    result, manifest, check = outputs_of(store, check_run, tmp_path)
    assert (result["result"], manifest["detail"]) == ("awaiting", "pr")   # still at the same gate
    assert f"Commit checked: {manifest['feature_head']}" in check
    assert (f"| S-01 | {PICTURE} | missing element | yes | The search box above the list is not there. |" in check)
    assert f"| S-01 | {PICTURE} | other | no | The heading wraps one word earlier. |" in check
    assert check.rstrip().endswith("## Blocking differences: 1")


def test_t167_no_pictures_at_all_is_a_blocking_difference_without_asking_claude(tmp_path):
    store, run_id = wave_feature_at_pr(tmp_path, pictures=False)
    check_run, _, _ = queued_check(tmp_path, store, run_id)

    done, calls = run_design_check(tmp_path, check_run)

    assert done.returncode == 0, done.stdout + done.stderr
    assert calls == []
    _, _, check = outputs_of(store, check_run, tmp_path)
    assert "| S-01 | none | no pictures | yes | No pictures of the started system: " in check
    assert check.rstrip().endswith("## Blocking differences: 1")


def test_t167_a_check_that_could_not_run_holds_the_feature_instead_of_a_revise_round(tmp_path):
    store, run_id = wave_feature_at_pr(tmp_path)
    check_run, _, _ = queued_check(tmp_path, store, run_id)

    run_design_check(tmp_path, check_run, exit_code="1")

    _, _, check = outputs_of(store, check_run, tmp_path)
    assert check.rstrip().endswith("## Blocking differences: unknown (the check could not run: Claude Code exited 1)")
    reason = design_check_refusal(unpacked(tmp_path, check), FEATURE_ID)
    assert reason == f"the design check could not run for {FEATURE_ID}: .sdd/review/{FEATURE_ID}/design-check.md says why"
    assert wave_outcome(reason, "pr") == "hold"


def test_t167_after_the_check_the_pr_draft_is_written_and_decided_past_it(tmp_path):
    store, run_id = wave_feature_at_pr(tmp_path)
    check_run, _, _ = queued_check(tmp_path, store, run_id)
    run_design_check(tmp_path, check_run)   # no differences

    done, calls = run_coordinator(tmp_path, check_run, draft_text=APPROVE_DRAFT, gate="pr", name="draft-again")

    assert done.returncode == 0, done.stderr
    assert len(calls) == 1 and store.list(draft_key(FEATURE_ID, check_run, "pr"))   # drafted this time
    assert len([event for event in read_events(store) if event["kind"] == "design-check-queued"]) == 1
    # The stand-in driver's pr pack lists blocking checks, so the decision is a revise round, as at any gate.
    assert f"{FEATURE_ID}: rejected the pr gate as claude-coordinator (the review pack lists blocking checks)" in done.stdout
    _, _, check = outputs_of(store, check_run, tmp_path)
    assert design_check_refusal(unpacked(tmp_path, check), FEATURE_ID) is None   # the check itself lets it pass


def test_t167_a_feature_that_builds_no_screen_is_drafted_at_once(tmp_path):
    store, run_id = wave_feature_at_pr(tmp_path, screens="screens: {S-01: design/screens/home.png}\nfeatures: {F-901: [S-01]}\n")

    _, _, calls = queued_check(tmp_path, store, run_id)

    assert len(calls) == 1 and store.list(draft_key(FEATURE_ID, run_id, "pr"))
    assert not [event for event in read_events(store) if event["kind"] == "design-check-queued"]


def test_t167_the_answer_is_read_from_its_table_only():
    assert read_answer(TWO_DIFFERENCES, 0) == ([
        Difference("S-01", PICTURE, "missing element", "The search box above the list is not there."),
        Difference("S-01", PICTURE, "other", "The heading wraps one word earlier.")], None)
    assert read_answer("Some words first.\n\n" + TABLE, 0) == ([], None)
    assert read_answer("The screens match.", 0) == ([], "its answer has no table of differences")
    assert read_answer(TABLE + "| S-01 | only three | cells |\n", 0) == (
        [], "a row of its table has 3 cells, not 4: | S-01 | only three | cells |")
    assert read_answer(TABLE, 1) == ([], "Claude Code exited 1")
    assert [d.blocking for d in read_answer(TABLE + "| S-01 | p.png | wrong token | x |\n| S-01 | p.png | "
                                            "wrong order or layout | y |\n| S-01 | p.png | missing state | z |\n"
                                            "| S-01 | p.png | looks odd | w |\n", 0)[0]] == [True, True, True, False]
