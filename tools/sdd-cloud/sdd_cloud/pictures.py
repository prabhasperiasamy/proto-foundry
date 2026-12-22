"""The laptop picture check at the pr gate (spec NFR-14, FR-58, Q13; tasks T071, T072).

The owner accepted cloud pictures on 8 Dec 2026, with a laptop check at each pr gate. On the
laptop, on the feature's commit, `sdd-cloud pictures check F-NNN`:
  1. sets aside the pictures the feature changed (the cloud's; they stay in git),
  2. runs the owner screenshot scripts, which take them again on the laptop,
  3. compares each pair as phase 1's comparison did (T020 part B),
  4. writes a table, and a side-by-side sheet for each pair that differs, into the feature's
     review folder beside the pr gate's pack,
  5. puts the worktree back as it was, whatever happened.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import json
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from sdd_cloud.gitops import GitError, pathspec_without, run_git
from sdd_cloud.layout import local_lease_copy
from sdd_cloud.png import Picture, read_png, write_png
from sdd_cloud.state_archive import FeatureState

# A colour channel that moves by more than this is a real difference, not anti-aliasing noise
# (the threshold phase 1's comparison used; docs/phase1-partb-comparison.md).
NOISE = 32

# The owner screenshot scripts (spec R18).
OWNER_SCREENSHOT_SCRIPTS = "test:e2e:shots-*"

TABLE = "pictures-check.md"
SHEETS = "pictures-check"

WHITE, MARK = b"\xff\xff\xff", b"\xff\x00\x00"
# Lightens a colour byte three quarters of the way to white, so the red marks stand out.
FADED = bytes(255 - (255 - value) // 4 for value in range(256))


class PicturesRefused(Exception):
    """The check cannot run, or a script failed. The message says what to do."""


@dataclass(frozen=True)
class Comparison:
    """How the laptop's picture differs from the cloud's. `box` is (left, top, right, bottom) of the
    pixels that differ beyond noise, right and bottom not included; None if there are none.
    `marks` is the differences panel: the laptop's picture faded, with those pixels in red."""
    laptop: Picture
    cloud: Picture
    changed_share: float
    beyond_noise_share: float
    box: tuple | None
    marks: list

    @property
    def laptop_size(self) -> str:
        return self.laptop.size

    @property
    def cloud_size(self) -> str:
        return self.cloud.size

    @property
    def differs(self) -> bool:
        return self.beyond_noise_share > 0

    def sheet(self) -> Picture:
        """Laptop | cloud | differences, side by side, each panel as wide as the wider picture."""
        width = max(self.laptop.width, self.cloud.width)
        height = len(self.marks)
        rows = [b"".join(padded(panel, y, width) for panel in (self.laptop.rows, self.cloud.rows, self.marks))
                for y in range(height)]
        return Picture(width * 3, height, rows)


def padded(rows: list, y: int, width: int) -> bytes:
    """Row `y` of a panel, filled out with white to `width` pixels (white if the panel has no such
    row). Width 0 gives the row as it is, or nothing."""
    row = rows[y] if y < len(rows) else b""
    return row + WHITE * max(0, width - len(row) // 3)


def compare(laptop: Picture, cloud: Picture) -> Comparison:
    """Compare pixel by pixel over the larger of the two sizes. A pixel only one picture has counts
    as changed beyond noise."""
    width, height = max(laptop.width, cloud.width), max(laptop.height, cloud.height)
    changed = beyond = 0
    left, top, right, bottom = width, height, 0, 0
    marks = []
    for y in range(height):
        row_changed, row_beyond, mark = compare_row(padded(laptop.rows, y, 0), padded(cloud.rows, y, 0), width)
        changed, beyond = changed + row_changed, beyond + len(row_beyond)
        if row_beyond:   # x values come in order, rows too
            left, top, right, bottom = min(left, row_beyond[0]), min(top, y), max(right, row_beyond[-1] + 1), y + 1
        marks.append(mark)
    area = width * height
    box = (left, top, right, bottom) if beyond else None
    return Comparison(laptop, cloud, changed / area, beyond / area, box, marks)


def compare_row(ours: bytes, theirs: bytes, width: int) -> tuple[int, list, bytes]:
    """One row: how many pixels changed, the x of each pixel beyond noise, and the row of the
    differences panel (the laptop's row faded, those pixels in red)."""
    mark = bytearray(ours.translate(FADED) + WHITE * (width - len(ours) // 3))
    if ours == theirs:
        return 0, [], bytes(mark)
    changed, beyond = 0, []
    for x in range(width):
        here, there = ours[3 * x:3 * x + 3], theirs[3 * x:3 * x + 3]
        if here == there:
            continue
        changed += 1
        if len(here) < 3 or len(there) < 3 or max(abs(a - b) for a, b in zip(here, there)) > NOISE:
            beyond.append(x)
            mark[3 * x:3 * x + 3] = MARK
    return changed, beyond, bytes(mark)


def changed_pictures(worktree: Path, base_branch: str) -> list[str]:
    """The PNG files the feature's commits added or changed since it left the base branch: the
    pictures the cloud took. Also how `pull` tells that a feature changes a screen."""
    since = run_git(worktree, "merge-base", base_branch, "HEAD")
    names = run_git(worktree, "diff", "--name-only", "--diff-filter=AM", since, "HEAD", "--", "*.png")
    return sorted(names.splitlines())


def pictures_reminder(row: dict, worktree: Path, base_branch: str, feature_id: str) -> str | None:
    """The line `pull` prints when a feature that changes pictures reaches its pr gate."""
    if (row.get("status"), row.get("detail")) != ("awaiting", "pr") or not Path(worktree).exists():
        return None
    if not changed_pictures(worktree, base_branch):
        return None
    return (f"pictures: {feature_id} changes screens. Before deciding its pr gate, run on the laptop: "
            f"sdd-cloud pictures check {feature_id}")


def screenshot_scripts(worktree: Path) -> list[str]:
    package = Path(worktree) / "package.json"
    scripts = json.loads(package.read_text()).get("scripts", {}) if package.is_file() else {}
    return sorted(name for name in scripts if fnmatch.fnmatchcase(name, OWNER_SCREENSHOT_SCRIPTS))


def check_pictures(repo: Path, feature_id: str, config, scripts: list | None = None, environ=None) -> str:
    """Steps 1 to 5 of the module docstring. Returns a short report; the table and sheets are in
    `.sdd/review/<feature>/`."""
    repo = Path(repo)
    environ = os.environ if environ is None else environ
    if local_lease_copy(repo, feature_id).exists():
        raise PicturesRefused(f"{feature_id} is held by the cloud. Bring it back first: sdd-cloud pull {feature_id}")
    worktree = FeatureState(repo, feature_id, []).worktree
    if not worktree.exists():
        raise PicturesRefused(f"{feature_id} has not started: there is no worktree to check.")
    if not own_worktree(worktree):
        raise PicturesRefused(f"{worktree} is no longer a git worktree (the feature was merged, or its worktree "
                              "removed), so there is nothing to check. Run the check before the merge.")
    pictures = changed_pictures(worktree, config.base_branch)
    if not pictures:
        return f"{feature_id} changes no picture since it left {config.base_branch}: nothing to check."
    everything = pathspec_without(config.snapshot_exclude)
    if run_git(worktree, "status", "--porcelain", "--", *everything):
        raise PicturesRefused(f"{worktree} has uncommitted changes. Commit or remove them first, so the check "
                              "can put the worktree back exactly.")
    scripts = scripts or screenshot_scripts(worktree)
    if not scripts:
        raise PicturesRefused(f"package.json has no {OWNER_SCREENSHOT_SCRIPTS} script to take the pictures again.")

    commit = run_git(worktree, "rev-parse", "--short", "HEAD")
    results = retake_and_compare(worktree, pictures, scripts, everything, environ)
    write_review(repo, feature_id, commit, scripts, results, environ, config.browser_channel_env)
    differing = sum(1 for result in results.values() if result is None or result.differs)
    return (f"{feature_id}: {differing} of {len(results)} pictures differ between the laptop and the cloud. "
            f"Read .sdd/review/{feature_id}/{TABLE} before deciding the pr gate.")


def own_worktree(folder: Path) -> bool:
    """True if `folder` is the top of its own git worktree. After a merge the folder can be left
    without one (T036 finding 5); git then works on the main checkout around it instead."""
    try:
        top = run_git(folder, "rev-parse", "--show-toplevel")
    except GitError:
        return False
    return Path(top).resolve() == Path(folder).resolve()


def retake_and_compare(worktree: Path, pictures: list, scripts: list, everything: list, environ) -> dict:
    """Steps 1, 2, 3 and 5: each picture's Comparison, or None if the laptop did not take it.
    `everything` is the pathspec of the worktree that is put back afterwards."""
    cloud = {path: (worktree / path).read_bytes() for path in pictures}
    try:
        for path in pictures:   # set aside, so a picture the laptop does not take shows as missing
            (worktree / path).unlink()
        for script in scripts:
            if subprocess.run(["npm", "run", script], cwd=worktree, env=environ).returncode != 0:
                raise PicturesRefused(f"npm run {script} failed (its output is above). The worktree is back as "
                                      "it was; nothing was compared.")
        return {path: compare(read_png((worktree / path).read_bytes()), read_png(cloud[path]))
                if (worktree / path).is_file() else None for path in pictures}
    finally:
        run_git(worktree, "checkout", "--", *everything)   # the cloud's pictures, and any file a script changed
        run_git(worktree, "clean", "-fdq", "--", *everything)   # files a script added; ignored ones stay


def write_review(repo: Path, feature_id: str, commit: str, scripts: list, results: dict, environ,
                 channel_env: str | None = None) -> None:
    """The table, and a sheet for each pair that differs. Sheets from an earlier check are removed.
    `channel_env` is the product's browser channel variable (sdd-cloud.yaml browser_channel_env), named
    in the header so a reader knows which browser the laptop's pictures came from."""
    review = Path(repo) / ".sdd" / "review" / feature_id
    shutil.rmtree(review / SHEETS, ignore_errors=True)
    if channel_env:
        browser = f"{channel_env}={environ.get(channel_env) or 'not set'}"
    else:
        browser = "browser channel: the tests' default (no browser_channel_env in sdd-cloud.yaml)"
    lines = [
        f"# Laptop picture check: {feature_id}",
        "",
        f"Commit `{commit}`, checked on the laptop at "
        f"{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} ({platform.system()}; {browser}).",
        f"Scripts: {', '.join(f'`npm run {script}`' for script in scripts)}.",
        f"A pixel differs beyond noise when a colour channel moves by more than {NOISE}. Each sheet shows "
        "laptop | cloud | differences in red.",
        "",
        "| Picture | Laptop size | Cloud size | Pixels changed | Beyond noise | Box of changes | Sheet |",
        "|---|---|---|---|---|---|---|",
    ]
    for path, result in results.items():
        if result is None:
            lines.append(f"| {path} | not made on the laptop | | | | | |")
            continue
        sheet = ""
        if result.differs:
            target = review / SHEETS / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(write_png(result.sheet()))
            sheet = f"{SHEETS}/{path}"
        lines.append(f"| {path} | {result.laptop_size} | {result.cloud_size} | {result.changed_share:.2%} | "
                     f"{result.beyond_noise_share:.2%} | {result.box or ''} | {sheet} |")
    review.mkdir(parents=True, exist_ok=True)
    (review / TABLE).write_text("\n".join(lines) + "\n")
