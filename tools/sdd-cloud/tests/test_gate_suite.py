"""The gate suite: a feature's full unit and integration suite in shards, gitleaks and its browser specs,
in one Cloud Run execution (spec FR-59, FR-60, NFR-16; DEC-SDDC-GATE-01; tasks T076 to T078).

`sdd-cloud gate-suite F-NNN` sends the head of the feature's branch and starts `sdd-gate-suite` with
shards + 1 tasks. Task i runs shard i+1 of the suite; the last task runs gitleaks over merge base..head
and the browser specs. `--report` joins what the tasks stored into one report. The suite and browser
commands here are stand-ins (fixtures/stand-in-suite), as the stage tests use a stand-in Spec Kit.
"""
import datetime as dt
import json
import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml
from conftest import FIXTURES
from fake_cloud_run import FakeJobRunner
from gitrepo import BASE_BRANCH, FEATURE_BRANCH, FEATURE_ID, git, make_laptop_repo
from test_round_trip import ENTRYPOINT

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.repositories import repository_store
from sdd_cloud.cli import main
from sdd_cloud.config import ConfigError, load_config
from sdd_cloud.gate_suite import (PROGRESS_REPORTER, SUITE_JOB, SuiteRefused, browser_specs, latest_suite,
                                  memory_in_use, read_progress, report_text, start_suite, suite_report, task_part,
                                  next_step, unit_command, write_balancing_config)

STAND_INS = FIXTURES / "stand-in-suite"
ALWAYS = ["sign-in.spec.ts", "shell-frame.spec.ts"]
# A marker the test repository's own gitleaks rule finds. Synthetic: no real secret has this shape.
SECRET_RULE = """[[rules]]
id = "synthetic-test-secret"
description = "A marker the gate suite tests plant (synthetic)."
regex = '''synthetic-gate-secret-[0-9a-f]{16}'''
"""
SUITE_FILES = """packages/a.test.ts passed 2
packages/b.test.ts passed 30
apps/c.test.ts passed 5
apps/d.test.ts passed 1
tests/e.test.ts passed 12
"""


def gate_suite_settings(shards: int = 2) -> dict:
    return {
        "shards": shards,
        "setup": "echo packages installed",
        "unit": f"{sys.executable} {STAND_INS / 'vitest.py'} {{shard}} {{shards}} {{report}}",
        "browser": f"{sys.executable} {STAND_INS / 'browser.py'} {{specs}}",
        "browser_folder": "tests/e2e/",
        "browser_always": ALWAYS,
    }


def write_settings(folder, gate_suite: dict | None) -> object:
    """sdd-cloud.yaml in `folder`: the round-trip fixture's settings, with these gate suite settings."""
    text = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text()
    if gate_suite is not None:
        text += yaml.safe_dump({"gate_suite": gate_suite})
    (folder / "sdd-cloud.yaml").write_text(text)
    return load_config(folder / "sdd-cloud.yaml")


def write(folder, files: dict) -> None:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)


def laptop_with_feature(tmp_path, suite_files: str = SUITE_FILES, extra: dict | None = None):
    """A laptop repository whose base has two browser specs and a gitleaks rule, and whose feature
    branch adds, changes and deletes specs and holds the suite's file list. Returns (repo, worktree)."""
    repo, worktree = make_laptop_repo(tmp_path)
    write(repo, {"tests/e2e/old.spec.ts": "old\n", "tests/e2e/gone.spec.ts": "gone\n", ".gitleaks.toml": SECRET_RULE})
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base: browser specs and a gitleaks rule")
    git(worktree, "merge", "-q", "--ff-only", BASE_BRANCH)
    write(worktree, {"tests/e2e/new.spec.ts": "new\n", "tests/e2e/old.spec.ts": "old, changed\n",
                     "tests/e2e/helpers.ts": "not a spec\n", "other/outside.spec.ts": "outside the browser folder\n",
                     "suite-files.txt": suite_files, **(extra or {})})
    git(worktree, "rm", "-q", "tests/e2e/gone.spec.ts")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-q", "-m", "feature work")
    return repo, worktree


def run_task(tmp_path, bucket, suite_id: str, index: int, count: int, token: str) -> subprocess.CompletedProcess:
    """One task of the sdd-gate-suite job, as Cloud Run starts it."""
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SDD_", "CLOUD_RUN_"))}
    env.update(SDD_JOB_KIND="gate-suite", SDD_GATE_SUITE=suite_id, CLOUD_RUN_TASK_INDEX=str(index),
               CLOUD_RUN_TASK_COUNT=str(count), CLOUD_RUN_EXECUTION="sdd-gate-suite-x7k2p",
               SDD_CLOUD_FOLDER=str(bucket), SDD_CLOUD_WORK=str(tmp_path / f"job-work-{index}"),
               HOME=str(tmp_path / "job-user"), CLAUDE_CODE_OAUTH_TOKEN=token)
    return subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)


def started_suite(tmp_path, settings: dict | None = None, **feature):
    """A suite of 2 shards started from a laptop repository. Returns (repo, store, runner, suite id)."""
    repo, _ = laptop_with_feature(tmp_path, **feature)
    config = write_settings(repo, {**gate_suite_settings(shards=2), **(settings or {})})
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    start_suite(repo, FEATURE_ID, config, store, runner)
    return repo, store, runner, runner.runs[0]["overrides"]["SDD_GATE_SUITE"]


def run_every_task(tmp_path, store, suite_id: str, count: int = 3) -> tuple[str, list]:
    token = f"synthetic-{secrets.token_hex(24)}"
    done = [run_task(tmp_path, store.folder, suite_id, index, count, token) for index in range(count)]
    for task in done:
        assert task.returncode == 0, task.stdout + task.stderr
    return token, done


LATER = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)   # a report read long after its tasks' time


def result_of(store, suite_id: str, index: int) -> dict:
    return json.loads(store.read(f"gate-suite/{suite_id}/task-{index}/result.json")[0])


# The settings ---------------------------------------------------------------------------------------

def test_fr59_the_gate_suite_settings_are_read_from_sdd_cloud_yaml(tmp_path):
    config = write_settings(tmp_path, gate_suite_settings(shards=8))

    assert config.gate_suite["shards"] == 8 and config.gate_suite["browser_always"] == ALWAYS
    assert write_settings(tmp_path, None).gate_suite is None


@pytest.mark.parametrize("change", [{"shards": 0}, {"shards": "eight"}, {"unit": "npx vitest run"},
                                    {"browser": "npx playwright test"}, {"setup": None},
                                    {"deadline_minutes": 0}, {"deadline_minutes": "soon"},
                                    {"extra_branches": "main"}, {"extra_branches": [""]},
                                    {"balance": "count"}, {"known_cloud_failures": "apps/d.test.ts"},
                                    {"known_cloud_failures": [{"file": "apps/d.test.ts"}]}])
def test_fr59_gate_suite_settings_that_cannot_work_are_refused(tmp_path, change):
    settings = {key: value for key, value in {**gate_suite_settings(), **change}.items() if value is not None}

    with pytest.raises(ConfigError, match="gate_suite"):
        write_settings(tmp_path, settings)


# What each task runs ------------------------------------------------------------------------------

@pytest.mark.parametrize("index, part", [(0, ("unit", 1)), (7, ("unit", 8)), (8, ("checks", None)), (9, ("spare", None))])
def test_fr59_each_task_runs_one_part_of_the_suite(index, part):
    assert task_part(index, 8) == part


def test_fr59_the_unit_command_names_its_shard_and_report():
    template = "npx vitest run --shard={shard}/{shards} --reporter=json --outputFile.json={report}"

    assert unit_command(template, 3, 8, "/work/report.json") == \
        "npx vitest run --shard=3/8 --reporter=json --outputFile.json=/work/report.json"


def test_fr60_the_browser_specs_are_the_features_new_or_changed_specs_and_the_always_set(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    head, base = git(repo, "rev-parse", FEATURE_BRANCH), git(repo, "rev-parse", BASE_BRANCH)

    specs = browser_specs(repo, base, head, "tests/e2e/", ALWAYS)

    assert specs == ALWAYS + ["new.spec.ts", "old.spec.ts"]   # not the deleted one, a helper, or one elsewhere


# Starting a suite (the laptop) ----------------------------------------------------------------------

def test_sc11_a_suite_from_a_prefixed_repository_is_started_with_its_prefix(tmp_path):
    # Phase 6, T113: the suite's tasks open the same store its request went to.
    repo, _ = laptop_with_feature(tmp_path)
    config = write_settings(repo, gate_suite_settings(shards=2))
    root, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    start_suite(repo, FEATURE_ID, config, repository_store(root, "sample"), runner)

    (started,) = runner.runs
    assert started["overrides"]["SDD_CLOUD_PREFIX"] == "repos/sample/"
    assert root.list("gate-suite/") == []


def test_fr59_start_sends_the_branch_head_and_starts_one_execution(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    config = write_settings(repo, gate_suite_settings(shards=2))
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    said = start_suite(repo, FEATURE_ID, config, store, runner)

    (started,) = runner.runs
    suite_id = started["overrides"]["SDD_GATE_SUITE"]
    assert started["job"] == SUITE_JOB == "sdd-gate-suite" and suite_id.startswith(f"{FEATURE_ID}-")
    request = json.loads(store.read(f"gate-suite/{suite_id}/request.json")[0])
    assert request["head"] == git(repo, "rev-parse", FEATURE_BRANCH)
    assert request["merge_base"] == git(repo, "merge-base", BASE_BRANCH, FEATURE_BRANCH)
    assert request["shards"] == 2 and request["specs"] == ALWAYS + ["new.spec.ts", "old.spec.ts"]
    assert store.list(f"gate-suite/{suite_id}/feature.bundle")
    assert f"sdd-cloud gate-suite {FEATURE_ID} --report {suite_id}" in said   # NFR-15: the next command


def test_fr59_start_needs_the_settings_and_the_branch(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    with pytest.raises(SuiteRefused, match="gate_suite"):
        start_suite(repo, FEATURE_ID, write_settings(repo, None), store, runner)
    with pytest.raises(SuiteRefused, match="sdd/F-901"):
        start_suite(repo, "F-901", write_settings(repo, gate_suite_settings()), store, runner)
    assert runner.runs == []


# The job's tasks ------------------------------------------------------------------------------------

def test_fr59_each_task_runs_its_part_and_stores_its_result_and_log(tmp_path):
    repo, store, _, suite_id = started_suite(tmp_path)
    head, base = git(repo, "rev-parse", FEATURE_BRANCH), git(repo, "rev-parse", BASE_BRANCH)

    token, _ = run_every_task(tmp_path, store, suite_id)

    first, second, checks = (result_of(store, suite_id, index) for index in range(3))
    assert (first["part"], first["shard"], second["shard"]) == ("unit", 1, 2)
    assert [item["file"] for item in first["files"]] == ["packages/a.test.ts", "apps/c.test.ts", "tests/e.test.ts"]
    assert first["files"][2] == {"file": "tests/e.test.ts", "status": "passed", "seconds": 12.0, "failed": []}
    assert first["commit"] == head and first["exit_code"] == 0
    assert checks["part"] == "checks" and checks["gitleaks_range"] == f"{base}..{head}" and checks["findings"] == []
    for index in range(3):
        log = store.read(f"gate-suite/{suite_id}/task-{index}/log.txt")[0].decode()
        assert token not in log
    assert "claude credential: absent" in store.read(f"gate-suite/{suite_id}/task-0/log.txt")[0].decode()
    assert "browser specs run: sign-in.spec.ts shell-frame.spec.ts new.spec.ts old.spec.ts" in \
        store.read(f"gate-suite/{suite_id}/task-2/log.txt")[0].decode()
    assert store.list(f"gate-suite/{suite_id}/task-0/report.json")   # vitest's own report, kept as evidence


def test_fr60_the_checks_task_finds_a_secret_in_the_features_commits(tmp_path):
    marker = f"synthetic-gate-secret-{secrets.token_hex(8)}"
    _, store, _, suite_id = started_suite(tmp_path, extra={"notes/planted.txt": f"value = {marker}\n"})

    run_every_task(tmp_path, store, suite_id)

    (finding,) = result_of(store, suite_id, 2)["findings"]
    assert (finding["rule"], finding["file"]) == ("synthetic-test-secret", "notes/planted.txt")
    assert marker not in json.dumps(result_of(store, suite_id, 2))
    assert suite_report(store, suite_id)["verdict"] == "failed"


def test_fr59_a_spare_task_does_nothing(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path)

    done = run_task(tmp_path, store.folder, suite_id, 3, 4, "unused")

    assert done.returncode == 0 and result_of(store, suite_id, 3)["part"] == "spare"


# Joining the results --------------------------------------------------------------------------------

def test_fr59_every_task_passing_gives_passed_with_every_file(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path)
    run_every_task(tmp_path, store, suite_id)

    report = suite_report(store, suite_id)

    assert report["verdict"] == "passed"
    assert sorted(item["file"] for item in report["files"]) == sorted(line.split()[0] for line in SUITE_FILES.splitlines())
    assert report["slowest"][0] == {"file": "packages/b.test.ts", "status": "passed", "seconds": 30.0, "failed": [],
                                    "shard": 2}


def test_fr59_a_failed_test_file_gives_failed_and_names_the_test(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path, suite_files=SUITE_FILES.replace("apps/d.test.ts passed", "apps/d.test.ts failed"))
    run_every_task(tmp_path, store, suite_id)

    report = suite_report(store, suite_id)

    assert report["verdict"] == "failed"
    assert "apps/d.test.ts adds two numbers" in report_text(report)


def test_fr59_a_failed_browser_run_gives_failed(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path, extra={"browser-exit.txt": "1"})
    run_every_task(tmp_path, store, suite_id)

    assert suite_report(store, suite_id)["verdict"] == "failed"


def test_fr59_a_task_with_no_result_gives_incomplete_never_passed(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path)
    token = f"synthetic-{secrets.token_hex(24)}"
    for index in (0, 2):   # task 1 never reports: it never started, two hours on
        run_task(tmp_path, store.folder, suite_id, index, 3, token)

    report = suite_report(store, suite_id, now=LATER)

    assert report["verdict"] == "incomplete"
    assert "task 1 (shard 2 of 2): no result" in report_text(report)


def test_fr59_a_failure_outweighs_a_missing_task(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path, extra={"browser-exit.txt": "1"})
    run_task(tmp_path, store.folder, suite_id, 2, 3, "unused")

    assert suite_report(store, suite_id, now=LATER)["verdict"] == "failed"   # once the other tasks' time is over


def test_fr59_a_unit_task_without_a_report_gives_incomplete(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path)
    run_every_task(tmp_path, store, suite_id)
    result = result_of(store, suite_id, 1)
    store.put_bytes(f"gate-suite/{suite_id}/task-1/result.json", json.dumps({**result, "files": None}).encode())

    assert suite_report(store, suite_id)["verdict"] == "incomplete"


# A task still within its time (T099) ----------------------------------------------------------------------------------
# The coordinator, 11 Dec 2026: the first report of F-037's suite said "no result" for three shards that were still
# running; joined again later, all eight had reported. A task with no result is running while it is within its time.

FAILING_SHARD_2 = SUITE_FILES.replace("packages/b.test.ts passed", "packages/b.test.ts failed")


def started_minutes_ago(store, suite_id: str, index: int, minutes: float) -> str:
    """Make task `index` one that started `minutes` ago and has no result yet. Returns its start, as stored."""
    folder = f"gate-suite/{suite_id}/task-{index}"
    store.delete(f"{folder}/result.json", store.read(f"{folder}/result.json")[1])
    started = json.loads(store.read(f"{folder}/started.json")[0])
    started["started_at"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes)).isoformat(timespec="seconds")
    store.put_bytes(f"{folder}/started.json", json.dumps(started).encode())
    return started["started_at"]


def test_fr59_a_task_within_its_time_is_still_running_and_the_suite_is_not_called_failed(tmp_path, monkeypatch, capsys):
    repo, store, _, suite_id = started_suite(tmp_path, suite_files=FAILING_SHARD_2)
    run_every_task(tmp_path, store, suite_id)               # shard 2 has a failed file
    started_at = started_minutes_ago(store, suite_id, 0, 5)  # the job's timeout: 30 minutes (no deadline set)

    report = suite_report(store, suite_id)

    until = (dt.datetime.fromisoformat(started_at) + dt.timedelta(minutes=30)).isoformat(timespec="seconds")
    assert report["verdict"] == "running" and report["try_again_after"] == until
    assert any(note.startswith("task 0 (shard 1 of 2): still running") and until in note for note in report["notes"])
    assert report_text(report).startswith(f"# Gate suite {suite_id}: RUNNING")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(store.folder))
    capsys.readouterr()
    main(["gate-suite", FEATURE_ID, "--report", suite_id])
    assert f"Next, after {until}: sdd-cloud gate-suite {FEATURE_ID} --report {suite_id}" in capsys.readouterr().out


def test_fr59_a_task_past_its_time_with_no_result_is_no_longer_running(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path, suite_files=FAILING_SHARD_2)
    run_every_task(tmp_path, store, suite_id)
    started_minutes_ago(store, suite_id, 0, 45)

    report = suite_report(store, suite_id)

    assert report["verdict"] == "failed"
    assert any("task 0 (shard 1 of 2): no result" in note and "should have reported by" in note
               for note in report["notes"])


def test_fr59_a_task_with_a_deadline_has_until_a_minute_after_it(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path, settings={"deadline_minutes": 10})
    run_every_task(tmp_path, store, suite_id)

    started_minutes_ago(store, suite_id, 0, 10.5)
    assert suite_report(store, suite_id)["verdict"] == "running"
    started = json.loads(store.read(f"gate-suite/{suite_id}/task-0/started.json")[0])
    started["started_at"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=11.5)).isoformat(timespec="seconds")
    store.put_bytes(f"gate-suite/{suite_id}/task-0/started.json", json.dumps(started).encode())
    assert suite_report(store, suite_id)["verdict"] == "incomplete"


def test_fr59_tasks_not_started_yet_are_waiting_while_the_suite_is_new(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path)     # no task has run

    report = suite_report(store, suite_id)
    assert report["verdict"] == "running"
    assert any("waiting to start" in note for note in report["notes"])

    report = suite_report(store, suite_id, now=LATER)
    assert report["verdict"] == "incomplete"
    assert any("no result: it has not started" in note for note in report["notes"])


# Branches the suite's tests read (T098) ------------------------------------------------------------------------------
# F-037's first real suite (11 Dec 2026): tests/system/accountability-offline.test.ts runs `git merge-base HEAD main`,
# and the job's clone had only the feature's branch.

READS_MAIN = "git merge-base HEAD main && echo packages installed"


def test_fr59_the_job_has_each_extra_branch_the_suites_tests_read(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    git(repo, "branch", "main", BASE_BRANCH)
    config = write_settings(repo, {**gate_suite_settings(shards=2), "setup": READS_MAIN, "extra_branches": ["main"]})
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    start_suite(repo, FEATURE_ID, config, store, runner)
    suite_id = runner.runs[0]["overrides"]["SDD_GATE_SUITE"]

    run_every_task(tmp_path, store, suite_id)

    main_head = git(repo, "rev-parse", "main").strip()
    request = json.loads(store.read(f"gate-suite/{suite_id}/request.json")[0])
    assert request["extra_branches"] == {"main": main_head}
    assert [result_of(store, suite_id, index)["exit_code"] for index in range(3)] == [0, 0, 0]
    assert main_head in store.read(f"gate-suite/{suite_id}/task-0/log.txt")[0].decode()   # the merge base, found
    assert suite_report(store, suite_id)["verdict"] == "passed"


def test_fr59_an_extra_branch_the_laptop_does_not_have_is_refused_before_anything_is_sent(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    config = write_settings(repo, {**gate_suite_settings(shards=2), "extra_branches": ["main"]})
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    with pytest.raises(SuiteRefused, match="extra_branches names main"):
        start_suite(repo, FEATURE_ID, config, store, runner)
    assert runner.runs == [] and store.list("gate-suite/") == []


# A shard that hangs, is killed or is stopped (T097) ---------------------------------------------------------
# The coordinator, after F-037's first real suite (11 Dec 2026): three of eight shards never reported, so 512 files had
# no result and nothing said which, or where those shards stopped.

# With 2 shards, shard 1 runs files 0, 2 and 4: a passes, c hangs (sleeps 20 s), e never starts. Shard 2 runs b and d.
HANGING = """packages/a.test.ts passed 2
packages/b.test.ts passed 30
apps/c.test.ts hangs 20
apps/d.test.ts passed 1
tests/e.test.ts passed 12
"""


def start_task(tmp_path, bucket, suite_id: str, index: int, count: int) -> subprocess.Popen:
    """One task of the sdd-gate-suite job, running, in its own process group so a test can kill it as Cloud Run would."""
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SDD_", "CLOUD_RUN_"))}
    env.update(SDD_JOB_KIND="gate-suite", SDD_GATE_SUITE=suite_id, CLOUD_RUN_TASK_INDEX=str(index),
               CLOUD_RUN_TASK_COUNT=str(count), CLOUD_RUN_EXECUTION="sdd-gate-suite-x7k2p",
               SDD_CLOUD_FOLDER=str(bucket), SDD_CLOUD_WORK=str(tmp_path / f"job-work-{index}"),
               HOME=str(tmp_path / "job-user"))
    return subprocess.Popen([sys.executable, str(ENTRYPOINT)], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, start_new_session=True)


def running_in_progress(store, suite_id: str, index: int) -> list:
    """The files the task's last uploaded progress says were running, or none yet."""
    key = f"gate-suite/{suite_id}/task-{index}/progress.json"
    if key not in store.list(key):
        return []
    return [item["file"] for item in json.loads(store.read(key)[0])["running"]]


def wait_for(check, seconds: float = 40):
    ends = time.monotonic() + seconds
    while time.monotonic() < ends:
        found = check()
        if found:
            return found
        time.sleep(0.2)
    raise AssertionError(f"nothing after {seconds} s")


def no_result(report: dict) -> list:
    return [(item["file"], item["running"]) for item in report["no_result"]]


def test_fr59_a_shard_that_hangs_stops_at_its_deadline_and_names_the_files_with_no_result(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path, settings={"deadline_minutes": 0.05}, suite_files=HANGING)

    run_every_task(tmp_path, store, suite_id)     # every task exits 0: the hanging one at its 3-second deadline

    result = result_of(store, suite_id, 0)
    assert result["stopped"] == "deadline"
    assert [item["file"] for item in result["files"]] == ["packages/a.test.ts"]
    report = suite_report(store, suite_id)
    assert report["verdict"] == "incomplete"
    assert no_result(report) == [("apps/c.test.ts", True), ("tests/e.test.ts", False)]
    assert any("deadline" in note and "apps/c.test.ts" in note for note in report["notes"])
    assert "## Files with no result" in report_text(report) and "`tests/e.test.ts`" in report_text(report)


def test_fr59_a_shard_killed_outright_leaves_its_last_progress_and_log(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path, settings={"deadline_minutes": 0.5}, suite_files=HANGING)
    task = start_task(tmp_path, store.folder, suite_id, 0, 3)

    wait_for(lambda: "apps/c.test.ts" in running_in_progress(store, suite_id, 0))
    os.killpg(task.pid, signal.SIGKILL)            # as a container killed for memory: no handler runs
    task.wait()

    report = suite_report(store, suite_id, now=LATER)
    assert report["tasks"][0]["state"] == "started" and report["verdict"] == "incomplete"
    assert ("apps/c.test.ts", True) in no_result(report) and ("tests/e.test.ts", False) in no_result(report)
    assert any("last heard" in note and "apps/c.test.ts" in note for note in report["notes"])
    assert "apps/c.test.ts" in store.read(f"gate-suite/{suite_id}/task-0/log.txt")[0].decode()


def test_fr59_a_shard_cloud_run_stops_says_so_and_names_the_files_with_no_result(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path, settings={"deadline_minutes": 0.5}, suite_files=HANGING)
    task = start_task(tmp_path, store.folder, suite_id, 0, 3)

    wait_for(lambda: "apps/c.test.ts" in running_in_progress(store, suite_id, 0))
    os.kill(task.pid, signal.SIGTERM)              # as Cloud Run stops a task

    assert task.wait(timeout=30) == 0, task.stdout.read()
    assert result_of(store, suite_id, 0)["stopped"] == "SIGTERM"
    report = suite_report(store, suite_id)
    assert ("apps/c.test.ts", True) in no_result(report)
    assert any("SIGTERM" in note for note in report["notes"])


def test_fr59_a_worker_killed_for_memory_names_the_file_it_was_running(tmp_path):
    dies = HANGING.replace("apps/c.test.ts hangs 20", "apps/c.test.ts dies 1")
    _, store, _, suite_id = started_suite(tmp_path, suite_files=dies)

    run_every_task(tmp_path, store, suite_id)

    report = suite_report(store, suite_id)
    assert report["verdict"] == "incomplete"
    assert no_result(report) == [("apps/c.test.ts", True), ("tests/e.test.ts", False)]


def test_fr59_a_shard_that_finishes_has_no_file_without_a_result(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path)

    run_every_task(tmp_path, store, suite_id)

    assert result_of(store, suite_id, 0)["planned"] == ["packages/a.test.ts", "apps/c.test.ts", "tests/e.test.ts"]
    assert f"--reporter={PROGRESS_REPORTER}" in store.read(f"gate-suite/{suite_id}/task-0/log.txt")[0].decode()
    report = suite_report(store, suite_id)
    assert report["no_result"] == [] and report["verdict"] == "passed"
    assert "## Files with no result" not in report_text(report)


def test_fr59_memory_in_use_reads_the_containers_cgroup(tmp_path):
    gib = 2 ** 30
    (tmp_path / "memory.current").write_text(f"{15 * gib}\n")
    (tmp_path / "memory.max").write_text(f"{16 * gib}\n")
    (tmp_path / "memory.peak").write_text(f"{int(15.5 * gib)}\n")

    assert memory_in_use(tmp_path) == {"used_gib": 15.0, "limit_gib": 16.0, "peak_gib": 15.5}
    (tmp_path / "memory.max").write_text("max\n")
    assert memory_in_use(tmp_path)["limit_gib"] is None
    assert memory_in_use(tmp_path / "no-cgroup") is None


REAL_VITEST = Path(__file__).resolve().parents[3] / "node_modules" / ".bin" / "vitest"


@pytest.mark.skipif(not REAL_VITEST.exists(), reason="the repository's vitest is not installed (npm ci)")
def test_fr59_the_progress_reporter_plans_each_shards_own_files_in_real_vitest(tmp_path):
    # Checked with vitest 4.0.15: vitest hands a reporter every file, so the reporter asks vitest's sequencer for the
    # shard's share. The plan must match what vitest's own report then lists, shard by shard.
    root = tmp_path / "suite"
    write(root, {"tests/one.test.js": "test('adds', () => { if (1 + 1 !== 2) throw new Error('no') })\n",
                 "tests/two.test.js": "test('waits', async () => { await new Promise((r) => setTimeout(r, 50)) })\n",
                 "tests/three.test.js": "test('fails', () => { throw new Error('expected 1 to be 2') })\n"})
    planned_by_shard = []
    for shard in (1, 2):
        progress, report = tmp_path / f"progress-{shard}.jsonl", tmp_path / f"report-{shard}.json"
        subprocess.run([str(REAL_VITEST), "run", "--root", str(root), "--globals", f"--shard={shard}/2",
                        "--reporter=json", f"--outputFile.json={report}", f"--reporter={PROGRESS_REPORTER}"],
                       cwd=root, env={**os.environ, "SDD_GATE_PROGRESS": str(progress)}, capture_output=True, timeout=120)
        seen = read_progress(progress, root)
        reported = {os.path.relpath(item["name"], root.resolve()): item["status"]
                    for item in json.loads(report.read_text())["testResults"]}
        assert sorted(seen["planned"]) == sorted(reported)
        assert {item["file"]: item["status"] for item in seen["files"]} == reported and seen["running"] == []
        planned_by_shard.append(seen["planned"])
    assert sorted(planned_by_shard[0] + planned_by_shard[1]) == ["tests/one.test.js", "tests/three.test.js",
                                                                  "tests/two.test.js"]


# Shards balanced by time (T100) -----------------------------------------------------------------------------------
# F-037's first suite (11 Dec 2026): vitest's own split gave each shard 170 files, and one shard 7,112 s of them
# (four of the five slowest files) against 911 s in another; that shard took 1,694 s of the task's 1,800.

def earlier_report(repo, feature_id: str, suite_id: str, started_at: str, seconds: dict) -> None:
    """A gate suite report this laptop wrote before, as `--report` writes it."""
    folder = repo / ".sdd" / "coordinator" / "gate-suite" / feature_id / suite_id
    folder.mkdir(parents=True)
    files = [{"file": name, "status": "passed", "seconds": value, "failed": [], "shard": 1} for name, value in seconds.items()]
    (folder / "report.json").write_text(json.dumps({"suite": suite_id, "started_at": started_at, "files": files}))


def test_fr59_shards_are_balanced_by_the_newest_times_of_earlier_suites(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    earlier_report(repo, "F-899", "F-899-20261209T010000-aaaa", "2026-12-09T01:00:00+00:00",
                   {"packages/a.test.ts": 5.0, "packages/b.test.ts": 9.0})
    earlier_report(repo, "F-898", "F-898-20261210T010000-bbbb", "2026-12-10T01:00:00+00:00",
                   {"packages/b.test.ts": 30.0, "apps/c.test.ts": 4.0})
    config = write_settings(repo, {**gate_suite_settings(shards=2), "balance": "time"})
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    said = start_suite(repo, FEATURE_ID, config, store, runner)

    suite_id = runner.runs[0]["overrides"]["SDD_GATE_SUITE"]
    request = json.loads(store.read(f"gate-suite/{suite_id}/request.json")[0])
    assert request["balance"] == {"by": "time", "files": 3,
                                  "from": ["F-898-20261210T010000-bbbb", "F-899-20261209T010000-aaaa"]}
    assert json.loads(store.read(f"gate-suite/{suite_id}/timings.json")[0]) == {
        "packages/a.test.ts": 5.0, "packages/b.test.ts": 30.0, "apps/c.test.ts": 4.0}
    assert "balanced by time" in said


def test_fr59_without_earlier_times_vitest_splits_the_shards_itself(tmp_path):
    repo, _ = laptop_with_feature(tmp_path)
    config = write_settings(repo, {**gate_suite_settings(shards=2), "balance": "time"})
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    said = start_suite(repo, FEATURE_ID, config, store, runner)

    suite_id = runner.runs[0]["overrides"]["SDD_GATE_SUITE"]
    assert json.loads(store.read(f"gate-suite/{suite_id}/request.json")[0])["balance"] is None
    assert "vitest's own split" in said


def test_fr59_a_balanced_shard_runs_with_the_balancing_config_and_the_times(tmp_path):
    repo, _ = laptop_with_feature(tmp_path, extra={"vitest.config.ts": "export default {};\n"})
    earlier_report(repo, "F-899", "F-899-20261209T010000-aaaa", "2026-12-09T01:00:00+00:00", {"packages/a.test.ts": 5.0})
    config = write_settings(repo, {**gate_suite_settings(shards=2), "balance": "time"})
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    start_suite(repo, FEATURE_ID, config, store, runner)
    suite_id = runner.runs[0]["overrides"]["SDD_GATE_SUITE"]

    run_every_task(tmp_path, store, suite_id)

    log = store.read(f"gate-suite/{suite_id}/task-0/log.txt")[0].decode()
    assert "--config node_modules/.sdd-gate/vitest.config.mjs" in log and "times: 1 files" in log
    written = (tmp_path / "job-work-0" / "feature" / "node_modules" / ".sdd-gate" / "vitest.config.mjs").read_text()
    assert 'import repositoryConfig from "../../vitest.config.ts";' in written
    assert suite_report(store, suite_id)["verdict"] == "passed"


@pytest.mark.skipif(not REAL_VITEST.exists(), reason="the repository's vitest is not installed (npm ci)")
def test_fr59_the_balancing_sequencer_gives_each_shard_about_the_same_seconds_in_real_vitest(tmp_path):
    # The longest file first, each to the shard with the fewest seconds so far. A file with no time counts as the
    # median (3 here). Expected: shard 1 heavy (10) and d (2); shard 2 b (4), c (3), new (3) and e (1).
    root = tmp_path / "suite"
    tests = {name: "test('ok', () => {})\n" for name in ("heavy", "b", "c", "d", "e", "new")}
    write(root, {f"tests/{name}.test.js": body for name, body in tests.items()})
    write(root, {"vitest.config.mjs": "export default { test: { globals: true, include: ['**/*.test.js'] } };\n"})
    (root / "node_modules").mkdir()
    (root / "node_modules" / "vitest").symlink_to(REAL_VITEST.parent.parent / "vitest")
    config = write_balancing_config(root)
    times = tmp_path / "times.json"
    times.write_text(json.dumps({f"tests/{name}.test.js": value
                                 for name, value in {"heavy": 10, "b": 4, "c": 3, "d": 2, "e": 1}.items()}))
    planned = []
    for shard in (1, 2):
        progress = tmp_path / f"progress-{shard}.jsonl"
        run = subprocess.run([str(REAL_VITEST), "run", "--root", str(root), "--config", str(config), f"--shard={shard}/2",
                              f"--reporter={PROGRESS_REPORTER}"], cwd=root, capture_output=True, text=True, timeout=120,
                             env={**os.environ, "SDD_GATE_PROGRESS": str(progress), "SDD_GATE_TIMINGS": str(times)})
        assert run.returncode == 0, run.stdout + run.stderr
        seen = read_progress(progress, root)
        assert sorted(item["file"] for item in seen["files"]) == sorted(seen["planned"])   # it ran what it planned
        planned.append(seen["planned"])
    assert planned == [["tests/heavy.test.js", "tests/d.test.js"],
                       ["tests/b.test.js", "tests/c.test.js", "tests/new.test.js", "tests/e.test.js"]]


# Failures known to come from the cloud job's environment (T101) -------------------------------------------------------
# The coordinator, 11 Dec 2026: name the failures that come from the cloud job's environment, and show them apart from
# the others. They still fail the suite: a person decides at the gate, with the laptop's run of those files.

KNOWN = [{"file": "apps/d.test.ts", "why": "needs a fixed port the cloud job's network does not give"}]


def suite_with(tmp_path, suite_files: str, known: list):
    _, store, _, suite_id = started_suite(tmp_path, settings={"known_cloud_failures": known}, suite_files=suite_files)
    run_every_task(tmp_path, store, suite_id)
    return suite_report(store, suite_id)


def test_fr60_a_known_cloud_failure_is_shown_apart_and_still_fails_the_suite(tmp_path):
    failing = SUITE_FILES.replace("apps/d.test.ts passed", "apps/d.test.ts failed").replace(
        "packages/a.test.ts passed", "packages/a.test.ts failed")

    report = suite_with(tmp_path, failing, KNOWN)

    assert report["verdict"] == "failed"
    assert [item["file"] for item in report["known_cloud_failures"]] == ["apps/d.test.ts"]
    text = report_text(report)
    other = text.split("## Failed tests")[1].split("## ")[0]
    apart = text.split("## Failed, known to fail only in the cloud job")[1].split("## ")[0]
    assert "packages/a.test.ts" in other and "apps/d.test.ts" not in other
    assert "apps/d.test.ts" in apart and KNOWN[0]["why"] in apart
    assert "2 failed (1 of them a known cloud failure, listed apart)" in text


def test_fr60_when_only_known_cloud_failures_failed_the_next_step_is_the_laptop_run(tmp_path):
    report = suite_with(tmp_path, SUITE_FILES.replace("apps/d.test.ts passed", "apps/d.test.ts failed"), KNOWN)

    assert report["verdict"] == "failed"
    assert next_step(report) == (f"Next: only known cloud failures failed. Run them on the laptop and cite both "
                                 f"reports at {FEATURE_ID}'s pr gate: npx vitest run apps/d.test.ts")


def test_fr60_a_known_cloud_failure_that_passed_is_noted_for_the_list(tmp_path):
    report = suite_with(tmp_path, SUITE_FILES, KNOWN)

    assert report["verdict"] == "passed" and report["known_cloud_failures"] == []
    assert any("apps/d.test.ts is listed as a known cloud failure and passed" in note for note in report["notes"])


def test_fr59_a_job_with_too_few_tasks_says_so(tmp_path):
    _, store, _, suite_id = started_suite(tmp_path)
    run_every_task(tmp_path, store, suite_id, count=2)   # Terraform's task count is one short

    report = suite_report(store, suite_id)

    assert report["verdict"] == "incomplete"
    assert "ran 2 tasks, and this suite needs 3" in report_text(report)


# The report command ---------------------------------------------------------------------------------

def test_fr60_the_report_command_writes_the_report_for_the_coordinator(tmp_path, monkeypatch):
    repo, store, _, suite_id = started_suite(tmp_path)
    run_every_task(tmp_path, store, suite_id)
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(store.folder))

    assert main(["gate-suite", FEATURE_ID, "--report", suite_id]) == 0

    folder = repo / ".sdd" / "coordinator" / "gate-suite" / FEATURE_ID / suite_id
    written = (folder / "report.md").read_text()
    for evidence in (git(repo, "rev-parse", FEATURE_BRANCH), git(repo, "rev-parse", BASE_BRANCH), "packages/b.test.ts",
                     "new.spec.ts", f"gate-suite/{suite_id}/task-2/log.txt", "PASSED"):
        assert evidence in written
    assert json.loads((folder / "report.json").read_text())["verdict"] == "passed"


def test_fr60_the_report_brings_each_task_log_back_next_to_the_report(tmp_path, monkeypatch):
    # The coordinator, after F-037's first real suite (11 Dec 2026): only report.md and report.json came back, so the
    # failures could not be read on the laptop.
    repo, store, _, suite_id = started_suite(tmp_path)
    run_every_task(tmp_path, store, suite_id)
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(store.folder))

    assert main(["gate-suite", FEATURE_ID, "--report", suite_id]) == 0

    folder = repo / ".sdd" / "coordinator" / "gate-suite" / FEATURE_ID / suite_id
    for index in range(3):
        stored = store.read(f"gate-suite/{suite_id}/task-{index}/log.txt")[0]
        assert (folder / f"task-{index}" / "log.txt").read_bytes() == stored
    assert json.loads((folder / "task-0" / "report.json").read_text())["testResults"]   # vitest's own report
    assert "next to this report" in (folder / "report.md").read_text()


def test_fr59_report_without_a_suite_id_reads_the_newest_suite(tmp_path, monkeypatch):
    repo, store, _, first = started_suite(tmp_path)
    config = load_config(repo / "sdd-cloud.yaml")
    runner = FakeJobRunner()
    start_suite(repo, FEATURE_ID, config, store, runner)
    newest = runner.runs[0]["overrides"]["SDD_GATE_SUITE"]

    assert latest_suite(store, FEATURE_ID) == max(first, newest)
    with pytest.raises(SuiteRefused, match="sdd-cloud gate-suite F-901"):
        latest_suite(store, "F-901")


def test_fr59_the_start_command_uses_cloud_run(tmp_path, monkeypatch):
    repo, _ = laptop_with_feature(tmp_path)
    write_settings(repo, gate_suite_settings())
    runner = FakeJobRunner()
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    monkeypatch.setattr("sdd_cloud.cli.open_runner", lambda region: runner)

    assert main(["gate-suite", FEATURE_ID]) == 0

    assert [run["job"] for run in runner.runs] == ["sdd-gate-suite"]
