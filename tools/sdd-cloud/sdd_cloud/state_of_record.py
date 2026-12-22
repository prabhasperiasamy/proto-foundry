"""The driver's state of record in the bucket (phase 6, package P1; spec FR-70; ADR-SDDC-17; tasks T114).

The driver keeps its state in `.sdd/state/`, which is git-ignored and exists only in the laptop's
main checkout. For the cloud to work out `sdd status` without the laptop, the laptop uploads that
state as a snapshot at each `sync-base` (and each `run`, which calls it):

  state/<commit>.tar.gz   the laptop's driver state, named by the base commit it goes with
  state/latest.json       which snapshot is the newest, written only after the snapshot exists

Inside the snapshot, what `sdd status` reads (T115):
  state/<id>.json           each `.sdd/state/*.json`
  runs/<id>/<run-id>.json   a started feature's run state, from its worktree's
                            `.specify/workflows/runs/<run-id>/state.json`
  approvals/<id>/<name>     each gate decision, `.sdd/approvals/<id>/*.json`

The same files already travel in every run's state archive (state_archive.py), so the snapshot
sends nothing new to the bucket. As there, the states name no laptop folder: each worktree path is
stored relative, and file owners are blanked.
"""
from __future__ import annotations

import json
import re
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

from sdd_cloud.layout import STATE_LATEST_KEY, state_snapshot_key
from sdd_cloud.state_archive import add_json, add_tree

# One folder or file name in the snapshot: no path separator, no "..", no leading dot.
PLAIN_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class SnapshotError(ValueError):
    """The snapshot holds a path it must not, so nothing is unpacked."""


def upload_snapshot(repo: Path, store, commit: str, at: str) -> str:
    """Upload the laptop's driver state for the base `commit`, then name it in state/latest.json.
    Returns the snapshot's key."""
    key = state_snapshot_key(commit)
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / "state.tar.gz"
        pack_driver_state(Path(repo), archive)
        store.put_file(key, archive)
    store.put_bytes(STATE_LATEST_KEY, json.dumps({"commit": commit, "snapshot": key, "uploaded_at": at}).encode())
    return key


def pack_driver_state(repo: Path, out: Path) -> None:
    """Write what `sdd status` reads in the driver root `repo` to the gzip tar `out`."""
    with tarfile.open(out, "w:gz") as tar:
        for state_file in sorted((repo / ".sdd" / "state").glob("*.json")):
            state = json.loads(state_file.read_text())
            run_state = started_run_state(state)
            if run_state is not None:
                add_tree(tar, run_state, f"runs/{state_file.stem}/{state['run_id']}.json")
            if "worktree" in state:   # a laptop folder: stored relative, as in a run's state archive
                state["worktree"] = f".sdd/worktrees/{state_file.stem}"
            add_json(tar, f"state/{state_file.name}", state)
        for decision in sorted((repo / ".sdd" / "approvals").glob("*/*.json")):
            add_tree(tar, decision, f"approvals/{decision.parent.name}/{decision.name}")


def started_run_state(state: dict) -> Path | None:
    """The run state file of a started feature (the driver's `run_state`), if it is there."""
    if not (state.get("worktree") and state.get("run_id")):
        return None
    path = Path(state["worktree"]) / ".specify" / "workflows" / "runs" / state["run_id"] / "state.json"
    return path if path.is_file() else None


def unpack_driver_state(archive: Path, repo: Path) -> None:
    """Restore a snapshot into the driver root `repo`. Every path is checked before anything is
    written. Each worktree path names the folder that feature would have under `repo`, as the
    driver expects an absolute one (state_archive.context_state_for_job does the same), and the
    feature's run state is put in that folder."""
    sdd = Path(repo) / ".sdd"
    with tarfile.open(archive) as tar:
        members = tar.getmembers()
        for member in members:
            check_member(member)
        for member in members:
            target = snapshot_destination(PurePosixPath(member.name), sdd)
            target.parent.mkdir(parents=True, exist_ok=True)
            payload = tar.extractfile(member).read()
            if member.name.startswith("state/"):
                state = json.loads(payload)
                if "worktree" in state:
                    state["worktree"] = str(sdd / "worktrees" / target.stem)
                payload = json.dumps(state, indent=2).encode()
            target.write_bytes(payload)


def snapshot_destination(path: PurePosixPath, sdd: Path) -> Path:
    """Where a checked snapshot member goes under the driver's `.sdd` folder."""
    if path.parts[0] == "state":
        return sdd / "state" / path.parts[1]
    if path.parts[0] == "runs":
        return sdd / "worktrees" / path.parts[1] / ".specify" / "workflows" / "runs" / path.stem / "state.json"
    return sdd / "approvals" / path.parts[1] / path.parts[2]


def check_member(member: tarfile.TarInfo) -> None:
    """Only plain .json files in the three places a snapshot has: anything else could write outside
    the driver's folders."""
    path = PurePosixPath(member.name)
    expected_depth = {"state": 2, "runs": 3, "approvals": 3}.get(path.parts[0] if path.parts else "")
    if not member.isfile() or path.is_absolute() or len(path.parts) != expected_depth \
            or path.suffix != ".json" or not all(PLAIN_NAME.match(part) for part in path.parts):
        raise SnapshotError(f"the state snapshot holds '{member.name}', which is not one of state/<id>.json, "
                            "runs/<id>/<run-id>.json or approvals/<id>/<name>.json. Nothing was unpacked; "
                            "upload a fresh one with: sdd-cloud sync-base")
