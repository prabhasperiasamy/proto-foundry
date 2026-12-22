"""A key prefix per repository (phase 6, package P0; spec SC-11; tasks T113).

Two repositories can share one bucket. A repository whose `sdd-cloud.yaml` sets `bucket_prefix:
<name>` keeps every object under `repos/<name>/`, so phase 6's end-to-end run on the sample
repository cannot touch this repository's leases, queue or runs. With no `bucket_prefix`, every key
is as it was before phase 6.

- The laptop opens its repository's store from `sdd-cloud.yaml`, and registers the name under
  `repositories/`.
- Every execution is started with the prefix of the store its queue entry came from
  (`SDD_CLOUD_PREFIX`), so the job opens that same store.
- The scheduled dispatcher serves the bucket's own keys, then each registered repository.
"""
import datetime as dt
import json

import pytest
from contract_object_store import ObjectStoreContract
from fake_cloud_run import FakeJobRunner
from test_outcome import load_entrypoint
from driver import DRIVER, FEATURE_ID
from test_round_trip import CONFIG, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.backends.prefixed import PrefixedStore
from sdd_cloud.cli import run
from sdd_cloud.config import ConfigError, load_config
from sdd_cloud.dispatch import dispatch, enqueue
from sdd_cloud.lease import create_lease
from sdd_cloud.repositories import (PREFIX_VARIABLE, open_job_store, open_repository_store, prefix_overrides,
                                    registered_repositories, repository_store)

NOW = dt.datetime(2026, 12, 18, 1, 0, tzinfo=dt.timezone.utc)
SLOTS = {"total": 3, "heavy": 2}


class TestPrefixedStoreKeepsTheContract(ObjectStoreContract):
    """The lease's rules hold under a prefix exactly as in the bucket's own keys."""

    @pytest.fixture
    def store(self, tmp_path):
        return PrefixedStore(FolderObjectStore(tmp_path / "bucket"), "repos/sample/")


def test_sc11_every_key_of_a_prefixed_store_is_under_its_prefix(tmp_path):
    root = FolderObjectStore(tmp_path / "bucket")
    sample = PrefixedStore(root, "repos/sample/")

    sample.create("features/F-900/lease.json", b"{}")
    sample.put_bytes("queue/0-x-r1.json", b"{}")

    assert root.list("") == ["repos/sample/features/F-900/lease.json", "repos/sample/queue/0-x-r1.json"]
    assert sample.list("features/") == ["features/F-900/lease.json"]   # the caller never sees the prefix


def test_sc11_bucket_prefix_names_the_repositorys_folder(tmp_path):
    config = write_config(tmp_path, "bucket_prefix: sample\n")

    assert config.bucket_prefix == "sample"


def test_sc11_with_no_bucket_prefix_the_repository_uses_the_buckets_own_keys():
    assert CONFIG.bucket_prefix == ""


@pytest.mark.parametrize("name", ["Sample", "repos/sample", "../sample", "sample/", "-sample", "a" * 41])
def test_sc11_a_bucket_prefix_that_is_not_a_plain_name_is_refused(tmp_path, name):
    with pytest.raises(ConfigError, match="bucket_prefix"):
        write_config(tmp_path, f"bucket_prefix: '{name}'\n")


def test_sc11_the_laptop_opens_and_registers_its_repositorys_store(tmp_path, monkeypatch):
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    config = write_config(tmp_path, "bucket_prefix: sample\n")

    store = open_repository_store(config, now=NOW)
    store.put_bytes("queue/0-x-r1.json", b"{}")

    root = FolderObjectStore(tmp_path / "bucket")
    assert registered_repositories(root) == ["sample"]
    assert root.list("queue/") == []                       # this repository's queue is untouched
    assert root.list("repos/sample/queue/") == ["repos/sample/queue/0-x-r1.json"]


def test_sc11_with_no_bucket_prefix_the_laptop_opens_the_bucket_and_registers_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))

    store = open_repository_store(CONFIG, now=NOW)
    store.put_bytes("queue/0-x-r1.json", b"{}")

    root = FolderObjectStore(tmp_path / "bucket")
    assert root.list("") == ["queue/0-x-r1.json"]
    assert registered_repositories(root) == []


def test_sc11_a_job_opens_the_store_its_execution_names(tmp_path, monkeypatch):
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    monkeypatch.setenv(PREFIX_VARIABLE, "repos/sample/")

    open_job_store().put_bytes("events/e.json", b"{}")

    assert FolderObjectStore(tmp_path / "bucket").list("") == ["repos/sample/events/e.json"]


def test_sc11_a_job_with_no_prefix_opens_the_buckets_own_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    monkeypatch.delenv(PREFIX_VARIABLE, raising=False)

    open_job_store().put_bytes("events/e.json", b"{}")

    assert FolderObjectStore(tmp_path / "bucket").list("") == ["events/e.json"]


@pytest.mark.parametrize("prefix", ["sample/", "repos/../x/", "repos/sample"])
def test_sc11_a_job_refuses_a_prefix_outside_the_repositories_folder(tmp_path, monkeypatch, prefix):
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    monkeypatch.setenv(PREFIX_VARIABLE, prefix)

    with pytest.raises(RuntimeError, match=PREFIX_VARIABLE):
        open_job_store()


def test_sc11_an_execution_is_started_with_the_prefix_of_its_queue_entrys_store(tmp_path):
    sample = repository_store(FolderObjectStore(tmp_path / "bucket"), "sample")
    runner = FakeJobRunner()
    queued(sample, "F-900")

    dispatch(sample, runner, SLOTS, now=NOW)

    assert runner.runs[0]["overrides"][PREFIX_VARIABLE] == "repos/sample/"


def test_sc11_an_execution_from_the_buckets_own_keys_gets_no_prefix(tmp_path):
    assert prefix_overrides(FolderObjectStore(tmp_path / "bucket")) == {}


def test_sc11_the_scheduled_dispatcher_also_serves_each_registered_repository(tmp_path, monkeypatch):
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    root = FolderObjectStore(tmp_path / "bucket")
    sample = open_repository_store(write_config(tmp_path, "bucket_prefix: sample\n"), now=NOW)
    queued(root, "F-101")
    queued(sample, "F-900")
    runner = FakeJobRunner()

    load_entrypoint().run_every_dispatch(root, runner, now=NOW)

    started = {(item["overrides"]["SDD_FEATURE"], item["overrides"].get(PREFIX_VARIABLE)) for item in runner.runs}
    assert started == {("F-101", None), ("F-900", "repos/sample/")}


def test_sc11_a_run_under_a_prefix_writes_only_under_it(tmp_path):
    # The laptop queues the run in the repository's folder; the dispatcher starts the job with the
    # prefix; the job's lease, events, outputs and result all land in that folder too.
    home, _ = feature_at_approved_spec(tmp_path / "laptop")
    root = FolderObjectStore(tmp_path / "bucket")
    sample, runner = repository_store(root, "sample"), FakeJobRunner()
    run_id = run(home, FEATURE_ID, CONFIG, sample, DRIVER)
    dispatch(sample, runner, SLOTS, now=NOW)

    (started,) = runner.runs   # the job runs as the execution the dispatcher started, with its overrides
    job = run_job(tmp_path, tmp_path / "bucket", run_id, CLOUD_RUN_EXECUTION=started["execution"],
                  **{PREFIX_VARIABLE: started["overrides"][PREFIX_VARIABLE]})

    assert job.returncode == 0, job.stderr
    assert sample.list(f"features/{FEATURE_ID}/runs/{run_id}/result.json")
    assert [key for key in root.list("") if not key.startswith("repos/sample/")] == []


def queued(store, feature):
    lease = create_lease(store, feature, f"{feature}-20261218T000000-abcd", "heavy", 0, "owner",
                         now="2026-12-18T00:00:00+00:00")
    enqueue(store, lease.data)


def write_config(tmp_path, extra: str):
    """This repository's sdd-cloud.yaml, with `extra` lines added."""
    from driver import REPO_ROOT
    path = tmp_path / "sdd-cloud.yaml"
    path.write_text((REPO_ROOT / "sdd-cloud.yaml").read_text() + extra)
    return load_config(path)


def test_sc11_the_dispatch_settings_of_each_repository_are_its_own(tmp_path):
    root = FolderObjectStore(tmp_path / "bucket")
    sample = repository_store(root, "sample")
    sample.put_bytes("settings/dispatch.json", json.dumps({"slots": {"total": 1, "heavy": 1}}).encode())

    assert root.list("settings/") == []
