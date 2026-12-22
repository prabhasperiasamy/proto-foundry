"""Simulation of the build-rounds proposal (docs/proposals/build-rounds.md; T036, FR-27).

The proposal is a patch to files a person owns: workflows/sdd-feature-governed.yml,
workflows/sdd-revise.yml, tools/sdd.py and sdd-cloud.yaml. These tests apply it to copies of this
branch's files (the same as the base branch's) and check what it does, without changing the files
that live runs use.

The engine tests run the real Spec Kit engine (`specify` on PATH, 0.12.11 as the image pins) on
the patched steps after the tasks gate. Agent steps are swapped for fixtures/stand-in-agent.py, and
the gates and loop checks are the patched driver's own commands. Without `specify` they are skipped.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from conftest import FIXTURES, MODULE_DIR
from driver import FEATURE_ID, REPO_ROOT

from sdd_cloud.actions import choose_action
from sdd_cloud.config import load_config

PATCH = MODULE_DIR / "docs" / "proposals" / "build-rounds.patch"
PATCHED_FILES = ("workflows/sdd-feature-governed.yml", "workflows/sdd-revise.yml", "tools/sdd.py", "sdd-cloud.yaml")
STAND_IN = FIXTURES / "stand-in-agent.py"
ROUND_LIMIT = 5
needs_engine = pytest.mark.skipif(shutil.which("specify") is None, reason="needs the Spec Kit CLI (specify)")


# ---------------------------------------------------------------------------------------- setup
def patch_applies(*options: str) -> bool:
    """Whether `git apply --check` accepts the patch in this checkout (forward, or with --reverse)."""
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=REPO_ROOT,
                          capture_output=True).returncode == 0


def on_the_base() -> bool:
    """Whether the base has this proposal: what the patch adds is in this checkout's own files. The owner applied it on
    10 Dec 2026 (3722cad55c), and the PR80 patch (cffbedce8e) then changed the same files, so the patch text matches
    them neither forward nor in reverse. From then on these tests read the real files (T104)."""
    def has(name: str, text: str) -> bool:
        return text in (REPO_ROOT / name).read_text()
    return (has("workflows/sdd-feature-governed.yml", 'sdd.py" another-round')
            and has("workflows/sdd-revise.yml", "id: build-rounds-r")
            and has("tools/sdd.py", 'add("another-round", cmd_another_round')
            and has("sdd-cloud.yaml", '"retry:build-rounds"'))


@pytest.fixture(scope="module")
def patched(tmp_path_factory) -> Path:
    """Copies of the files the patch changes, with the patch applied. Once a person has applied it
    and the base branch is merged here, the files are already patched and are copied as they are."""
    folder = tmp_path_factory.mktemp("patched")
    for name in (*PATCHED_FILES, "tools/sdd_governed.py"):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO_ROOT / name, folder / name)
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True)
    return folder


def task_list(open_count: int, ticked: int = 0) -> str:
    ticks = ["- [x]"] * ticked + ["- [ ]"] * open_count
    return "# Tasks\n\n" + "".join(f"{box} T{n:03d} Synthetic task {n}\n" for n, box in enumerate(ticks, 1))


@pytest.fixture
def feature(tmp_path, patched):
    """An SDD home with the patched driver, and a feature worktree holding tasks.md."""
    home, project = tmp_path / "home", tmp_path / "project"
    (home / "tools").mkdir(parents=True)
    for name in ("tools/sdd.py", "tools/sdd_governed.py"):
        shutil.copy(patched / name, home / name)
    (home / ".sdd" / "state").mkdir(parents=True)
    (home / ".sdd" / "state" / f"{FEATURE_ID}.json").write_text(
        json.dumps({"id": FEATURE_ID, "number": 1, "worktree": str(project)}))
    (project / ".specify").mkdir(parents=True)
    (project / "specs" / "001-probe-feature").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    return home, project


def write_tasks(project: Path, text: str) -> None:
    (project / "specs" / "001-probe-feature" / "tasks.md").write_text(text)


def tasks_text(project: Path) -> str:
    return (project / "specs" / "001-probe-feature" / "tasks.md").read_text()


def keep_approved_task_list(home: Path, text: str) -> None:
    """What the driver keeps when a person approves the tasks gate (cmd_approve)."""
    kept = home / ".sdd" / "approvals" / FEATURE_ID / "tasks.approved.md"
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(text)


def approve(home: Path, gate: str) -> None:
    """A decision file, as `sdd approve` writes it."""
    decision = home / ".sdd" / "approvals" / FEATURE_ID / f"{gate}.json"
    decision.parent.mkdir(parents=True, exist_ok=True)
    decision.write_text(json.dumps({"decision": "approved", "by": "test-person", "at": "now", "comment": ""}))


def driver(home: Path, project: Path, *args: str) -> subprocess.CompletedProcess:
    """One of the patched driver's workflow commands, run in the worktree as the engine runs it."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("SDD_")}
    env["SDD_HOME"] = str(home)
    return subprocess.run([sys.executable, str(home / "tools" / "sdd.py"), *args], cwd=project,
                          capture_output=True, text=True, env=env)


def rounds_log(project: Path) -> list[str]:
    return (project / ".sdd-verify" / "build-rounds.log").read_text().splitlines()


# ------------------------------------------------------------------------------- engine helpers
def with_stand_ins(steps: list) -> list:
    """The same steps with each agent step replaced by the stand-in, at any depth."""
    swapped = []
    for step in steps:
        if "command" in step or step.get("type") == "prompt":
            step = {"id": step["id"], "type": "shell", "run": f'python3 "{STAND_IN}" {step["id"]}'}
        else:
            step = dict(step)
            for key in ("then", "else", "steps"):
                if isinstance(step.get(key), list):
                    step[key] = with_stand_ins(step[key])
        swapped.append(step)
    return swapped


def stand_in_workflow(patched: Path, name: str, project: Path, first_step: str | None = None) -> Path:
    """The patched workflow from `first_step` on, with stand-ins, written into the worktree."""
    workflow = yaml.safe_load((patched / "workflows" / name).read_text())
    ids = [step["id"] for step in workflow["steps"]]
    workflow["steps"] = with_stand_ins(workflow["steps"][ids.index(first_step) if first_step else 0:])
    target = project / name
    target.write_text(yaml.safe_dump(workflow, sort_keys=False))
    return target


def engine(home: Path, project: Path, plan: dict, *args: str) -> subprocess.CompletedProcess:
    env = {key: value for key, value in os.environ.items() if not key.startswith("SDD_")}
    plan_file, calls_file = project.parent / "plan.json", project.parent / "calls.txt"
    plan_file.write_text(json.dumps(plan))
    env.update(NO_COLOR="1", SDD_HOME=str(home), SDD_STAND_IN_PLAN=str(plan_file), SDD_STAND_IN_CALLS=str(calls_file))
    return subprocess.run(["specify", "workflow", *args], cwd=project, env=env, capture_output=True, text=True)


def build(home, project, patched, plan) -> dict:
    """Run the governed workflow from the build rounds on, as after an approved tasks gate."""
    workflow = stand_in_workflow(patched, "sdd-feature-governed.yml", project, first_step="build-rounds")
    engine(home, project, plan, "run", str(workflow), "-i", f"feature_id={FEATURE_ID}", "-i", "title=Probe",
           "-i", "number=1", "-i", "slug=probe-feature", "-i", "description=A synthetic probe feature.",
           "-i", "manual_gates=convergence,pr")
    return run_state(project)


def resume(home, project, plan, run_id) -> dict:
    engine(home, project, plan, "resume", run_id)
    return run_state(project)


def run_state(project: Path) -> dict:
    (state_file,) = (project / ".specify" / "workflows" / "runs").glob("*/state.json")
    return json.loads(state_file.read_text())


def calls(project: Path) -> list[str]:
    return (project.parent / "calls.txt").read_text().split()


# ------------------------------------------------------------------------- the patch and its shape
def test_build_rounds_the_patch_applies_to_this_branch_or_is_on_the_base():
    assert on_the_base() or patch_applies() or patch_applies("--reverse"), \
        "the base files changed since the patch was made: make it again (docs/proposals/build-rounds.md)"


def nested_steps(steps: list, depth: int = 0):
    """(step, depth) for every step, at any depth."""
    for step in steps:
        yield step, depth
        for key in ("then", "else", "steps"):
            if isinstance(step.get(key), list):
                yield from nested_steps(step[key], depth + 1)


@pytest.mark.parametrize("name", ["sdd-feature-governed.yml", "sdd-revise.yml"])
def test_build_rounds_every_gate_stays_a_top_level_step(patched, name):
    # The driver finds a waiting gate only in a top-level step named gate-<name>, and the engine
    # resumes only a top-level step exactly (the workflow's header).
    steps = yaml.safe_load((patched / "workflows" / name).read_text())["steps"]

    nested_gates = [step["id"] for step, depth in nested_steps(steps)
                    if depth > 0 and (step["id"].startswith("gate-") or step.get("type") == "gate")]
    assert nested_gates == []


@pytest.mark.parametrize("name, loops", [("sdd-feature-governed.yml", ["build-rounds", "build-rounds-2"]),
                                         ("sdd-revise.yml", ["build-rounds-r"])])
def test_build_rounds_every_loop_stops_at_five_rounds_on_its_own_round_check(patched, name, loops):
    steps = yaml.safe_load((patched / "workflows" / name).read_text())["steps"]

    found = {step["id"]: step for step, _ in nested_steps(steps) if step.get("type") == "do-while"}
    # The proposal's loops, and on the base any later one (PR80's build-rounds-3), each held to the same rule (T104).
    assert set(loops) <= set(found) and (on_the_base() or sorted(found) == sorted(loops))
    for loop in found.values():
        check = loop["steps"][-1]
        assert loop["max_iterations"] == ROUND_LIMIT
        assert check["id"].startswith("another-round") and "sdd.py\" another-round" in check["run"]
        assert loop["condition"] == f"{{{{ steps.{check['id']}.output.exit_code == 0 }}}}"


def test_build_rounds_every_stage_the_patched_workflow_can_reach_has_a_class(patched):
    # As test_stage_classes.py, plus the names the engine gives a loop's later rounds.
    config = load_config(patched / "sdd-cloud.yaml")
    steps = yaml.safe_load((patched / "workflows" / "sdd-feature-governed.yml").read_text())["steps"]
    details = []
    for step, _ in nested_steps(steps):
        if not step["id"].startswith("gate-"):
            details.append(step["id"])
        if step.get("type") == "do-while":
            details += [f"{step['id']}:{child['id']}:1" for child in step["steps"]]

    row = {"id": FEATURE_ID, "status": "failed", "detail": ""}
    classes = {detail: choose_action({**row, "detail": detail}, config).stage_class for detail in details}
    assert classes["build-rounds:implement:1"] == "heavy" and classes["another-round-2"] == "heavy"


# --------------------------------------------------------------------- `sdd another-round`, alone
def test_build_rounds_another_round_runs_while_a_round_ticks_tasks(feature):
    home, project = feature
    write_tasks(project, task_list(open_count=6, ticked=2))

    first = driver(home, project, "another-round", FEATURE_ID)
    second = driver(home, project, "another-round", FEATURE_ID)

    assert first.returncode == 0 and "round 1: ticked 2, tasks 2/8 done -> another round" in first.stdout
    assert second.returncode == 1 and "round 2: ticked 0, tasks 2/8 done -> stop: this round ticked no task" in second.stdout
    assert len(rounds_log(project)) == 2


def test_build_rounds_another_round_stops_when_every_task_is_ticked(feature):
    home, project = feature
    write_tasks(project, task_list(open_count=0, ticked=4))

    result = driver(home, project, "another-round", FEATURE_ID)

    assert result.returncode == 1 and "tasks 4/4 done -> stop: every task is ticked" in result.stdout


def test_build_rounds_the_convergence_pack_says_which_tasks_are_open_and_why_the_build_stopped(feature):
    home, project = feature
    approved = task_list(open_count=5)
    keep_approved_task_list(home, approved)
    write_tasks(project, approved.replace("- [ ] T001", "- [x] T001") + "\n## Phase 9: Convergence\n\n- [ ] T006 Added\n")
    (project / ".sdd-verify").mkdir()
    (project / ".sdd-verify" / "build-rounds.log").write_text(
        "".join(f"2026-12-10T00:00:0{n}+00:00 round {n}: ticked 1, tasks 1/5 done -> another round\n" for n in range(1, 6)))

    gate = driver(home, project, "gate", FEATURE_ID, "convergence", "--manual", "convergence")

    pack = (home / ".sdd" / "review" / FEATURE_ID / "convergence.md").read_text()
    assert gate.returncode == 10
    assert ("5 task(s) open (4 approved at the tasks gate that the build rounds did not finish, 1 added by converge)"
            in pack)
    assert "## Build rounds" in pack and "The last build stopped at its round limit with tasks still open." in pack


# --------------------------------------------------------------------- the real engine, patched
@needs_engine
def test_build_rounds_repeat_until_every_task_is_ticked(feature, patched):
    home, project = feature
    write_tasks(project, task_list(open_count=7))

    state = build(home, project, patched, {"implement": [3, 3, 3]})

    assert (state["status"], state["current_step_id"]) == ("failed", "gate-pr")   # a person decides the pr gate
    assert calls(project) == ["implement", "implement", "implement", "converge", "review-pr"]
    assert rounds_log(project)[-1].endswith("tasks 7/7 done -> stop: every task is ticked")


@needs_engine
def test_build_rounds_a_round_that_ticks_nothing_sends_the_feature_to_a_person(feature, patched):
    home, project = feature
    write_tasks(project, task_list(open_count=10))
    keep_approved_task_list(home, task_list(open_count=10))

    state = build(home, project, patched, {"implement": [2, 0], "converge": [1]})

    assert (state["status"], state["current_step_id"]) == ("failed", "gate-convergence")
    assert calls(project) == ["implement", "implement", "converge"]
    pack = (home / ".sdd" / "review" / FEATURE_ID / "convergence.md").read_text()
    assert "9 task(s) open (8 approved at the tasks gate that the build rounds did not finish, 1 added by converge)" in pack
    assert "-> stop: this round ticked no task" in pack


@needs_engine
def test_build_rounds_the_build_stops_after_five_rounds(feature, patched):
    home, project = feature
    write_tasks(project, task_list(open_count=20))

    state = build(home, project, patched, {"implement": [1] * 9})

    assert state["current_step_id"] == "gate-convergence"
    assert calls(project).count("implement") == ROUND_LIMIT
    assert "The last build stopped at its round limit" in (home / ".sdd" / "review" / FEATURE_ID / "convergence.md").read_text()


@needs_engine
def test_build_rounds_round_two_builds_what_the_convergence_gate_approved_in_rounds(feature, patched):
    home, project = feature
    write_tasks(project, task_list(open_count=6))
    plan = {"implement": [2, 0], "converge": [2], "implement-2": [3, 3]}
    state = build(home, project, patched, plan)
    assert state["current_step_id"] == "gate-convergence"

    approve(home, "convergence")
    state = resume(home, project, plan, state["run_id"])

    assert state["current_step_id"] == "gate-pr"
    assert calls(project) == ["implement", "implement", "converge",
                              "implement-2", "implement-2", "converge-2", "review-pr"]
    assert "- [ ]" not in tasks_text(project)


@needs_engine
def test_build_rounds_a_step_that_fails_in_a_later_round_retries_its_loop_in_the_heavy_class(feature, patched):
    home, project = feature
    write_tasks(project, task_list(open_count=9))
    plan = {"implement": [3, 0, 3, 3], "fail": ["implement:2"]}

    state = build(home, project, patched, plan)
    assert (state["status"], state["current_step_id"]) == ("failed", "build-rounds:implement:1")
    choice = choose_action({"id": FEATURE_ID, "status": "failed", "detail": state["current_step_id"]},
                           load_config(patched / "sdd-cloud.yaml"))
    assert (choice.action, choice.stage, choice.stage_class) == ("retry", "retry:build-rounds", "heavy")

    state = resume(home, project, plan, state["run_id"])

    assert state["current_step_id"] == "gate-pr"
    assert calls(project).count("implement") == 4
    assert [line.split(": ", 1)[1] for line in rounds_log(project)] == [
        "ticked 3, tasks 3/9 done -> another round",
        "ticked 3, tasks 6/9 done -> another round",
        "ticked 3, tasks 9/9 done -> stop: every task is ticked"]


@needs_engine
@pytest.mark.parametrize("gate, builds", [("pr", True), ("spec", False)])
def test_build_rounds_a_rejected_pr_gate_builds_the_open_tasks(feature, patched, gate, builds):
    home, project = feature
    write_tasks(project, task_list(open_count=5, ticked=2))
    workflow = stand_in_workflow(patched, "sdd-revise.yml", project)

    engine(home, project, {"implement-r": [2, 2, 1]}, "run", str(workflow), "-i", f"feature_id={FEATURE_ID}",
           "-i", f"gate={gate}", "-i", "feedback_file=feedback.md")

    assert run_state(project)["status"] == "completed"
    if builds:
        assert calls(project) == ["apply", "implement-r", "implement-r", "implement-r", "review-again"]
        assert "- [ ]" not in tasks_text(project)
    else:
        assert calls(project) == ["apply", "review-again"]
