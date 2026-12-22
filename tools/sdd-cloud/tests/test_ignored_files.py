"""sdd-cloud's runtime files on the laptop stay out of git (spec FR-23, FR-21; tasks T012).

`run` writes a lease copy under .sdd/cloud/ and `pull` writes the job's audit events under
.sdd/audit.d/. In the main checkout they would otherwise show as untracked files and could be
committed by mistake.
"""
import subprocess

import pytest
from driver import REPO_ROOT


@pytest.mark.parametrize("path", [".sdd/cloud/leases/F-900.json", ".sdd/audit.d/sdd-step-abc12.jsonl"])
def test_fr23_sdd_cloud_runtime_files_are_git_ignored(path):
    ignored = subprocess.run(["git", "check-ignore", "-q", path], cwd=REPO_ROOT)

    assert ignored.returncode == 0, f"{path} is not git-ignored"
