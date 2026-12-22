"""The replan gate and the wave's assumptions under wave approvals (phase 7, package P15; spec FR-90,
FR-91; tasks T159).

- With the guard passing, the cloud decides the replan gate too: a feature's replanning (R-F-NNN)
  and the wave's own (R-W<n>). A replanning run follows a feature or a wave, so the guard asks about
  the wave it belongs to. The driver approves a clean replan gate by itself, so one that waits has
  something blocking it, most often a constitution amendment, which stays the owner's (FR-86): under
  wave approvals a blocked replan gate holds, never goes to a revise round.
- The end pack lists every `ASSUMPTION:` the wave's specs and plans recorded (FR-91), with its file
  and line.
"""
from driver import make_sdd_home
from gitrepo import BASE_BRANCH, git
from test_round_trip import CONFIG
from test_wave_approvals_switch import ALLOWED, TODAY, config_with

from sdd_cloud.coordinate import coordination_features
from sdd_cloud.delegated import CLOUD_GATES, cloud_gates_for, run_wave, wave_outcome
from sdd_cloud.waves import wave_assumptions, wave_branch

RECORD = "governance/decisions/agent-delegation.yaml"
MANIFEST = """\
waves:
  - {id: W1, name: First wave}
  - {id: W2, name: Second wave}
features:
  - {id: F-901, title: First probe, wave: W1, description: A synthetic probe feature.}
  - {id: F-904, title: Fourth probe, wave: W2, description: A synthetic probe feature.}
"""


def test_t159_replan_joins_the_cloud_gates_under_the_guard(tmp_path):
    on = config_with(tmp_path, "coordination: {mode: delegated, wave_approvals: true}\n")

    assert "replan" in cloud_gates_for(on, ALLOWED, "W2", TODAY)
    assert cloud_gates_for(CONFIG, ALLOWED, "W2", TODAY) == CLOUD_GATES


def test_t159_a_replanning_run_belongs_to_the_wave_it_follows(tmp_path):
    manifest = tmp_path / "features.yml"
    manifest.write_text(MANIFEST)

    assert run_wave(manifest, "R-W2") == "W2"
    assert run_wave(manifest, "R-F-901") == "W1"
    assert run_wave(manifest, "F-904") == "W2"
    assert run_wave(manifest, "C-0") is None


def test_t159_a_blocked_replan_gate_holds_and_never_goes_to_a_revise_round():
    assert wave_outcome("the review pack lists blocking checks", "replan") == "hold"
    assert wave_outcome("the change amends the constitution", "replan") == "hold"
    assert wave_outcome("the review pack lists blocking checks", "pr") == "reject"


def test_t159_the_end_pack_gathers_every_assumption_the_wave_recorded(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")
    (home / "specs" / "000-earlier").mkdir(parents=True)
    (home / "specs" / "000-earlier" / "spec.md").write_text("ASSUMPTION: from an earlier wave, already landed.\n")
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "an earlier wave's spec")
    git(home, "checkout", "-q", "-b", wave_branch("W1"))
    (home / "specs" / "001-first").mkdir(parents=True)
    (home / "specs" / "001-first" / "spec.md").write_text(
        "# Spec\n\n- FR-001: list the stakeholders.\n- ASSUMPTION: the list shows 25 rows a page.\n")
    (home / "specs" / "001-first" / "plan.md").write_text("# Plan\n\nASSUMPTION: the sample data has 40 records.\n")
    (home / "specs" / "001-first" / "tasks.md").write_text("- [ ] T001 ASSUMPTION: not read; tasks are not specs or plans\n")
    (home / "notes.md").write_text("ASSUMPTION: outside specs, not read.\n")
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "the wave's feature")

    assert wave_assumptions(home, BASE_BRANCH, wave_branch("W1")) == [
        "specs/001-first/plan.md:3: ASSUMPTION: the sample data has 40 records.",
        "specs/001-first/spec.md:4: ASSUMPTION: the list shows 25 rows a page.",
    ]


def test_t173_under_wave_approvals_the_dispatcher_asks_for_each_named_wave_s_replan_draft(tmp_path):
    """Found by the phase 7 end-to-end test (T173): R-W<n>'s replan gate is a cloud gate under wave
    approvals, so the dispatcher must ask for its draft as it does for the wave's features."""
    repo = tmp_path / "repo"
    (repo / "governance" / "decisions").mkdir(parents=True)
    (repo / "features.yml").write_text(MANIFEST)
    (repo / RECORD).write_text("id: DLG-001\nwave_approvals: true\nfeatures_named: []\nwaves_named: [W1]\n")
    off = config_with(tmp_path, f"coordination: {{mode: delegated, features_from: {RECORD}}}\n")
    on = config_with(tmp_path, f"coordination: {{mode: delegated, features_from: {RECORD}, wave_approvals: true}}\n")

    assert coordination_features(repo, on) == ["F-901", "R-W1"]
    assert coordination_features(repo, off) == ["F-901"]
