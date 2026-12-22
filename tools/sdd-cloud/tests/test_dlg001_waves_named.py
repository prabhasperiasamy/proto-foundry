"""DLG-001 names a feature by itself or by its wave (Q18: B; tasks T140).

The owner applied the `waves_named` proposal on 18 Dec 2026 (docs/proposals/dlg-001-waves-named.md),
which says: sdd-cloud reads a feature as named when it is in `features_named`, or when its wave is
in `waves_named`, in the starter, the coordinator's list and `delegation_refusal`. The starter did
(T118). These tests hold the other two to it, so a wave an intake's DLG-001 names (FR-76)
gets the coordinator's drafts and delegated decisions, as the starter's starts.

A feature's wave is read as the driver reads it: its `wave` (or `phase`), else the first wave.

Also: a repository whose sdd-cloud.yaml names the DLG-001 file before that file exists, as a new
one does before its intake drafts DLG-001, opens no feature to coordination instead of failing.
"""
import dataclasses

from driver import DRIVER, make_sdd_home
from gitrepo import git
from test_round_trip import CONFIG

from sdd_cloud.agent_context import COORDINATOR, delegation_refusal
from sdd_cloud.coordinate import coordination_features

RECORD = "governance/decisions/agent-delegation.yaml"
MANIFEST = """\
defaults:
  gate_policy: {medium: [spec, plan, tasks, convergence, pr]}
waves:
  - {id: W1, name: First wave}
  - {id: W2, name: Second wave}
features:
  - {id: F-900, title: Probe, wave: W1, description: A synthetic probe feature.}
  - {id: F-901, title: Second probe, wave: W2, description: A synthetic probe feature.}
  - {id: F-902, title: Third probe, description: A synthetic probe feature with no wave of its own.}
"""
SETTINGS = dataclasses.replace(CONFIG, coordination={"mode": "delegated", "features_from": RECORD})


def home_with_dlg001(tmp_path, features_named=(), waves_named=("W1",)):
    """A repository whose committed DLG-001 names these features and waves."""
    home = make_sdd_home(tmp_path / "laptop")
    (home / "features.yml").write_text(MANIFEST)
    record = home / RECORD
    record.parent.mkdir(parents=True)
    record.write_text('id: DLG-001\ndelegate_github: "claude-coordinator"\nexpires: "2099-12-31"\n'
                      f"features_named: {list(features_named)}\nwaves_named: {list(waves_named)}\n")
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "three probe features and DLG-001")
    return home


def refusal_for(home, feature_id, gate="plan"):
    return delegation_refusal(home, DRIVER, feature_id, gate, COORDINATOR, manifest=home / "features.yml")


def test_t140_the_features_of_a_named_wave_are_open_to_coordination(tmp_path):
    home = home_with_dlg001(tmp_path)

    assert coordination_features(home, SETTINGS) == ["F-900", "F-902"]   # F-902 is in the first wave


def test_t140_a_feature_named_by_itself_stays_open_with_the_named_waves(tmp_path):
    home = home_with_dlg001(tmp_path, features_named=("F-901",))

    assert coordination_features(home, SETTINGS) == ["F-901", "F-900", "F-902"]


def test_t140_the_coordinator_may_decide_for_a_feature_of_a_named_wave(tmp_path):
    home = home_with_dlg001(tmp_path)

    assert refusal_for(home, "F-900") is None
    assert refusal_for(home, "F-902") is None


def test_t140_a_feature_whose_wave_is_not_named_is_left_to_the_owner(tmp_path):
    home = home_with_dlg001(tmp_path)

    assert refusal_for(home, "F-901") == "DLG-001 does not name F-901 or its wave W2. The owner decides."


def test_t140_a_named_wave_does_not_delegate_the_constitution_gate(tmp_path):
    home = home_with_dlg001(tmp_path)

    assert refusal_for(home, "F-900", gate="constitution") == "DLG-001 does not delegate the constitution gate. The owner decides."


def test_t140_a_record_that_does_not_exist_yet_opens_no_feature(tmp_path):
    home = make_sdd_home(tmp_path / "laptop")   # no governance/ folder at all

    assert coordination_features(home, SETTINGS) == []
