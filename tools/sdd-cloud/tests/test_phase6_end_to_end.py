"""Phase 6 end to end, simulated (spec SC-11 to SC-14, FR-64 to FR-77; tasks T133).

A sample repository with no features.yml, no DLG-001 and no constitution yet. One intent file goes
in, and the first wave's feature comes out at its pr gate, is landed, and its replanning runs:

1. `sdd-cloud intake`; the intake job, with a stand-in Claude that drafts, awaits G0.
2. `pull I-<id>`. A stand-in for the owner moves the drafts into place, keeps DLG-001 naming the
   new waves, and records G0 (acts 1 and 3). It commits, pushes and runs `sync-base`.
3. The starter starts C-0; its step job stops at the constitution gate. The owner approves it
   (act 2); the finish run; `pull C-0`; `land C-0` (act 5).
4. The starter starts F-900, the first wave's feature (DLG-001 names its wave). It runs to its pr
   gate in step jobs, the coordinator approving spec, plan and tasks in delegated mode. The build
   round ticks every task, so the convergence gate has nothing to approve.
5. `pull --at-pr-gate`; the owner approves the pr gate (act 4) and lands it (act 5).
6. The starter starts R-F-900, the replanning, which runs in the cloud. With nothing to amend, its
   gate approves itself and the run ends.

Landing R-F-900 is not in this test: it closes wave W1, and until driver change DR2 is applied
the driver then starts the wave's own replanning on the laptop. test_defer_wave_replan_proposal.py
goes on from here on the patched driver: R-W1 runs in the cloud and the owner lands it (T141).

The test plays the dispatcher: it runs each queued job itself, in order, against the folder bucket.

**What it checks (SC-11):**
- The only human acts are the five of FR-64. The stand-in records each one as it acts, and the
  laptop's own audit trail shows the same two gate approvals and nothing else from a person.
- The coordinator made the other approvals (spec, plan, tasks), in the cloud.
- No laptop process started a stage: the laptop's audit trail has no `start` of a workflow. Each
  stage ran in a cloud job. The one workflow step the laptop ran is `finish`, a shell commit with no
  agent, when `land` finished the feature the owner approved at pr with `--no-run`.

**Not covered here:** the sample is not governed (it has no check_gate.py), so the starter does not
check G0 itself. The owner's real run (T134) does, on the real sample repository and bucket.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest
from conftest import FIXTURES
from driver import DRIVER, FEATURE_ID, driver_env, make_sdd_home
from gitrepo import BASE_BRANCH, git
from test_coordinate import STUB_COORDINATOR_DIR
from test_delegated import APPROVE_DRAFT
from test_intake import write_intent
from test_round_trip import ENTRYPOINT, job_env

from sdd_cloud.agent_context import AGENT_SESSION_VARIABLE
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import decide, intake, pull, pull_at_pr_gate
from sdd_cloud.config import load_config
from sdd_cloud.events import read_events
from sdd_cloud.land import land
from sdd_cloud.lease import read_lease
from sdd_cloud.lease_commands import copy_missing_leases
from sdd_cloud.layout import result_key
from sdd_cloud.nightly import sync_base
from sdd_cloud.starter import start_pass

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

STUB_INTAKE_DIR = FIXTURES / "stub-claude-intake"
REMOTE = "origin"
C0 = "C-0"
REPLAN = f"R-{FEATURE_ID}"
RECORD = "governance/decisions/agent-delegation.yaml"
SETTINGS = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text() + (
    f"coordination: {{mode: delegated, features_from: {RECORD}}}\n"
    "auto_start: {enabled: true, waves: [W1], max_running: 1}\n")

# What the stand-in Claude drafts from the intent. Synthetic. The constitution needs the mission.
DRAFTS = {
    "features.yml": """\
project:
  mission: A synthetic mission for the phase 6 end-to-end test.
  tech_stack: Python and git.
  standards: Simple code that a person can read.
defaults:
  gate_policy: {medium: [spec, plan, tasks, convergence, pr]}
waves:
  - {id: W1, name: First wave}
  - {id: W2, name: Second wave}
features:
  - {id: F-900, title: Probe feature, wave: W1, description: A synthetic probe feature for the sdd-cloud tests.}
  - {id: F-901, title: Second probe, wave: W2, description: A synthetic probe feature.}
""",
    # FR-76: the draft names exactly the new waves; the sample had none.
    "agent-delegation.yaml": ('id: DLG-001\ndelegate_github: "claude-coordinator"\nexpires: "2099-12-31"\n'
                              "features_named: []\nwaves_named: [W1, W2]\n"),
    "G0-pack.md": "**Ready for review**\n\n# G0 pack (draft)\n",
    "baseline/BASELINE-MANIFEST.md": "# Baseline manifest (draft)\n",
    "baseline/business-intent.md": "# Business intent (draft)\n",
}
# Where the owner moves each draft (the places `pull I-<id>` prints).
PLACES = {"features.yml": "features.yml", "agent-delegation.yaml": RECORD,
          "G0-pack.md": "governance/packs/baseline/G0-pack.md",
          "baseline/BASELINE-MANIFEST.md": "governance/baseline/BASELINE-MANIFEST.md",
          "baseline/business-intent.md": "governance/baseline/business-intent.md"}
G0_RECORD = "governance/approvals/project/G0.yaml"


class Flow:
    """The sample repository, its remote, the folder bucket, and the human acts so far."""

    def __init__(self, tmp_path, driver=DRIVER):
        self.tmp = tmp_path
        self.driver = driver   # the driver the laptop and the jobs run (a patched copy for a proposal)
        self.home = make_sdd_home(tmp_path / "laptop")
        git(self.home, "rm", "-q", "features.yml")   # nothing is planned yet
        (self.home / "sdd-cloud.yaml").write_text(SETTINGS)
        git(self.home, "add", "-A")
        git(self.home, "commit", "-q", "-m", "a sample repository with sdd-cloud settings and no features")
        (self.home / ".sdd" / "state" / f"{C0}.json").unlink()   # no constitution yet
        self.remote = tmp_path / "remote.git"
        git(tmp_path, "init", "-q", "--bare", "-b", BASE_BRANCH, str(self.remote))
        git(self.home, "remote", "add", REMOTE, str(self.remote))
        git(self.home, "push", "-q", "-u", REMOTE, BASE_BRANCH)
        self.config = load_config(self.home / "sdd-cloud.yaml")
        self.store = FolderObjectStore(tmp_path / "bucket")
        self.acts = []
        self.jobs = 0

    # The cloud, as the dispatcher would run it ----------------------------------------------------

    def job(self, run_for, kind="step", path_first=(), **settings):
        """Run the job's entrypoint for the run the cloud holds or queued for `run_for`."""
        self.jobs += 1
        folder = self.tmp / "jobs" / f"{self.jobs:02d}-{run_for}-{kind}"
        folder.mkdir(parents=True)
        run_id = read_lease(self.store, run_for).data["run_id"]
        env = job_env(folder, self.tmp / "bucket", run_id, SDD_FEATURE=run_for, SDD_JOB_KIND=kind,
                      CLOUD_RUN_EXECUTION=f"sdd-{kind}-{self.jobs:02d}",
                      SDD_PACKAGE_DIR=str(self.driver.parents[1]), **settings)
        env["PATH"] = os.pathsep.join([*(str(place) for place in path_first), env["PATH"]])
        done = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)
        assert done.returncode == 0, done.stdout + done.stderr
        return run_id

    def step(self, run_for, **settings):
        """A stage, with the stand-in Spec Kit writing each gate's review pack through the driver."""
        run_id = self.job(run_for, **{"SDD_STUB_DRIVER": str(self.driver), **settings})
        return self.outcome(run_for, run_id)

    def coordinator_approves(self, gate):
        """The coordinator job drafts `approve` for F-900's gate, and delegated mode records it."""
        folder = self.tmp / f"draft-{gate}"
        folder.mkdir()
        (folder / "draft.txt").write_text(APPROVE_DRAFT)
        self.job(FEATURE_ID, kind="coordinate", path_first=[STUB_COORDINATOR_DIR], SDD_GATE=gate,
                 STUB_DRAFT=str(folder / "draft.txt"), STUB_CLAUDE_LOG=str(folder / "claude.log"),
                 STUB_REVIEW_PACK=f".sdd/review/{FEATURE_ID}/{gate}.md", STUB_WORKTREE=f".sdd/worktrees/{FEATURE_ID}")
        refused = [event["details"].get("reason") for event in read_events(self.store)
                   if event["kind"] == "delegation-refused"]
        assert read_lease(self.store, FEATURE_ID).data["state"] == "queued", f"the {gate} gate was refused: {refused}"

    def starter(self):
        number = self.jobs = self.jobs + 1
        return start_pass(self.store, self.tmp / "jobs" / f"{number:02d}-starter", f"sdd-start-{number:02d}",
                          config=self.config, driver=self.driver)

    def outcome(self, run_for, run_id):
        result = json.loads(self.store.read(result_key(run_for, run_id))[0])
        return json.loads(self.store.read(f"{result['outputs']}/manifest.json")[0])["result_text"]

    # The owner, on the laptop ---------------------------------------------------------------------

    def act(self, number, what):
        self.acts.append((number, what))

    def terminal(self):
        """The owner's own terminal: no agent session."""
        env = driver_env(self.home)
        env.pop(AGENT_SESSION_VARIABLE, None)
        return env

    def land(self, run_id):
        land(self.home, run_id, self.config, self.store, self.driver, lambda question: True, environ=self.terminal())
        self.act(5, f"merge and push {run_id}")


def to_the_first_replanning(flow):
    """Steps 1 to 6 above: from the intent file to R-F-900 finished in the cloud."""
    tmp_path, home, store, driver = flow.tmp, flow.home, flow.store, flow.driver

    # 1. Intake ----------------------------------------------------------------------------------
    said = intake(home, write_intent(tmp_path), flow.config, store, runner=None)
    intake_id = said.split(":")[0]
    writes = tmp_path / "claude-writes"
    for name, text in DRAFTS.items():
        path = writes / "drafts" / "intake" / intake_id.removeprefix("I-") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    run_id = flow.job(intake_id, path_first=[STUB_INTAKE_DIR], STUB_INTAKE_WRITES=str(writes),
                      STUB_CLAUDE_LOG=str(tmp_path / "intake-claude.jsonl"))
    assert flow.outcome(intake_id, run_id) == "awaiting g0"

    # 2. Drafts back; G0 and DLG-001 (acts 1 and 3) ------------------------------------------------
    report = pull(home, intake_id, flow.config, store, driver)
    assert "Your next steps" in report
    drafts = home / ".sdd" / "worktrees" / intake_id / "drafts" / "intake" / intake_id.removeprefix("I-")
    for name, place in PLACES.items():
        (home / place).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(drafts / name, home / place)
    flow.act(3, "DLG-001 names the waves W1 and W2, as drafted")
    (home / G0_RECORD).parent.mkdir(parents=True)
    (home / G0_RECORD).write_text("gate: G0\ndecision: approved\nby: test.person\n")
    flow.act(1, "G0")
    git(home, "add", "--", *PLACES.values(), G0_RECORD)
    git(home, "commit", "-q", "-m", "the baseline, features.yml and DLG-001 from the intake; G0 approved")
    git(home, "push", "-q", REMOTE, BASE_BRANCH)
    sync_base(home, flow.config, store)

    # 3. The constitution (acts 2 and 5) ---------------------------------------------------------
    assert flow.starter().started == [f"{C0}: started as run {read_lease(store, C0).data['run_id']} (constitution)"]
    assert flow.step(C0) == "awaiting constitution"
    copy_missing_leases(home, store)   # what every sdd-cloud command does first
    decide(home, C0, "approve", "constitution", flow.config, store, driver, environ={})
    flow.act(2, "the constitution gate")
    assert flow.step(C0) == "done"
    pull(home, C0, flow.config, store, driver)
    flow.land(C0)

    # 4. The first wave, to its pr gate ------------------------------------------------------------
    started = flow.starter().started
    assert [line.split(":")[0] for line in started] == [FEATURE_ID]   # W2 is not in auto_start.waves
    assert flow.step(FEATURE_ID) == "awaiting spec"
    # The build round ticks every task, so the convergence gate has nothing to approve and the run
    # goes on to the pr gate, as the driver does (tools/sdd.py, cmd_gate).
    for gate, next_gate in (("spec", "plan"), ("plan", "tasks"), ("tasks", "pr")):
        flow.coordinator_approves(gate)
        assert flow.step(FEATURE_ID) == f"awaiting {next_gate}"

    # 5. The pr review and land (acts 4 and 5) ----------------------------------------------------
    assert f"{FEATURE_ID}: awaiting pr" in pull_at_pr_gate(home, flow.config, store, driver)
    decide(home, FEATURE_ID, "approve", "pr", flow.config, store, driver, no_run=True, environ={})
    flow.act(4, "the pr gate")
    flow.land(FEATURE_ID)

    # 6. Replanning, in the cloud ----------------------------------------------------------------
    assert [line.split(":")[0] for line in flow.starter().started] == [REPLAN]
    # Nothing to amend, so the replan gate approves itself (the driver's policy) and the run ends.
    assert flow.step(REPLAN) == "done"


def test_sc11_one_intent_file_leads_to_the_first_wave_at_its_pr_gate_with_only_the_five_human_acts(tmp_path):
    flow = Flow(tmp_path)
    home, store = flow.home, flow.store
    to_the_first_replanning(flow)

    # What SC-11 counts ----------------------------------------------------------------------------
    assert sorted({number for number, _ in flow.acts}) == [1, 2, 3, 4, 5]
    assert len(flow.acts) == 6   # land twice: C-0 and F-900

    laptop_trail = [json.loads(line) for line in (home / ".sdd" / "audit.jsonl").read_text().splitlines()]
    approvals = [(event["feature"], event["gate"]) for event in laptop_trail if event["event"] == "approved"]
    assert approvals == [(C0, "constitution"), (FEATURE_ID, "pr")]   # the owner's two gate decisions
    assert not [event for event in laptop_trail if event["event"] == "start"]   # no stage started on the laptop
    # The one workflow step the laptop ran: land finished F-900 after the owner's pr approval with
    # --no-run. That is the workflow's last step, `finish`, a shell commit with no agent (runbook 9.6).
    resumed = [(event["feature"], event.get("gate")) for event in laptop_trail if event["event"] == "resume"]
    assert resumed == [(FEATURE_ID, "pr")]

    delegated = [event["details"]["gate"] for event in read_events(store) if event["kind"] == "delegated-approval"]
    assert delegated == ["spec", "plan", "tasks"]

    assert git(flow.remote, "rev-parse", BASE_BRANCH) == git(home, "rev-parse", BASE_BRANCH)
    assert read_lease(store, REPLAN).data["state"] == "held"
