"""Tests for the small sdd-cloud adapter in tools/sdd.py (plan section 9, A1 to A6;
spec FR-21, FR-25, FR-28, FR-57; tasks T009).

Each test runs the real driver against a temporary SDD_HOME with the one-feature probe manifest.
The "unchanged" tests compare this branch's driver with the driver as it was before the adapter
(DRIVER_BEFORE_ADAPTER), on the same commands, so the laptop's behaviour is proven the same.
"""
import json
import shutil
import subprocess

import pytest
from driver import DRIVER, FEATURE_ID, REPO_ROOT, load_driver_module, make_sdd_home, run_driver

DRIVER_BEFORE_ADAPTER = "7203d19"   # the base commit this branch was cut from; tools/sdd.py had no adapter
RUN_ID = "F-900-20261208T000000-ab12"
RUN_ENVIRONMENT = "cloud job sdd-step-abc12; Linux; browser: Playwright Chromium (Playwright 1.65.1)"
FIXED_TIME = "2026-12-08T00:00:00+00:00"


@pytest.fixture
def old_driver(tmp_path):
    """tools/sdd.py and its helper as they were before the adapter."""
    folder = tmp_path / "driver-before"
    folder.mkdir()
    source = subprocess.run(["git", "show", f"{DRIVER_BEFORE_ADAPTER}:tools/sdd.py"], cwd=REPO_ROOT,
                            capture_output=True, text=True, check=True).stdout
    (folder / "sdd.py").write_text(source)
    shutil.copy(REPO_ROOT / "tools" / "sdd_governed.py", folder / "sdd_governed.py")
    return folder / "sdd.py"


def write_lease_copy(home):
    leases = home / ".sdd" / "cloud" / "leases"
    leases.mkdir(parents=True)
    (leases / f"{FEATURE_ID}.json").write_text(json.dumps({"feature": FEATURE_ID, "run_id": RUN_ID, "state": "held"}))


def status_row(home, **extra):
    rows = json.loads(run_driver(home, "status", "--json", **extra).stdout)
    return next(row for row in rows if row["id"] == FEATURE_ID)


def test_a1_audit_lines_go_to_the_file_named_in_sdd_audit_file(tmp_path):
    home = make_sdd_home(tmp_path)

    run_driver(home, "reject", FEATURE_ID, "spec", "-m", "change it", SDD_AUDIT_FILE=".sdd/audit.d/exec1.jsonl")

    lines = (home / ".sdd" / "audit.d" / "exec1.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["event"] == "rejected"
    assert not (home / ".sdd" / "audit.jsonl").exists()


def test_a2_reconcile_and_entry_checks_do_nothing_in_a_cloud_job(tmp_path, monkeypatch):
    home = make_sdd_home(tmp_path)
    (home / "features.yml").write_text((home / "features.yml").read_text()
                                       + "waves:\n  - {id: W1, name: One, entry_check: 'true'}\n")
    finished_replan = home / ".sdd" / "worktrees" / "R-F-001"
    (finished_replan / ".specify" / "workflows" / "runs" / "r1").mkdir(parents=True)
    (finished_replan / ".specify" / "workflows" / "runs" / "r1" / "state.json").write_text('{"status": "completed"}')
    (home / ".sdd" / "state" / "R-F-001.json").write_text(json.dumps(
        {"id": "R-F-001", "run_id": "r1", "worktree": str(finished_replan)}))
    sdd = load_driver_module(home, monkeypatch, SDD_CLOUD_JOB="1")
    sdd.load_manifest()

    assert sdd.reconcile() == []
    assert sdd.entry_checks_due() == []
    assert "closed" not in json.loads((home / ".sdd" / "state" / "R-F-001.json").read_text())


def test_a4_a_lease_copy_shows_the_feature_as_cloud(tmp_path):
    home = make_sdd_home(tmp_path)
    write_lease_copy(home)

    row = status_row(home)

    assert row["status"] == "cloud"
    assert row["detail"] == f"held {RUN_ID}"


def test_a3_a_cloud_job_ignores_a_lease_copy(tmp_path):
    home = make_sdd_home(tmp_path)
    write_lease_copy(home)

    assert status_row(home, SDD_CLOUD_JOB="1")["status"] == "ready"


@pytest.mark.parametrize("command", [["approve", FEATURE_ID, "spec"], ["retry", FEATURE_ID], ["merge", FEATURE_ID]])
def test_a4_commands_that_check_status_refuse_a_cloud_feature(tmp_path, command):
    home = make_sdd_home(tmp_path)
    write_lease_copy(home)

    result = run_driver(home, *command)

    assert result.returncode != 0
    assert "status: cloud" in result.stderr


def test_a4_start_and_advance_skip_a_cloud_feature(tmp_path):
    home = make_sdd_home(tmp_path)
    write_lease_copy(home)

    started = run_driver(home, "start", FEATURE_ID)
    advanced = run_driver(home, "advance", FEATURE_ID)

    assert "skipped (cloud" in started.stdout
    assert "nothing to advance" in advanced.stdout
    assert not (home / ".sdd" / "worktrees").exists()


@pytest.mark.parametrize("command", [["reject", FEATURE_ID, "spec", "-m", "change it"], ["reset", FEATURE_ID],
                                     ["rebind", FEATURE_ID, "spec", "--yes"], ["mark-merged", FEATURE_ID]])
def test_a5_commands_without_a_status_check_refuse_a_cloud_feature(tmp_path, command):
    home = make_sdd_home(tmp_path)
    write_lease_copy(home)

    result = run_driver(home, *command)

    assert result.returncode != 0
    assert f"sdd-cloud pull {FEATURE_ID}" in result.stderr
    assert not (home / ".sdd" / "approvals").exists()


COMMANDS_WITHOUT_A_LEASE = [
    ["status", "--json"], ["start", FEATURE_ID], ["status", "--json"], ["approve", FEATURE_ID, "plan"],
    ["retry", FEATURE_ID], ["merge", FEATURE_ID], ["advance", FEATURE_ID],
    ["reject", FEATURE_ID, "spec", "-m", "change it"], ["status", "--json"], ["reset", FEATURE_ID],
]


def run_commands(home, driver):
    """Run COMMANDS_WITHOUT_A_LEASE in order; return each result with the home folder masked."""
    results = []
    for command in COMMANDS_WITHOUT_A_LEASE:
        done = run_driver(home, *command, driver=driver)
        results.append((command, done.returncode, done.stdout.replace(str(home), "<home>"),
                        done.stderr.replace(str(home), "<home>")))
    return results


def test_a1_to_a5_change_nothing_on_the_laptop_without_a_lease(tmp_path, old_driver):
    before = run_commands(make_sdd_home(tmp_path / "before"), old_driver)
    after = run_commands(make_sdd_home(tmp_path / "after"), DRIVER)

    assert after == before


def make_verified_worktree(home):
    (home / ".sdd-verify").mkdir()
    (home / ".sdd-verify" / "verify.exit").write_text("0\n")
    (home / ".sdd-verify" / "verify.log").write_text("12 passed\n")
    return home


def test_a6_a_cloud_run_pack_states_the_environment_in_its_header_and_by_the_tests(tmp_path, monkeypatch):
    home = make_verified_worktree(make_sdd_home(tmp_path))
    sdd = load_driver_module(home, monkeypatch, SDD_RUN_ENVIRONMENT=RUN_ENVIRONMENT)
    sdd.load_manifest()

    pack, _ = sdd.build_pack(FEATURE_ID, "pr", home, {"base_ref": "HEAD", "number": 1})

    lines = pack.splitlines()
    assert f"- run environment: {RUN_ENVIRONMENT}" in lines[:8]
    verification = lines.index("## Verification exit code: `0`")
    assert lines[verification + 1] == f"- run environment: {RUN_ENVIRONMENT}"


def test_a6_the_pack_is_unchanged_without_a_run_environment(tmp_path, monkeypatch, old_driver):
    home = make_verified_worktree(make_sdd_home(tmp_path))
    old = load_driver_module(home, monkeypatch, driver=old_driver)
    new = load_driver_module(home, monkeypatch)
    old.load_manifest()
    new.load_manifest()
    monkeypatch.setattr(old, "now", lambda: FIXED_TIME)
    monkeypatch.setattr(new, "now", lambda: FIXED_TIME)

    state = {"base_ref": "HEAD", "number": 1}

    assert new.build_pack(FEATURE_ID, "pr", home, state) == old.build_pack(FEATURE_ID, "pr", home, state)
