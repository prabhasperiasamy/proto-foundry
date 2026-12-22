"""An object store whose keys all sit under one prefix (phase 6, package P0; spec SC-11; tasks T113).

A repository with `bucket_prefix` in its `sdd-cloud.yaml` shares the bucket with others. Every key
it reads or writes goes under its own folder, so two repositories can never see each other's
leases, queue or runs. The callers use the same keys as before (`features/F-900/lease.json`); only
this wrapper knows the prefix.
"""
from __future__ import annotations

from pathlib import Path

from sdd_cloud.backends.base import ObjectStore


class PrefixedStore(ObjectStore):
    """`store` with `prefix` put in front of every key, and taken off every key it lists."""

    def __init__(self, store: ObjectStore, prefix: str):
        self.store = store
        self.prefix = prefix

    def create(self, key: str, data: bytes) -> int:
        return self.store.create(self.prefix + key, data)

    def read(self, key: str) -> tuple[bytes, int]:
        return self.store.read(self.prefix + key)

    def replace(self, key: str, data: bytes, generation: int) -> int:
        return self.store.replace(self.prefix + key, data, generation)

    def delete(self, key: str, generation: int) -> None:
        self.store.delete(self.prefix + key, generation)

    def list(self, prefix: str) -> list[str]:
        return [key[len(self.prefix):] for key in self.store.list(self.prefix + prefix)]

    def put_bytes(self, key: str, data: bytes) -> None:
        self.store.put_bytes(self.prefix + key, data)

    def put_file(self, key: str, path: Path) -> None:
        self.store.put_file(self.prefix + key, path)

    def get_file(self, key: str, path: Path) -> None:
        self.store.get_file(self.prefix + key, path)
