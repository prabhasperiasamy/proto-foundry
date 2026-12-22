"""The proposed DLG-001 version for two approvals per wave (docs/proposals/dlg-001-wave-approvals.md;
spec FR-84, FR-87, FR-89, FR-90; tasks T147).

DLG-001 is human-owned, so the change is a patch for the product owner to apply. These tests apply
it to a copy of this branch's record and check that the patched record passes the wave-approvals
guard (T155) while today's record does not, and that the fields the driver, the gate check and
sdd-cloud read keep their form.
"""
import datetime as dt
import re
import shutil
import subprocess

import pytest
import yaml
from conftest import MODULE_DIR
from driver import REPO_ROOT

from sdd_cloud.delegated import wave_approvals_refusal

PATCH = MODULE_DIR / "docs" / "proposals" / "dlg-001-wave-approvals.patch"
RECORD = "governance/decisions/agent-delegation.yaml"
TODAY = dt.date(2026, 12, 19)


def patch_applies(*options: str) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=REPO_ROOT,
                          capture_output=True).returncode == 0


def on_the_base() -> bool:
    return yaml.safe_load((REPO_ROOT / RECORD).read_text()).get("wave_approvals") is True


@pytest.fixture(scope="module")
def records(tmp_path_factory) -> tuple[dict, str]:
    """The record on this branch, and the patched text (the record itself once applied)."""
    folder = tmp_path_factory.mktemp("dlg001-wave-approvals")
    (folder / RECORD).parent.mkdir(parents=True)
    shutil.copy(REPO_ROOT / RECORD, folder / RECORD)
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True)
    return yaml.safe_load((REPO_ROOT / RECORD).read_text()), (folder / RECORD).read_text()


def test_t147_the_patch_applies_to_this_branch_or_is_on_the_base():
    assert on_the_base() or patch_applies() or patch_applies("--reverse")


def test_t147_the_patched_record_passes_the_guard_and_todays_does_not(records):
    current, patched_text = records
    patched = yaml.safe_load(patched_text)

    assert wave_approvals_refusal(patched, TODAY) is None
    if not on_the_base():
        assert "does not allow wave approvals" in wave_approvals_refusal(current, TODAY)


def test_t147_the_fields_code_reads_keep_their_form(records):
    current, patched_text = records
    patched = yaml.safe_load(patched_text)

    for key in ("delegate_github", "features_named", "waves_named"):
        assert patched[key] == current[key]
    # sdd_governed.delegated_agent reads these two lines with regular expressions, not YAML.
    assert re.search(r'^delegate_github:\s*"?claude-coordinator"?\s*$', patched_text, re.M)
    assert re.search(r'^expires:\s*"?\d{4}-\d{2}-\d{2}"?\s*$', patched_text, re.M)


def test_t147_the_scope_keeps_the_base_main_and_the_constitution_a_persons(records):
    scope = yaml.safe_load(records[1])["wave_approvals_scope"]
    for kept in ("never decides the constitution", "never merges into the base branch or main",
                 "never releases or deploys", "never records a start or end approval"):
        assert kept in scope
