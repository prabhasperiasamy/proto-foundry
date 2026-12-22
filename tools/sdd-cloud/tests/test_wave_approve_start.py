"""The owner's start approval of a wave (phase 7, package P19; spec FR-85, FR-86, FR-94; tasks T169).

`sdd-cloud wave approve-start W<n> -m "..."` runs only in the owner's own terminal. For the first wave,
from the intake waiting at G0, it brings back sdd/I-<id>, moves the drafts into place on the base, sets
the baseline manifest's hashes, records G0 (and G1 for a drafted constitution) with the owner's words,
adopts the constitution with `sdd constitution --skip`, names the wave in DLG-001, commits as the owner,
asks before the push, pushes, runs sync-base and makes sdd/W<n> in the bucket with the start approval.
For a later wave it only names the wave, once the wave before it has landed (FR-94).

The sample repository is phase 6's: no features.yml, no DLG-001 and no constitution yet. A stand-in
check_gate.py makes it governed; it checks only that the G0 and G1 records exist.
"""
import json
import shutil

import pytest
from driver import DRIVER, driver_env
from gitrepo import BASE_BRANCH, git
from test_intake import write_intent
from test_intake_job import STUB_INTAKE_DIR
from test_phase6_end_to_end import DRAFTS, RECORD, REMOTE, Flow

from sdd_cloud.agent_context import AGENT_SESSION_VARIABLE
from sdd_cloud.audit_trail import merged_audit
from sdd_cloud.cli import intake, main
from sdd_cloud.config import load_config
from sdd_cloud.lease import read_lease
from sdd_cloud.waves import read_wave, record_wave_approval, wave_branch
from sdd_cloud.wave_acts import WaveActRefused, approve_start

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

WORDS = "Start W1: the baseline, the constitution and the first wave as drafted."
CONSTITUTION = "# Constitution (synthetic)\n\n## Article 1\nPeople decide; agents draft.\n"
START_PACK = ("**Ready for review**\n\n# Start pack: W1\n\n| Feature | Builds |\n|---|---|\n"
              "| F-900 | The probe feature |\n")
MANIFEST = ("# Baseline manifest\n\n| # | Path | Version | Status | Owner | SHA-256 |\n|---|---|---|---|---|---|\n"
            "| 1 | `governance/baseline/business-intent.md` | 1 | draft | owner | [set when approved] |\n")
GATE_CHECK = """import pathlib, sys
missing = [gate for gate in ("G0", "G1") if not pathlib.Path(f"governance/approvals/project/{gate}.yaml").is_file()]
print("missing: " + ", ".join(missing) if missing else "ok")
sys.exit(1 if missing else 0)
"""


@pytest.fixture
def owner(monkeypatch):
    """The owner's own identity for the governed records, and no agent session."""
    monkeypatch.setenv("SDD_APPROVER_GITHUB", "test-owner")
    monkeypatch.setenv("SDD_APPROVER_NAME", "Test Owner")
    monkeypatch.delenv("SDD_GOVERNED", raising=False)


def sample_with_waiting_intake(tmp_path):
    """Phase 6's sample, governed and with wave approvals on, and an intake the job left at G0 with the
    drafts a new product needs: the constitution, the roadmap and W1's start pack too."""
    flow = Flow(tmp_path)
    home = flow.home
    (home / "sdd-cloud.yaml").write_text((home / "sdd-cloud.yaml").read_text().replace(
        f"features_from: {RECORD}}}", f"features_from: {RECORD}, wave_approvals: true}}"))
    (home / "governance" / "scripts").mkdir(parents=True)
    (home / "governance" / "scripts" / "check_gate.py").write_text(GATE_CHECK)
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "wave approvals on; a stand-in gate check")
    git(home, "push", "-q", REMOTE, BASE_BRANCH)
    flow.config = load_config(home / "sdd-cloud.yaml")
    assert flow.config.coordination["wave_approvals"] is True
    # Under wave approvals the DLG-001 draft names no wave: each start approval names its own.
    no_wave = DRAFTS["agent-delegation.yaml"].replace("waves_named: [W1, W2]", "waves_named: []")
    drafts = {**DRAFTS, "agent-delegation.yaml": no_wave, "constitution.md": CONSTITUTION,
              "roadmap.md": "# Roadmap (draft)\n\n- W1: the probe.\n", "start-pack.md": START_PACK,
              "baseline/BASELINE-MANIFEST.md": MANIFEST}
    said = intake(home, write_intent(tmp_path), flow.config, flow.store, runner=None)
    intake_id = said.split(":")[0]
    writes = tmp_path / "claude-writes"
    for name, text in drafts.items():
        path = writes / "drafts" / "intake" / intake_id.removeprefix("I-") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    run_id = flow.job(intake_id, path_first=[STUB_INTAKE_DIR], STUB_INTAKE_WRITES=str(writes),
                      STUB_CLAUDE_LOG=str(tmp_path / "intake-claude.jsonl"))
    assert flow.outcome(intake_id, run_id) == "awaiting g0"
    return flow, intake_id


def terminal(flow):
    env = driver_env(flow.home)
    env.pop(AGENT_SESSION_VARIABLE, None)
    return env


def answering(answer):
    asked = []

    def confirm(question):
        asked.append(question)
        return answer
    confirm.asked = asked
    return confirm


def test_t169_an_agent_session_is_refused_and_nothing_changes(tmp_path, owner):
    flow, intake_id = sample_with_waiting_intake(tmp_path)
    before = git(flow.home, "rev-parse", BASE_BRANCH)

    with pytest.raises(WaveActRefused, match="only the owner approves a wave's start"):
        approve_start(flow.home, "W1", WORDS, flow.config, flow.store, DRIVER, answering(True),
                      environ={**terminal(flow), AGENT_SESSION_VARIABLE: "1"})

    assert git(flow.home, "rev-parse", BASE_BRANCH) == before
    assert read_lease(flow.store, intake_id).data["state"] == "held"   # the intake is not even pulled


def test_t169_the_first_wave_s_start_does_every_step_and_records_the_owner_s_words(tmp_path, owner):
    flow, intake_id = sample_with_waiting_intake(tmp_path)
    home, confirm = flow.home, answering(True)

    said = approve_start(home, "W1", WORDS, flow.config, flow.store, DRIVER, confirm, environ=terminal(flow))

    # 1. The intake is back, and its drafts are in place on the base.
    assert read_lease(flow.store, intake_id) is None
    assert (home / "features.yml").read_text() == DRAFTS["features.yml"]
    assert (home / ".specify" / "memory" / "constitution.md").read_text() == CONSTITUTION
    assert (home / "docs" / "roadmap.md").is_file() and (home / "governance" / "packs" / "baseline" / "G0-pack.md").is_file()
    assert (home / "governance" / "packs" / "waves" / "W1" / "start-pack.md").read_text() == START_PACK
    # The manifest's hashes are set, for the files as approved.
    manifest = (home / "governance" / "baseline" / "BASELINE-MANIFEST.md").read_text()
    assert "[set when approved]" not in manifest
    # 2. G0 and G1, with the owner's words.
    g0 = (home / "governance" / "approvals" / "project" / "G0.yaml").read_text()
    assert "approver_github: \"test-owner\"" in g0 and "governance/baseline/BASELINE-MANIFEST.md" in g0 and WORDS in g0
    assert "approver_github: \"test-owner\"" in (home / "governance" / "approvals" / "project" / "G1.yaml").read_text()
    # 3. The constitution is adopted; 4. DLG-001 names W1, and only W1: W2 waits for its own start approval.
    assert json.loads((home / ".sdd" / "state" / "C-0.json").read_text())["closed"] is True
    assert 'waves_named: ["W1"]' in (home / RECORD).read_text() and "DLG-001 now names W1" in said
    # 5. One commit as the owner, asked about before the push; 6. pushed, synced, and the wave made.
    assert "Push base to origin, then send the new base and sdd/W1 to the cloud? [y/N] " in confirm.asked[0]
    assert git(home, "log", "-1", "--format=%s", BASE_BRANCH) == "Start W1 (wave approve-start)"
    assert git(home, "log", "-1", "--format=%b", BASE_BRANCH).strip() == WORDS
    assert git(home, "rev-parse", BASE_BRANCH) == git(flow.remote, "rev-parse", BASE_BRANCH)
    assert git(home, "rev-parse", wave_branch("W1")) == git(home, "rev-parse", BASE_BRANCH)
    record = read_wave(flow.store, "W1")
    assert record["commit"] == git(home, "rev-parse", BASE_BRANCH)
    assert (record["approvals"]["start"]["by"], record["approvals"]["start"]["words"]) == ("test-owner", WORDS)
    assert json.loads(flow.store.read("base/latest.json")[0])["commit"] == record["commit"]
    (event,) = [event for event in merged_audit(home, "W1") if event["event"] == "wave_start_approved"]
    assert (event["by"], event["words"]) == ("test-owner", WORDS)
    assert said.splitlines()[-1] == f"W1: started. The cloud builds it from {wave_branch('W1')} at {record['commit'][:12]}."


def test_t169_without_a_yes_the_commit_stays_on_the_laptop_and_a_second_run_goes_on_from_the_push(tmp_path, owner):
    flow, _ = sample_with_waiting_intake(tmp_path)
    home = flow.home

    said = approve_start(home, "W1", WORDS, flow.config, flow.store, DRIVER, answering(False), environ=terminal(flow))

    assert "Nothing was pushed or uploaded" in said and read_wave(flow.store, "W1") is None
    assert git(home, "rev-parse", BASE_BRANCH) != git(flow.remote, "rev-parse", BASE_BRANCH)
    committed = git(home, "rev-parse", BASE_BRANCH)

    approve_start(home, "W1", WORDS, flow.config, flow.store, DRIVER, answering(True), environ=terminal(flow))

    assert git(home, "rev-parse", BASE_BRANCH) == committed == git(flow.remote, "rev-parse", BASE_BRANCH)
    assert read_wave(flow.store, "W1")["approvals"]["start"]["words"] == WORDS


def test_t169_a_draft_that_would_replace_a_file_on_the_base_is_refused_before_anything_moves(tmp_path, owner):
    flow, _ = sample_with_waiting_intake(tmp_path)
    home = flow.home
    (home / "docs").mkdir(exist_ok=True)
    (home / "docs" / "roadmap.md").write_text("# The base's own roadmap\n")
    git(home, "add", "docs/roadmap.md")
    git(home, "commit", "-q", "-m", "a roadmap already on the base")

    with pytest.raises(WaveActRefused, match="would replace files on base: docs/roadmap.md"):
        approve_start(home, "W1", WORDS, flow.config, flow.store, DRIVER, answering(True), environ=terminal(flow))

    assert not (home / "features.yml").exists() and git(home, "status", "--porcelain") == ""


def test_t169_a_later_wave_waits_for_the_one_before_it_to_land_then_only_names_itself(tmp_path, owner):
    flow, _ = sample_with_waiting_intake(tmp_path)
    home = flow.home
    approve_start(home, "W1", WORDS, flow.config, flow.store, DRIVER, answering(True), environ=terminal(flow))

    with pytest.raises(WaveActRefused, match="W1 has not landed yet"):
        approve_start(home, "W2", "Start W2.", flow.config, flow.store, DRIVER, answering(True), environ=terminal(flow))

    record_wave_approval(flow.store, "W1", "end", {"at": "2026-12-19T09:00:00+00:00", "by": "test-owner", "words": "Land W1."})
    assert 'waves_named: ["W1"]' in (home / RECORD).read_text()   # W1's start named W1 only
    before = (home / "features.yml").read_text()
    approve_start(home, "W2", "Start W2.", flow.config, flow.store, DRIVER, answering(True), environ=terminal(flow))

    assert (home / "features.yml").read_text() == before   # no intake: nothing moved
    assert 'waves_named: ["W1", "W2"]' in (home / RECORD).read_text()
    assert read_wave(flow.store, "W2")["approvals"]["start"]["words"] == "Start W2."
    assert git(home, "log", "-1", "--format=%s", BASE_BRANCH) == "Start W2 (wave approve-start)"


def test_t169_the_command_line_refuses_in_an_agent_session(tmp_path, owner, monkeypatch, capsys):
    flow, _ = sample_with_waiting_intake(tmp_path)
    monkeypatch.chdir(flow.home)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    monkeypatch.setenv(AGENT_SESSION_VARIABLE, "1")

    assert main(["wave", "approve-start", "W1", "-m", WORDS]) == 1

    assert "sdd-cloud wave approve-start: only the owner approves a wave's start" in capsys.readouterr().err
    assert read_wave(flow.store, "W1") is None
