"""Phase 7 end to end, simulated (spec SC-15 to SC-19, FR-78 to FR-98; tasks T173).

Phase 6's sample repository (no features.yml, DLG-001 or constitution yet), made governed with a
stand-in check_gate.py, with wave approvals on and GitHub settings. One intake folder goes in, and
wave W1 comes out landed on the base, with only the owner's two acts for the wave:

1. `sdd-cloud intake <folder>`: a folder with a file of each accepted kind and a `design/` folder.
   The intake job, with a stand-in Claude that drafts, waits at G0.
2. **Act 1:** `wave approve-start W1`, by a stand-in for the owner.
3. The starter starts F-900, a screen-building feature, from W1's base. Its stages run in step jobs,
   and the coordinator decides spec, plan and tasks in the cloud.
4. The pr gate: the design check, the gate suite's tasks, then the cloud's approval.
5. The wave merge into sdd/W1; F-900's replanning runs and merges too, which closes F-900.
6. R-W1, the wave's replanning: its end pack, its gate decided in the cloud, its merge, which closes
   the wave; the last push opens the wave's pull request.
7. **Act 2:** `wave land W1`, with the laptop pictures check.

The second test answers the end with `wave reject W1 F-900` first (T171, the owner's decision of 20 Dec 2026):
F-902, the revise feature, runs through the cloud as F-900 did, and `wave land` follows once it is merged.

The test plays the dispatcher and Cloud Run: each pass is the real `dispatch` with an in-memory job
runner, and the test then runs each job it started, in order, against the folder bucket. The push job
runs in the test's process, with stand-ins for Secret Manager and GitHub's API, and pushes into the
owner's own remote. Inside the step and coordinator jobs no app key exists, so their after-gate pushes
are refused, as designed (T164), and the wave goes on.

**Stand-ins:** Claude (intake drafts, coordinator drafts, the design check's answer), Spec Kit (stub
specify through the real driver), the independent reviewer's files and the workflow's verify result
(the stand-in agent's files), the test runner (the gate suite's stand-in vitest), and npm (the
pictures check). The converter is T151's; each document's text is made here.

**What it checks:**
- SC-15: the only human acts for the wave are the two approvals, and the laptop's trail holds the
  owner's two events and no gate decision.
- SC-16: the index lists a file of each accepted kind.
- SC-17: the design check runs before the pr draft, and the land's pictures check compares the
  wave's picture.
- SC-18: every push the cloud makes is to sdd/W1, and leaves the base and main as they were; the base
  moves only by the owner's pushes.
- SC-19: every gate between the two acts is decided in the cloud, a reject included.
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys

import pytest
import yaml
from conftest import FIXTURES
from driver import DRIVER, FEATURE_ID
from gitrepo import BASE_BRANCH, git
from fake_cloud_run import FakeJobRunner
from office_files import JPEG, PNG, SVG, WEBP, full_pptx, full_xlsx, office_file, text_pdf
from test_coordinate import STUB_COORDINATOR_DIR
from test_delegated import APPROVE_DRAFT
from test_gate_suite import gate_suite_settings, run_task
from test_github_push import GITHUB, KEY_SECRET, NOW, remote_branches, secret_of
from test_pictures_check import RED, plain, png_bytes, with_pixel
from test_round_trip import ENTRYPOINT, job_env
from test_wave_pull_request import GitHub, make_app_key
from test_intake import INTENT
from test_intake_job import STUB_INTAKE_DIR
from test_phase6_end_to_end import DRAFTS, RECORD, REMOTE, REPLAN, Flow
from test_wave_approve_start import CONSTITUTION, GATE_CHECK, MANIFEST, answering, terminal

from sdd_cloud import intake_files
from sdd_cloud.audit_trail import merged_audit
from sdd_cloud.cli import intake
from sdd_cloud.config import load_config
from sdd_cloud.dispatch import dispatch
from sdd_cloud.events import read_events
from sdd_cloud.gate_suite import SUITE_JOB
from sdd_cloud.github_push import KEY_SECRET_ENV, push_wave
from sdd_cloud.layout import dispatch_settings_key, input_folder, wave_end_pack_key, wave_pull_request_key
from sdd_cloud.lease import read_lease
from sdd_cloud.waves import read_wave, wave_branch
from sdd_cloud.wave_acts import WaveActRefused, approve_start, land_wave, reject_wave

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

SLOTS = {"total": 3, "heavy": 2}
REVISE = "F-902"   # the revise feature `wave reject W1 F-900` adds (T171)
REJECT_WORDS = "Reject F-900: the probe must also list its synthetic sources."
# Each feature's spec folder, as the stand-in Spec Kit makes it from the workflow's number and slug inputs.
SPEC_FOLDERS = {FEATURE_ID: "specs/001-probe-feature", REVISE: "specs/003-revise-f-900-probe-feature"}
# The picture of S-01 each feature's screenshot script takes: the revise feature changes one pixel.
PICTURES = {FEATURE_ID: plain(6, 4), REVISE: with_pixel(plain(6, 4), 2, 1, RED)}
NO_DIFFERENCES = "| Screen | Picture | Class | What differs |\n|---|---|---|---|\n"
START_WORDS = "Start W1: the drafts and the start pack are as I want them."
LAND_WORDS = "Land W1: the end pack and its pictures are as I want them."
SHOTS = {"name": "sample", "scripts": {"test:e2e:shots-probe": "playwright test probe"}}
SCREENS = "screens: {S-01: design/screens/home.png}\nfeatures: {F-900: [S-01]}\n"
START_PACK = ("**Ready for review**\n\n# Start pack: W1\n\n| # | Feature | Title | Design inputs |\n|---|---|---|---|\n"
              "| 1 | F-900 | Probe feature | S-01 (design/screens/home.png) |\n")
# The intake's drafts: phase 6's, with DLG-001's new version (T147) and what a new product needs.
WAVE_DRAFTS = {
    **DRAFTS,
    "agent-delegation.yaml": ('id: DLG-001\ndelegate_github: "claude-coordinator"\nexpires: "2099-12-31"\n'
                              "wave_approvals: true\nfeatures_named: []\nwaves_named: []\n"),   # no wave: each start names its own
    "baseline/BASELINE-MANIFEST.md": MANIFEST,
    "constitution.md": CONSTITUTION,
    "roadmap.md": "# Roadmap (draft)\n\n- W1: the probe.\n- W2: the second probe.\n",
    "start-pack.md": START_PACK,
    "design/reference.md": "# Design reference (draft)\n\n- Theme: design/theme.json.\n- S-01: design/screens/home.png.\n",
    "design/screens.yaml": SCREENS,
}


@pytest.fixture
def owner(monkeypatch):
    """The owner's identity for the governed records; the converter's work is T151's, so each
    document's text is made here."""
    monkeypatch.setenv("SDD_APPROVER_GITHUB", "test-owner")
    monkeypatch.setenv("SDD_APPROVER_NAME", "Test Owner")
    monkeypatch.delenv("SDD_GOVERNED", raising=False)

    def converter(source, target):
        target.write_text(f"Synthetic text of {source.name}.\n", encoding="utf-8")
    monkeypatch.setattr(intake_files, "run_converter", converter)


def intake_folder(tmp_path):
    """One file of each accepted kind (FR-78), and a design/ folder of a theme, a mockup and a sample
    screen (FR-95). Every text is synthetic."""
    folder = tmp_path / "intake-folder"
    texts = {"intent.md": INTENT, "notes/notes.txt": "Synthetic notes.\n", "notes/scope.md": "# Synthetic scope\n",
             "data/settings.yaml": "probe: true\n", "data/settings.json": '{"probe": true}\n',
             "data/table.csv": "name,count\nprobe,1\n", "pages/page.html": "<p>Synthetic page</p>\n",
             "pages/page.css": "p { color: #123456; }\n", "pictures/logo.svg": SVG.decode(),
             "design/theme.json": '{"colour": {"primary": "#123456"}}\n'}
    for name, text in texts.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    for name, data in {"pictures/photo.png": PNG, "pictures/photo.jpg": JPEG, "pictures/photo.webp": WEBP,
                       "design/screens/home.png": PNG}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    office_file(folder / "documents" / "scope.docx", "word")
    full_pptx(folder / "documents" / "deck.pptx", "Synthetic slide")
    full_xlsx(folder / "documents" / "sheet.xlsx", "Synthetic cell")
    text_pdf(folder / "documents" / "brief.pdf", "Synthetic brief")
    text_pdf(folder / "design" / "mockup.pdf", "Synthetic mockup")
    return folder


def jobs_of(runs):
    """What each job the dispatcher started was for: ("coordinate", gate), ("decide", gate), ("suite", None)."""
    def what(run):
        overrides = run["overrides"]
        if run["job"] == SUITE_JOB:
            return "suite", None
        if overrides.get("SDD_JOB_KIND") == "coordinate":
            return ("decide" if overrides.get("SDD_DECIDE") else "coordinate"), overrides.get("SDD_GATE")
        return overrides.get("SDD_JOB_KIND", run["job"]), overrides.get("SDD_FEATURE")
    return [what(run) for run in runs]


class WaveFlow(Flow):
    """Phase 6's flow, governed, with wave approvals on and a stand-in owner who counts their acts."""

    def __init__(self, tmp_path):
        super().__init__(tmp_path)
        home = self.home
        (home / "sdd-cloud.yaml").write_text((home / "sdd-cloud.yaml").read_text().replace(
            f"features_from: {RECORD}}}", f"features_from: {RECORD}, wave_approvals: true}}"))
        suite = {**gate_suite_settings(shards=1), "browser_always": []}
        with (home / "sdd-cloud.yaml").open("a") as settings:
            settings.write(yaml.safe_dump({"gate_suite": suite, "github": GITHUB}))
        (home / "governance" / "scripts").mkdir(parents=True)
        (home / "governance" / "scripts" / "check_gate.py").write_text(GATE_CHECK)
        git(home, "add", "-A")
        git(home, "commit", "-q", "-m", "wave approvals on; a stand-in gate check")
        git(home, "push", "-q", REMOTE, BASE_BRANCH)
        self.config = load_config(home / "sdd-cloud.yaml")
        self.github, self.app_key, self.pushed = GitHub(), make_app_key(tmp_path), []

    def intake_waiting_at_g0(self) -> str:
        said = intake(self.home, intake_folder(self.tmp), self.config, self.store, runner=None)
        intake_id = said.split(":")[0]
        writes = self.tmp / "claude-writes"
        for name, text in WAVE_DRAFTS.items():
            path = writes / "drafts" / "intake" / intake_id.removeprefix("I-") / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        run_id = self.job(intake_id, path_first=[STUB_INTAKE_DIR], STUB_INTAKE_WRITES=str(writes),
                          STUB_CLAUDE_LOG=str(self.tmp / "intake-claude.jsonl"))
        assert self.outcome(intake_id, run_id) == "awaiting g0"
        return intake_id, run_id

    def job(self, run_for, kind="step", path_first=(), execution=None, **settings):
        """Phase 6's job, under the execution the dispatcher started (`execution`), keeping its output in
        `self.said` for the checks that read what a job did."""
        self.jobs += 1
        folder = self.tmp / "jobs" / f"{self.jobs:02d}-{run_for}-{kind}"
        folder.mkdir(parents=True)
        run_id = read_lease(self.store, run_for).data["run_id"]
        env = job_env(folder, self.tmp / "bucket", run_id, SDD_FEATURE=run_for, SDD_JOB_KIND=kind,
                      CLOUD_RUN_EXECUTION=execution or f"sdd-{kind}-{self.jobs:02d}",
                      SDD_PACKAGE_DIR=str(self.driver.parents[1]), **settings)
        env["PATH"] = os.pathsep.join([*(str(place) for place in path_first), env["PATH"]])
        done = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)
        assert done.returncode == 0, done.stdout + done.stderr
        self.said = done.stdout + done.stderr
        return run_id

    def step(self, run_for, **settings):
        """A stage, with the stand-in agent's files in place, each feature in its own spec folder."""
        return super().step(run_for, SDD_STUB_EXTRA_FILES=str(self.agent_files(run_for)), SDD_STUB_OWN_FOLDERS="1",
                            **settings)

    def agent_files(self, run_for):
        """What the stand-in agent leaves in a feature's worktree besides the stage's own files: the independent
        reviews (the governed driver's review pack blocks a gate whose review is missing), a picture of the
        screen it builds, the workflow's verify result (the governed pr pack reads it), and, for F-900, the
        list the stand-in test runner reads and the screenshot script. A replanning run leaves nothing."""
        folder = self.tmp / "agent-files" / run_for
        if folder.exists() or run_for not in SPEC_FOLDERS:
            folder.mkdir(parents=True, exist_ok=True)
            return folder
        spec = folder / SPEC_FOLDERS[run_for]
        for gate in ("spec", "plan", "tasks", "pr"):
            (spec / "reviews").mkdir(parents=True, exist_ok=True)
            (spec / "reviews" / f"{gate}-review.md").write_text(f"# Independent review: {gate} (synthetic)\n\n"
                                                                 "Blocking findings: 0\n")
        (spec / "evidence").mkdir()
        (spec / "evidence" / "home.png").write_bytes(png_bytes(PICTURES[run_for]))
        (folder / ".sdd-verify").mkdir()
        (folder / ".sdd-verify" / "verify.exit").write_text("0\n")
        (folder / ".sdd-verify" / "verify.log").write_text("synthetic verification: 1 passed\n")
        if run_for == FEATURE_ID:
            (folder / "suite-files.txt").write_text("tests/probe.test.ts passed 1\n")
            (folder / "package.json").write_text(json.dumps(SHOTS) + "\n")   # the screenshot script (D27)
        return folder

    def coordinator(self, gate, run_for=FEATURE_ID, **settings):
        """The coordinator job for `run_for`'s `gate`, with the stand-in Claude drafting `approve`."""
        folder = self.tmp / f"coordinate-{self.jobs + 1:02d}-{run_for}-{gate}"
        folder.mkdir()
        (folder / "draft.txt").write_text(APPROVE_DRAFT)
        self.job(run_for, kind="coordinate", path_first=[STUB_COORDINATOR_DIR], SDD_GATE=gate,
                 STUB_DRAFT=str(folder / "draft.txt"), STUB_CLAUDE_LOG=str(folder / "claude.log"),
                 STUB_REVIEW_PACK=f".sdd/review/{run_for}/{gate}.md", STUB_WORKTREE=f".sdd/worktrees/{run_for}",
                 **settings)

    def design_check(self, answer, run_for):
        """The queued design-check run, with the stand-in Claude giving `answer` (T167)."""
        folder = self.tmp / f"design-check-{self.jobs + 1:02d}"
        folder.mkdir()
        (folder / "answer.txt").write_text(answer)
        run_id = self.job(run_for, path_first=[STUB_COORDINATOR_DIR], STUB_DRAFT=str(folder / "answer.txt"),
                          STUB_CLAUDE_LOG=str(folder / "claude.log"))
        return self.outcome(run_for, run_id)

    def dispatcher(self, now=None):
        """One pass of the dispatcher, then Cloud Run's part: each job it started, run here in order.
        Returns the jobs it started."""
        runner = FakeJobRunner()
        settings = json.loads(self.store.read(dispatch_settings_key())[0])   # as the laptop recorded them
        dispatch(self.store, runner, SLOTS, now=now, coordinate_features=settings["coordinate"])
        for run in runner.runs:
            overrides = run["overrides"]
            if run["job"] == SUITE_JOB:
                suite_id = overrides["SDD_GATE_SUITE"]
                count = self.suite_tasks(suite_id)
                for index in range(count):
                    self.jobs += 1
                    folder = self.tmp / "jobs" / f"{self.jobs:02d}-suite-task-{index}"
                    folder.mkdir(parents=True)
                    done = run_task(folder, self.store.folder, suite_id, index, count, "synthetic-unused")
                    assert done.returncode == 0, done.stdout + done.stderr
            elif overrides.get("SDD_JOB_KIND") == "push":
                self.push(overrides["SDD_WAVE"])
            elif overrides.get("SDD_JOB_KIND") == "coordinate":
                self.coordinator(overrides["SDD_GATE"], overrides["SDD_FEATURE"],
                                 **{key: value for key, value in overrides.items() if key.startswith("SDD_DECIDE")})
            elif overrides.get("SDD_JOB_KIND", "step") == "step":
                self.job(overrides["SDD_FEATURE"], execution=run["execution"], SDD_STUB_DRIVER=str(self.driver),
                         SDD_STUB_EXTRA_FILES=str(self.agent_files(overrides["SDD_FEATURE"])), SDD_STUB_OWN_FOLDERS="1")
        return runner.runs

    def push(self, wave):
        """The coordinator's `push` kind (job/entrypoint.py, push_job), with the app's key from a stand-in
        for Secret Manager, GitHub's API from a stand-in, and the owner's own remote as GitHub's. It checks
        that the push leaves the base and main as they were (SC-18)."""
        before = remote_branches(self.remote)
        self.jobs += 1
        said = push_wave(self.store, self.tmp / "jobs" / f"{self.jobs:02d}-{wave}-push", wave, {KEY_SECRET_ENV: KEY_SECRET},
                         NOW, post=self.github, remote=str(self.remote), read_secret=secret_of(self.app_key))
        after = remote_branches(self.remote)
        assert {branch: head for branch, head in after.items() if not branch.startswith("sdd/")} == \
            {branch: head for branch, head in before.items() if not branch.startswith("sdd/")}, said
        self.pushed.append(said)

    def reject(self, wave, features, words):
        said = reject_wave(self.home, wave, features, words, self.config, self.store, DRIVER, answering(True),
                           environ=terminal(self))
        self.act(2, f"reject {wave}")
        return said

    def land(self, wave, words, environ):
        said = land_wave(self.home, wave, words, self.config, self.store, DRIVER, answering(True), environ=environ)
        self.act(2, f"land {wave}")
        return said

    def suite_tasks(self, suite_id):
        request = json.loads(self.store.read(f"gate-suite/{suite_id}/request.json")[0])
        return request["shards"] + 1

    def approve_start(self, wave, words):
        said = approve_start(self.home, wave, words, self.config, self.store, DRIVER, answering(True),
                             environ=terminal(self))
        self.act(1, f"start {wave}")
        return said


def feature_through_the_cloud(flow, feature_id):
    """Steps 3 to 5 for a feature the starter starts from W1's base: its stages, the pr gate with the design check
    and the gate suite, the wave merge, then its replanning and that run's merge, which closes the feature."""
    store = flow.store
    started = flow.starter().started
    assert [line.split(":")[0] for line in started] == [feature_id], started
    assert flow.step(feature_id) == "awaiting spec"
    for gate, next_gate in (("spec", "plan"), ("plan", "tasks"), ("tasks", "pr")):
        assert jobs_of(flow.dispatcher()) == [("coordinate", gate)]
        assert flow.step(feature_id) == f"awaiting {next_gate}"
    # The pr gate: the design check, the gate suite, then the cloud's approval (FR-87, FR-98).
    assert jobs_of(flow.dispatcher()) == [("coordinate", "pr")]   # its draft is asked for
    assert read_lease(store, feature_id).data["state"] == "queued"   # the design check, not a draft
    assert flow.design_check(NO_DIFFERENCES, feature_id) == "awaiting pr"
    assert jobs_of(flow.dispatcher()) == [("coordinate", "pr")]   # the draft; the decision waits for the suite
    assert [event["kind"] for event in read_events(store)][-1] == "decision-waiting"
    assert jobs_of(flow.dispatcher()) == [("suite", None)]
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=1)
    assert jobs_of(flow.dispatcher(now=later)) == [("decide", "pr")]
    # The wave merge, and the feature's replanning (FR-88, FR-90).
    wave_before = read_wave(store, "W1")["commit"]
    flow.job(feature_id)   # the queued wave-merge run
    assert read_wave(store, "W1")["commit"] != wave_before
    replan = f"R-{feature_id}"
    assert [line.split(":")[0] for line in flow.starter().started] == [replan]
    assert flow.step(replan) == "done"   # nothing to amend: its gate approves itself (the driver's policy)
    # The wave merge queued a push of sdd/W1, which the dispatcher starts at once; then the replanning's merge.
    assert jobs_of(flow.dispatcher()) == [("push", feature_id), ("step", replan)]
    assert f"{replan}: merged into sdd/W1" in flow.said


def to_the_closed_wave(flow):
    """Steps 1 to 6: from the intake folder to W1 closed in the cloud, its pull request open. Returns the
    intake's ID and run."""
    home, store = flow.home, flow.store

    # 1. Intake of a folder of many kinds ---------------------------------------------------------
    intake_id, intake_run = flow.intake_waiting_at_g0()

    # 2. Act 1: the start approval -----------------------------------------------------------------
    flow.approve_start("W1", START_WORDS)
    assert read_wave(store, "W1")["approvals"]["start"]["words"] == START_WORDS
    assert (home / "design" / "screens" / "home.png").read_bytes() == PNG   # the sample screen is on the base
    assert yaml.safe_load((home / RECORD).read_text())["waves_named"] == ["W1"]   # W2 waits for its own start

    # 3 to 5. F-900 through the cloud --------------------------------------------------------------
    feature_through_the_cloud(flow, FEATURE_ID)

    # 6. The wave's replanning, decided in the cloud, and the end pack (FR-90, FR-91, FR-93) ----------
    assert [line.split(":")[0] for line in flow.starter().started] == ["R-W1"]
    assert flow.step("R-W1") == "awaiting replan"
    assert "# Wave W1 end pack" in store.read(wave_end_pack_key("W1"))[0].decode()
    assert jobs_of(flow.dispatcher()) == [("push", REPLAN), ("coordinate", "replan")]   # R-W1's draft (found by T173)
    assert jobs_of(flow.dispatcher()) == [("step", "R-W1")]   # approved in the cloud: the run finishes
    assert jobs_of(flow.dispatcher()) == [("step", "R-W1")]   # its merge into sdd/W1
    assert "W1 is now closed" in flow.said
    assert jobs_of(flow.dispatcher()) == [("push", "R-W1")]   # the last push opens the pull request
    (request,) = flow.github.pull_requests()
    assert {key: request["body"][key] for key in ("title", "head", "base")} == \
        {"title": "Wave W1: end approval", "head": wave_branch("W1"), "base": BASE_BRANCH}
    assert request["body"]["body"] == store.read(wave_end_pack_key("W1"))[0].decode()
    assert json.loads(store.read(wave_pull_request_key("W1"))[0])["number"] == 42
    return intake_id, intake_run


def laptop_takes_the_same_pictures(flow, features):
    """The owner's terminal for `wave land`, with the stand-in npm retaking each feature's picture unchanged."""
    for feature_id in features:
        picture = flow.tmp / "laptop-pictures" / SPEC_FOLDERS[feature_id] / "evidence" / "home.png"
        picture.parent.mkdir(parents=True)
        picture.write_bytes(png_bytes(PICTURES[feature_id]))
    return {**terminal(flow), "PATH": f"{FIXTURES / 'stub-npm'}{os.pathsep}{terminal(flow)['PATH']}",
            "SDD_STUB_NPM_LOG": str(flow.tmp / "npm.log"), "SDD_STUB_NPM_PICTURES": str(flow.tmp / "laptop-pictures")}


def cloud_decisions(store):
    return [(event["feature"], event["kind"], event["details"]["gate"]) for event in read_events(store)
            if event["kind"] in ("delegated-approval", "delegated-rejection")]


def test_sc15_one_intake_folder_leads_to_a_landed_wave_with_only_the_owner_s_two_acts(tmp_path, owner):
    flow = WaveFlow(tmp_path)
    home, store = flow.home, flow.store
    intake_id, intake_run = to_the_closed_wave(flow)

    # 7. Act 2: the end approval -------------------------------------------------------------------
    said = flow.land("W1", LAND_WORDS, laptop_takes_the_same_pictures(flow, [FEATURE_ID]))
    assert "W1: 0 of 1 pictures differ between the laptop and the cloud" in said
    assert (tmp_path / "npm.log").read_text() == "test:e2e:shots-probe\n"
    assert git(home, "log", "-1", "--format=%s", BASE_BRANCH) == "Land W1 (wave land)"
    assert read_wave(store, "W1")["approvals"]["end"]["words"] == LAND_WORDS
    assert (home / "governance" / "packs" / "waves" / "W2" / "start-pack.md").is_file()

    # 8. What SC-15 to SC-19 count -----------------------------------------------------------------
    assert flow.acts == [(1, "start W1"), (2, "land W1")]   # SC-15: two human acts for the wave
    trail = merged_audit(home)
    assert [(event["event"], event["feature"]) for event in trail if event.get("by") == "test-owner"] == \
        [("wave_start_approved", "W1"), ("wave_landed", "W1")]
    assert not [event for event in trail if event["event"] in ("start", "resume", "approved", "rejected")]

    index = json.loads(store.read(f"{input_folder(intake_id, intake_run)}/intent/index.json")[0])   # SC-16
    assert {entry["kind"] for entry in index["files"]} == {"text", "picture", "pdf", "word", "powerpoint", "excel"}

    checked = [event for event in read_events(store) if event["kind"] == "design-check-queued"]
    assert [event["details"]["screens"] for event in checked] == [["S-01"]]   # SC-17, once, before the pr draft

    remote = remote_branches(flow.remote)   # SC-18
    assert set(remote) == {BASE_BRANCH, wave_branch("W1")} and "main" not in remote
    assert remote[BASE_BRANCH] == git(home, "rev-parse", BASE_BRANCH)   # the base moved by the owner's land only
    assert len(flow.pushed) == 3 and all(line.startswith(f"W1: pushed {wave_branch('W1')} at ") for line in flow.pushed)
    refused = {event["details"]["branch"] for event in read_events(store) if event["kind"] == "push-refused"}
    assert refused <= {f"sdd/{FEATURE_ID}", "sdd/R-W1"}   # after-gate pushes, refused in jobs without the key

    # SC-19: every gate between the acts. The stand-in agent leaves its independent review from the second
    # stage on, so the first spec pack lists it as missing: the cloud rejects with the pack's reason, and the
    # revise round adds it (FR-87).
    assert cloud_decisions(store) == [(FEATURE_ID, "delegated-rejection", "spec"), (FEATURE_ID, "delegated-approval", "plan"),
                                      (FEATURE_ID, "delegated-approval", "tasks"), (FEATURE_ID, "delegated-approval", "pr"),
                                      ("R-W1", "delegated-approval", "replan")]


def test_t171_a_rejected_end_gets_its_revise_feature_built_in_the_cloud_before_the_land(tmp_path, owner):
    flow = WaveFlow(tmp_path)
    home, store = flow.home, flow.store
    to_the_closed_wave(flow)

    # 7. Act 2, answered with what to change: F-900 gets a revise feature, and W1 is open again --------
    said = flow.reject("W1", [FEATURE_ID], REJECT_WORDS)
    assert f"{REVISE} revises {FEATURE_ID}" in said
    with pytest.raises(WaveActRefused, match=f"W1 is open again: {REVISE}"):
        land_wave(home, "W1", LAND_WORDS, flow.config, store, DRIVER, answering(True), environ=terminal(flow))

    # 8. The revise feature through the cloud, as F-900 went: its stages, design check, suite, merges -----
    feature_through_the_cloud(flow, REVISE)
    assert jobs_of(flow.dispatcher()) == [("push", f"R-{REVISE}")]
    assert flow.starter().started == []   # W1's replanning ran already: nothing more starts in the wave

    # 9. Act 2 again: the end approval, with both features' pictures --------------------------------
    said = flow.land("W1", LAND_WORDS, laptop_takes_the_same_pictures(flow, [FEATURE_ID, REVISE]))
    assert "W1: 0 of 2 pictures differ between the laptop and the cloud" in said
    assert git(home, "log", "-1", "--format=%s", BASE_BRANCH) == "Land W1 (wave land)"
    landed = yaml.safe_load((home / "features.yml").read_text())["features"][-1]
    assert (landed["id"], landed["depends_on"]) == (REVISE, [FEATURE_ID])
    assert yaml.safe_load((home / "design" / "screens.yaml").read_text())["features"][REVISE] == ["S-01"]

    # What it counts: the owner's acts, the cloud's decisions for the revise feature, and the pushes ------
    assert flow.acts == [(1, "start W1"), (2, "reject W1"), (2, "land W1")]
    trail = merged_audit(home)
    assert [(event["event"], event["feature"]) for event in trail if event.get("by") == "test-owner"] == \
        [("wave_start_approved", "W1"), ("wave_rejected", "W1"), ("wave_landed", "W1")]
    assert not [event for event in trail if event["event"] in ("start", "resume", "approved", "rejected")]
    assert [decision for decision in cloud_decisions(store) if decision[0] == REVISE] == [
        (REVISE, "delegated-rejection", "spec"), (REVISE, "delegated-approval", "plan"),
        (REVISE, "delegated-approval", "tasks"), (REVISE, "delegated-approval", "pr")]
    checked = [event["details"]["screens"] for event in read_events(store) if event["kind"] == "design-check-queued"]
    assert checked == [["S-01"], ["S-01"]]   # F-900's, then F-902's, which builds the same screen
    remote = remote_branches(flow.remote)
    assert set(remote) == {BASE_BRANCH, wave_branch("W1")}
    assert remote[BASE_BRANCH] == git(home, "rev-parse", BASE_BRANCH)
