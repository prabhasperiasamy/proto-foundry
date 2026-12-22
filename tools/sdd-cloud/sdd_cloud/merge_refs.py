"""Merging refs into the feature branch before the stage (plan section 6, step 7; spec FR-33, US-06;
tasks T025, T026).

`sdd-cloud run --merge <branch>` sends each branch in the bundle, so the job finds it as
`origin/<branch>`. On a conflict, `stop` (the default) puts the feature back as it arrived and runs
no stage. `builder`, only at a rejected gate, adds the conflicting files to the rejection's comment,
which the driver writes into the feedback file the revise round reads (`tools/sdd.py`, `revise`).
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from sdd_cloud.gitops import run_git

MERGE_MODES = ("stop", "builder")

# The lines git writes around a conflict. A bare "=======" is left out: it is also a Markdown
# heading underline, and a conflict always has the other two.
CONFLICT_MARKER = re.compile(r"^(<{7}|>{7}) ", re.MULTILINE)


@dataclass(frozen=True)
class Conflict:
    """A merge that stopped on a conflict: the ref and the files git could not merge."""
    ref: str
    files: tuple[str, ...]


def merge_ref(worktree: Path, ref: str, identity: tuple) -> Conflict | None:
    """Merge `origin/<ref>` into the worktree's branch, as a merge commit. Returns the conflict, if
    any, leaving the merge in progress for the caller to abort or hand to the builder."""
    done = subprocess.run(
        ["git", "-c", f"user.name={identity[0]}", "-c", f"user.email={identity[1]}",
         "merge", "--no-ff", "-m", f"merge {ref} before the cloud stage (sdd-cloud run --merge)", f"origin/{ref}"],
        cwd=worktree, capture_output=True, text=True)
    if done.returncode == 0:
        return None
    files = run_git(worktree, "diff", "--name-only", "--diff-filter=U").splitlines()
    if not files:
        raise RuntimeError(f"git merge {ref} failed without a conflict: {done.stderr.strip()}")
    return Conflict(ref, tuple(files))


def add_conflict_to_feedback(decision_file: Path, conflict: Conflict) -> None:
    """Append the conflicting files to the rejection's comment, so the revise round resolves them."""
    decision = json.loads(decision_file.read_text())
    decision["comment"] = (decision.get("comment", "").rstrip() + "\n\n" + conflict_note(conflict)).lstrip()
    decision_file.write_text(json.dumps(decision, indent=2))


def conflict_note(conflict: Conflict) -> str:
    return (f"Merging {conflict.ref} into this branch conflicted. Resolve every conflict marker "
            "(<<<<<<<, =======, >>>>>>>) in these files:\n" + "\n".join(f"- {name}" for name in conflict.files))


def files_with_markers(worktree: Path, files: tuple[str, ...]) -> list[str]:
    """The files that still hold a conflict marker."""
    left = []
    for name in files:
        path = Path(worktree) / name
        if path.is_file() and CONFLICT_MARKER.search(path.read_text(errors="replace")):
            left.append(name)
    return left


def merge_in_progress(worktree: Path) -> bool:
    done = subprocess.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=worktree,
                          capture_output=True, text=True)
    return done.returncode == 0
