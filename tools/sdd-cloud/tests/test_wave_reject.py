"""The owner's rejection at a wave's end (phase 7, package P19; spec FR-93; tasks T171).

`sdd-cloud wave reject W<n> F-NNN [F-NNN ...] -m "..."` is the end approval's other answer. By then each
named feature is merged into the wave branch and closed, so the driver cannot send it back to a gate.
The owner's decision of 20 Dec 2026 ("Option 2: new feature", governance/stops/2026-12-19-sdd-cloud-T171-
wave-reject.md): each named feature gets a revise feature in the same wave, depending on it, with the
owner's words as its description, and the wave stays open until each one is merged.

In the owner's own terminal only, it:
1. brings back the wave and refuses a wave not done, or a named feature not merged into it;
2. appends each revise feature to the base's features.yml (and to design/screens.yaml, with the screens of
   the feature it revises), and commits as the owner with their words;
3. merges the base into sdd/W<n>, keeping the wave's own driver state, and asks y/N;
4. pushes the base, syncs it, saves the new wave base and records the rejection.
`wave land` then refuses until each revise feature is merged into the wave.

The cloud's side is played in a clone of the laptop, as in test_wave_land.py.
"""
import json
import shutil

import pytest
import yaml
from gitrepo import BASE_BRANCH, git
from test_wave_approve_start import answering, terminal
from test_wave_land import LAND_WORDS, land, wave_done
from driver import DRIVER

from sdd_cloud.agent_context import AGENT_SESSION_VARIABLE
from sdd_cloud.audit_trail import merged_audit
from sdd_cloud.cli import main
from sdd_cloud.layout import dispatch_settings_key
from sdd_cloud.waves import read_wave, rebuild_wave_base, save_wave_base, wave_branch, wave_line
from sdd_cloud.wave_acts import WaveActRefused, reject_wave

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

REJECT_WORDS = "Reject F-900: the probe must also list its synthetic sources."
SCREENS = "screens: {S-01: design/screens/home.png}\nfeatures: {F-900: [S-01]}\n"


@pytest.fixture
def owner(monkeypatch):
    """The owner's identity for the records, as in test_wave_approve_start.py."""
    monkeypatch.setenv("SDD_APPROVER_GITHUB", "test-owner")
    monkeypatch.setenv("SDD_APPROVER_NAME", "Test Owner")
    monkeypatch.delenv("SDD_GOVERNED", raising=False)


def reject(flow, features, confirm, environ=None, words=REJECT_WORDS):
    return reject_wave(flow.home, "W1", features, words, flow.config, flow.store, DRIVER, confirm,
                       environ=environ or terminal(flow))


def features_of(text):
    return {feature["id"]: feature for feature in yaml.safe_load(text)["features"]}


def test_t171_an_agent_session_is_refused_and_nothing_changes(tmp_path, owner):
    flow, _ = wave_done(tmp_path)
    before = git(flow.home, "rev-parse", BASE_BRANCH)

    with pytest.raises(WaveActRefused, match="only the owner rejects a wave's end"):
        reject(flow, ["F-900"], answering(True), environ={**terminal(flow), AGENT_SESSION_VARIABLE: "1"})

    assert git(flow.home, "rev-parse", BASE_BRANCH) == before


@pytest.mark.parametrize(("closed", "features", "refusal"), [
    (False, ["F-900"], "W1 is not done yet"),
    (True, ["F-901"], "F-901 is not a feature of W1"),
    (True, ["F-999"], "F-999 is not a feature of W1"),
])
def test_t171_a_wave_not_done_or_a_feature_outside_it_is_refused(tmp_path, owner, closed, features, refusal):
    flow, _ = wave_done(tmp_path, closed=closed)
    before = git(flow.home, "rev-parse", BASE_BRANCH)

    with pytest.raises(WaveActRefused, match=refusal):
        reject(flow, features, answering(True))

    assert git(flow.home, "rev-parse", BASE_BRANCH) == before
    assert "F-902" not in features_of((flow.home / "features.yml").read_text())


def test_t171_a_feature_not_merged_into_the_wave_is_refused(tmp_path, owner):
    flow, _ = wave_done(tmp_path)
    cloud = tmp_path / "cloud"
    (cloud / ".sdd" / "state" / "F-900.json").write_text(json.dumps({"id": "F-900", "run_id": "held-run"}))
    save_wave_base(cloud, flow.store, "W1", "2026-12-19T10:00:00+00:00")

    with pytest.raises(WaveActRefused, match="F-900 is not merged into sdd/W1"):
        reject(flow, ["F-900"], answering(True))


def test_t171_each_named_feature_gets_a_revise_feature_in_the_wave_and_the_wave_gets_it_too(tmp_path, owner):
    flow, _ = wave_done(tmp_path)
    home, store, confirm = flow.home, flow.store, answering(True)

    said = reject(flow, ["F-900"], confirm)

    added = features_of((home / "features.yml").read_text())["F-902"]
    assert added == {"id": "F-902", "title": "Revise F-900: Probe feature", "wave": "W1", "depends_on": ["F-900"],
                     "description": f"Change F-900 (Probe feature) as the owner asked at W1's end approval: {REJECT_WORDS}"}
    assert list(features_of((home / "features.yml").read_text()))[-1] == "F-902"   # appended: no number moves
    assert git(home, "log", "-1", "--format=%s", BASE_BRANCH) == "Reject in W1: F-900 to F-902 (wave reject)"
    assert git(home, "log", "-1", "--format=%b", BASE_BRANCH).strip() == REJECT_WORDS
    assert confirm.asked[0].endswith(f"Push {BASE_BRANCH} to origin, then send the new base and {wave_branch('W1')} "
                                     "to the cloud? [y/N] ")
    head = git(home, "rev-parse", BASE_BRANCH)
    assert head == git(flow.remote, "rev-parse", BASE_BRANCH)
    assert json.loads(store.read("base/latest.json")[0])["commit"] == head
    assert "F-902" in json.loads(store.read(dispatch_settings_key())[0])["coordinate"]   # its drafts are asked for

    wave = rebuild_wave_base(store, tmp_path / "check", "W1")   # the wave has the revise feature, and its own state
    assert "F-902" in features_of((wave / "features.yml").read_text())
    assert git(wave, "merge-base", "--is-ancestor", head, "HEAD") == ""
    assert json.loads((wave / ".sdd" / "state" / "W1.json").read_text())["closed"] is True
    assert json.loads((wave / ".sdd" / "state" / "F-900.json").read_text())["closed"] is True

    (rejection,) = read_wave(store, "W1")["approvals"]["rejections"]
    assert (rejection["by"], rejection["words"], rejection["revisions"]) == ("test-owner", REJECT_WORDS, {"F-900": "F-902"})
    (event,) = [event for event in merged_audit(home, "W1") if event["event"] == "wave_rejected"]
    assert event["revisions"] == {"F-900": "F-902"}
    assert "F-902 revises F-900" in said and "the wave stays open until" in said
    assert wave_line(read_wave(store, "W1")).endswith("; rejected at the end, so: F-902 revises F-900")   # in status


def test_t171_a_feature_already_being_revised_is_refused(tmp_path, owner):
    flow, _ = wave_done(tmp_path)
    reject(flow, ["F-900"], answering(True))
    before = git(flow.home, "rev-parse", BASE_BRANCH)

    with pytest.raises(WaveActRefused, match="F-902 already revises F-900 and is not merged into sdd/W1 yet"):
        reject(flow, ["F-900"], answering(True), words="Reject F-900 again: a second change.")

    assert git(flow.home, "rev-parse", BASE_BRANCH) == before


def test_t171_a_screen_building_feature_s_revision_builds_the_same_screens(tmp_path, owner):
    flow, _ = wave_done(tmp_path)
    (flow.home / "design").mkdir(exist_ok=True)
    (flow.home / "design" / "screens.yaml").write_text(SCREENS)   # on the base only: the merge brings it to the wave
    git(flow.home, "add", "design/screens.yaml")
    git(flow.home, "commit", "-q", "-m", "the screens, on the base")

    reject(flow, ["F-900"], answering(True))

    screens = yaml.safe_load((flow.home / "design" / "screens.yaml").read_text())
    assert screens["features"] == {"F-900": ["S-01"], "F-902": ["S-01"]}
    wave = rebuild_wave_base(flow.store, tmp_path / "check", "W1")
    assert yaml.safe_load((wave / "design" / "screens.yaml").read_text())["features"]["F-902"] == ["S-01"]


def test_t171_without_a_yes_the_commit_stays_and_a_second_run_goes_on_from_the_push(tmp_path, owner):
    flow, _ = wave_done(tmp_path)
    before_remote = git(flow.remote, "rev-parse", BASE_BRANCH)

    said = reject(flow, ["F-900"], answering(False))

    assert "Nothing was pushed or uploaded" in said
    assert git(flow.remote, "rev-parse", BASE_BRANCH) == before_remote
    assert "rejections" not in read_wave(flow.store, "W1")["approvals"]
    reject(flow, ["F-900"], answering(True))
    assert git(flow.remote, "rev-parse", BASE_BRANCH) == git(flow.home, "rev-parse", BASE_BRANCH)
    assert list(features_of((flow.home / "features.yml").read_text())).count("F-902") == 1   # added once
    (rejection,) = read_wave(flow.store, "W1")["approvals"]["rejections"]
    assert rejection["revisions"] == {"F-900": "F-902"}


def test_t171_land_waits_until_each_revise_feature_is_merged_into_the_wave(tmp_path, owner):
    flow, _ = wave_done(tmp_path)
    reject(flow, ["F-900"], answering(True))

    with pytest.raises(WaveActRefused, match="W1 is open again: F-902 .revises F-900. is not merged into it yet"):
        land(flow, answering(True))

    wave = rebuild_wave_base(flow.store, tmp_path / "cloud-again", "W1")   # the cloud builds and merges F-902
    (wave / ".sdd" / "state" / "F-902.json").write_text(json.dumps({"id": "F-902", "closed": True, "merged": True}))
    save_wave_base(wave, flow.store, "W1", "2026-12-20T09:00:00+00:00")
    confirm = answering(True)
    land(flow, confirm)
    assert "Revised after your rejection" in confirm.asked[0] and "F-902 revises F-900: merged" in confirm.asked[0]
    assert git(flow.home, "log", "-1", "--format=%b", BASE_BRANCH).strip() == LAND_WORDS


def test_t171_the_command_line_refuses_in_an_agent_session(tmp_path, owner, monkeypatch, capsys):
    flow, _ = wave_done(tmp_path)
    monkeypatch.chdir(flow.home)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    monkeypatch.setenv(AGENT_SESSION_VARIABLE, "1")

    assert main(["wave", "reject", "W1", "F-900", "-m", REJECT_WORDS]) == 1

    assert "sdd-cloud wave reject: only the owner rejects a wave's end" in capsys.readouterr().err
