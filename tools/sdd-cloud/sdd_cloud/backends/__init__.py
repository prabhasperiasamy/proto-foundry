"""The thin cloud layer (plan section 2, point 3): every Google Cloud call goes through base.py's
interfaces. localfs.py is the folder implementation for tests; gcp.py (T019) is Google Cloud."""
from __future__ import annotations

import os

from sdd_cloud.backends.base import ObjectStore
from sdd_cloud.backends.localfs import FolderObjectStore


def open_store() -> ObjectStore:
    """The object store named by the environment: SDD_CLOUD_FOLDER for a folder (tests and the
    local container test), or SDD_CLOUD_BUCKET (with SDD_CLOUD_PROJECT) for Cloud Storage. The
    project and bucket are the owner's values, so they come from the environment, never a file in
    the repository (spec Q3)."""
    folder = os.environ.get("SDD_CLOUD_FOLDER")
    if folder:
        return FolderObjectStore(folder)
    bucket = os.environ.get("SDD_CLOUD_BUCKET")
    if bucket:
        from sdd_cloud.backends.gcp import open_gcs_store   # Google libraries load only when used
        return open_gcs_store(os.environ.get("SDD_CLOUD_PROJECT"), bucket)
    raise RuntimeError("No object store: set SDD_CLOUD_BUCKET and SDD_CLOUD_PROJECT (or SDD_CLOUD_FOLDER for tests).")


def open_runner(region: str):
    """Cloud Run for the owner's project, to check and cancel executions; None with a folder store
    (tests and the local container test have no Cloud Run). The project comes from the environment."""
    if os.environ.get("SDD_CLOUD_FOLDER"):
        return None
    project = os.environ.get("SDD_CLOUD_PROJECT")
    if not project:
        raise RuntimeError("No project: set SDD_CLOUD_PROJECT.")
    from sdd_cloud.backends.gcp import CloudRunJobRunner   # Google libraries load only when used
    return CloudRunJobRunner(project, region)
