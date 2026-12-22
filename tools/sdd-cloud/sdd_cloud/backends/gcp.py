"""Google Cloud backend: Cloud Storage as the ObjectStore and Cloud Run as the JobRunner
(plan sections 2 and 3; spec FR-04, FR-54; ADR-SDDC-05).

This is the only file that imports a Google library. Cloud Storage's generation preconditions
give the create-only and compare-and-swap rules the lease needs: if_generation_match=0 writes only
when no object exists, and any other number writes only if the object is still at that
generation; otherwise the request fails with 412 (verification-notes.md).
"""
from __future__ import annotations

from pathlib import Path

from google.api_core import exceptions as google_errors
from google.cloud import run_v2, storage

from sdd_cloud.backends.base import AlreadyExists, GenerationMismatch, JobRunner, NotFound, ObjectStore

# A read takes the object's generation, then its bytes at that generation. If a writer slips in
# between, the read starts again; after this many tries the object is changing too fast to trust.
READ_TRIES = 3


class GcsObjectStore(ObjectStore):
    """ObjectStore on a Cloud Storage bucket. `prefix` keeps a test's objects apart."""

    def __init__(self, bucket, prefix: str = ""):
        self.bucket = bucket
        self.prefix = prefix

    def full_key(self, key: str) -> str:
        return f"{self.prefix}{key}"

    def create(self, key, data):
        blob = self.bucket.blob(self.full_key(key))
        try:
            blob.upload_from_string(data, if_generation_match=0)
        except google_errors.PreconditionFailed:
            raise AlreadyExists(key) from None
        return blob.generation

    def read(self, key):
        for _ in range(READ_TRIES):
            blob = self.bucket.get_blob(self.full_key(key))
            if blob is None:
                raise NotFound(key)
            try:
                return blob.download_as_bytes(if_generation_match=blob.generation), blob.generation
            except (google_errors.NotFound, google_errors.PreconditionFailed):
                continue
        raise GenerationMismatch(f"{key} kept changing while it was read")

    def replace(self, key, data, generation):
        blob = self.bucket.blob(self.full_key(key))
        try:
            blob.upload_from_string(data, if_generation_match=generation)
        except google_errors.PreconditionFailed:
            raise GenerationMismatch(f"{key} is no longer at generation {generation}") from None
        return blob.generation

    def delete(self, key, generation):
        try:
            self.bucket.blob(self.full_key(key)).delete(if_generation_match=generation)
        except (google_errors.PreconditionFailed, google_errors.NotFound):
            raise GenerationMismatch(f"{key} is no longer at generation {generation}") from None

    def list(self, prefix):
        names = (blob.name for blob in self.bucket.list_blobs(prefix=self.full_key(prefix)))
        return sorted(name[len(self.prefix):] for name in names)

    def put_bytes(self, key, data):
        self.bucket.blob(self.full_key(key)).upload_from_string(data)

    def put_file(self, key, path):
        self.bucket.blob(self.full_key(key)).upload_from_filename(str(path), timeout=600)

    def get_file(self, key, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self.bucket.blob(self.full_key(key)).download_to_filename(str(path))
        except google_errors.NotFound:
            raise NotFound(key) from None


def open_gcs_store(project: str | None, bucket_name: str, prefix: str = "") -> GcsObjectStore:
    """The store for a bucket, signed in with the caller's Application Default Credentials."""
    return GcsObjectStore(storage.Client(project=project).bucket(bucket_name), prefix)


class CloudRunJobRunner(JobRunner):
    """Executes Cloud Run jobs with environment overrides, lists and cancels executions."""

    def __init__(self, project: str, region: str, jobs=None, executions=None):
        self.parent = f"projects/{project}/locations/{region}"
        self.jobs = jobs or run_v2.JobsClient()
        self.executions_client = executions or run_v2.ExecutionsClient()

    def run(self, job, overrides):
        container = run_v2.RunJobRequest.Overrides.ContainerOverride(
            env=[run_v2.EnvVar(name=name, value=value) for name, value in overrides.items()])
        request = run_v2.RunJobRequest(name=f"{self.parent}/jobs/{job}",
                                       overrides=run_v2.RunJobRequest.Overrides(container_overrides=[container]))
        operation = self.jobs.run_job(request=request)
        return operation.metadata.name   # the operation's metadata is the new execution

    def executions(self, job):
        listed = self.executions_client.list_executions(parent=f"{self.parent}/jobs/{job}")
        return [{"name": execution.name, "state": execution_state(execution)} for execution in listed]

    def cancel(self, execution):
        self.executions_client.cancel_execution(name=execution)


def execution_state(execution) -> str:
    """One word for an execution of a one-task job, from its task counts."""
    if execution.cancelled_count:
        return "cancelled"
    if execution.failed_count:
        return "failed"
    if execution.succeeded_count:
        return "succeeded"
    return "running"
