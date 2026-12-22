"""A build stage ends at once when its agent has stopped for a person (T036 finding 12: the
coordinator's overnight retrospective of 11 Dec 2026, item 2).

F-033's build ran rounds 8 and 9 after its agent had stopped on a refused command; neither round
changed anything. The job now watches a heavy stage while it runs. A new stop note, or an agent's
status block that says "stopped" with nothing changed since the last one, ends the stage the way
Ctrl-C does on the laptop, so Spec Kit records the run as paused and `sdd retry` can resume it.
"""
import os
import time

import pytest
from gitrepo import make_laptop_repo
from test_outcome import load_entrypoint

from sdd_cloud.outcome import Outcome
from sdd_cloud.stop_watch import PersonNeeded, StopWatch

EXCLUDE = ["test-results/"]
NOTE = "governance/stops/2026-12-11-F-033-refused-command.md"

# A stand-in driver: it starts a child (as the driver starts Spec Kit and the agent), writes a stop
# note as an agent would, then waits. On Ctrl-C each process writes "paused" to its marker file.
STAND_IN_DRIVER = """
import os, subprocess, sys, time
from pathlib import Path
CHILD = "import os, sys, time\\ntry:\\n    time.sleep(60)\\nexcept KeyboardInterrupt:\\n    open(os.environ['CHILD_MARKER'], 'w').write('paused')\\n"
child = subprocess.Popen([sys.executable, "-c", CHILD])
if os.environ.get("WRITE_STOP_NOTE"):
    note = Path(os.environ["WORKTREE"]) / os.environ["WRITE_STOP_NOTE"]
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("Blocked: a command needs approval.\\n")
try:
    child.wait(timeout=float(os.environ.get("RUN_SECONDS", "60")))
except KeyboardInterrupt:
    open(os.environ["DRIVER_MARKER"], "w").write("paused")
except subprocess.TimeoutExpired:
    child.kill()
print("stand-in driver done")
"""


@pytest.fixture(scope="module")
def entrypoint():
    return load_entrypoint()


@pytest.fixture
def worktree(tmp_path):
    return make_laptop_repo(tmp_path)[1]


def test_a_new_stop_note_needs_a_person_and_an_earlier_one_does_not(worktree, tmp_path):
    stops = worktree / "governance" / "stops"
    stops.mkdir(parents=True)
    (stops / "2026-12-09-F-033-earlier.md").write_text("an earlier stop\n")
    watch = StopWatch(worktree, {"governance/stops/2026-12-09-F-033-earlier.md"}, tmp_path / "F-033.log", EXCLUDE)
    assert watch.check() is None

    (worktree / NOTE).write_text("Blocked: a command needs approval.\n")

    assert watch.check() == PersonNeeded(f"stop note {NOTE}", NOTE)


def test_an_agent_that_stopped_and_changed_nothing_needs_a_person(worktree, tmp_path):
    log = tmp_path / "F-033.log"
    watch = StopWatch(worktree, set(), log, EXCLUDE)

    log.write_text("[agent_stage] stage=implement\nThis command requires approval\n```\nSTATUS: stopped\nSTAGE: implement\n```\n")

    seen = watch.check()
    assert seen is not None and seen.stop_note is None


def test_an_agent_that_stopped_after_changing_files_lets_the_stage_go_on(worktree, tmp_path):
    log = tmp_path / "F-033.log"
    watch = StopWatch(worktree, set(), log, EXCLUDE)

    (worktree / "app.ts").write_text("export const built = true;\n")
    log.write_text("**STATUS:** stopped\n")

    assert watch.check() is None


@pytest.mark.parametrize("status", ["done", "partial"])
def test_a_done_or_partial_status_lets_the_stage_go_on(worktree, tmp_path, status):
    log = tmp_path / "F-033.log"
    watch = StopWatch(worktree, set(), log, EXCLUDE)

    log.write_text(f"STATUS: {status}\n")

    assert watch.check() is None


def test_a_status_line_still_being_written_is_read_once_it_is_whole(worktree, tmp_path):
    log = tmp_path / "F-033.log"
    watch = StopWatch(worktree, set(), log, EXCLUDE)

    log.write_text("STATUS: sto")
    assert watch.check() is None
    with log.open("a") as more:
        more.write("pped\n")

    assert watch.check() is not None


def stand_in_driver(tmp_path, worktree, **settings):
    driver = tmp_path / "stand-in-driver.py"
    driver.write_text(STAND_IN_DRIVER)
    env = {**os.environ, "WORKTREE": str(worktree), "DRIVER_MARKER": str(tmp_path / "driver-paused"),
           "CHILD_MARKER": str(tmp_path / "child-paused"), **settings}
    return driver, env


def wait_for(path, seconds=10.0):
    deadline = time.monotonic() + seconds
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    return path.exists()


def test_a_heavy_stage_is_interrupted_like_ctrl_c_once_a_stop_note_appears(entrypoint, worktree, tmp_path, monkeypatch):
    monkeypatch.setattr(entrypoint, "WATCH_SECONDS", 0.2)
    driver, env = stand_in_driver(tmp_path, worktree, WRITE_STOP_NOTE=NOTE)
    watch = StopWatch(worktree, set(), tmp_path / "F-033.log", EXCLUDE)
    began = time.monotonic()

    seen = entrypoint.run_stage(tmp_path, env, driver, "run", "F-033", watch)

    assert seen == PersonNeeded(f"stop note {NOTE}", NOTE)
    assert time.monotonic() - began < 30   # not the stand-in's 60 seconds
    assert (tmp_path / "driver-paused").read_text() == "paused"
    assert wait_for(tmp_path / "child-paused")   # Spec Kit, below the driver, gets Ctrl-C too


def test_a_stage_with_no_watch_runs_to_its_end_whatever_it_writes(entrypoint, worktree, tmp_path, monkeypatch):
    monkeypatch.setattr(entrypoint, "WATCH_SECONDS", 0.2)
    driver, env = stand_in_driver(tmp_path, worktree, WRITE_STOP_NOTE=NOTE, RUN_SECONDS="1")

    assert entrypoint.run_stage(tmp_path, env, driver, "run", "F-033", None) is None
    assert not (tmp_path / "driver-paused").exists()


def test_a_stage_ended_early_is_stopped_at_its_step_with_the_stop_note(entrypoint, worktree, tmp_path, monkeypatch):
    inputs = {"feature": "F-033", "class": "heavy",
              "settings": {"worktree_ignored_keep": [], "snapshot_exclude": EXCLUDE}}
    monkeypatch.setattr(entrypoint, "FeatureState", lambda repo, feature, keep: type("F", (), {"worktree": worktree})())
    monkeypatch.setattr(entrypoint, "run_stage", lambda *args: PersonNeeded(f"stop note {NOTE}", NOTE))
    monkeypatch.setattr(entrypoint, "stage_status",
                        lambda *args: {"status": "failed", "detail": "build-rounds:implement:3"})

    outcome, _ = entrypoint.run_and_classify(tmp_path, inputs, {}, tmp_path / "sdd.py", "run", set())

    assert outcome == Outcome("stopped", "build-rounds:implement:3", NOTE)


def test_only_a_heavy_stage_is_watched(entrypoint, worktree, tmp_path, monkeypatch):
    watched = []
    monkeypatch.setattr(entrypoint, "FeatureState", lambda repo, feature, keep: type("F", (), {"worktree": worktree})())
    monkeypatch.setattr(entrypoint, "run_stage", lambda repo, env, driver, action, feature, watch: watched.append(watch))
    monkeypatch.setattr(entrypoint, "stage_status", lambda *args: {"status": "awaiting", "detail": "plan"})
    for stage_class in ("heavy", "light"):
        inputs = {"feature": "F-033", "class": stage_class,
                  "settings": {"worktree_ignored_keep": [], "snapshot_exclude": EXCLUDE}}
        entrypoint.run_and_classify(tmp_path, inputs, {}, tmp_path / "sdd.py", "run", set())

    assert isinstance(watched[0], StopWatch) and watched[1] is None
