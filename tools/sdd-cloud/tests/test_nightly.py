"""The nightly suite (spec FR-40; plan section 12, "Nightly"; tasks T044, T045).

`sdd-cloud sync-base` (and every `run`) uploads the base branch as a bundle. At the scheduled time
the `sdd-nightly` job runs the command `sdd-cloud.yaml` names on the newest base, unless that
commit already has a clean result, and stores the result per commit. `pull --nightly` copies the
results to `.sdd/coordinator/nightly/`. `status` lists a failed nightly first.

The base commit carries its own sdd-cloud.yaml, as the product's does; the job reads the command
from there. The test commands are shell one-liners that leave a mark, so a skipped night shows.
"""
import datetime as dt
import json
import subprocess
import sys
import time

import pytest

from conftest import FIXTURES
from driver import DRIVER, FEATURE_ID, make_sdd_home
from gitrepo import BASE_BRANCH, git
from test_round_trip import CONFIG, ENTRYPOINT, feature_at_approved_spec, job_env

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.events import read_events
from sdd_cloud.monitoring import status_data, status_text
from sdd_cloud.layout import NIGHTLY_STARTED_KEY, base_bundle_key
from sdd_cloud.nightly import deadline_minutes_for, pull_nightly, restore_base, result_word, sync_base

PASSING = 'echo "nightly suite ran" >> "$NIGHTLY_TEST_MARK"; echo "all specs passed"'
FAILING = 'echo "nightly suite ran" >> "$NIGHTLY_TEST_MARK"; echo "2 specs failed"; exit 3'


def home_with_nightly(root, command, more=""):
    """A driver home whose base commit has an sdd-cloud.yaml with this nightly command (and `more` settings)."""
    home = make_sdd_home(root)
    settings = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text()
    settings += f"nightly: {{command: {json.dumps(command)}, schedule: '0 1 * * *', timezone: Australia/Sydney{more}}}\n"
    (home / "sdd-cloud.yaml").write_text(settings)
    git(home, "add", "sdd-cloud.yaml")
    git(home, "commit", "-q", "-m", "sdd-cloud settings with a nightly command")
    return home, git(home, "rev-parse", BASE_BRANCH)


def night(tmp_path, number, mark):
    """One run of the sdd-nightly job against the folder bucket."""
    where = tmp_path / f"night-{number}"
    where.mkdir()
    env = job_env(where, tmp_path / "bucket", "unused", SDD_JOB_KIND="nightly", CLOUD_RUN_EXECUTION=f"sdd-nightly-n{number}",
                  NIGHTLY_TEST_MARK=str(mark))
    return subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)


def test_fr40_sync_base_uploads_the_base_once_per_commit(tmp_path):
    home, commit = home_with_nightly(tmp_path / "laptop", PASSING)
    store = FolderObjectStore(tmp_path / "bucket")

    first = sync_base(home, CONFIG, store)
    second = sync_base(home, CONFIG, store)

    assert store.list(f"base/{commit}.bundle") == [f"base/{commit}.bundle"]
    assert json.loads(store.read("base/latest.json")[0])["commit"] == commit
    assert commit[:12] in first and "already" in second


def test_fr40_every_run_also_uploads_the_base(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")

    run(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert store.list(f"base/{git(home, 'rev-parse', BASE_BRANCH)}.bundle")


def test_fr40_the_nightly_job_runs_the_command_on_the_newest_base_and_stores_its_result(tmp_path):
    home, commit = home_with_nightly(tmp_path / "laptop", PASSING)
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    mark = tmp_path / "mark.txt"

    job = night(tmp_path, 1, mark)

    assert job.returncode == 0, job.stdout + job.stderr
    result = json.loads(store.read(f"nightly/{commit}/result.json")[0])
    assert (result["commit"], result["exit_code"], result["clean"]) == (commit, 0, True)
    assert "all specs passed" in store.read(f"nightly/{commit}/log.txt")[0].decode()
    assert [event["kind"] for event in read_events(store)] == ["nightly-passed"]


def test_fr40_a_commit_with_a_clean_result_is_skipped(tmp_path):
    home, _ = home_with_nightly(tmp_path / "laptop", PASSING)
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    mark = tmp_path / "mark.txt"
    night(tmp_path, 1, mark)

    second = night(tmp_path, 2, mark)

    assert second.returncode == 0 and "already has a clean result" in second.stdout
    assert mark.read_text().count("nightly suite ran") == 1


def test_fr40_fr44_a_failed_suite_is_stored_reported_and_run_again_next_night(tmp_path):
    home, commit = home_with_nightly(tmp_path / "laptop", FAILING)
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    mark = tmp_path / "mark.txt"

    first = night(tmp_path, 1, mark)
    night(tmp_path, 2, mark)

    assert first.returncode == 0   # a failed suite is a result, not a fault of the job
    result = json.loads(store.read(f"nightly/{commit}/result.json")[0])
    assert (result["exit_code"], result["clean"]) == (3, False)
    assert [event["kind"] for event in read_events(store)] == ["nightly-failed", "nightly-failed"]
    assert mark.read_text().count("nightly suite ran") == 2


def test_fr40_pull_nightly_copies_the_results_to_the_coordinator_folder(tmp_path):
    home, commit = home_with_nightly(tmp_path / "laptop", PASSING)
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    night(tmp_path, 1, tmp_path / "mark.txt")

    report = pull_nightly(home, store)

    folder = home / ".sdd" / "coordinator" / "nightly" / commit
    assert json.loads((folder / "result.json").read_text())["clean"] is True
    assert "all specs passed" in (folder / "log.txt").read_text()
    assert commit[:12] in report and "passed" in report


def test_fr44_status_lists_a_failed_nightly_first(tmp_path):
    home, commit = home_with_nightly(tmp_path / "laptop", FAILING)
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    night(tmp_path, 1, tmp_path / "mark.txt")

    data = status_data(store, None, CONFIG.slots)
    text = status_text(data)

    assert (data["nightly"]["commit"], data["nightly"]["clean"]) == (commit, False)
    assert text.splitlines()[0].startswith(f"nightly FAILED on {commit[:12]}")
    assert "sdd-cloud pull --nightly" in text.splitlines()[0]


# The fault of 10 to 24 Dec 2026 (0.3.1): every night the suite ran into the task timeout, twice, and stored nothing ------

# Prints, then outlives any deadline a test sets. The mark shows it started; "never printed" shows it was stopped.
SLOW = 'echo "nightly suite ran" >> "$NIGHTLY_TEST_MARK"; echo "still running"; sleep 120; echo "never printed"'


def test_fault_dec_the_suite_is_stopped_at_its_deadline_and_the_stop_is_stored_as_a_result(tmp_path):
    home, commit = home_with_nightly(tmp_path / "laptop", SLOW, more=", deadline_minutes: 0.05")   # three seconds
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    began = time.monotonic()

    job = night(tmp_path, 1, tmp_path / "mark.txt")

    assert job.returncode == 0, job.stdout + job.stderr
    assert time.monotonic() - began < 60   # the sleep of two minutes did not run to its end
    result = json.loads(store.read(f"nightly/{commit}/result.json")[0])
    assert (result["clean"], result["exit_code"], result["stopped"], result["deadline_minutes"]) == (False, None, "deadline", 0.05)
    log = store.read(f"nightly/{commit}/log.txt")[0].decode()
    assert "still running" in log and "never printed" not in log and "stopped at the deadline" in log
    assert [(event["kind"], event["details"].get("stopped")) for event in read_events(store)] == [("nightly-failed", "deadline")]
    assert "stopped at its deadline" in job.stdout


def test_fault_dec_status_lists_a_stopped_nightly_first_as_a_failure(tmp_path):
    home, commit = home_with_nightly(tmp_path / "laptop", SLOW, more=", deadline_minutes: 0.05")
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)
    night(tmp_path, 1, tmp_path / "mark.txt")

    text = status_text(status_data(store, None, CONFIG.slots))

    assert text.splitlines()[0].startswith(f"nightly STOPPED at its deadline (0.05 minutes) on {commit[:12]}")
    assert "sdd-cloud pull --nightly" in text.splitlines()[0]
    assert result_word({"clean": False, "exit_code": None, "stopped": "deadline", "deadline_minutes": 330}) == \
        "STOPPED at its deadline (330 minutes)"


def test_fault_dec_the_deadline_is_the_settings_or_else_the_job_timeout_less_the_time_to_store():
    assert deadline_minutes_for({"command": "x", "deadline_minutes": 200}, {"SDD_NIGHTLY_TIMEOUT_SECONDS": "21600"}) == 200
    assert deadline_minutes_for({"command": "x"}, {"SDD_NIGHTLY_TIMEOUT_SECONDS": "21600"}) == 350   # 6 h less 10 min
    assert deadline_minutes_for({"command": "x"}, {}) is None                                     # a laptop run: none


def test_fault_dec_the_nightly_marks_its_start_before_it_restores_the_base(tmp_path, monkeypatch):
    home, commit = home_with_nightly(tmp_path / "laptop", PASSING)
    store = FolderObjectStore(tmp_path / "bucket")
    sync_base(home, CONFIG, store)

    def killed(*args, **kwargs):
        raise MemoryError("the container was killed")
    monkeypatch.setattr("sdd_cloud.nightly.restore_base", killed)
    from sdd_cloud.nightly import run_nightly
    with pytest.raises(MemoryError):
        run_nightly(store, tmp_path / "work", {"SDD_NIGHTLY_TIMEOUT_SECONDS": "21600"}, "sdd-nightly-hzs4n")

    started = json.loads(store.read(NIGHTLY_STARTED_KEY)[0])
    assert (started["commit"], started["execution"]) == (commit, "sdd-nightly-hzs4n")
    began = dt.datetime.fromisoformat(started["at"])
    assert dt.datetime.fromisoformat(started["until"]) == began + dt.timedelta(seconds=21600)


def test_fault_dec_status_says_when_a_nightly_started_and_stored_no_result_by_its_timeout(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    began = dt.datetime(2026, 12, 22, 14, 0, tzinfo=dt.timezone.utc)
    store.put_bytes(NIGHTLY_STARTED_KEY, json.dumps({
        "commit": "a" * 40, "execution": "sdd-nightly-hzs4n", "at": began.isoformat(timespec="seconds"),
        "until": (began + dt.timedelta(hours=6)).isoformat(timespec="seconds")}).encode())

    late = status_data(store, None, CONFIG.slots, now=began + dt.timedelta(hours=7))
    first = status_text(late).splitlines()[0]
    early = status_text(status_data(store, None, CONFIG.slots, now=began + dt.timedelta(hours=1)))

    assert late["nightly_started"]["execution"] == "sdd-nightly-hzs4n"
    assert first.startswith("the nightly started at ") and "sdd-nightly-hzs4n" in first and "stored no result" in first
    assert "stopped before its end" in first and "aaaaaaaaaaaa" in first
    assert "sdd-nightly-hzs4n" not in early   # within its timeout it may still be running


def test_fault_25dec_the_base_is_cloned_with_one_thread_so_the_pass_fits_its_memory(tmp_path, monkeypatch):
    """git's index-pack with one thread per core peaked near 950 MB on a 407 MB base pack (measured 25 Dec 2026),
    past the pass job's 512 MiB; with one thread it peaked near 400 MB."""
    calls = []
    monkeypatch.setattr("sdd_cloud.nightly.run_git", lambda cwd, *args, **kwargs: calls.append(args) or "")
    store = FolderObjectStore(tmp_path / "bucket")
    store.put_bytes(base_bundle_key("f" * 40), b"")

    restore_base(store, tmp_path / "work", {"commit": "f" * 40, "branch": "main"})

    assert calls[0][:5] == ("-c", "pack.threads=1", "-c", "index.threads=1", "clone")
