"""Tests for input and output manifests (spec FR-13, FR-22; tasks T003)."""
import hashlib
import json

import pytest

from sdd_cloud.manifest import ManifestError, check_files, describe_files, upload_with_manifest


class RecordingStore:
    """Stands in for the object store: remembers what was written, in order."""

    def __init__(self):
        self.writes = []

    def put_file(self, key, path):
        self.writes.append((key, path.read_bytes()))

    def put_bytes(self, key, data):
        self.writes.append((key, data))


def test_fr22_hashes_every_file_with_its_size(tmp_path):
    first = tmp_path / "repo.bundle"
    second = tmp_path / "state.tar.gz"
    first.write_bytes(b"bundle bytes")
    second.write_bytes(b"state bytes")

    described = describe_files({"repo.bundle": first, "state.tar.gz": second})

    assert described == {
        "repo.bundle": {"size": 12, "sha256": hashlib.sha256(b"bundle bytes").hexdigest()},
        "state.tar.gz": {"size": 11, "sha256": hashlib.sha256(b"state bytes").hexdigest()},
    }


def test_fr22_accepts_files_that_match_the_manifest(tmp_path):
    (tmp_path / "repo.bundle").write_bytes(b"bundle bytes")
    described = describe_files({"repo.bundle": tmp_path / "repo.bundle"})

    check_files(described, tmp_path)


def test_fr22_catches_one_changed_byte(tmp_path):
    (tmp_path / "repo.bundle").write_bytes(b"bundle bytes")
    described = describe_files({"repo.bundle": tmp_path / "repo.bundle"})
    (tmp_path / "repo.bundle").write_bytes(b"bundle bytez")

    with pytest.raises(ManifestError, match="repo.bundle does not match its manifest"):
        check_files(described, tmp_path)


def test_fr22_catches_a_missing_file(tmp_path):
    described = {"repo.bundle": {"size": 1, "sha256": "0" * 64}}

    with pytest.raises(ManifestError, match="repo.bundle is missing"):
        check_files(described, tmp_path)


def test_fr13_writes_the_manifest_last_and_lists_every_file(tmp_path):
    (tmp_path / "repo.bundle").write_bytes(b"bundle bytes")
    (tmp_path / "state.tar.gz").write_bytes(b"state bytes")
    store = RecordingStore()

    upload_with_manifest(store, "features/F-900/runs/R1/input",
                         {"repo.bundle": tmp_path / "repo.bundle", "state.tar.gz": tmp_path / "state.tar.gz"},
                         {"run_id": "R1", "feature": "F-900"})

    keys = [key for key, _ in store.writes]
    assert keys == ["features/F-900/runs/R1/input/repo.bundle",
                    "features/F-900/runs/R1/input/state.tar.gz",
                    "features/F-900/runs/R1/input/manifest.json"]
    manifest = json.loads(store.writes[-1][1])
    assert manifest["run_id"] == "R1"
    assert sorted(manifest["files"]) == ["repo.bundle", "state.tar.gz"]
