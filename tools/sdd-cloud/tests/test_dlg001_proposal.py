"""The proposed DLG-001 change for cloud approvals (docs/proposals/dlg-001-cloud-approvals.md; FR-50).

DLG-001 is human-owned, so the change is a patch for the product owner to apply. These tests apply
it to a copy of this branch's record and check two things. First, the fields the driver, the gate
check and sdd-cloud read keep their values. Second, the new wording names exactly the gates that
delegated mode may approve in the cloud.
"""
import re
import shutil
import subprocess

import pytest
import yaml
from conftest import MODULE_DIR
from driver import REPO_ROOT

from sdd_cloud.delegated import CLOUD_GATES

PATCH = MODULE_DIR / "docs" / "proposals" / "dlg-001-cloud-approvals.patch"
RECORD = "governance/decisions/agent-delegation.yaml"
# The fields code reads: the driver and check_gate.py (delegate_github, expires), sdd-cloud (features_named).
READ_BY_CODE = ("delegate_github", "expires", "features_named")


def patch_applies(*options: str) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=REPO_ROOT,
                          capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def records(tmp_path_factory) -> tuple[dict, str]:
    """The record as it is on this branch, and the patched text (the same text once applied)."""
    folder = tmp_path_factory.mktemp("dlg001")
    (folder / RECORD).parent.mkdir(parents=True)
    shutil.copy(REPO_ROOT / RECORD, folder / RECORD)
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True)
    return yaml.safe_load((REPO_ROOT / RECORD).read_text()), (folder / RECORD).read_text()


def on_the_base() -> bool:
    """Whether the base has this proposal: the record has the two fields the patch adds. The owner
    applied it on 10 Dec 2026 (9b0cd8284c), then changed the same lines (the expiry, on 16 Dec), so
    the patch text matches the record neither forward nor in reverse. The `records` fixture then
    reads the real record, as T104's proposal tests do (T109)."""
    record = yaml.safe_load((REPO_ROOT / RECORD).read_text())
    return "cloud_job_approvals" in record and "sdd_cloud" in record


def test_fr50_the_dlg001_patch_applies_to_this_branch_or_is_on_the_base():
    assert on_the_base() or patch_applies() or patch_applies("--reverse")


def test_fr50_the_patched_record_keeps_every_field_code_reads(records):
    current, patched_text = records
    patched = yaml.safe_load(patched_text)

    assert {key: patched[key] for key in READ_BY_CODE} == {key: current[key] for key in READ_BY_CODE}
    # sdd_governed.delegated_agent reads these two lines with regular expressions, not YAML.
    assert re.search(r'^delegate_github:\s*"?claude-coordinator"?\s*$', patched_text, re.M)
    assert re.search(rf'^expires:\s*"?{current["expires"]}"?\s*$', patched_text, re.M)


def test_fr50_the_record_names_the_gates_delegated_mode_may_approve_in_the_cloud(records):
    wording = yaml.safe_load(records[1])["cloud_job_approvals"]
    approves = wording.split(" gate of a feature")[0]
    never = wording.split("never decides the ")[1]

    assert all(gate in approves for gate in CLOUD_GATES)
    assert "pr" not in CLOUD_GATES and "pr gate" in never and "constitution" in never
