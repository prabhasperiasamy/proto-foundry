"""The intake job's checks of drafts from many files (phase 7, P13; spec FR-82, FR-96; tasks T154).

Every required draft exists: the four phase 6 drafts; the design reference and design/screens.yaml
when design files came; and, with wave approvals on, the start pack, plus the constitution and the
roadmap for a new product. Then every screen in design/screens.yaml has its file, every feature it
names is in the drafted features.yml, and every screen a feature names is listed.
"""
import shutil

import pytest
from office_files import PNG
from test_intake import INTENT
from test_intake_drafts_many_files import FOLDER, GOVERNED, inputs, worktree_with
from test_intake_job import claude_writes, good_drafts, outcome_of, run_intake_job
from test_round_trip import CONFIG

from driver import make_sdd_home
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import intake
from sdd_cloud.dispatch import queue_entries
from sdd_cloud.intake import design_problem, missing_drafts, required_drafts


def test_t154_the_required_drafts_follow_what_came_and_the_settings(tmp_path):
    base = set(required_drafts(GOVERNED, worktree_with(tmp_path / "a"), FOLDER, inputs()["settings"]))
    assert base == {"features.yml", "agent-delegation.yaml", "G0-pack.md", "baseline/BASELINE-MANIFEST.md"}

    design = set(required_drafts(GOVERNED, worktree_with(tmp_path / "b", files=True, design=True), FOLDER,
                                 inputs()["settings"]))
    assert design - base == {"design/reference.md", "design/screens.yaml"}

    wave = set(required_drafts(GOVERNED, worktree_with(tmp_path / "c", constitution=False), FOLDER,
                               inputs(wave_approvals=True)["settings"]))
    assert wave - base == {"start-pack.md", "constitution.md", "roadmap.md"}

    drafts = tmp_path / "c" / "worktree" / FOLDER
    assert missing_drafts(drafts, sorted(wave)).startswith("drafts-missing (")


SCREENS = """\
screens:
  S-01: design/screens/home.png
  S-02: design/screens/list.png
features:
  F-901: [S-01, S-02]
"""
MANIFEST = "features:\n  - {id: F-900, title: Probe, wave: W1}\n  - {id: F-901, title: Second, wave: W2}\n"


@pytest.fixture
def design_drafts(tmp_path):
    drafts = tmp_path / "drafts"
    (drafts / "design" / "screens").mkdir(parents=True)
    for name in ("home.png", "list.png"):
        (drafts / "design" / "screens" / name).write_bytes(b"synthetic")
    (drafts / "design" / "screens.yaml").write_text(SCREENS)
    (drafts / "features.yml").write_text(MANIFEST)
    return drafts


def test_t154_screens_that_exist_for_features_that_exist_pass(design_drafts):
    assert design_problem(design_drafts) is None


def test_t154_a_screen_without_its_file_fails(design_drafts):
    (design_drafts / "design" / "screens" / "list.png").unlink()
    assert design_problem(design_drafts) == "design-screens (S-02: design/screens/list.png is not in the drafts)"


def test_t154_a_screen_for_an_unknown_feature_fails(design_drafts):
    (design_drafts / "design" / "screens.yaml").write_text(SCREENS.replace("F-901", "F-999"))
    assert design_problem(design_drafts) == "design-screens (F-999 is not in the drafted features.yml)"


def test_t154_a_feature_naming_an_unknown_screen_fails(design_drafts):
    (design_drafts / "design" / "screens.yaml").write_text(SCREENS.replace("[S-01, S-02]", "[S-01, S-09]"))
    assert design_problem(design_drafts) == "design-screens (F-901 names S-09, which screens: does not list)"


def test_t154_no_design_folder_means_no_design_check(tmp_path):
    shutil.rmtree(tmp_path, ignore_errors=True)
    (tmp_path / "drafts").mkdir(parents=True)
    assert design_problem(tmp_path / "drafts") is None


# With the stub Claude: the job fails a folder intake whose design drafts are missing or wrong.

def sent_design_intake(tmp_path):
    """A folder intake with one sample screen, sent from a laptop to a folder bucket."""
    folder = tmp_path / "intake"
    (folder / "design" / "screens").mkdir(parents=True)
    (folder / "intent.md").write_text(INTENT)
    (folder / "design" / "screens" / "home.png").write_bytes(PNG)
    store = FolderObjectStore(tmp_path / "bucket")
    intake(make_sdd_home(tmp_path / "laptop"), folder, CONFIG, store, runner=None)
    (entry,) = [entry for _, _, entry in queue_entries(store)]
    return store, entry["feature"], entry["run_id"]


def test_t154_the_job_fails_a_design_intake_without_its_design_drafts(tmp_path):
    store, intake_id, run_id = sent_design_intake(tmp_path)

    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, good_drafts()))

    _, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == "failed at drafts-missing (design/reference.md, design/screens.yaml)"


def test_t154_the_job_fails_a_screen_whose_file_did_not_come_and_passes_a_good_one(tmp_path):
    store, intake_id, run_id = sent_design_intake(tmp_path)
    drafts = {**good_drafts(), "design/reference.md": "# Design reference (draft)\n",
              "design/screens.yaml": "screens: {S-01: design/screens/home.png, S-02: design/screens/list.png}\n"
                                     "features: {F-901: [S-01, S-02]}\n"}

    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, drafts))

    _, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == "failed at design-screens (S-02: design/screens/list.png is not in the drafts)"

    good = {**drafts, "design/screens.yaml": "screens: {S-01: design/screens/home.png}\nfeatures: {F-901: [S-01]}\n"}
    store, intake_id, run_id = sent_design_intake(tmp_path / "again")
    run_intake_job(tmp_path / "again", intake_id, run_id, claude_writes(tmp_path / "again", intake_id, good))
    _, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == "awaiting g0"
