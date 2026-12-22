"""The product's engine lock, `.sdd-engine.lock`, as the cloud module reads it.

tools/sdd_engine.py writes the lock when it installs the engine into a product: the engine version and
commit, and the SHA-256 of every engine file as installed (the engine repository's README, "Installing into
a product"). The module only reads it:

- `run` refuses a main checkout whose engine files differ from the lock (spec FR-15's reason: the job would
  run an engine the lock does not describe), unless the lock lists the file under `local_patches`;
- each outcome record names the engine version and commit, so a pack's provenance includes the engine
  (spec FR-02 records which driver copy ran; this says which engine release that copy came from).

Without a lock the module behaves as before: nothing is compared, and the outcome says `engine: null`.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

LOCK = ".sdd-engine.lock"


def read_lock(repo: Path) -> dict | None:
    path = Path(repo) / LOCK
    if not path.is_file():
        return None
    lock = yaml.safe_load(path.read_text()) or {}
    return lock if isinstance(lock, dict) else None


def engine_record(repo: Path) -> dict | None:
    """{version, commit} from the lock, or None when the product has none."""
    lock = read_lock(repo)
    if lock is None:
        return None
    return {"version": str(lock.get("version", "")), "commit": str(lock.get("commit", ""))}


def engine_drift(repo: Path) -> list[str]:
    """Each engine file that differs from the lock, as "changed: <path>" or "missing: <path>", in lock
    order. A file under local_patches is the product's deliberate change, so it never counts."""
    lock = read_lock(repo)
    if lock is None:
        return []
    patched = {entry.get("path") for entry in lock.get("local_patches") or []}
    drift = []
    for rel, digest in (lock.get("files") or {}).items():
        if rel in patched:
            continue
        path = Path(repo) / rel
        if not path.is_file():
            drift.append(f"missing: {rel}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            drift.append(f"changed: {rel}")
    return drift
