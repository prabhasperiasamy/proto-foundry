"""T040 (spec FR-32): does `specify workflow resume` continue a run whose process was killed in
the middle of a step?

A real Spec Kit workflow (the `specify` on PATH, 0.12.11 as the image pins) runs three shell steps;
the second stands in for a long agent step. The process is killed while that step runs, then the
run is resumed. The result decides whether a retry may start from the newest checkpoint
(implementation-notes.md, "T040").

Observed: no. A killed run's state still says `running`, and `resume` takes only a `paused` or
`failed` run. Marked `failed` by hand, it runs the killed step again from its start. So a retried
stage starts from the stage's inputs, as now. If a later Spec Kit changes this, this test fails and
says so.
"""
import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(shutil.which("specify") is None, reason="needs the Spec Kit CLI (specify)")

WORKFLOW = """\
schema_version: "1.0"
workflow:
  id: "resume-probe"
  name: "Kill a run in the middle of a step, then resume it (T040)"
  version: "1.0.0"
requires:
  speckit_version: ">=0.12.0"
steps:
  - id: one
    type: shell
    run: "echo one >> one.txt"
  - id: two
    type: shell
    # Long only the first time, so the kill lands inside it and the step run again is quick.
    run: "echo started >> two.txt && if [ ! -f slept ]; then touch slept && sleep 60; fi && echo finished >> two.txt"
    timeout: 120
  - id: three
    type: shell
    run: "echo three >> three.txt"
"""
STARTED_LIMIT_SECONDS = 60


def specify(project, *args, wait=True):
    env = {**os.environ, "NO_COLOR": "1"}
    if wait:
        return subprocess.run(["specify", "workflow", *args], cwd=project, env=env, capture_output=True, text=True)
    return subprocess.Popen(["specify", "workflow", *args], cwd=project, env=env, start_new_session=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run_state(project):
    (state_file,) = (project / ".specify" / "workflows" / "runs").glob("*/state.json")
    return state_file, json.loads(state_file.read_text())


def test_t040_a_run_killed_mid_step_cannot_be_resumed_and_a_failed_one_redoes_the_step(tmp_path):
    project = tmp_path / "project"
    (project / ".specify").mkdir(parents=True)
    (project / "resume-probe.yml").write_text(WORKFLOW)

    running = specify(project, "run", "resume-probe.yml", wait=False)
    deadline = time.monotonic() + STARTED_LIMIT_SECONDS
    while not (project / "two.txt").exists() and time.monotonic() < deadline:
        time.sleep(0.2)
    assert (project / "two.txt").exists(), "step two never started"
    os.killpg(running.pid, signal.SIGKILL)   # the job's container dying, as Cloud Run ends a task
    running.wait()

    state_file, state = run_state(project)
    assert state["status"] == "running" and state["current_step_id"] == "two"

    refused = specify(project, "resume", state["run_id"])
    assert refused.returncode != 0
    assert "Cannot resume" in refused.stdout + refused.stderr

    state["status"] = "failed"               # what a retry from the checkpoint would have to do
    state_file.write_text(json.dumps(state))
    resumed = specify(project, "resume", state["run_id"])
    assert resumed.returncode == 0, resumed.stdout + resumed.stderr
    assert (project / "two.txt").read_text().splitlines() == ["started", "started", "finished"]   # step two again
    assert (project / "one.txt").read_text().splitlines() == ["one"]                             # step one kept
    assert (project / "three.txt").read_text().splitlines() == ["three"]
