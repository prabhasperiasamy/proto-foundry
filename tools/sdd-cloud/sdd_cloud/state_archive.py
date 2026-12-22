"""Pack and unpack the driver state that travels with a run (spec FR-16, FR-17; plan section 5.3).

What travels, by folder inside the archive:
  state/<id>.json        the feature's driver state, both ways
  context/<id>.json      other features' state that `sdd start` checks, laptop to job only;
                         in the job each names a worktree folder that is not there
  approvals/<id>/...     gate decisions and the approved copies used for stale checks, both ways
  review/<id>/...        review packs and their .pending-* markers, both ways
  worktree/<path>        git-ignored worktree files the driver needs, both ways

Nothing in the archive names a laptop folder or user: the worktree path is stored relative and
rewritten on arrival, and file owners are blanked. Unpacking checks every path first.
"""
from __future__ import annotations

import io
import json
import shutil
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

TO_JOB = "to_job"
TO_LAPTOP = "to_laptop"


class ArchiveError(ValueError):
    """The archive holds a path it must not, so nothing is unpacked."""


@dataclass(frozen=True)
class FeatureState:
    """Where one feature's driver state lives: the driver root (SDD_HOME), the feature ID, and the
    git-ignored worktree paths to keep (sdd-cloud.yaml worktree_ignored_keep)."""
    root: Path
    feature_id: str
    keep: list

    @property
    def sdd(self) -> Path:
        return Path(self.root) / ".sdd"

    @property
    def worktree(self) -> Path:
        return self.sdd / "worktrees" / self.feature_id

    @property
    def relative_worktree(self) -> str:
        return f".sdd/worktrees/{self.feature_id}"


def pack_state(feature: FeatureState, out: Path, direction: str) -> None:
    """Write the feature's state to the gzip tar `out`. Context state goes only to the job."""
    with tarfile.open(out, "w:gz") as tar:
        state_file = feature.sdd / "state" / f"{feature.feature_id}.json"
        if state_file.is_file():
            add_json(tar, f"state/{feature.feature_id}.json", state_with_relative_worktree(state_file, feature))
        if direction == TO_JOB:
            add_context_states(tar, feature)
        add_tree(tar, feature.sdd / "approvals" / feature.feature_id, f"approvals/{feature.feature_id}")
        add_tree(tar, feature.sdd / "review" / feature.feature_id, f"review/{feature.feature_id}")
        for kept in feature.keep:
            add_tree(tar, feature.worktree / kept, f"worktree/{kept.rstrip('/')}")


def unpack_state(archive: Path, feature: FeatureState, direction: str) -> None:
    """Restore the archive into the driver folders of `feature.root`. Every path is checked before
    anything is written; folders that travel are replaced whole, so a file removed on the other
    side is removed here too. Context state is never unpacked on the laptop."""
    with tarfile.open(archive) as tar:
        members = [member for member in tar.getmembers() if member.isfile()]
        for member in tar.getmembers():
            check_member(member, feature)
        clear_travelling_folders(feature)
        for member in members:
            if direction == TO_LAPTOP and member.name.startswith("context/"):
                continue
            target = destination(member.name, feature)
            target.parent.mkdir(parents=True, exist_ok=True)
            payload = tar.extractfile(member).read()
            if member.name.startswith("context/"):
                payload = context_state_for_job(payload, feature, target.stem)
            target.write_bytes(payload)
    rewrite_worktree_path(feature)


def state_with_relative_worktree(state_file: Path, feature: FeatureState) -> dict:
    """The feature's state with its laptop or job folder replaced by the relative worktree path."""
    state = json.loads(state_file.read_text())
    if "worktree" in state:
        state["worktree"] = feature.relative_worktree
    return state


def add_context_states(tar: tarfile.TarFile, feature: FeatureState) -> None:
    """Other features' state files, read-only for the job's start checks (spec FR-16, R7). Their
    worktree paths are left out: the job does not need them and they name laptop folders."""
    for state_file in sorted((feature.sdd / "state").glob("*.json")):
        if state_file.stem == feature.feature_id:
            continue
        state = json.loads(state_file.read_text())
        state.pop("worktree", None)
        add_json(tar, f"context/{state_file.name}", state)


def context_state_for_job(payload: bytes, feature: FeatureState, state_id: str) -> bytes:
    """Another feature's state as the job's driver reads it. `sdd status` reads the worktree of
    every started feature, so a state without one stops it (T036 finding, 9 Dec 2026: KeyError
    'worktree'). The job has no worktree for another feature, so the state names the folder that
    feature would have here, which does not exist: the driver then reads it as having no run state."""
    state = json.loads(payload)
    state["worktree"] = str(feature.sdd / "worktrees" / state_id)
    return json.dumps(state, indent=2).encode()


def add_json(tar: tarfile.TarFile, name: str, data: dict) -> None:
    payload = json.dumps(data, indent=2).encode()
    info = tarfile.TarInfo(name)
    info.size = len(payload)
    tar.addfile(info, fileobj=io.BytesIO(payload))


def add_tree(tar: tarfile.TarFile, path: Path, name: str) -> None:
    """Add a file or folder if it exists, with owner names blanked (they would name the user)."""
    if path.exists():
        tar.add(str(path), arcname=name, filter=without_owner)


def without_owner(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
    if not (info.isfile() or info.isdir()):
        return None   # links and devices never travel
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def check_member(member: tarfile.TarInfo, feature: FeatureState) -> None:
    """Refuse anything that is not a plain file or folder in one of the expected places."""
    path = PurePosixPath(member.name)
    allowed = (member.isfile() or member.isdir()) and not path.is_absolute() and ".." not in path.parts
    if allowed:
        allowed = is_expected_place(path, feature)
    if not allowed:
        raise ArchiveError(f"unexpected path '{member.name}' in the state archive; nothing was unpacked.")


def is_expected_place(path: PurePosixPath, feature: FeatureState) -> bool:
    top, rest = path.parts[0], path.parts[1:]
    if top == "state":
        return rest == (f"{feature.feature_id}.json",)
    if top == "context":
        return len(rest) == 1 and rest[0].endswith(".json")
    if top in ("approvals", "review"):
        return len(rest) >= 1 and rest[0] == feature.feature_id
    if top == "worktree":
        inside = "/".join(rest)
        return any(inside == kept.rstrip("/") or inside.startswith(kept.rstrip("/") + "/") for kept in feature.keep)
    return False


def destination(name: str, feature: FeatureState) -> Path:
    """Where an archive member goes under the driver root."""
    top, _, rest = name.partition("/")
    if top == "context":
        return feature.sdd / "state" / rest
    if top == "worktree":
        return feature.worktree / rest
    return feature.sdd / top / rest


def clear_travelling_folders(feature: FeatureState) -> None:
    for folder in (feature.sdd / "approvals" / feature.feature_id, feature.sdd / "review" / feature.feature_id):
        shutil.rmtree(folder, ignore_errors=True)
    for kept in feature.keep:
        path = feature.worktree / kept
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()


def rewrite_worktree_path(feature: FeatureState) -> None:
    """Point the restored state at this machine's worktree folder (spec FR-17, FR-19)."""
    state_file = feature.sdd / "state" / f"{feature.feature_id}.json"
    if not state_file.is_file():
        return
    state = json.loads(state_file.read_text())
    if "worktree" in state:
        state["worktree"] = str(feature.worktree)
        state_file.write_text(json.dumps(state, indent=2))
