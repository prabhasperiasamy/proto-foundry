"""`sdd seed-record F-NNN --worktree <train folder>`: the driver writes a version-only seed record in a merge-train
branch (spec FR-63; task T092). The owner chose this on 11 Dec 2026 ("Driver patch"), because WVR-SEED-01 says the
records are written "through the driver". The driver is the owner's to change, so the option is a patch
(docs/proposals/seed-record-worktree.patch). These tests apply it to a copy of the driver, after item 8's patch and
the pr-gate patch where this branch does not have them yet, and run the driver on synthetic seeds.
"""
import json
import shutil
import subprocess

import pytest
from conftest import MODULE_DIR
from driver import REPO_ROOT, make_sdd_home, run_driver
from gitrepo import BASE_BRANCH, git
from test_seed_record_proposal import (LOG, RECORDS, SEED, WAIVER, commit_all, log_entry, log_text, person_record,
                                       seed_file, seed_review_check_accepts, write)

PROPOSALS = MODULE_DIR / "docs" / "proposals"
PATCH = PROPOSALS / "seed-record-worktree.patch"
# The driver patches the base branch already has, in the order they were applied there.
EARLIER_PATCHES = [PROPOSALS / "seed-record-command.patch", PROPOSALS / "pr-gate-task-ratio.patch"]
TRAIN = "train-20261211T120000-ab12"


def applies(patch, cwd, *options: str) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(patch)], cwd=cwd, capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def patched_driver(tmp_path_factory):
    """A copy of the driver's folder as the base branch has it, with this patch applied (or as it is, once the
    owner has applied it)."""
    folder = tmp_path_factory.mktemp("driver")
    shutil.copytree(REPO_ROOT / "tools", folder / "tools", ignore=shutil.ignore_patterns("sdd-cloud", "__pycache__"))
    for patch in [*EARLIER_PATCHES, PATCH]:
        if applies(patch, folder, "--include=tools/*"):   # the copy holds tools/ only; the pr-gate patch has more
            subprocess.run(["git", "apply", "--include=tools/*", str(patch)], cwd=folder, check=True)
    return folder / "tools" / "sdd.py"


def home_with_a_car(tmp_path, feature_id: str = "F-900"):
    """An SDD home whose base has an approved seed GEN-001 and the waiver, and a merge-train folder for
    `feature_id` that regenerated the seed as GEN-002 for pack 1.1.0, not yet reviewed. Returns (home, car folder)."""
    home = make_sdd_home(tmp_path)
    old_seed, new_seed = seed_file("1.0.0", "GEN-001"), seed_file("1.1.0", "GEN-002")
    record = person_record("GEN-001", old_seed)
    first = log_entry("GEN-001", "1.0.0", old_seed, f"{RECORDS}/directory-review-GEN-001.yaml", record)
    write(home, WAIVER, b"# Waiver WVR-SEED-01 (synthetic copy for the test)\n")
    write(home, SEED, old_seed)
    write(home, first["review"]["recordPath"], record)
    write(home, LOG, log_text([first]))
    commit_all(home, "base: an approved seed")
    car = home / ".sdd" / "trains" / TRAIN / f"2-{feature_id}"
    git(home, "worktree", "add", "-q", "-b", f"sdd-train/{TRAIN}/2-{feature_id}", str(car), BASE_BRANCH)
    second = log_entry("GEN-002", "1.1.0", new_seed, f"{RECORDS}/directory-review-GEN-002.yaml", earlier="GEN-001")
    write(car, SEED, new_seed)
    write(car, LOG, log_text([first, second]))
    commit_all(car, "a car: npm run generate (pack 1.1.0)")
    return home, car


def test_the_patch_applies_to_the_driver_as_the_base_has_it_or_is_already_applied(patched_driver):
    assert "--worktree" in patched_driver.read_text()
    assert applies(PATCH, patched_driver.parent.parent, "--reverse")


def test_seed_record_with_worktree_writes_and_commits_the_record_in_the_train_folder(patched_driver, tmp_path):
    home, car = home_with_a_car(tmp_path)
    base_head = git(home, "rev-parse", BASE_BRANCH)

    done = run_driver(home, "seed-record", "F-900", "--worktree", str(car), driver=patched_driver)

    assert done.returncode == 0, done.stdout + done.stderr
    written = f"{RECORDS}/directory-review-GEN-002.yaml"
    assert f"wrote and committed {written}" in done.stdout
    assert seed_review_check_accepts(car, SEED, "entries", "GEN-002")
    assert git(car, "status", "--porcelain") == "" and "WVR-SEED-01" in git(car, "log", "-1", "--format=%s")
    assert git(home, "rev-parse", BASE_BRANCH) == base_head          # nothing outside the train branch
    audit = [json.loads(line) for line in (home / ".sdd" / "audit.jsonl").read_text().splitlines()]
    assert any(event.get("event") == "seed_record_written" and event.get("worktree") == str(car.resolve())
               for event in audit)


def test_seed_record_refuses_a_folder_outside_the_train_folders(patched_driver, tmp_path):
    home, car = home_with_a_car(tmp_path)
    elsewhere = home / ".sdd" / "worktrees" / "F-900"
    git(home, "worktree", "add", "-q", "-b", "sdd/F-900", str(elsewhere), BASE_BRANCH)

    done = run_driver(home, "seed-record", "F-900", "--worktree", str(elsewhere), driver=patched_driver)

    assert done.returncode != 0 and "merge-train folder" in done.stdout + done.stderr
    assert git(elsewhere, "log", "-1", "--format=%s") == "base: an approved seed"


def test_seed_record_refuses_a_train_folder_of_another_feature(patched_driver, tmp_path):
    home, car = home_with_a_car(tmp_path, feature_id="F-901")

    done = run_driver(home, "seed-record", "F-900", "--worktree", str(car), driver=patched_driver)

    assert done.returncode != 0 and "not on a merge-train branch for F-900" in done.stdout + done.stderr
    assert git(car, "log", "-1", "--format=%s") == "a car: npm run generate (pack 1.1.0)"


def test_without_worktree_seed_record_never_touches_a_train_folder(patched_driver, tmp_path):
    home, car = home_with_a_car(tmp_path)

    done = run_driver(home, "seed-record", "F-900", driver=patched_driver)

    # As before the patch: F-900 has no worktree in its state, and the driver reads Path("") as the folder it runs
    # in (here the home, whose seed is approved), so it records nothing.
    assert done.returncode == 0 and "nothing to record" in done.stdout
    assert git(car, "log", "-1", "--format=%s") == "a car: npm run generate (pack 1.1.0)"


def test_the_proposal_note_says_what_the_owner_runs():
    note = (PROPOSALS / "seed-record-worktree.md").read_text()

    assert "apply --check" in note and "seed-record-worktree.patch" in note
    assert "Driver patch" in note and "WVR-SEED-01" in note
