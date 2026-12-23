"""The start gate and the two-gate mode (ADR-ENGINE-01) in tools/sdd.py and tools/sdd_governed.py.

The driver reads its repository from SDD_HOME and SDD_MANIFEST at import, so each test imports it afresh
against a temporary repository: a features.yml with two tiers, a closed constitution, no runs.
Run: uv run --quiet --python 3.11 --with pytest --with pyyaml pytest tests/test_driver_gates.py -q
"""
import datetime as dt
import importlib.util
import json
import os
import sys
from argparse import Namespace
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"

MANIFEST = """\
defaults:
  gate_policy:
    low:  [pr]
    high: [start, pr]
  governed_gates: policy
features:
  - id: F-001
    title: Sign-in
    risk: high
    description: "A person signs in with the organisation account."
    out_of_scope: "Password reset."
  - id: F-002
    title: Home page
    risk: low
    description: "The home page lists the cards."
"""


def load_driver(repo: Path, manifest: str = MANIFEST):
    """Import tools/sdd.py against `repo`, with the constitution already closed."""
    (repo / "features.yml").write_text(manifest)
    state = repo / ".sdd" / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "C-0.json").write_text(json.dumps({"id": "C-0", "closed": True}))
    os.environ["SDD_HOME"] = str(repo)
    os.environ["SDD_MANIFEST"] = str(repo / "features.yml")
    sys.path.insert(0, str(TOOLS))
    sys.modules.pop("sdd_governed", None)
    spec = importlib.util.spec_from_file_location("sdd_under_test", TOOLS / "sdd.py")
    sdd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sdd)
    return sdd


@pytest.fixture
def sdd(tmp_path):
    return load_driver(tmp_path)


# --- the start gate ----------------------------------------------------------------------------------------------

def test_the_tier_policy_may_name_the_start_gate(sdd):
    defaults, feats = sdd.load_manifest()
    assert sdd.manual_gates(feats["F-001"], defaults) == {"start", "constitution", "pr"}
    assert sdd.manual_gates(feats["F-002"], defaults) == {"constitution", "pr"}


def test_a_feature_with_a_start_gate_waits_for_a_person_before_its_first_run(sdd):
    defaults, feats = sdd.load_manifest()
    assert sdd.status_of("F-001", feats["F-001"]) == ("awaiting", "start")
    assert sdd.status_of("F-002", feats["F-002"]) == ("ready", "")


def test_approving_the_start_gate_makes_the_feature_ready(sdd, capsys):
    sdd.load_manifest()
    assert sdd.cmd_approve(Namespace(id="F-001", gate="start", by="jane", comment=None, allow_open=False)) == 0
    decision = json.loads((sdd.SDD / "approvals" / "F-001" / "start.json").read_text())
    assert decision["decision"] == "approved" and decision["by"] == "jane"
    assert "ready" in capsys.readouterr().out
    defaults, feats = sdd.load_manifest()
    assert sdd.status_of("F-001", feats["F-001"]) == ("ready", "")


def test_the_start_gate_cannot_be_rejected_only_changed_in_the_backlog(sdd):
    sdd.load_manifest()
    with pytest.raises(SystemExit):
        sdd.cmd_reject(Namespace(id="F-001", gate="start", by="jane", message="no"))
    assert not (sdd.SDD / "approvals" / "F-001" / "start.json").exists()


def test_the_start_review_pack_shows_the_brief_from_the_backlog(sdd, capsys):
    sdd.load_manifest()
    sdd.cmd_review(Namespace(id="F-001", gate=None))
    out = capsys.readouterr().out
    assert "F-001 / start gate" in out and "Sign-in" in out and "organisation account" in out
    assert "Password reset" in out and "constitution, pr, start" in out
    assert (sdd.SDD / "review" / "F-001" / "start.md").is_file()


def test_the_start_gate_is_never_a_workflow_step_but_the_command_answers_sensibly(sdd, tmp_path, capsys):
    sdd.load_manifest()
    assert sdd.cmd_gate(Namespace(id="F-001", gate="start", manual="start,pr")) == sdd.EXIT_PENDING
    sdd.jwrite(sdd.SDD / "approvals" / "F-001" / "start.json", {"decision": "approved", "by": "jane"})
    assert sdd.cmd_gate(Namespace(id="F-001", gate="start", manual="start,pr")) == 0


# --- which gates a person decides ---------------------------------------------------------------------------------

def test_a_governed_repository_in_all_mode_makes_every_workflow_gate_a_persons(sdd):
    gates = sdd.gates_for_a_person("pr", governed_repo=True, mode="all")
    assert gates == {"constitution", "spec", "plan", "tasks", "convergence", "pr"}


def test_a_governed_repository_in_policy_mode_keeps_the_tier_policy(sdd):
    assert sdd.gates_for_a_person("start,pr", governed_repo=True, mode="policy") == {"start", "constitution", "pr"}
    assert sdd.gates_for_a_person("spec,plan,pr", governed_repo=False, mode="all") == {"spec", "plan", "constitution", "pr"}


def test_an_unknown_governed_gates_value_is_a_manifest_error(tmp_path):
    sdd = load_driver(tmp_path, MANIFEST.replace("governed_gates: policy", "governed_gates: sometimes"))
    with pytest.raises(SystemExit):
        sdd.load_manifest()


# --- the delegate the policy approves as --------------------------------------------------------------------------

def write_delegation(repo: Path, expires: str) -> None:
    path = repo / "governance" / "decisions" / "agent-delegation.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'id: DLG-001\ndelegate_name: "Coordinator agent"\ndelegate_github: "claude-coordinator"\n'
                    f'expires: "{expires}"\n')


def test_the_policy_approves_as_the_delegate_while_the_delegation_is_valid(sdd, tmp_path):
    write_delegation(tmp_path, (dt.date.today() + dt.timedelta(days=30)).isoformat())
    assert sdd.governed.policy_approver(tmp_path) == ("claude-coordinator", "Coordinator agent")


def test_the_policy_has_no_approver_without_a_valid_delegation(sdd, tmp_path):
    assert sdd.governed.policy_approver(tmp_path) is None
    write_delegation(tmp_path, "2020-01-01")
    assert sdd.governed.policy_approver(tmp_path) is None


def test_a_clean_gate_in_a_governed_repository_waits_when_no_delegate_is_named(sdd, tmp_path, capsys):
    """auto_approve must not write a decision when the library record cannot name a valid delegate."""
    (tmp_path / "governance" / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "governance" / "scripts" / "check_gate.py").write_text("# governed\n")
    assert sdd.auto_approve("F-002", "plan", tmp_path, {"number": 2}) is False
    assert not (sdd.SDD / "approvals" / "F-002" / "plan.json").exists()
    assert "names no valid delegate" in capsys.readouterr().out


def test_a_clean_gate_outside_governance_is_approved_by_the_policy(sdd, tmp_path, capsys):
    assert sdd.auto_approve("F-002", "plan", tmp_path, {"number": 2}) is True
    decision = json.loads((sdd.SDD / "approvals" / "F-002" / "plan.json").read_text())
    assert decision == {**decision, "decision": "approved", "by": "auto-policy"}
