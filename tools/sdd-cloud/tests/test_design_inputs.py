"""The design inputs reach the screen-building features' stages (phase 7, package P18; spec FR-97, FR-85;
plan D25; tasks T168).

D25: the start approval commits the design reference into the base under `design/`, and the owner's P11
change to the context manifest lets the plan, implement and converge stages load `design/**`
(test_phase7_rule_changes_proposal.py checks that patch). So no job code hands the design inputs to a
stage: a stage in the cloud finds them in its worktree, at the same paths as on the laptop.

The owner's one start approval covers the design inputs too, so the intake job also checks that the start
pack names each screen-building feature and each screen design/screens.yaml gives it.
"""
from driver import DRIVER, FEATURE_ID, make_sdd_home, run_driver
from gitrepo import git
from test_intake_design_checks import sent_design_intake
from test_intake_job import claude_writes, good_drafts, outcome_of, run_intake_job
from test_round_trip import CONFIG, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.intake import start_pack_problem

DESIGN_FILES = ("design/reference.md", "design/screens.yaml", "design/screens/home.png")
SCREENS = "screens: {S-01: design/screens/home.png, S-02: design/screens/list.png}\nfeatures: {F-900: [S-01, S-02]}\n"
START_PACK = ("**Ready for review**\n\n# Start pack: W1\n\n| Feature | Builds | Design inputs |\n|---|---|---|\n"
              "| F-900 | The home screen and the list | S-01 (design/screens/home.png), S-02 (design/screens/list.png) |\n")


def test_t168_a_screen_building_feature_s_stage_finds_the_design_reference_in_the_base(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")
    (home / "design" / "screens").mkdir(parents=True)
    (home / "design" / "reference.md").write_text("# Design reference (synthetic)\n\nTokens: colour.primary #0b5394.\n")
    (home / "design" / "screens.yaml").write_text("screens: {S-01: design/screens/home.png}\nfeatures: {F-900: [S-01]}\n")
    (home / "design" / "screens" / "home.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "the design reference, as the start approval commits it (D25)")
    assert run_driver(home, "start", FEATURE_ID).returncode == 0
    assert run_driver(home, "approve", FEATURE_ID, "spec").returncode == 0
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    seen = tmp_path / "agent.log"

    # The stand-in agent step lists the design files from inside the plan stage's worktree.
    stepped = run_job(tmp_path, tmp_path / "bucket", run_id, SDD_STUB_AGENT_COMMAND="ls " + " ".join(DESIGN_FILES),
                      SDD_STUB_AGENT_LOG=str(seen))

    assert stepped.returncode == 0, stepped.stdout + stepped.stderr
    said = seen.read_text()
    assert "exit 0" in said and all(path in said for path in DESIGN_FILES), said


def test_t168_the_start_pack_names_each_feature_and_each_of_its_screens(tmp_path):
    drafts = tmp_path / "drafts"
    (drafts / "design").mkdir(parents=True)
    (drafts / "design" / "screens.yaml").write_text(SCREENS)
    (drafts / "start-pack.md").write_text(START_PACK)
    assert start_pack_problem(drafts) is None

    (drafts / "start-pack.md").write_text(START_PACK.replace(", S-02 (design/screens/list.png)", ""))
    assert start_pack_problem(drafts) == (
        "start-pack (it does not name S-02; design/screens.yaml gives F-900 the screens S-01, S-02)")
    (drafts / "start-pack.md").write_text("**Ready for review**\n\n# Start pack: W1\n\nNo features yet.\n")
    assert start_pack_problem(drafts) == (
        "start-pack (it does not name F-900, S-01, S-02; design/screens.yaml gives F-900 the screens S-01, S-02)")


def test_t168_no_start_pack_or_no_screens_means_nothing_to_check(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "start-pack.md").write_text(START_PACK)
    assert start_pack_problem(tmp_path / "a") is None
    (tmp_path / "b" / "design").mkdir(parents=True)
    (tmp_path / "b" / "design" / "screens.yaml").write_text(SCREENS)
    assert start_pack_problem(tmp_path / "b") is None


def test_t168_the_intake_job_fails_a_start_pack_that_leaves_out_a_feature_s_screen(tmp_path):
    store, intake_id, run_id = sent_design_intake(tmp_path)
    drafts = {**good_drafts(), "design/reference.md": "# Design reference (draft)\n",
              "design/screens.yaml": "screens: {S-01: design/screens/home.png}\nfeatures: {F-901: [S-01]}\n",
              "start-pack.md": "**Ready for review**\n\n# Start pack: W1\n\nF-901 builds the home screen.\n"}

    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, drafts))

    _, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == (
        "failed at start-pack (it does not name S-01; design/screens.yaml gives F-901 the screens S-01)")
