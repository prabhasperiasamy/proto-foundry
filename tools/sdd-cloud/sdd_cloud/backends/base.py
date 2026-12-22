"""The three interfaces between sdd-cloud and the cloud: ObjectStore, JobRunner and EventBus
(plan sections 2 and 3; spec FR-54).

The rest of the code talks only to these, so it runs the same against a folder in tests and
against Google Cloud in a project. An object's generation is a number the store changes on every
write; passing it back on a change makes the change happen only if nobody wrote in between.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class ObjectStoreError(Exception):
    """A store refused a request."""


class AlreadyExists(ObjectStoreError):
    """create() found an object at the key already."""


class NotFound(ObjectStoreError):
    """No object at the key."""


class GenerationMismatch(ObjectStoreError):
    """The object changed (or went) since the generation the caller read."""


class ObjectStore(ABC):
    """A bucket of objects named by keys such as `features/F-NNN/lease.json`."""

    @abstractmethod
    def create(self, key: str, data: bytes) -> int:
        """Write a new object and return its generation. Raises AlreadyExists if the key is taken."""

    @abstractmethod
    def read(self, key: str) -> tuple[bytes, int]:
        """Return the object's bytes and generation. Raises NotFound."""

    @abstractmethod
    def replace(self, key: str, data: bytes, generation: int) -> int:
        """Overwrite the object only if its generation is still `generation`; return the new one.
        Raises GenerationMismatch otherwise."""

    @abstractmethod
    def delete(self, key: str, generation: int) -> None:
        """Delete the object only if its generation is still `generation`. Raises GenerationMismatch."""

    @abstractmethod
    def list(self, prefix: str) -> list[str]:
        """The keys that start with `prefix`, in sorted order."""

    @abstractmethod
    def put_bytes(self, key: str, data: bytes) -> None:
        """Write the object whatever is there (inputs and outputs, which only one writer owns)."""

    @abstractmethod
    def put_file(self, key: str, path: Path) -> None:
        """Upload a local file to the key, whatever is there."""

    @abstractmethod
    def get_file(self, key: str, path: Path) -> None:
        """Download the object to a local file. Raises NotFound."""


class JobRunner(ABC):
    """Starts and watches executions of a job (plan section 6). Built for Google Cloud in T019."""

    @abstractmethod
    def run(self, job: str, overrides: dict) -> str:
        """Execute `job` with these environment overrides; return the execution's name."""

    @abstractmethod
    def executions(self, job: str) -> list[dict]:
        """The job's executions, each with at least `name` and `state`."""

    @abstractmethod
    def cancel(self, execution: str) -> None:
        """Cancel a running execution."""


class EventBus(ABC):
    """Records what happened, for `sdd-cloud status` and `watch` (plan section 5.1, `events/`).
    There are no push notifications (spec Q6)."""

    @abstractmethod
    def publish(self, kind: str, execution: str, details: dict) -> None:
        """Record one event of `kind` from `execution`."""
