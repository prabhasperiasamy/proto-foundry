"""Tests for the Google Cloud backend and the credential mapping (spec FR-04, FR-54; plan section
7.3; tasks T019).

The object store contract runs twice: against a fake bucket with Cloud Storage's precondition
rules (always), and against the owner's real bucket when SDD_CLOUD_TEST_BUCKET is set (the owner
sets it after T020's apply). The job runner is checked against fake Cloud Run clients.
"""
import os
import uuid
from types import SimpleNamespace

import pytest
from contract_object_store import ObjectStoreContract
from fake_gcs import FakeBucket
from google.cloud import run_v2

from sdd_cloud.backends.gcp import CloudRunJobRunner, GcsObjectStore, open_gcs_store
from sdd_cloud.credentials import SECRET_BY_MODE, keep_only, mode_in

OWNER_BUCKET = os.environ.get("SDD_CLOUD_TEST_BUCKET")
EXECUTION = "projects/sdd-test-project/locations/australia-southeast1/jobs/sdd-step/executions/sdd-step-abc12"


class TestGcsObjectStoreOnAFakeBucket(ObjectStoreContract):
    @pytest.fixture
    def store(self):
        return GcsObjectStore(FakeBucket())


@pytest.mark.skipif(not OWNER_BUCKET, reason="SDD_CLOUD_TEST_BUCKET is not set. The owner sets it after "
                                             "T020's apply to run this contract against the real bucket.")
class TestGcsObjectStoreOnTheOwnersBucket(ObjectStoreContract):
    @pytest.fixture
    def store(self):
        store = open_gcs_store(os.environ.get("SDD_CLOUD_TEST_PROJECT"), OWNER_BUCKET,
                               prefix=f"contract-tests/{uuid.uuid4().hex}/")
        yield store
        for key in store.list(""):
            store.bucket.blob(store.full_key(key)).delete()


def test_fr13_a_file_upload_may_take_600_seconds(tmp_path):
    # The run bundle can be large; the owner's commit 5743f84540 gives its upload 600 s.
    bucket = FakeBucket()
    source = tmp_path / "repo.bundle"
    source.write_bytes(b"bundle bytes")

    GcsObjectStore(bucket).put_file("features/F-900/runs/r1/input/repo.bundle", source)

    assert bucket.upload_timeouts["features/F-900/runs/r1/input/repo.bundle"] == 600


def test_fr54_keys_can_live_under_a_prefix_without_the_caller_seeing_it():
    bucket = FakeBucket()
    store = GcsObjectStore(bucket, prefix="contract-tests/abc/")

    store.create("features/F-900/lease.json", b"{}")

    assert list(bucket.objects) == ["contract-tests/abc/features/F-900/lease.json"]
    assert store.list("features/") == ["features/F-900/lease.json"]


class FakeJobsClient:
    def run_job(self, request):
        self.request = request
        return SimpleNamespace(metadata=run_v2.Execution(name=EXECUTION))


class FakeExecutionsClient:
    def __init__(self, executions=()):
        self.listed = list(executions)

    def list_executions(self, parent):
        self.parent = parent
        return self.listed

    def cancel_execution(self, name):
        self.cancelled = name


def test_fr04_a_job_runs_with_the_run_and_the_feature_as_overrides():
    jobs = FakeJobsClient()
    runner = CloudRunJobRunner("sdd-test-project", "australia-southeast1", jobs=jobs, executions=FakeExecutionsClient())

    execution = runner.run("sdd-step", {"SDD_RUN_ID": "F-900-20261208T000000-ab12", "SDD_FEATURE": "F-900"})

    assert execution == EXECUTION
    assert jobs.request.name == "projects/sdd-test-project/locations/australia-southeast1/jobs/sdd-step"
    variables = {item.name: item.value for item in jobs.request.overrides.container_overrides[0].env}
    assert variables == {"SDD_RUN_ID": "F-900-20261208T000000-ab12", "SDD_FEATURE": "F-900"}


def test_fr04_executions_are_listed_with_their_state_and_can_be_cancelled():
    executions = FakeExecutionsClient([
        run_v2.Execution(name="e-running", running_count=1),
        run_v2.Execution(name="e-done", succeeded_count=1),
        run_v2.Execution(name="e-failed", failed_count=1),
        run_v2.Execution(name="e-cancelled", cancelled_count=1),
    ])
    runner = CloudRunJobRunner("sdd-test-project", "australia-southeast1", jobs=FakeJobsClient(), executions=executions)

    listed = runner.executions("sdd-step")
    runner.cancel("e-running")

    assert executions.parent == "projects/sdd-test-project/locations/australia-southeast1/jobs/sdd-step"
    assert listed == [{"name": "e-running", "state": "running"}, {"name": "e-done", "state": "succeeded"},
                      {"name": "e-failed", "state": "failed"}, {"name": "e-cancelled", "state": "cancelled"}]
    assert executions.cancelled == "e-running"


@pytest.mark.parametrize("env, mode", [
    ({"ANTHROPIC_API_KEY": "synthetic"}, "api_key"),
    ({"CLAUDE_CODE_OAUTH_TOKEN": "synthetic"}, "oauth_token"),
    ({"CLAUDE_CODE_USE_VERTEX": "1", "CLOUD_ML_REGION": "australia-southeast1"}, "vertex"),
    ({}, None),
])
def test_plan73_the_auth_mode_is_read_from_the_credential_the_job_received(env, mode):
    assert mode_in(env) == mode


def test_plan73_only_the_chosen_modes_variables_are_kept():
    env = {"ANTHROPIC_API_KEY": "synthetic", "CLAUDE_CODE_OAUTH_TOKEN": "synthetic", "CLAUDE_CODE_USE_VERTEX": "1",
           "ANTHROPIC_AUTH_TOKEN": "synthetic", "PATH": "/usr/bin"}

    assert keep_only(env, "api_key") == {"ANTHROPIC_API_KEY": "synthetic", "PATH": "/usr/bin"}
    assert keep_only(env, None) == {"PATH": "/usr/bin"}


def test_plan73_each_secret_mode_names_its_secret():
    assert SECRET_BY_MODE == {"api_key": "sdd-claude-api-key", "oauth_token": "sdd-claude-oauth-token", "vertex": None}
