"""The stage's log in Cloud Logging while it runs, and `sdd-cloud logs` (spec FR-42, FR-34; the
part of tasks T042 and T043 the owner moved ahead on 9 Dec 2026, implementation-notes.md "Phase 3,
pulled ahead").

The agent's output goes to `.sdd/logs/F-NNN.log` inside the container. The job copies each new
complete line of it to its own output as the stage runs, with the credential's value removed, and
Cloud Run sends that output to the `sdd-cloud` log bucket. `sdd-cloud logs F-NNN` reads the
execution's lines back from that bucket with `gcloud logging read`.
"""
import io
import json
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

import pytest
from driver import DRIVER, FEATURE_ID
from test_round_trip import CONFIG, ENTRYPOINT, feature_at_approved_spec, job_env

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import run
from sdd_cloud.lease import create_lease, move_lease, read_lease

TERRAFORM_LOGGING = Path(__file__).resolve().parents[1] / "terraform" / "logging.tf"
RUN_ID = "F-900-20261209T012751-a8c0"
EXECUTION = "sdd-step-drccp"


def progress_module():
    """Imported inside each test, so each test fails on its own until the module exists."""
    import sdd_cloud.progress as progress
    return progress


def cloud_logs_module():
    import sdd_cloud.cloud_logs as cloud_logs
    return cloud_logs


def synthetic_credential():
    return f"synthetic-{secrets.token_hex(24)}"


# In the job: copying the stage log as it grows -------------------------------------------------

def test_fr42_each_new_complete_line_is_copied_once_with_the_credential_removed(tmp_path):
    value = synthetic_credential()
    log, out = tmp_path / "F-900.log", io.StringIO()
    follower = progress_module().LogFollower(log, {"ANTHROPIC_API_KEY": value}, out)

    follower.copy_new_lines()                                   # no log yet: nothing to copy
    log.write_text(f"$ specify workflow resume\nkey={value[:20]}")
    follower.copy_new_lines()
    with open(log, "a") as handle:
        handle.write(f"{value[20:]} end\npartial")              # the value arrived in two writes
    follower.copy_new_lines()
    first = out.getvalue()
    follower.copy_new_lines(final=True)                         # the stage ended: the rest too

    assert first == "$ specify workflow resume\nkey=[redacted: ANTHROPIC_API_KEY] end\n"
    assert out.getvalue() == first + "partial\n"


def line_with(path, text, seconds=60):
    """Wait until the file being written holds a line with `text`; return that line."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        for line in path.read_text().splitlines() if path.exists() else []:
            if text in line:
                return line
        time.sleep(0.1)
    pytest.fail(f"no line with {text!r} after {seconds} s in:\n{path.read_text() if path.exists() else ''}")


def test_fr42_fr34_the_job_copies_the_stage_log_while_the_stage_runs_without_the_credential(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    store = FolderObjectStore(tmp_path / "bucket")
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    value = synthetic_credential()
    # The stub prints the key into the stage log, then keeps the step running until released.
    # The job's output goes to files, standing in for Cloud Logging, which the test reads as they grow.
    release, out_file, err_file = tmp_path / "release-the-step", tmp_path / "job.out", tmp_path / "job.err"
    with open(out_file, "w") as out, open(err_file, "w") as err:
        job = subprocess.Popen([sys.executable, str(ENTRYPOINT)], stdout=out, stderr=err, text=True,
                               env=job_env(tmp_path, tmp_path / "bucket", run_id, ANTHROPIC_API_KEY=value,
                                           SDD_STUB_ECHO_CREDENTIAL="1", SDD_STUB_HOLD_UNTIL=str(release),
                                           SDD_LOG_FOLLOW_SECONDS="0.2"))
        try:
            line = line_with(out_file, "environment: ANTHROPIC_API_KEY=")
            still_running = job.poll() is None
        finally:
            release.touch()
            job.wait(timeout=180)
    everything = out_file.read_text() + err_file.read_text()

    assert job.returncode == 0, everything
    assert still_running                                         # copied during the stage, not after
    assert line == "environment: ANTHROPIC_API_KEY=[redacted: ANTHROPIC_API_KEY]"
    assert value not in everything


# On the laptop: `sdd-cloud logs` ---------------------------------------------------------------

def running_lease(store, job="sdd-step"):
    lease = create_lease(store, FEATURE_ID, RUN_ID, "heavy", priority=None, started_by="owner")
    return move_lease(store, lease, "running", execution=EXECUTION, attempt=1, job=job)


def entry(timestamp, text):
    """One Cloud Logging entry as `gcloud logging read --format=json` prints it."""
    return {"timestamp": timestamp, "textPayload": text, "resource": {"type": "cloud_run_job"}}


def test_fr42_logs_reads_the_executions_lines_from_the_sdd_cloud_log_bucket(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    running_lease(store)
    commands, printed = [], []

    def read(command):
        commands.append(command)
        return [entry("2026-12-09T01:28:10Z", "sdd-cloud job: started"),
                entry("2026-12-09T01:29:00Z", "$ specify workflow resume")]

    footer = cloud_logs_module().logs(FEATURE_ID, store, "australia-southeast1", "stand-in-project", read,
                                      out=printed.append)

    assert commands == [[
        "gcloud", "logging", "read",
        'resource.type="cloud_run_job" AND resource.labels.job_name="sdd-step" AND '
        f'(labels."run.googleapis.com/execution_name"="{EXECUTION}" OR labels.execution_name="{EXECUTION}") '
        'AND timestamp>="2026-12-09T01:27:51Z"',
        "--project=stand-in-project", "--bucket=sdd-cloud", "--location=australia-southeast1", "--view=_AllLogs",
        "--order=asc", "--format=json"]]
    assert printed == ["sdd-cloud job: started", "$ specify workflow resume"]
    assert footer == f"{FEATURE_ID} is still running (execution {EXECUTION}). Add --follow to keep reading."


def test_fr42_follow_reads_on_from_the_last_line_until_the_stage_ends(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    running_lease(store)
    filters, printed = [], []

    def read(command):
        filters.append(command[3])
        if len(filters) == 2:   # the stage ends between the second and third reads
            move_lease(store, read_lease(store, FEATURE_ID), "held", execution=EXECUTION, attempt=1)
        return [entry(f"2026-12-09T01:3{len(filters)}:00Z", f"line {len(filters)}")]

    footer = cloud_logs_module().logs(FEATURE_ID, store, "australia-southeast1", "stand-in-project", read,
                                      follow=True, sleep=lambda seconds: None, out=printed.append)

    assert printed == ["line 1", "line 2", "line 3"]
    assert filters[0].endswith('timestamp>="2026-12-09T01:27:51Z"')
    assert filters[1].endswith('timestamp>"2026-12-09T01:31:00Z"')
    assert filters[2].endswith('timestamp>"2026-12-09T01:32:00Z"')
    assert footer == f"{FEATURE_ID}: the stage has ended (lease held). Bring it back with: sdd-cloud pull {FEATURE_ID}"


def test_fr42_logs_refuses_a_feature_with_no_execution_yet(tmp_path):
    store = FolderObjectStore(tmp_path / "bucket")
    create_lease(store, FEATURE_ID, RUN_ID, "heavy", priority=None, started_by="owner")

    with pytest.raises(cloud_logs_module().LogsRefused, match="queued"):
        cloud_logs_module().logs(FEATURE_ID, store, "australia-southeast1", "stand-in-project", lambda c: [])


def test_fr42_logs_reads_the_bucket_terraform_creates():
    bucket_id = re.search(r'bucket_id\s*=\s*"([^"]+)"', TERRAFORM_LOGGING.read_text()).group(1)

    assert cloud_logs_module().LOG_BUCKET_ID == bucket_id


def test_fr42_gcloud_output_is_read_as_json_entries():
    printed = json.dumps([entry("2026-12-09T01:28:10Z", "one")])

    assert cloud_logs_module().entries_from(printed) == [entry("2026-12-09T01:28:10Z", "one")]
    assert cloud_logs_module().entries_from("") == []
