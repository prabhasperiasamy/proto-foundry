"""`sdd seed-record F-NNN` under waiver WVR-SEED-01 (the coordinator's overnight retrospective of
11 Dec 2026, item 8). The waiver is on the base branch (08ad4f58ab) and says the coordinator writes the
record "through the driver". The driver is the owner's to change, so the command is a patch
(docs/proposals/seed-record-command.patch). These tests apply it to a copy of the driver and run it on
synthetic seeds in real git repositories.
"""
import datetime as dt
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys

import pytest
from conftest import MODULE_DIR
from driver import REPO_ROOT
from gitrepo import git

PATCH = MODULE_DIR / "docs" / "proposals" / "seed-record-command.patch"
SEED = "data/synthetic/seeds/sys-001.json"
CHANGES = "data/synthetic/seeds/sys-001-changes.json"
LOG = "data/synthetic/directory/generation-log.json"
WAIVER = "governance/decisions/WVR-SEED-01-version-only-seed-records.md"
RECORDS = "governance/approvals/004-sign-in-probe"
TODAY = dt.date(2026, 12, 11)


def patch_applies(*options: str) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=REPO_ROOT,
                          capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def patched_tools(tmp_path_factory):
    """A copy of the driver's folder with the patch applied (or as it is, once the owner has applied it)."""
    folder = tmp_path_factory.mktemp("driver")
    shutil.copytree(REPO_ROOT / "tools", folder / "tools", ignore=shutil.ignore_patterns("sdd-cloud", "__pycache__"))
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True)
    return folder / "tools"


@pytest.fixture(scope="module")
def seeds(patched_tools):
    spec = importlib.util.spec_from_file_location("sdd_seed_record_patched", patched_tools / "sdd_seed_record.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module   # its dataclasses look themselves up there, as after an import
    spec.loader.exec_module(module)
    return module


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def seed_file(version: str, generation_id: str, person: str = "Synthetic Person A") -> bytes:
    return (json.dumps({"generationId": generation_id, "packVersion": version,
                        "records": [{"displayName": person, "packVersion": None}]}, indent=2) + "\n").encode()


def person_record(generation_id: str, seed: bytes) -> bytes:
    return (f"generationId: {generation_id}\noutcome: approved\nseedSha256: {sha(seed)}\n"
            "feature: 004-sign-in-probe\nreviewer: Test Owner\nrole: \"product owner\"\n").encode()


def log_entry(generation_id, version, seed, record_path, record=None, earlier=None, outcome=None):
    return {"generationId": generation_id, "packVersion": version, "regenerationOf": earlier, "seedSha256": sha(seed),
            "review": {"outcome": outcome or ("approved" if record else "pending"), "recordPath": record_path,
                       "recordSha256": sha(record) if record else None}}


def write(root, path, data: bytes):
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_bytes(data)


def commit_all(root, message):
    git(root, "add", "-A")
    git(root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", message)


def feature_regenerated(tmp_path, new_person="Synthetic Person A", earlier_outcome=None):
    """A base branch with seed GEN-001 approved by a person, and a feature branch that regenerated it as
    GEN-002 for pack 1.1.0, not yet reviewed. Returns the repository, checked out on the feature."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "base")
    old_seed, new_seed = seed_file("1.0.0", "GEN-001"), seed_file("1.1.0", "GEN-002", new_person)
    record = person_record("GEN-001", old_seed)
    first = log_entry("GEN-001", "1.0.0", old_seed, f"{RECORDS}/directory-review-GEN-001.yaml", record,
                      outcome=earlier_outcome)
    write(repo, WAIVER, b"# Waiver WVR-SEED-01 (synthetic copy for the test)\n")
    write(repo, SEED, old_seed)
    write(repo, first["review"]["recordPath"], record)
    write(repo, LOG, log_text([first]))
    commit_all(repo, "base")
    git(repo, "checkout", "-q", "-b", "sdd/F-900")
    second = log_entry("GEN-002", "1.1.0", new_seed, f"{RECORDS}/directory-review-GEN-002.yaml", earlier="GEN-001")
    write(repo, SEED, new_seed)
    write(repo, LOG, log_text([first, second]))
    commit_all(repo, "F-900: npm run generate (pack 1.1.0)")
    return repo


def log_text(entries, changes=()) -> bytes:
    log = {"changeRecordGenerations": list(changes), "entries": entries, "logVersion": "1.0.0"}
    return (json.dumps(log, sort_keys=True, separators=(",", ":")) + "\n").encode()


def seed_review_check_accepts(repo, seed_path, section, generation_id) -> bool:
    """mocks/shared/seed-review-check.ts assertSeedReviewed, step by step, in Python."""
    entry = next(e for e in json.loads((repo / LOG).read_text())[section] if e["generationId"] == generation_id)
    record = (repo / entry["review"]["recordPath"]).read_bytes()
    named = re.search(r"^seedSha256:\s*([0-9a-f]{64})\s*$", record.decode(), re.M)
    return (sha(record) == entry["review"]["recordSha256"] and entry["review"]["outcome"] == "approved"
            and named is not None and named.group(1) == sha((repo / seed_path).read_bytes()))


def on_the_base() -> bool:
    """Whether the base has this proposal: the driver has `sdd seed-record`. The owner applied it on 11 Dec 2026
    (4e7b786bf4); the PR80 and --worktree patches then changed the same lines, so the patch text matches the driver
    neither forward nor in reverse. The other tests here then run the real driver (T104)."""
    driver = (REPO_ROOT / "tools" / "sdd.py").read_text()
    return 'add("seed-record", cmd_seed_record' in driver and "def cmd_seed_record(a)" in driver


def test_the_patch_applies_to_this_branch_or_is_on_the_base():
    assert on_the_base() or patch_applies() or patch_applies("--reverse")


def test_a_version_only_seed_gets_a_committed_record_that_the_seed_check_accepts(seeds, tmp_path):
    repo = feature_regenerated(tmp_path)

    written = seeds.record_version_only_seeds(repo, "F-900", "base", TODAY)

    assert written == [f"{RECORDS}/directory-review-GEN-002.yaml"]
    assert seed_review_check_accepts(repo, SEED, "entries", "GEN-002")
    record = (repo / written[0]).read_text()
    for line in ("reviewer: claude-coordinator", "waiver: WVR-SEED-01",
                 f'relies_on: "{RECORDS}/directory-review-GEN-001.yaml"',
                 f"earlier_seed_sha256: {sha(seed_file('1.0.0', 'GEN-001'))}",
                 f"seedSha256: {sha(seed_file('1.1.0', 'GEN-002'))}"):
        assert line in record
    assert git(repo, "status", "--porcelain") == ""
    assert "WVR-SEED-01" in git(repo, "log", "-1", "--format=%s")
    assert git(repo, "diff", "--name-only", "HEAD~1", "HEAD").split() == sorted([LOG, written[0]])


def test_a_seed_with_any_other_change_is_refused_and_nothing_is_written(seeds, tmp_path):
    repo = feature_regenerated(tmp_path, new_person="Synthetic Person B")
    head = git(repo, "rev-parse", "HEAD")

    with pytest.raises(seeds.SeedRefused, match="product owner"):
        seeds.record_version_only_seeds(repo, "F-900", "base", TODAY)

    assert git(repo, "rev-parse", "HEAD") == head and git(repo, "status", "--porcelain") == ""


def test_a_seed_whose_earlier_generation_is_not_approved_is_refused(seeds, tmp_path):
    repo = feature_regenerated(tmp_path, earlier_outcome="rejected")

    with pytest.raises(seeds.SeedRefused, match="approved generation"):
        seeds.record_version_only_seeds(repo, "F-900", "base", TODAY)
    assert git(repo, "status", "--porcelain") == ""


def test_a_record_already_at_the_path_is_never_overwritten(seeds, tmp_path):
    repo = feature_regenerated(tmp_path)
    write(repo, f"{RECORDS}/directory-review-GEN-002.yaml", b"outcome: pending\n")

    with pytest.raises(seeds.SeedRefused, match="already exists"):
        seeds.record_version_only_seeds(repo, "F-900", "base", TODAY)
    assert (repo / RECORDS / "directory-review-GEN-002.yaml").read_bytes() == b"outcome: pending\n"


def test_a_seed_with_its_record_needs_nothing_more(seeds, tmp_path):
    repo = feature_regenerated(tmp_path)
    seeds.record_version_only_seeds(repo, "F-900", "base", TODAY)
    head = git(repo, "rev-parse", "HEAD")

    assert seeds.record_version_only_seeds(repo, "F-900", "base", TODAY) == []
    assert git(repo, "rev-parse", "HEAD") == head


def test_after_the_waiver_ends_nothing_is_written(seeds, tmp_path):
    repo = feature_regenerated(tmp_path)

    with pytest.raises(seeds.SeedRefused, match="ended"):
        seeds.record_version_only_seeds(repo, "F-900", "base", dt.date(2027, 4, 1))
    assert git(repo, "status", "--porcelain") == ""


def test_the_change_records_seed_is_compared_without_its_review_id(seeds, tmp_path):
    repo = feature_regenerated(tmp_path)
    old, new = changes_seed("1.0.0", "GEN-009-R1"), changes_seed("1.1.0", "GEN-009-R2")
    record = person_record("GEN-009-R1", old)
    first = log_entry("GEN-009-R1", "1.0.0", old, f"{RECORDS}/change-records-review-GEN-009-R1.yaml", record)
    second = log_entry("GEN-009-R2", "1.1.0", new, f"{RECORDS}/change-records-review-GEN-009-R2.yaml",
                       earlier="GEN-009-R1")
    entries = json.loads((repo / LOG).read_text())["entries"]
    write(repo, CHANGES, old)
    write(repo, first["review"]["recordPath"], record)
    write(repo, LOG, log_text(entries, [first]))
    commit_all(repo, "the approved change records")
    write(repo, CHANGES, new)
    write(repo, LOG, log_text(entries, [first, second]))
    commit_all(repo, "F-900: npm run generate (change records, pack 1.1.0)")

    written = seeds.record_version_only_seeds(repo, "F-900", "base", TODAY)

    assert f"{RECORDS}/change-records-review-GEN-009-R2.yaml" in written
    assert seed_review_check_accepts(repo, CHANGES, "changeRecordGenerations", "GEN-009-R2")


def changes_seed(version: str, review_id: str) -> bytes:
    return (json.dumps({"changes": [{"kind": "joiner", "account": "synthetic-account-1"}],
                        "generation": {"configVersion": "1.0.0", "reviewRecordId": review_id},
                        "packVersion": version}, indent=2) + "\n").encode()


def test_the_driver_offers_the_command(patched_tools, tmp_path):
    shown = subprocess.run([sys.executable, str(patched_tools / "sdd.py"), "seed-record", "--help"],
                           cwd=tmp_path, capture_output=True, text=True)

    assert shown.returncode == 0, shown.stderr
    assert "usage:" in shown.stdout and "seed-record" in shown.stdout
