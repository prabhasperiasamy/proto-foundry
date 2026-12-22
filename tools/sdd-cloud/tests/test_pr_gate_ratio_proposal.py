"""No pr gate below 80% of tasks ticked (DEC-SDDC-PR80-01, the product owner's OK of 11 Dec 2026; the
coordinator's overnight retrospective, item 6). The change is to the driver and the governed workflow,
which are the owner's to change, so it is a patch (docs/proposals/pr-gate-task-ratio.patch). These
tests apply it to a copy of the driver and the workflow, and run the driver's commands on a test feature.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest
import yaml
from conftest import MODULE_DIR
from driver import FEATURE_ID, REPO_ROOT
from test_round_trip import CONFIG, feature_at_approved_spec

PATCH = MODULE_DIR / "docs" / "proposals" / "pr-gate-task-ratio.patch"
WORKFLOW = "workflows/sdd-feature-governed.yml"
FEATURE_DIR = "specs/001-probe-feature"
OWNER = "owner-login"   # a synthetic GitHub login


def patch_applies(*options: str) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=REPO_ROOT,
                          capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def patched(tmp_path_factory):
    """A copy of the driver's folder and the governed workflow, with the patch applied (or as they are,
    once the owner has applied it)."""
    folder = tmp_path_factory.mktemp("driver")
    shutil.copytree(REPO_ROOT / "tools", folder / "tools", ignore=shutil.ignore_patterns("sdd-cloud", "__pycache__"))
    (folder / "workflows").mkdir()
    shutil.copy(REPO_ROOT / WORKFLOW, folder / WORKFLOW)
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True)
    return folder


def feature_with_tasks(tmp_path, ticked: int, total: int):
    """A started test feature whose tasks.md has `ticked` of `total` tasks ticked. Returns (home, worktree)."""
    home, worktree = feature_at_approved_spec(tmp_path / "laptop")
    write_tasks(worktree, ticked, total)
    return home, worktree


def write_tasks(worktree, ticked: int, total: int) -> None:
    lines = [f"- [{'x' if number <= ticked else ' '}] T{number:03d} [FR-01] task {number}" for number in range(1, total + 1)]
    (worktree / FEATURE_DIR / "tasks.md").write_text("\n".join(lines) + "\n")


def sdd(patched, home, *args, cwd=None):
    """One command of the patched driver, as the workflow (cwd: the worktree) or a person (cwd: home) runs it."""
    env = {**os.environ, "SDD_HOME": str(home), "SDD_MANIFEST": str(home / CONFIG.manifest)}
    return subprocess.run([sys.executable, str(patched / "tools" / "sdd.py"), *args], cwd=cwd or home, env=env,
                          capture_output=True, text=True)


def test_the_patch_applies_to_this_branch_or_is_already_applied():
    assert patch_applies() or patch_applies("--reverse")


@pytest.mark.parametrize("ticked, total, passes", [(7, 10, False), (8, 10, True), (10, 10, True), (0, 0, False)])
def test_open_tasks_at_least_80_counts_every_task(patched, tmp_path, ticked, total, passes):
    home, worktree = feature_with_tasks(tmp_path, ticked, total)

    done = sdd(patched, home, "open-tasks", FEATURE_ID, "--at-least", "80", cwd=worktree)

    assert (done.returncode == 0) is passes, done.stdout + done.stderr


def test_open_tasks_without_the_option_still_needs_every_task(patched, tmp_path):
    home, worktree = feature_with_tasks(tmp_path, 8, 10)

    assert sdd(patched, home, "open-tasks", FEATURE_ID, cwd=worktree).returncode == 1


def test_below_80_the_pr_ready_step_fails_and_says_what_to_do(patched, tmp_path):
    home, worktree = feature_with_tasks(tmp_path, 7, 10)

    done = sdd(patched, home, "pr-ready", FEATURE_ID, cwd=worktree)

    assert done.returncode == 1
    assert "NO PR GATE" in done.stdout and "7 of 10" in done.stdout
    assert f"sdd pr-ready {FEATURE_ID} --below-80" in done.stdout and f"sdd retry {FEATURE_ID}" in done.stdout
    assert "NO PR GATE" in (home / ".sdd" / "logs" / f"{FEATURE_ID}.log").read_text()


def test_at_80_the_pr_ready_step_passes(patched, tmp_path):
    home, worktree = feature_with_tasks(tmp_path, 8, 10)

    assert sdd(patched, home, "pr-ready", FEATURE_ID, cwd=worktree).returncode == 0


def test_a_recorded_reason_lets_the_gate_open_below_80(patched, tmp_path):
    home, worktree = feature_with_tasks(tmp_path, 7, 10)
    reason = "T008 to T010 wait for a person: the owner's sandbox tenant"

    recorded = sdd(patched, home, "pr-ready", FEATURE_ID, "--below-80", "-m", reason, "--by", OWNER)

    assert recorded.returncode == 0, recorded.stdout + recorded.stderr
    record = json.loads((home / ".sdd" / "approvals" / FEATURE_ID / "pr-ready.json").read_text())
    assert record["by"] == OWNER and record["comment"] == reason and (record["ticked"], record["total"]) == (7, 10)
    assert sdd(patched, home, "pr-ready", FEATURE_ID, "--accepted", cwd=worktree).returncode == 0
    assert sdd(patched, home, "pr-ready", FEATURE_ID, cwd=worktree).returncode == 0


def test_a_reason_is_required(patched, tmp_path):
    home, _ = feature_with_tasks(tmp_path, 7, 10)

    assert sdd(patched, home, "pr-ready", FEATURE_ID, "--below-80", "--by", OWNER).returncode != 0
    assert not (home / ".sdd" / "approvals" / FEATURE_ID / "pr-ready.json").exists()


def test_a_record_for_another_task_list_does_not_count(patched, tmp_path):
    home, worktree = feature_with_tasks(tmp_path, 7, 10)
    sdd(patched, home, "pr-ready", FEATURE_ID, "--below-80", "-m", "held for a person", "--by", OWNER)
    write_tasks(worktree, 7, 12)   # converge added two tasks since

    assert sdd(patched, home, "pr-ready", FEATURE_ID, "--accepted", cwd=worktree).returncode == 1
    assert sdd(patched, home, "pr-ready", FEATURE_ID, cwd=worktree).returncode == 1


def step_ids(steps) -> list:
    return [step["id"] for step in steps]


def all_ids(steps) -> list:
    found = []
    for step in steps:
        found.append(step["id"])
        for key in ("steps", "then", "else"):
            found += all_ids(step.get(key) or [])
    return found


def test_the_workflow_builds_a_third_time_before_the_pr_review(patched):
    workflow = yaml.safe_load((patched / WORKFLOW).read_text())
    top = step_ids(workflow["steps"])

    assert top.index("round2") < top.index("round3-needed") < top.index("round3") < top.index("review-pr") < top.index("gate-pr")
    steps = {step["id"]: step for step in workflow["steps"]}
    assert "--at-least 80" in steps["round3-needed"]["run"]
    assert step_ids(steps["round3"]["then"]) == ["below-80-accepted", "round3-build", "pr-ready"]
    pr_ready = steps["round3"]["then"][2]
    assert "pr-ready" in pr_ready["run"] and not pr_ready.get("continue_on_error")
    rounds = steps["round3"]["then"][1]["then"][0]
    assert step_ids(rounds["steps"]) == ["implement-3", "verify-3", "repair-3", "another-round-3"]
    implement_2 = steps["round2"]["then"][0]["steps"][0]
    assert rounds["steps"][0]["input"] == implement_2["input"]   # the same instructions as round 2
    ids = all_ids(workflow["steps"])
    assert len(ids) == len(set(ids))


# The engine's part (Spec Kit 0.12.11), on a shell-only copy of the block --------------------------

PROBE = """schema_version: "1.0"
workflow: {id: "pr80-probe", name: "pr-ready probe", version: "1.0.0"}
requires: {speckit_version: ">=0.12.0"}
steps:
  - {id: round3-needed, type: shell, continue_on_error: true, run: 'test "$(cat pct)" -ge 80'}
  - id: round3
    type: if
    condition: "{{ steps.round3-needed.output.exit_code != 0 }}"
    then:
      - {id: below-80-accepted, type: shell, continue_on_error: true, run: 'test -f accepted'}
      - id: round3-build
        type: if
        condition: "{{ steps.below-80-accepted.output.exit_code != 0 }}"
        then:
          - id: build-rounds-3
            type: do-while
            max_iterations: 3
            condition: "{{ steps.another-round-3.output.exit_code == 0 }}"
            steps:
              - {id: implement-3, type: shell, run: 'echo round >> rounds.log'}
              - {id: another-round-3, type: shell, continue_on_error: true, run: 'test "$(wc -l < rounds.log)" -lt 2'}
      - {id: pr-ready, type: shell, run: 'test "$(cat pct)" -ge 80 || test -f accepted'}
  - {id: review-pr, type: shell, run: 'echo reviewed > reviewed.txt'}
"""


def engine_run(project, *args):
    subprocess.run(["specify", "workflow", *args], cwd=project, capture_output=True, text=True, timeout=120)
    (state,) = (project / ".specify" / "workflows" / "runs").glob("*/state.json")
    data = json.loads(state.read_text())
    rounds = len((project / "rounds.log").read_text().splitlines()) if (project / "rounds.log").exists() else 0
    return data, rounds


@pytest.mark.skipif(shutil.which("specify") is None, reason="needs the Spec Kit CLI")
@pytest.mark.parametrize("between, more_rounds", [("accepted", 0), ("built", 1)])
def test_the_engine_fails_at_pr_ready_and_a_retry_builds_again_unless_accepted(tmp_path, between, more_rounds):
    project = tmp_path / between
    (project / ".specify").mkdir(parents=True)
    (project / "probe.yml").write_text(PROBE)
    (project / "pct").write_text("50\n")

    first, rounds = engine_run(project, "run", str(project / "probe.yml"))
    assert (first["status"], first["current_step_id"], rounds) == ("failed", "pr-ready", 2)
    assert not (project / "reviewed.txt").exists()   # no pr review, so no pr gate
    if between == "accepted":
        (project / "accepted").write_text("held for a person\n")
    else:
        (project / "pct").write_text("85\n")

    resumed, after = engine_run(project, "resume", first["run_id"])

    assert resumed["status"] == "completed" and (project / "reviewed.txt").exists()
    assert after - rounds == more_rounds
