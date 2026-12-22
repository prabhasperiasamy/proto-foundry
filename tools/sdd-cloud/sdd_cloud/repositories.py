"""Repositories that share one bucket (phase 6, package P0; spec SC-11; tasks T113).

A repository whose `sdd-cloud.yaml` sets `bucket_prefix: <name>` keeps every object under
`repos/<name>/`. A repository with no `bucket_prefix` uses the bucket's own keys, exactly as before
phase 6, so this repository is unchanged.

Three places must agree on the prefix:
- the laptop opens its repository's store from `sdd-cloud.yaml`, and registers the name under
  `repositories/`, so the scheduled dispatcher can find the repository's queue;
- the dispatcher starts every execution with the prefix of the store its queue entry came from,
  in `SDD_CLOUD_PREFIX`;
- each job opens the store that variable names.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re

from sdd_cloud.backends import open_store
from sdd_cloud.backends.base import AlreadyExists, ObjectStore
from sdd_cloud.backends.prefixed import PrefixedStore

# The environment variable that tells a job which repository's store to open.
PREFIX_VARIABLE = "SDD_CLOUD_PREFIX"
REPOSITORIES_FOLDER = "repos/"
REGISTER_FOLDER = "repositories/"
# The same rule as config.py's BUCKET_PREFIX_PATTERN, with the folder around it. A job refuses any
# other value, so a wrong override can never open another repository's keys or the bucket's own.
JOB_PREFIX_PATTERN = re.compile(r"^repos/[a-z0-9][a-z0-9-]{0,39}/$")


def repository_store(store: ObjectStore, name: str) -> ObjectStore:
    """The store of the repository called `name`, inside the bucket's `store`."""
    return PrefixedStore(store, f"{REPOSITORIES_FOLDER}{name}/")


def open_repository_store(config, now: dt.datetime | None = None) -> ObjectStore:
    """The laptop's store for this repository: the bucket itself with no `bucket_prefix`, or the
    repository's folder, registered so the scheduled dispatcher serves its queue."""
    store = open_store()
    if not config.bucket_prefix:
        return store
    register(store, config.bucket_prefix, now or dt.datetime.now(dt.timezone.utc))
    return repository_store(store, config.bucket_prefix)


def register(store: ObjectStore, name: str, now: dt.datetime) -> None:
    """Record the repository once. Create-only: a second registration leaves the first as it is."""
    record = {"name": name, "prefix": f"{REPOSITORIES_FOLDER}{name}/", "registered_at": now.isoformat()}
    try:
        store.create(f"{REGISTER_FOLDER}{name}.json", json.dumps(record, indent=2).encode())
    except AlreadyExists:
        pass


def registered_repositories(store: ObjectStore) -> list[str]:
    """The names registered in the bucket, in name order. A key that is not a plain name is skipped."""
    names = []
    for key in store.list(REGISTER_FOLDER):
        name = key[len(REGISTER_FOLDER):].removesuffix(".json")
        if JOB_PREFIX_PATTERN.match(f"{REPOSITORIES_FOLDER}{name}/"):
            names.append(name)
    return sorted(names)


def open_job_store() -> ObjectStore:
    """The store a job works in: the repository's folder its execution names, or the bucket's own
    keys when no prefix was passed. Refuses a prefix outside `repos/<name>/`."""
    store = open_store()
    prefix = os.environ.get(PREFIX_VARIABLE, "")
    if not prefix:
        return store
    if not JOB_PREFIX_PATTERN.match(prefix):
        raise RuntimeError(f"{PREFIX_VARIABLE} is '{prefix}', which is not repos/<name>/. The dispatcher sets it; "
                           "a job started by hand must pass the prefix its repository's queue entry came from.")
    return PrefixedStore(store, prefix)


def prefix_overrides(store: ObjectStore) -> dict:
    """The environment an execution needs to open `store`: the prefix, or nothing for the bucket's own keys."""
    if isinstance(store, PrefixedStore):
        return {PREFIX_VARIABLE: store.prefix}
    return {}
