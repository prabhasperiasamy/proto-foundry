"""The proposed .gitleaks.toml change for synthetic UUIDs (docs/proposals/gitleaks-synthetic-uuids.md;
Q17: A; FR-77; tasks T129).

`.gitleaks.toml` is human-owned, so the change is a patch for the product owner to apply. These
tests run the cloud job's own scan (`redact.scan_archive`) on a state archive like the one in which
the generic rule flagged 22 synthetic mention keys (phase5-evidence.md, part C), once with the rules
as they are and once with the patch applied to a copy.

Every value is made at run time, so no secret-looking text is committed (as in test_redact.py).
"""
import math
import secrets
import shutil
import subprocess
import tarfile
import uuid
from collections import Counter

import pytest
from conftest import MODULE_DIR
from driver import REPO_ROOT

from sdd_cloud.redact import scan_archive

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

PATCH = MODULE_DIR / "docs" / "proposals" / "gitleaks-synthetic-uuids.patch"
CONFIG = ".gitleaks.toml"
MARK = "is a synthetic id, not a secret (Q17)"   # the new allowlist's description
GENERIC = "generic-api-key"
# The generic rule flags a value whose entropy is 3.5 or more; the 22 real ones scored 3.50 to 3.75.
FLAGGED_ENTROPY = 3.6


def patch_applies(*options: str) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=REPO_ROOT,
                          capture_output=True).returncode == 0


def on_the_base() -> bool:
    return MARK in (REPO_ROOT / CONFIG).read_text()


@pytest.fixture(scope="module")
def configs(tmp_path_factory):
    """The rules as they are on this branch, and a copy with the patch applied (the same once it is)."""
    folder = tmp_path_factory.mktemp("gitleaks-q17")
    current, patched = folder / "current" / CONFIG, folder / "patched" / CONFIG
    for path in (current, patched):
        path.parent.mkdir()
        shutil.copy(REPO_ROOT / CONFIG, path)
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=patched.parent, check=True)
    return current, patched


def entropy(text: str) -> float:
    counts = Counter(text)
    return -sum(n / len(text) * math.log2(n / len(text)) for n in counts.values())


def synthetic_ids(count: int = 3) -> list[str]:
    """Random UUIDs with an entropy the generic rule flags."""
    ids = []
    while len(ids) < count:
        value = str(uuid.uuid4())
        if entropy(value) >= FLAGGED_ENTROPY:
            ids.append(value)
    return ids


def rules_found(tmp_path, config, log_text: str) -> list[str]:
    """The cloud job's scan of a state archive whose test log holds `log_text`."""
    folder = tmp_path / f"scan-{secrets.token_hex(4)}"
    (folder / "worktree" / ".sdd-verify").mkdir(parents=True)
    (folder / "worktree" / ".sdd-verify" / "verify.log").write_text(log_text)
    archive = folder / "state.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(str(folder / "worktree"), arcname="worktree")
    return [finding.rule for finding in scan_archive(archive, config, folder, {})]


def mention_rows(values) -> str:
    return "".join(f'{{"sample_mentionKey":"{value}"}}\n' for value in values)


def test_fr77_the_gitleaks_patch_applies_to_this_branch_or_is_on_the_base():
    assert on_the_base() or patch_applies() or patch_applies("--reverse")


def test_fr77_today_the_generic_rule_flags_a_key_whose_value_is_one_uuid(configs, tmp_path):
    if on_the_base():
        pytest.skip("the base already has the change, so there is no 'today' to show")
    assert GENERIC in rules_found(tmp_path, configs[0], mention_rows(synthetic_ids()))


def test_fr77_the_patched_rules_pass_a_key_whose_value_is_exactly_one_uuid(configs, tmp_path):
    assert rules_found(tmp_path, configs[1], mention_rows(synthetic_ids())) == []


def test_fr77_the_patched_rules_still_flag_a_uuid_with_anything_around_it(configs, tmp_path):
    assert GENERIC in rules_found(tmp_path, configs[1], mention_rows([f"x{synthetic_ids(1)[0]}"]))


def test_fr77_the_patched_rules_still_catch_a_key_like_secret(configs, tmp_path):
    # A random value can hold one of the generic rule's stop words, so draw until today's rules flag one.
    for _ in range(20):
        line = f'api_key = "{secrets.token_urlsafe(24)}"\n'
        if GENERIC in rules_found(tmp_path, configs[0], line):
            break
    else:
        pytest.fail("no random key-like value was flagged by today's rules in 20 draws")

    assert GENERIC in rules_found(tmp_path, configs[1], line)


def test_fr77_a_vendor_rule_for_uuid_shaped_keys_still_applies(configs, tmp_path):
    line = f'heroku_api_key = "{synthetic_ids(1)[0]}"\n'

    assert "heroku-api-key" in rules_found(tmp_path, configs[1], line)
