"""Keeping secrets out of what a job uploads (spec FR-34, NFR-03; plan section 6, step 12; tasks
T027, T028).

Before uploading, the job removes the Claude credential's value from the log, the audit events and
the outcome. It cannot remove anything from the commits or the state archive, so it scans those
with gitleaks, and also looks there for the credential itself, which gitleaks may have no rule for.
A finding sends every output to `quarantine/<run-id>/` and the result is `secret-found`.

Every credential and secret here is made at run time, so no secret-looking text is committed (as in
test_image_gitleaks_config.py).
"""
import json
import random
import secrets
import shutil
import string

import pytest
from driver import DRIVER, FEATURE_ID
from gitrepo import git
# The round trip's helpers: the same laptop feature and the same job run as T017's test.
from test_retry import attempt_outcome, queued_run
from test_round_trip import CONFIG, EXECUTION, run_job

from sdd_cloud.cli import CliRefusal, pull
from sdd_cloud.layout import attempt_folder, result_key
from sdd_cloud.lease import read_lease

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

SETTINGS_FILE = "specs/001-probe-feature/settings.py"
OUTPUT_FILES = ["audit.jsonl", "log.txt", "manifest.json", "repo.bundle", "state.tar.gz"]


def redact_module():
    """Imported inside each test, so each test fails on its own until redact.py exists."""
    import sdd_cloud.redact as redact
    return redact


def synthetic_credential():
    return f"synthetic-{secrets.token_hex(24)}"


def fake_secret_line():
    """A line gitleaks' default generic-api-key rule finds: a key name and a value made when the test
    runs. The value is the same each run: a random one is missed about 1 time in 50, when it happens
    to contain one of the rule's stopwords (Observed, 18 Dec 2026, gitleaks 8.30.1; T137)."""
    value = "".join(random.Random(125).choices(string.ascii_letters + string.digits, k=32))
    return f'api_key = "{value}"\n'


def stage_writes(tmp_path, files):
    """A folder whose files the stub stage copies into the worktree (SDD_STUB_EXTRA_FILES)."""
    folder = tmp_path / "stage-writes"
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    return str(folder)


def quarantine(run_id, attempt=1):
    return f"quarantine/{run_id}/attempt-{attempt}"


# Removing the credential's value -------------------------------------------------------------

def test_fr34_the_credentials_are_the_api_key_and_the_oauth_token():
    value = synthetic_credential()
    env = {"ANTHROPIC_API_KEY": value, "CLAUDE_CODE_OAUTH_TOKEN": "", "CLOUD_ML_REGION": "australia-southeast1",
           "PATH": "/usr/bin"}

    assert redact_module().credential_values(env) == {"ANTHROPIC_API_KEY": value}
    assert redact_module().credential_values({"CLAUDE_CODE_USE_VERTEX": "1"}) == {}   # Vertex has no secret


def test_fr34_the_credential_is_removed_from_a_file(tmp_path):
    value = synthetic_credential()
    log = tmp_path / "log.txt"
    log.write_text(f"$ specify workflow resume\ntoken {value}\nagain {value}\ndone\n")

    redact_module().redact_file(log, {"ANTHROPIC_API_KEY": value})

    assert log.read_text() == ("$ specify workflow resume\ntoken [redacted: ANTHROPIC_API_KEY]\n"
                               "again [redacted: ANTHROPIC_API_KEY]\ndone\n")


def test_fr34_the_credential_is_removed_from_every_outcome_field():
    value = synthetic_credential()
    fields = {"detail": f"failed at plan: {value}", "conflicting_files": [f"notes-{value}.md"],
              "run_environment": {"summary": f"cloud job {value}"}, "attempt": 1, "stage_retry_used": False}

    cleaned = redact_module().redact_fields(fields, {"ANTHROPIC_API_KEY": value})

    assert value not in json.dumps(cleaned)
    assert cleaned["detail"] == "failed at plan: [redacted: ANTHROPIC_API_KEY]"
    assert cleaned["conflicting_files"] == ["notes-[redacted: ANTHROPIC_API_KEY].md"]
    assert (cleaned["attempt"], cleaned["stage_retry_used"]) == (1, False)


def test_fr34_a_credential_the_stage_printed_is_removed_before_upload(tmp_path):
    home, store, run_id = queued_run(tmp_path)
    value = synthetic_credential()

    # The stub prints the key and puts it in an audit event, as a tool echoing its environment would.
    job = run_job(tmp_path, tmp_path / "bucket", run_id, ANTHROPIC_API_KEY=value, SDD_STUB_ECHO_CREDENTIAL="1")

    assert job.returncode == 0, job.stdout + job.stderr
    folder = attempt_folder(FEATURE_ID, run_id, 1)
    for name in ("log.txt", "audit.jsonl", "manifest.json"):
        assert value.encode() not in store.read(f"{folder}/{name}")[0], name
    assert b"[redacted: ANTHROPIC_API_KEY]" in store.read(f"{folder}/log.txt")[0]
    assert b"[redacted: ANTHROPIC_API_KEY]" in store.read(f"{folder}/audit.jsonl")[0]
    assert attempt_outcome(store, run_id)["result_text"] == "awaiting plan"   # removed, so nothing was found

    pull(home, FEATURE_ID, CONFIG, store, DRIVER)
    assert value not in (home / ".sdd" / "logs" / f"{FEATURE_ID}.log").read_text()


# The secret scan -----------------------------------------------------------------------------

def test_fr34_a_commit_holding_a_secret_sends_every_output_to_quarantine(tmp_path):
    _, store, run_id = queued_run(tmp_path)
    secret = fake_secret_line()

    job = run_job(tmp_path, tmp_path / "bucket", run_id,
                  SDD_STUB_EXTRA_FILES=stage_writes(tmp_path, {SETTINGS_FILE: secret}))

    assert job.returncode == 0, job.stdout + job.stderr   # a finding is an answer, not a crash (FR-30)
    assert store.list(attempt_folder(FEATURE_ID, run_id, 1)) == []
    held = quarantine(run_id)
    assert sorted(key.rsplit("/", 1)[1] for key in store.list(held)) == OUTPUT_FILES
    outcome = json.loads(store.read(f"{held}/manifest.json")[0])
    assert outcome["result"] == "secret-found"
    assert "awaiting plan" in outcome["detail"]   # where the stage itself got to
    assert {"rule": "generic-api-key", "file": SETTINGS_FILE} in [
        {"rule": found["rule"], "file": found["file"]} for found in outcome["findings"]]
    assert secret.split('"')[1].encode() not in store.read(f"{held}/manifest.json")[0]
    assert json.loads(store.read(result_key(FEATURE_ID, run_id))[0]) == {
        "attempt": 1, "execution": EXECUTION, "result": "secret-found", "outputs": held}
    assert read_lease(store, FEATURE_ID).data["state"] == "held"


def test_fr34_the_credential_in_a_commit_is_found_without_a_gitleaks_rule(tmp_path):
    _, store, run_id = queued_run(tmp_path)
    value = synthetic_credential()   # no gitleaks rule knows this shape

    job = run_job(tmp_path, tmp_path / "bucket", run_id, ANTHROPIC_API_KEY=value,
                  SDD_STUB_EXTRA_FILES=stage_writes(tmp_path, {"specs/001-probe-feature/notes.md": f"{value}\n"}))

    assert job.returncode == 0, job.stdout + job.stderr
    outcome = json.loads(store.read(f"{quarantine(run_id)}/manifest.json")[0])
    assert outcome["result"] == "secret-found"
    assert {"rule": "claude-credential", "file": "specs/001-probe-feature/notes.md"} in [
        {"rule": found["rule"], "file": found["file"]} for found in outcome["findings"]]


def test_fr34_the_stage_cannot_turn_the_scan_off(tmp_path):
    _, store, run_id = queued_run(tmp_path)
    allow_everything = "[extend]\nuseDefault = true\n\n[allowlist]\npaths = ['''.*''']\n"

    # An inline allow comment, and a config of its own that allows every path: the job scans with
    # the config from the base commit and ignores allow comments.
    job = run_job(tmp_path, tmp_path / "bucket", run_id, SDD_STUB_EXTRA_FILES=stage_writes(tmp_path, {
        SETTINGS_FILE: fake_secret_line().replace("\n", "  # gitleaks:allow\n"), ".gitleaks.toml": allow_everything}))

    assert job.returncode == 0, job.stdout + job.stderr
    assert json.loads(store.read(f"{quarantine(run_id)}/manifest.json")[0])["result"] == "secret-found"


def test_fr34_pull_brings_nothing_back_from_quarantine(tmp_path):
    home, store, run_id = queued_run(tmp_path)
    worktree = home / ".sdd" / "worktrees" / FEATURE_ID
    head = git(worktree, "rev-parse", "HEAD")
    run_job(tmp_path, tmp_path / "bucket", run_id,
            SDD_STUB_EXTRA_FILES=stage_writes(tmp_path, {SETTINGS_FILE: fake_secret_line()}))

    with pytest.raises(CliRefusal, match=f"secret.*{quarantine(run_id)}"):
        pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert git(worktree, "rev-parse", "HEAD") == head
    assert read_lease(store, FEATURE_ID).data["state"] == "held"
    assert (home / ".sdd" / "cloud" / "leases" / f"{FEATURE_ID}.json").exists()
