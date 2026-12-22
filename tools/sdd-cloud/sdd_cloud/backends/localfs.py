"""A folder that behaves like a bucket, for tests and the local container test (plan section 3).

Objects live under `<folder>/objects/<key>` and each object's generation in
`<folder>/generations/<key>`. Every request takes a file lock on the folder, so the job and the
command line can share one folder the way they share a bucket.
"""
from __future__ import annotations

import fcntl
from contextlib import contextmanager
from pathlib import Path

from sdd_cloud.backends.base import AlreadyExists, GenerationMismatch, NotFound, ObjectStore


class FolderObjectStore(ObjectStore):
    """ObjectStore on a local folder, with the same create-only and generation rules as a bucket."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.objects = self.folder / "objects"
        self.generations = self.folder / "generations"
        self.counter = self.folder / "last-generation"
        self.objects.mkdir(parents=True, exist_ok=True)
        self.generations.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def locked(self):
        """Hold the folder's lock for one request."""
        with open(self.folder / ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def create(self, key, data):
        with self.locked():
            if self.object_path(key).exists():
                raise AlreadyExists(key)
            return self.write(key, data)

    def read(self, key):
        with self.locked():
            generation = self.current_generation(key)
            return self.object_path(key).read_bytes(), generation

    def replace(self, key, data, generation):
        with self.locked():
            self.check_generation(key, generation)
            return self.write(key, data)

    def delete(self, key, generation):
        with self.locked():
            self.check_generation(key, generation)
            self.object_path(key).unlink()
            self.generation_path(key).unlink()

    def list(self, prefix):
        with self.locked():
            keys = [path.relative_to(self.objects).as_posix() for path in self.objects.rglob("*") if path.is_file()]
            return sorted(key for key in keys if key.startswith(prefix))

    def put_bytes(self, key, data):
        with self.locked():
            self.write(key, data)

    def put_file(self, key, path):
        self.put_bytes(key, Path(path).read_bytes())

    def get_file(self, key, path):
        data, _ = self.read(key)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(data)

    # The helpers below run with the lock already held.

    def object_path(self, key: str) -> Path:
        if key.startswith("/") or ".." in key.split("/"):
            raise ValueError(f"object key must stay inside the bucket: {key}")
        return self.objects / key

    def generation_path(self, key: str) -> Path:
        return self.generations / key

    def current_generation(self, key: str) -> int:
        if not self.object_path(key).exists():
            raise NotFound(key)
        return int(self.generation_path(key).read_text())

    def check_generation(self, key: str, generation: int) -> None:
        try:
            current = self.current_generation(key)
        except NotFound:
            raise GenerationMismatch(f"{key} no longer exists") from None
        if current != generation:
            raise GenerationMismatch(f"{key} is at generation {current}, not {generation}")

    def write(self, key: str, data: bytes) -> int:
        """Write the object and give it the next generation number of the folder."""
        generation = int(self.counter.read_text()) + 1 if self.counter.exists() else 1
        self.counter.write_text(str(generation))
        for path, content in ((self.object_path(key), data), (self.generation_path(key), str(generation).encode())):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return generation
