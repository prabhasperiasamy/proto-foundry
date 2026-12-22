"""Input and output manifests: every file of a run with its size and SHA-256 (spec FR-13, FR-22).

A manifest is written after the files it lists, so a reader that finds a manifest knows every file
it names was uploaded first. Every download is checked against it before use.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

MANIFEST_NAME = "manifest.json"
READ_CHUNK_BYTES = 1024 * 1024


class ManifestError(ValueError):
    """A file is missing or does not match its manifest. The run or pull must stop."""


def sha256_file(path: Path) -> str:
    """Return the SHA-256 of a file as hex, reading it in chunks (bundles can be large)."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(READ_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def describe_files(files: dict) -> dict:
    """{name: path} -> {name: {"size": bytes, "sha256": hex}}."""
    return {name: {"size": Path(path).stat().st_size, "sha256": sha256_file(path)}
            for name, path in files.items()}


def check_files(described: dict, folder: Path) -> None:
    """Check that every file named in `described` is in `folder` with the same size and hash.
    Raises ManifestError naming the first file that is missing or different."""
    for name, expected in described.items():
        path = Path(folder) / name
        if not path.is_file():
            raise ManifestError(f"{name} is missing from {folder}.")
        if path.stat().st_size != expected["size"] or sha256_file(path) != expected["sha256"]:
            raise ManifestError(f"{name} does not match its manifest. Do not use it; run again.")


def upload_with_manifest(store, prefix: str, files: dict, fields: dict) -> dict:
    """Upload each file under `prefix`, then the manifest last (spec FR-13). `fields` are the
    run's facts (run ID, feature, action ...) recorded beside the file list. Returns the manifest."""
    manifest = {**fields, "files": describe_files(files)}
    for name, path in files.items():
        store.put_file(f"{prefix}/{name}", Path(path))
    store.put_bytes(f"{prefix}/{MANIFEST_NAME}", json.dumps(manifest, indent=2, sort_keys=True).encode())
    return manifest


def download_one_with_manifest(store, prefix: str, name: str, folder: Path) -> Path:
    """Download only the file `name` that the manifest under `prefix` lists, checked against it, into
    `folder`. Returns its path. For a reader that needs one output, not the run's whole bundle."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    listed = json.loads(store.read(f"{prefix}/{MANIFEST_NAME}")[0])["files"]
    if name not in listed:
        raise ManifestError(f"{name} is not in the manifest under {prefix}.")
    store.get_file(f"{prefix}/{name}", folder / name)
    check_files({name: listed[name]}, folder)
    return folder / name


def download_with_manifest(store, prefix: str, folder: Path) -> dict:
    """Download the manifest under `prefix` and every file it names into `folder`, and check each
    file's size and hash. Returns the manifest. Raises ManifestError on any difference."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(store.read(f"{prefix}/{MANIFEST_NAME}")[0])
    for name in manifest["files"]:
        store.get_file(f"{prefix}/{name}", folder / name)
    check_files(manifest["files"], folder)
    return manifest
