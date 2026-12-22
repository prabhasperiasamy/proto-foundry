"""The owner's end approval of a wave (phase 7, package P19; spec FR-93, FR-94; plan D27; tasks T170).

`sdd-cloud wave land W<n> -m "..."` runs only in the owner's own terminal. It brings back the wave branch
and its driver state from the bucket, refuses a wave that is not done, runs the laptop pictures check over
the wave's pictures when a feature of the wave builds screens (D27), shows the end pack and asks y/N, then
merges the wave into the base, pushes, runs sync-base, records the end approval with the owner's words,
and writes the next wave's start pack.

The cloud's side is played in a clone of the laptop: a merged feature on sdd/W1, the wave closed in its
driver state, and the end pack in the bucket.
"""
import json
import os
import shutil

import pytest
from conftest import FIXTURES
from gitrepo import BASE_BRANCH, git
from test_pictures_check import plain, png_bytes
from test_wave_approve_start import WORDS, answering, sample_with_waiting_intake, terminal
from driver import DRIVER

from sdd_cloud.agent_context import AGENT_SESSION_VARIABLE
from sdd_cloud.audit_trail import merged_audit
from sdd_cloud.cli import main
from sdd_cloud.layout import wave_end_pack_key
from sdd_cloud.waves import read_wave, save_wave_base, wave_branch
from sdd_cloud.wave_acts import WaveActRefused, approve_start, land_wave

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

LAND_WORDS = "Land W1: the end pack and its pictures are as I want them."
END_PACK = "Ready for review\n\n# Wave W1 end pack\n\n| Feature | Title | Result | Next |\n|---|---|---|---|\n" \
           "| F-900 | Probe feature | merged and closed | |\n"
PICTURE = "specs/001-probe-feature/evidence/home.png"


@pytest.fixture
def owner(monkeypatch):
    """The owner's identity for the records, as in test_wave_approve_start.py."""
    monkeypatch.setenv("SDD_APPROVER_GITHUB", "test-owner")
    monkeypatch.setenv("SDD_APPROVER_NAME", "Test Owner")
    monkeypatch.delenv("SDD_GOVERNED", raising=False)


def wave_done(tmp_path, closed=True, screens=False, shots_script=True):
    """W1 started by the owner, then built in the cloud: F-900 merged into sdd/W1 (with a picture of a
    screen, if `screens`), R-W1 merged and the wave closed (if `closed`), and the end pack in the bucket."""
    flow, _ = sample_with_waiting_intake(tmp_path)
    approve_start(flow.home, "W1", WORDS, flow.config, flow.store, DRIVER, answering(True), environ=terminal(flow))
    cloud = tmp_path / "cloud"
    git(tmp_path, "clone", "-q", "--branch", wave_branch("W1"), str(flow.home), str(cloud))
    (cloud / "src").mkdir()
    (cloud / "src" / "probe.txt").write_text("Synthetic work of the probe feature.\n")
    if screens:
        (cloud / "design").mkdir(exist_ok=True)
        (cloud / "design" / "screens.yaml").write_text("screens: {S-01: design/screens/home.png}\nfeatures: {F-900: [S-01]}\n")
        (cloud / PICTURE).parent.mkdir(parents=True)
        (cloud / PICTURE).write_bytes(png_bytes(plain(6, 4)))
        scripts = {"test:e2e:shots-probe": "playwright test probe"} if shots_script else {}
        (cloud / "package.json").write_text(json.dumps({"name": "sample", "scripts": scripts}) + "\n")
    git(cloud, "add", "-A")
    git(cloud, "commit", "-q", "-m", "Merge F-900 into sdd/W1 (wave merge)")
    shutil.copytree(flow.home / ".sdd" / "state", cloud / ".sdd" / "state")
    for run_id in ("F-900", "R-F-900", "R-W1"):
        (cloud / ".sdd" / "state" / f"{run_id}.json").write_text(json.dumps({"id": run_id, "closed": True, "merged": True}))
    if closed:
        (cloud / ".sdd" / "state" / "W1.json").write_text(json.dumps({"closed": True}))
    save_wave_base(cloud, flow.store, "W1", "2026-12-19T09:00:00+00:00")
    flow.store.put_bytes(wave_end_pack_key("W1"), END_PACK.encode())
    return flow, git(cloud, "rev-parse", "HEAD")


def land(flow, confirm, environ=None):
    return land_wave(flow.home, "W1", LAND_WORDS, flow.config, flow.store, DRIVER, confirm,
                     environ=environ or terminal(flow))


def test_t170_an_agent_session_is_refused_and_nothing_changes(tmp_path, owner):
    flow, _ = wave_done(tmp_path)
    before = git(flow.home, "rev-parse", BASE_BRANCH)

    with pytest.raises(WaveActRefused, match="only the owner lands a wave"):
        land(flow, answering(True), environ={**terminal(flow), AGENT_SESSION_VARIABLE: "1"})

    assert git(flow.home, "rev-parse", BASE_BRANCH) == before


def test_t170_a_wave_that_is_not_done_is_refused(tmp_path, owner):
    flow, _ = wave_done(tmp_path, closed=False)
    before = git(flow.home, "rev-parse", BASE_BRANCH)

    with pytest.raises(WaveActRefused, match="W1 is not done yet"):
        land(flow, answering(True))

    assert git(flow.home, "rev-parse", BASE_BRANCH) == before


def test_t170_the_land_merges_pushes_records_the_owner_s_words_and_the_next_start_pack_follows(tmp_path, owner):
    flow, wave_head = wave_done(tmp_path)
    home, confirm = flow.home, answering(True)

    said = land(flow, confirm)

    assert "# Wave W1 end pack" in confirm.asked[0]   # the end pack, shown before the question
    assert confirm.asked[0].endswith(f"Merge {wave_branch('W1')} into base, push base to origin and send the "
                                     "new base to the cloud? [y/N] ")
    assert "no feature of W1 builds screens: no pictures check" in said
    head = git(home, "rev-parse", BASE_BRANCH)
    assert git(home, "merge-base", "--is-ancestor", wave_head, head) == ""
    assert git(home, "log", "-1", "--format=%s", BASE_BRANCH) == "Land W1 (wave land)"
    assert git(home, "log", "-1", "--format=%b", BASE_BRANCH).strip() == LAND_WORDS
    assert head == git(flow.remote, "rev-parse", BASE_BRANCH)
    assert json.loads(flow.store.read("base/latest.json")[0])["commit"] == head
    assert json.loads((home / ".sdd" / "state" / "F-900.json").read_text())["closed"] is True   # the wave's state
    end = read_wave(flow.store, "W1")["approvals"]["end"]
    assert (end["by"], end["words"], end["commit"]) == ("test-owner", LAND_WORDS, head)
    (event,) = [event for event in merged_audit(home, "W1") if event["event"] == "wave_landed"]
    assert event["words"] == LAND_WORDS
    start_pack = (home / "governance" / "packs" / "waves" / "W2" / "start-pack.md").read_text()
    assert start_pack.startswith("**Ready for review**") and "| 1 | F-901 | Second probe |" in start_pack
    assert 'sdd-cloud wave approve-start W2 -m "' in start_pack
    assert said.splitlines()[-1] == "W2: its start pack is governance/packs/waves/W2/start-pack.md. Approve it with: " \
                                    "sdd-cloud wave approve-start W2 -m \"...\""


def test_t170_without_a_yes_nothing_is_merged(tmp_path, owner):
    flow, _ = wave_done(tmp_path)
    before = git(flow.home, "rev-parse", BASE_BRANCH)

    said = land(flow, answering(False))

    assert git(flow.home, "rev-parse", BASE_BRANCH) == before and "Nothing was merged" in said
    assert "end" not in read_wave(flow.store, "W1")["approvals"]


def test_t170_a_refused_pictures_check_stops_the_land(tmp_path, owner):
    flow, _ = wave_done(tmp_path, screens=True, shots_script=False)
    before = git(flow.home, "rev-parse", BASE_BRANCH)

    with pytest.raises(WaveActRefused, match="the pictures check refused: package.json has no test:e2e:shots-"):
        land(flow, answering(True))

    assert git(flow.home, "rev-parse", BASE_BRANCH) == before
    assert not (flow.home / ".sdd" / "worktrees" / "W1").exists()   # the check's worktree is gone


def test_t170_the_pictures_check_runs_over_the_wave_s_pictures_before_the_question(tmp_path, owner):
    flow, _ = wave_done(tmp_path, screens=True)
    laptop_pictures = tmp_path / "laptop-pictures" / PICTURE
    laptop_pictures.parent.mkdir(parents=True)
    laptop_pictures.write_bytes(png_bytes(plain(6, 4)))   # the laptop takes the same picture
    environ = {**terminal(flow), "PATH": f"{FIXTURES / 'stub-npm'}{os.pathsep}{terminal(flow)['PATH']}",
               "SDD_STUB_NPM_LOG": str(tmp_path / "npm.log"), "SDD_STUB_NPM_PICTURES": str(tmp_path / "laptop-pictures")}
    confirm = answering(True)

    said = land(flow, confirm, environ=environ)

    assert "W1: 0 of 1 pictures differ between the laptop and the cloud" in confirm.asked[0]
    assert (tmp_path / "npm.log").read_text() == "test:e2e:shots-probe\n"
    assert (flow.home / ".sdd" / "review" / "W1" / "pictures-check.md").is_file()
    assert "Land W1" in git(flow.home, "log", "-1", "--format=%s", BASE_BRANCH) and said


def test_t170_the_command_line_refuses_in_an_agent_session(tmp_path, owner, monkeypatch, capsys):
    flow, _ = wave_done(tmp_path)
    monkeypatch.chdir(flow.home)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    monkeypatch.setenv(AGENT_SESSION_VARIABLE, "1")

    assert main(["wave", "land", "W1", "-m", LAND_WORDS]) == 1

    assert "sdd-cloud wave land: only the owner lands a wave" in capsys.readouterr().err
