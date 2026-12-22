"""The contract every ObjectStore backend must keep (spec FR-23, FR-24, FR-54; tasks T011).

One suite, two backends: the folder backend now, Google Cloud Storage in T019. A test file
subclasses ObjectStoreContract and gives a `store` fixture; pytest then runs every test below
against that backend. The lease relies on these rules: create-only, compare-and-swap on the
generation, list by prefix, read and delete.
"""
import pytest

from sdd_cloud.backends.base import AlreadyExists, GenerationMismatch, NotFound


class ObjectStoreContract:
    """Subclass with a `store` fixture that returns an empty store."""

    def test_create_then_read_returns_the_bytes_and_a_generation(self, store):
        generation = store.create("features/F-900/lease.json", b"first")

        data, read_generation = store.read("features/F-900/lease.json")

        assert data == b"first"
        assert read_generation == generation

    def test_create_is_refused_when_the_object_exists(self, store):
        store.create("features/F-900/lease.json", b"first")

        with pytest.raises(AlreadyExists):
            store.create("features/F-900/lease.json", b"second")
        assert store.read("features/F-900/lease.json")[0] == b"first"

    def test_replace_with_the_current_generation_writes_and_moves_the_generation(self, store):
        generation = store.create("features/F-900/lease.json", b"first")

        new_generation = store.replace("features/F-900/lease.json", b"second", generation)

        assert new_generation != generation
        assert store.read("features/F-900/lease.json") == (b"second", new_generation)

    def test_replace_with_an_old_generation_is_refused(self, store):
        old = store.create("features/F-900/lease.json", b"first")
        store.replace("features/F-900/lease.json", b"second", old)

        with pytest.raises(GenerationMismatch):
            store.replace("features/F-900/lease.json", b"third", old)
        assert store.read("features/F-900/lease.json")[0] == b"second"

    def test_delete_with_the_current_generation_removes_the_object(self, store):
        generation = store.create("features/F-900/lease.json", b"first")

        store.delete("features/F-900/lease.json", generation)

        with pytest.raises(NotFound):
            store.read("features/F-900/lease.json")

    def test_delete_with_an_old_generation_is_refused(self, store):
        old = store.create("features/F-900/lease.json", b"first")
        store.replace("features/F-900/lease.json", b"second", old)

        with pytest.raises(GenerationMismatch):
            store.delete("features/F-900/lease.json", old)
        assert store.read("features/F-900/lease.json")[0] == b"second"

    def test_reading_a_missing_object_raises_not_found(self, store):
        with pytest.raises(NotFound):
            store.read("features/F-900/lease.json")

    def test_list_returns_the_keys_under_a_prefix_in_order(self, store):
        for key in ["queue/2-b.json", "queue/1-a.json", "events/2026-12-08/e.json", "queue-other/x.json"]:
            store.create(key, b"{}")

        assert store.list("queue/") == ["queue/1-a.json", "queue/2-b.json"]

    def test_put_bytes_overwrites_and_files_round_trip(self, store, tmp_path):
        store.put_bytes("features/F-900/runs/r1/input/manifest.json", b"one")
        store.put_bytes("features/F-900/runs/r1/input/manifest.json", b"two")
        source = tmp_path / "repo.bundle"
        source.write_bytes(b"bundle bytes")
        store.put_file("features/F-900/runs/r1/input/repo.bundle", source)

        store.get_file("features/F-900/runs/r1/input/repo.bundle", tmp_path / "copy.bundle")

        assert store.read("features/F-900/runs/r1/input/manifest.json")[0] == b"two"
        assert (tmp_path / "copy.bundle").read_bytes() == b"bundle bytes"
