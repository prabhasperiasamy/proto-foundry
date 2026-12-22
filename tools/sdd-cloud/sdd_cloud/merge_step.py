"""The merge step: bring the base into a feature branch, renumbering what collides (spec FR-61; tasks T082 to T085).

Features built in parallel can take the same number of a numbered series: the same pack version, architecture
section, record-store rule or seed-routing rule (docs/phase5-numbers-inventory.md). The series are settings
(`merge_step.numbers` in sdd-cloud.yaml), so nothing here names this repository's files. On the laptop, in the
feature's worktree, the step:

1. finds each series where the base and the feature both added numbers since their merge base, and the
   feature's do not all come after the base's highest. The feature's added numbers move, in order, after it;
2. rewrites those numbers only in lines the feature added, never in a never-rewrite path (human-owned files,
   packs) or a generated folder, and commits that as one commit;
3. merges the base. With `regenerate` set (FR-62), the generated paths take the base's copy and are regenerated
   from the merged code before the merge commit; then the driver's `seed_record` command writes the review
   records of seeds regenerated only for a new version.

A merge train (FR-63, sdd_cloud/train.py) runs the same step, `merge_into`, in each car's own folder, with the car
before it as the base.

It stops for a person, changing nothing, when the renumbering would change an artifact approved at a `stop_for`
gate (the spec gate: AGENTS.md makes a stale spec approval a stop). Running it again renumbers nothing more,
because the feature's numbers then come after the base's.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from sdd_cloud.gitops import is_ancestor, pathspec_without, run_git
from sdd_cloud.layout import feature_branch, local_lease_copy
from sdd_cloud.merge_refs import merge_in_progress

# What a number looks like in each rule. Neither matches inside a longer number: RS-24 is found, but not the
# 24 of RS-240; 2.19.0 is found at the end of a sentence, but not in 12.19.0 or 2.19.0.1.
NUMBER_SHAPES = {
    "integer": r"(?<!\d)\d+(?!\d)",
    "minor": r"(?<![\d.])\d+\.\d+\.\d+(?!\.?\d)",
}

# A line of `git diff -U0` that starts a hunk: "@@ -12,3 +14,5 @@" means 5 lines from line 14 of the new file.
HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")

# Lines as git counts them: ended by a newline only, each keeping its ending. (str.splitlines also splits on
# form feeds and other separators, which would shift git's line numbers.)
GIT_LINE = re.compile(r"[^\n]*\n|[^\n]+$")

# How much of a line the report shows when it asks a person to check it.
LINE_SHOWN = 120


class MergeStepStopped(RuntimeError):
    """The step stopped for a person. The message says what it did and what to look at; `files` are the
    conflicts it could not resolve, if that is why it stopped."""

    def __init__(self, message: str, files: tuple | list = ()):
        super().__init__(message)
        self.files = tuple(files)


@dataclass(frozen=True)
class Series:
    """One numbered series from `merge_step.numbers`, with its patterns compiled.

    written_as holds only forms that surely name this series ('RS-{n}', 'pack {n}'); the step rewrites them.
    set_as is rewritten too, but only in the series' own set_in files: '## {n}.' is a section of
    architecture.md there, and may be any heading elsewhere.
    maybe_as holds bare forms that may name something else: a bare §22 may be another document's section 22,
    and a bare 2.19.0 a document's version. The step never rewrites those; it lists the lines for a person."""
    name: str
    rule: str
    set_in: tuple
    set_as: re.Pattern
    written_as: re.Pattern
    last_taken_as: re.Pattern | None
    maybe_as: re.Pattern | None
    set_or_written_as: re.Pattern  # set_as and written_as together: what is rewritten in set_in files
    mentions: re.Pattern          # set_as, written_as and last_taken_as together, for comparing conflicting lines

    @classmethod
    def from_settings(cls, settings: dict) -> "Series":
        rule = settings["rule"]
        last_taken = [settings["last_taken_as"]] if "last_taken_as" in settings else []
        maybe = list(settings.get("maybe_as") or [])
        return cls(name=settings["series"], rule=rule, set_in=tuple(settings["set_in"]),
                   set_as=number_pattern([settings["set_as"]], rule),
                   written_as=number_pattern(settings["written_as"], rule),
                   last_taken_as=number_pattern(last_taken, rule) if last_taken else None,
                   maybe_as=number_pattern(maybe, rule) if maybe else None,
                   set_or_written_as=number_pattern([settings["set_as"], *settings["written_as"]], rule),
                   mentions=number_pattern([settings["set_as"], *settings["written_as"], *last_taken], rule))

    def rewritten_in(self, path: str) -> re.Pattern:
        """The forms the step rewrites in the file at `path`."""
        return self.set_or_written_as if path in self.set_in else self.written_as


@dataclass(frozen=True)
class Renumbering:
    """What moves in one series: old number to new, after the base's highest number."""
    series: Series
    moves: dict
    base_highest: str


@dataclass
class Renumbered:
    """What the renumbering commit did, for the report."""
    commit: str | None = None
    files: list = field(default_factory=list)
    reapprove: list = field(default_factory=list)     # "path (G3)": approved artifacts it changed
    look_at: list = field(default_factory=list)       # never-rewrite paths whose added lines name a moved number
    maybe: list = field(default_factory=list)         # "path: the line": a moved number in a maybe_as form


# --- Numbers and the renumbering rule ---------------------------------------------------------------------------


def number_pattern(templates: list, rule: str) -> re.Pattern:
    """One pattern for all of a series' templates ('RS-{n}', '§{n}'). The number of template 0 is group n0, of
    template 1 group n1, and so on. A template that starts with a letter or digit must start a word, so
    'RS-{n}' does not match inside 'CRS-24'."""
    parts = []
    for index, template in enumerate(templates):
        before, after = template.split("{n}")
        word_start = r"(?<![A-Za-z0-9_])" if before[:1].isalnum() else ""
        parts.append(f"{word_start}{re.escape(before)}(?P<n{index}>{NUMBER_SHAPES[rule]}){re.escape(after)}")
    return re.compile("|".join(parts))


def found_number(match: re.Match) -> str:
    """The number a match of number_pattern found, whichever template matched."""
    return next(value for value in match.groupdict().values() if value is not None)


def with_number(match: re.Match, number: str) -> str:
    """The matched text with its number replaced by `number`."""
    group = next(name for name, value in match.groupdict().items() if value is not None)
    start, end = match.start(group) - match.start(), match.end(group) - match.start()
    return match.group(0)[:start] + number + match.group(0)[end:]


def sort_key(number: str) -> tuple:
    """Numbers in order: 24 before 25, 2.9.0 before 2.10.0."""
    return tuple(int(part) for part in number.split("."))


def next_number(number: str, rule: str) -> str:
    """The number after `number`: 24 gives 25; a minor version 2.19.0 gives 2.20.0."""
    if rule == "integer":
        return str(int(number) + 1)
    major, minor, _ = number.split(".")
    return f"{major}.{int(minor) + 1}.0"


def renumber_plan(before: set, on_base: set, on_feature: set, rule: str) -> dict:
    """Old number to new for the numbers the feature added, or {} when nothing collides. A collision: the base
    added numbers since the merge base, and the feature's added numbers do not all come after the base's
    highest. The feature's numbers then move as a block after the base's highest, so they keep their order and
    cannot land on one another (the F-024 case: RS-24 to RS-26 became RS-25 to RS-27)."""
    base_added, feature_added = on_base - before, on_feature - before
    if not base_added or not feature_added:
        return {}
    highest = max(on_base, key=sort_key)
    if min(sort_key(number) for number in feature_added) > sort_key(highest):
        return {}
    moves, number = {}, highest
    for old in sorted(feature_added, key=sort_key):
        number = next_number(number, rule)
        moves[old] = number
    return moves


# --- The step ---------------------------------------------------------------------------------------------------


def merge_step(repo: Path, feature_id: str, config) -> str:
    """Renumber what collides, then merge the base into the feature's branch. Returns the report; raises
    MergeStepStopped when a person must act."""
    settings = config.merge_step
    if settings is None:
        raise MergeStepStopped("sdd-cloud.yaml has no merge_step settings. Add them (spec FR-61).")
    worktree = ready_worktree(Path(repo), feature_id, config)
    return merge_into(Path(repo), worktree, feature_id, feature_branch(feature_id), config.base_branch, config)


def merge_into(repo: Path, worktree: Path, feature_id: str, branch: str, base_branch: str, config,
               train_car: bool = False, resolver=None) -> str:
    """Renumber what collides with `base_branch`, then merge it into `branch`, which is checked out in `worktree`.
    The feature's own merge step passes its worktree and the base; a train car (FR-63) passes its own folder and
    the car before it, and then the driver records seeds in that folder (`seed-record --worktree`) and the report
    leaves the next step to the train. Returns the report; raises MergeStepStopped when a person must act.
    `resolver(worktree, paths)` (a resolve-merge run, T161) is offered the conflicts the rules leave; it
    returns the paths it could not resolve."""
    settings = config.merge_step
    base = f"refs/heads/{base_branch}"
    if is_ancestor(worktree, base, "HEAD"):
        said = f"{feature_id} already has {base_branch}: nothing to merge, nothing renumbered."
        return said if train_car else (said + "\nNext: run the feature's checks if they have not run on this head: "
                                       f"sdd-cloud gate-suite {feature_id}")
    merge_base = run_git(worktree, "merge-base", "HEAD", base)
    series = [Series.from_settings(entry) for entry in settings["numbers"]]
    renumberings = find_renumberings(worktree, merge_base, base, series)
    renumbered = renumber(worktree, feature_id, merge_base, renumberings, settings)
    merged = merge_base_branch(worktree, branch, base_branch, series, settings, resolver)
    if merged.commit and settings.get("seed_record"):
        merged.records, merged.records_refused = record_seeds(repo, config, feature_id, settings["seed_record"],
                                                              worktree if train_car else None)
    report = report_text(feature_id, branch, base_branch, renumberings, renumbered, merged, say_next=not train_car)
    if merged.stopped_on or merged.regeneration_stop or merged.records_refused:
        raise MergeStepStopped(report, files=merged.stopped_on)
    return report


def ready_worktree(repo: Path, feature_id: str, config) -> Path:
    """The feature's worktree, after refusing anything that could lose work or race the cloud."""
    worktree = repo / ".sdd" / "worktrees" / feature_id
    if local_lease_copy(repo, feature_id).exists():
        raise MergeStepStopped(f"the cloud holds {feature_id}. Bring it back first: sdd-cloud pull {feature_id}")
    if not worktree.is_dir():
        raise MergeStepStopped(f"{feature_id} has no worktree at {worktree}: it has not started.")
    if run_git(worktree, "rev-parse", "--abbrev-ref", "HEAD") != feature_branch(feature_id):
        raise MergeStepStopped(f"{worktree} is not on {feature_branch(feature_id)}. Check it out there first.")
    if merge_in_progress(worktree):
        raise MergeStepStopped(f"a merge is in progress in {worktree}. Finish it or abort it first.")
    changed = run_git(worktree, "status", "--porcelain", "--", *pathspec_without(config.snapshot_exclude))
    if changed:
        raise MergeStepStopped(f"{worktree} has uncommitted changes:\n{changed}\nCommit or remove them first.")
    if not branch_exists(worktree, config.base_branch):
        raise MergeStepStopped(f"{config.base_branch} is not a local branch of this repository.")
    return worktree


def branch_exists(cwd: Path, branch: str) -> bool:
    done = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/heads/{branch}"], cwd=cwd,
                          capture_output=True, text=True)
    return done.returncode == 0


# --- 1. What collides -------------------------------------------------------------------------------------------


def find_renumberings(worktree: Path, merge_base: str, base: str, series: list) -> list:
    """The series where the feature's numbers must move (renumber_plan), read from each series' set_in files at
    the merge base, the base and the feature's head."""
    found = []
    for one in series:
        on_base = numbers_at(worktree, base, one)
        moves = renumber_plan(numbers_at(worktree, merge_base, one), on_base, numbers_at(worktree, "HEAD", one),
                              one.rule)
        if moves:
            found.append(Renumbering(one, moves, max(on_base, key=sort_key)))
    return found


def numbers_at(worktree: Path, ref: str, series: Series) -> set:
    """The numbers of `series` set at `ref`: every match of set_as in its set_in files (a missing file has none)."""
    numbers = set()
    for path in series.set_in:
        shown = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=worktree, capture_output=True, text=True)
        if shown.returncode == 0:
            numbers.update(found_number(match) for match in series.set_as.finditer(shown.stdout))
    return numbers


# --- 2. The renumbering commit ----------------------------------------------------------------------------------


def renumber(worktree: Path, feature_id: str, merge_base: str, renumberings: list, settings: dict) -> Renumbered:
    """Rewrite the moved numbers in the lines the feature added, and commit them as one commit. Stops, writing
    nothing, when a file approved at a stop_for gate would change."""
    if not renumberings:
        return Renumbered()
    rewrites, found = plan_rewrites(worktree, merge_base, renumberings, settings)
    approved = approved_artifacts(worktree, settings["approvals"], feature_id)
    refuse_stop_gates(feature_id, rewrites, approved, settings["stop_for"])
    for path, text in rewrites.items():
        (worktree / path).write_bytes(text.encode("utf-8"))
    found.commit = commit_renumbering(worktree, feature_id, renumberings, sorted(rewrites))
    found.files = sorted(rewrites)
    found.reapprove = [f"{path} ({', '.join(approved[path])})" for path in found.files if path in approved]
    return found


def plan_rewrites(worktree: Path, merge_base: str, renumberings: list, settings: dict) -> tuple:
    """The new text of each file to rewrite, and what a person looks at: never-rewrite files that name a moved
    number, and lines with a moved number in a maybe_as form. Nothing is written here."""
    rewrites, found = {}, Renumbered()
    for path, lines in sorted(added_lines(worktree, merge_base).items()):
        text = None if under(path, settings["generated"]) else read_text(worktree / path)
        if text is None:
            continue                                   # part C regenerates generated folders from the merged code
        new_text = renumbered_text(text, lines, renumberings, path)
        doubtful = doubtful_lines(text, lines, renumberings, path)
        if under(path, settings["never_rewrite"]):
            if new_text != text or doubtful:
                found.look_at.append(path)             # a person looks at it; the step never edits it
            continue
        found.maybe += [f"{path}: {line}" for line in doubtful]
        if new_text != text:
            rewrites[path] = new_text
    return rewrites, found


def added_lines(worktree: Path, merge_base: str) -> dict:
    """For each file the feature changed since the merge base: the numbers (from 1) of the lines it added. A
    file the feature created has every line added. Deleted and binary files have none."""
    diff = run_git(worktree, "-c", "core.quotePath=false", "diff", "-U0", "--no-renames", "--no-color",
                   "--no-ext-diff", merge_base, "HEAD")
    added, path = {}, None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[len("+++ b/"):] if line.startswith("+++ b/") else None
            continue
        hunk = HUNK_HEADER.match(line)
        if hunk and path:
            first, count = int(hunk.group(1)), int(hunk.group(2) or 1)
            added.setdefault(path, set()).update(range(first, first + count))
    return added


def read_text(path: Path) -> str | None:
    """The file as text, newlines untouched, or None for a file that is not UTF-8 text."""
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def under(path: str, entries: list) -> bool:
    """True when `path` is one of the entries, or inside one that is a folder (ends with /)."""
    return any(path == entry or (entry.endswith("/") and path.startswith(entry)) for entry in entries)


def renumbered_text(text: str, line_numbers: set, renumberings: list, path: str) -> str:
    """The text of the file at `path` with the moved numbers rewritten in the given lines only (numbered
    from 1)."""
    lines = GIT_LINE.findall(text)
    for number in line_numbers:
        if number <= len(lines):
            lines[number - 1] = renumbered_line(lines[number - 1], renumberings, path)
    return "".join(lines)


def renumbered_line(line: str, renumberings: list, path: str) -> str:
    """One line with each series' moved numbers rewritten, then any line naming the base's last number set to
    it. That order matters: the base's last number must not be moved again as if it were the feature's."""
    for renumbering in renumberings:
        moves = renumbering.moves
        line = renumbering.series.rewritten_in(path).sub(
            lambda match: with_number(match, moves.get(found_number(match), found_number(match))), line)
        if renumbering.series.last_taken_as:
            line = renumbering.series.last_taken_as.sub(
                lambda match: with_number(match, renumbering.base_highest), line)
    return line


def doubtful_lines(text: str, line_numbers: set, renumberings: list, path: str) -> list:
    """The text of each added line that names a moved number in a maybe_as form, once the forms the step rewrites
    are set aside: 'architecture §22 and new §22.7' is doubtful for its §22.7. The text, not a line number, goes
    in the report, because the merge moves the lines."""
    lines = GIT_LINE.findall(text)
    doubtful = []
    for number in sorted(line_numbers):
        line = lines[number - 1].strip() if number <= len(lines) else ""
        for renumbering in renumberings:
            maybe = renumbering.series.maybe_as
            rest = renumbering.series.rewritten_in(path).sub("", line)
            if maybe and any(found_number(match) in renumbering.moves for match in maybe.finditer(rest)):
                doubtful.append(line if len(line) <= LINE_SHOWN else line[:LINE_SHOWN] + " …")
                break
    return doubtful


def approved_artifacts(worktree: Path, approvals: str, feature_id: str) -> dict:
    """Path to the gates that approved it, from the feature's approval records: <approvals>/<NNN>-*/*.yaml,
    where NNN is the number of F-NNN. Records without a gate and artifacts (seed reviews) are not approvals."""
    number = feature_id.split("-", 1)[1]
    gates = {}
    for record in sorted((worktree / approvals).glob(f"{number}-*/*.yaml")):
        data = yaml.safe_load(record.read_text()) or {}
        if not isinstance(data, dict) or "gate" not in data:
            continue
        for artifact in data.get("artifacts") or []:
            gates.setdefault(artifact["path"], []).append(data["gate"])
    return gates


def refuse_stop_gates(feature_id: str, rewrites: dict, approved: dict, stop_for: list) -> None:
    """Stop, before anything is written, when the renumbering would change an artifact approved at a stop_for
    gate: a person decides whether to change the approved artifact or merge by hand."""
    stops = [f"- {path} (approved at {', '.join(approved[path])})" for path in sorted(rewrites)
             if set(approved.get(path, [])) & set(stop_for)]
    if stops:
        raise MergeStepStopped(
            f"{feature_id}: renumbering would change an artifact approved at {', '.join(stop_for)}, so the step "
            "stopped and changed nothing:\n" + "\n".join(stops) + "\n"
            "A person decides: change the approved artifact and approve it again, or merge the base by hand.")


def commit_renumbering(worktree: Path, feature_id: str, renumberings: list, paths: list) -> str | None:
    """Commit the rewritten files as one commit whose message says what moved. None when no line changed."""
    if not paths:
        return None
    message = (f"chore({feature_id}): renumber after the base (sdd-cloud merge-step)\n\n"
               + "\n".join(moves_lines(renumberings)) + "\n")
    run_git(worktree, "add", "--", *paths)
    run_git(worktree, "commit", "-q", "-F", "-", stdin=message)
    return run_git(worktree, "rev-parse", "--short", "HEAD")


def moves_lines(renumberings: list) -> list:
    """'- record-store rules: 24 to 25, after the base's 24', one line per series."""
    lines = []
    for renumbering in renumberings:
        moves = ", ".join(f"{old} to {new}" for old, new in renumbering.moves.items())
        lines.append(f"- {renumbering.series.name}: {moves}, after the base's {renumbering.base_highest}")
    return lines


# --- 3. The merge -----------------------------------------------------------------------------------------------

# How the step resolved a conflict, for the report and the merge commit's message.
NEWER_NUMBER = "the feature's newer number kept"
BASE_LAST = "the base's lines, with the base's last number set again"
APPENDED = "appended: the base's entries, then the feature's"
# How many lines of a command's output a stop message quotes, and how many regenerated files the report names.
OUTPUT_LINES_SHOWN = 15
REGENERATED_SHOWN = 20


@dataclass(frozen=True)
class ConflictRules:
    """What the step needs to resolve a conflict: the series, the files that are numbered lists (their set_in
    files), and the base's last number of each series that has a last_taken_as line."""
    series: list
    numbered_lists: set
    base_last: dict


@dataclass
class Merged:
    """How the merge of the base went: its commit, or why a person must take over."""
    commit: str | None = None
    resolved: list = field(default_factory=list)      # "path: how", conflicts the step resolved (or would have)
    stopped_on: list = field(default_factory=list)    # conflicts the step cannot decide; the merge was taken back
    regenerated: list = field(default_factory=list)   # generated files that differ from the base's after regenerating
    regeneration_stop: str | None = None              # why the regeneration took the merge back
    records: list = field(default_factory=list)       # what the driver's seed-record said
    records_refused: str | None = None                # what it said when it refused a seed


def merge_base_branch(worktree: Path, branch: str, base_branch: str, series: list, settings: dict,
                      resolver=None) -> Merged:
    """Merge the base into `branch` as a merge commit. A conflict is resolved only where the sides
    differ in a series' number and the feature's is newer, or both appended to a numbered list (a series' set_in
    file), and never in a never-rewrite or generated path. With `regenerate` set, the generated paths are rebuilt
    from the merged code instead (FR-62). Anything else takes the whole merge back, for a person."""
    base_ref = f"refs/heads/{base_branch}"
    untracked_before = untracked(worktree)
    # --no-commit: the step commits the merge itself, after any regeneration. diff3 writes the merge base's lines
    # into each conflict too, so the step can see whether a side appended.
    done = subprocess.run(["git", "-c", "merge.conflictStyle=diff3", "merge", "--no-ff", "--no-commit", base_ref],
                          cwd=worktree, capture_output=True, text=True)
    conflicted = run_git(worktree, "diff", "--name-only", "--diff-filter=U").splitlines()
    if done.returncode != 0 and not conflicted:
        raise MergeStepStopped(f"git merge {base_branch} failed without a conflict: {done.stderr.strip()}")
    regenerate = settings.get("regenerate")
    rebuilt = settings["generated"] if regenerate else []
    to_resolve = [path for path in conflicted if not under(path, rebuilt)]
    rules = ConflictRules(series, {path for one in series for path in one.set_in},
                          base_last_numbers(worktree, base_ref, series))
    left_alone = settings["never_rewrite"] + settings["generated"]
    resolved, unresolved = resolve_conflicts(worktree, to_resolve, rules, left_alone)
    offered = [path for path in unresolved if not under(path, left_alone)] if resolver else []
    if offered:   # T161: a resolve-merge run; a path left alone stays a person's
        still = resolver(worktree, offered)
        resolved += [f"{path}: resolved by the resolve-merge run" for path in offered if path not in still]
        unresolved = [path for path in unresolved if path not in offered or path in still]
    merged = Merged(resolved=resolved, stopped_on=unresolved)
    if not unresolved and to_resolve:
        run_git(worktree, "add", "--", *to_resolve)
    if not unresolved and regenerate:
        merged.regenerated, merged.regeneration_stop = regenerate_from_base(worktree, base_ref, regenerate, rebuilt,
                                                                           untracked_before)
    if unresolved or merged.regeneration_stop:
        take_back(worktree, untracked_before)
        return merged
    merged.commit = commit_merge(worktree, branch, base_branch, merged)
    return merged


def regenerate_from_base(worktree: Path, base_ref: str, command: str, generated: list,
                         untracked_before: set) -> tuple:
    """Set the generated paths to the base's copy, then run the regenerate command on the merged code, so the
    generator gives the next free ids after the base's (FR-62). Returns (the generated files that now differ from
    the base's, None), or ([], why the step must stop): the command failed, or it changed a file outside the
    generated paths, which the settings must then list."""
    take_base_copy(worktree, base_ref, generated)
    done = subprocess.run(command, shell=True, cwd=worktree, capture_output=True, text=True)
    if done.returncode != 0:
        said = "\n".join((done.stderr or done.stdout).strip().splitlines()[-OUTPUT_LINES_SHOWN:])
        return [], f"the regenerate command ({command}) failed with exit {done.returncode}:\n{said}"
    run_git(worktree, "add", "-A", "--", *generated)
    outside = [path for status, path in worktree_changes(worktree)
               if status[1] != " " and path not in untracked_before]
    if outside:
        return [], ("the regeneration changed files outside merge_step.generated: " + ", ".join(outside) +
                    ". If the generator owns them, add them to merge_step.generated; otherwise check the generator.")
    return run_git(worktree, "diff", "--cached", "--name-only", base_ref, "--", *generated).splitlines(), None


def take_base_copy(worktree: Path, base_ref: str, generated: list) -> None:
    """Every generated path as the base has it. The feature's generated files, and any conflict in them, are
    dropped: the regeneration rebuilds them from the merged code."""
    run_git(worktree, "rm", "-r", "-f", "-q", "--ignore-unmatch", "--", *generated)
    on_base = [path for path in generated if exists_at(worktree, base_ref, path.rstrip("/"))]
    if on_base:
        run_git(worktree, "checkout", base_ref, "--", *on_base)


def exists_at(worktree: Path, ref: str, path: str) -> bool:
    done = subprocess.run(["git", "cat-file", "-e", f"{ref}:{path}"], cwd=worktree, capture_output=True)
    return done.returncode == 0


def worktree_changes(worktree: Path) -> list:
    """(the two-letter status, the path) for each change git sees, untracked files included. The second letter
    is the change not yet staged; '??' is an untracked file."""
    done = subprocess.run(["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"], cwd=worktree,
                          capture_output=True, text=True, check=True)
    return [(entry[:2], entry[3:]) for entry in done.stdout.split("\0") if entry]


def untracked(worktree: Path) -> set:
    return {path for status, path in worktree_changes(worktree) if status == "??"}


def take_back(worktree: Path, untracked_before: set) -> None:
    """Abort the merge, and remove the untracked files the regeneration wrote (those that were not there
    before the merge), so the worktree is as it was."""
    run_git(worktree, "merge", "--abort")
    strays = sorted(untracked(worktree) - untracked_before)
    if strays:
        run_git(worktree, "clean", "-f", "-q", "--", *strays)


def commit_merge(worktree: Path, branch: str, base_branch: str, merged: Merged) -> str:
    """The merge commit, whose message says what the step resolved and regenerated."""
    message = f"Merge {base_branch} into {branch} (sdd-cloud merge-step)\n"
    if merged.resolved:
        message += "\nConflicts the step resolved:\n" + "".join(f"- {entry}\n" for entry in merged.resolved)
    if merged.regenerated:
        message += f"\nRegenerated from the merged code: {len(merged.regenerated)} generated files differ from the base's.\n"
    run_git(worktree, "commit", "-q", "-F", "-", stdin=message)
    return run_git(worktree, "rev-parse", "--short", "HEAD")


def record_seeds(repo: Path, config, feature_id: str, command: str, train_folder: Path | None = None) -> tuple:
    """The driver's seed-record command (`sdd seed-record F-NNN`, WVR-SEED-01), after the merge commit, because it
    commits. It writes and commits the review record of each seed regenerated only for a new pack version, and
    refuses any other seed, writing nothing. In a train car it works in the car's folder (`--worktree`, the owner's
    patch, FR-63). Returns (what it said, None), or ([], what it said when it refused)."""
    env = {**os.environ, "SDD_HOME": str(repo), "SDD_MANIFEST": str(repo / config.manifest)}
    where = ["--worktree", str(train_folder)] if train_folder else []
    done = subprocess.run([sys.executable, str(repo / config.driver), command, feature_id, *where], cwd=repo,
                          env=env, capture_output=True, text=True)
    said = (done.stdout + done.stderr).strip().splitlines()
    if done.returncode != 0:
        return [], "\n".join(said[-OUTPUT_LINES_SHOWN:]) or f"the driver ended with exit {done.returncode}"
    return said, None


def base_last_numbers(worktree: Path, base_ref: str, series: list) -> dict:
    """Series name to the base's highest number, for each series with a last_taken_as line."""
    found = {}
    for one in series:
        numbers = numbers_at(worktree, base_ref, one) if one.last_taken_as else set()
        if numbers:
            found[one.name] = max(numbers, key=sort_key)
    return found


def resolve_conflicts(worktree: Path, conflicted: list, rules: ConflictRules, left_alone: list) -> tuple:
    """Resolve each conflicted file in place where every conflict in it follows a rule. A path under
    `left_alone` is always a person's. Returns ("path: how" for each resolved file, the paths left for a
    person)."""
    resolved, unresolved = [], []
    for path in conflicted:
        ours_to_resolve = not under(path, left_alone) and both_sides_changed(worktree, path)
        text = read_text(worktree / path) if ours_to_resolve else None
        result = resolved_text(text, rules, path in rules.numbered_lists) if text is not None else None
        if result is None or (path.endswith(".json") and not parses_as_json(result[0])):
            unresolved.append(path)
            continue
        (worktree / path).write_bytes(result[0].encode("utf-8"))
        resolved.append(f"{path}: {'; '.join(sorted(result[1]))}")
    return resolved, unresolved


def both_sides_changed(worktree: Path, path: str) -> bool:
    """True when the conflict is in a file the merge base had and both sides changed (git's stages 1, 2 and 3):
    the only kind with lines to compare. Added-twice, deleted-on-one-side and renamed files are for a person."""
    stages = {line.split()[2] for line in run_git(worktree, "ls-files", "-u", "--", path).splitlines()}
    return stages == {"1", "2", "3"}


def parses_as_json(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except ValueError:
        return False


def resolved_text(text: str, rules: ConflictRules, numbered_list: bool) -> tuple | None:
    """The file with each conflict resolved by a rule, and the rules used; None when a conflict follows none."""
    lines = GIT_LINE.findall(text)
    out, used, index = [], set(), 0
    while index < len(lines):
        if not lines[index].startswith("<<<<<<< "):
            out.append(lines[index])
            index += 1
            continue
        hunk = read_conflict(lines, index)
        resolution = resolve_conflict(*hunk[:3], rules, numbered_list) if hunk else None
        if not resolution:
            return None
        out.extend(resolution[0])
        used.add(resolution[1])
        index = hunk[3]
    return "".join(out), used


def read_conflict(lines: list, start: int) -> tuple | None:
    """One diff3 conflict starting at its <<<<<<< line: (the feature's lines, the merge base's, the base's, the
    index after its >>>>>>> line). None when its markers are not all there."""
    sections, index = [], start + 1
    for is_end in (lambda line: line.startswith("||||||| "), lambda line: line.rstrip("\n") == "=======",
                   lambda line: line.startswith(">>>>>>> ")):
        section = []
        while index < len(lines) and not is_end(lines[index]):
            section.append(lines[index])
            index += 1
        if index == len(lines):
            return None
        sections.append(section)
        index += 1
    return sections[0], sections[1], sections[2], index


def resolve_conflict(ours: list, ancestor: list, theirs: list, rules: ConflictRules,
                     numbered_list: bool) -> tuple | None:
    """(the resolved lines, how), or None when no rule applies."""
    if newer_number_only(ours, ancestor, theirs, rules.series):
        return ours, NEWER_NUMBER
    base_lines = base_lines_with_last_number(ours, ancestor, theirs, rules)
    if base_lines is not None:
        return base_lines, BASE_LAST
    appended = appended_entries(ours, ancestor, theirs) if numbered_list else None
    return (appended, APPENDED) if appended is not None else None


def newer_number_only(ours: list, ancestor: list, theirs: list, series: list) -> bool:
    """True when the three sides differ only in one series' numbers and the feature's highest is above the base's.
    After renumbering, the feature's numbers come after the base's, so the feature's line is the newer
    (pack.json's packVersion, BASE_PACK_VERSION, a schema's const)."""
    sides = ["".join(ours), "".join(ancestor), "".join(theirs)]
    for one in series:
        masked = {one.mentions.sub(lambda match: with_number(match, "#"), side) for side in sides}
        feature_numbers = [sort_key(found_number(match)) for match in one.mentions.finditer(sides[0])]
        base_numbers = [sort_key(found_number(match)) for match in one.mentions.finditer(sides[2])]
        if len(masked) == 1 and feature_numbers and base_numbers and max(feature_numbers) > max(base_numbers):
            return True
    return False


def base_lines_with_last_number(ours: list, ancestor: list, theirs: list, rules: ConflictRules) -> list | None:
    """The feature changed nothing here but a line naming the base's last number (BASE_PACK_VERSION), while the
    base changed more (the comment above it names features). The base's lines win, with that line set to the
    base's last number again, as the renumbering set it. None when the feature changed anything else."""
    for one in rules.series:
        last = rules.base_last.get(one.name)
        if last is None:
            continue
        feature, before = (one.last_taken_as.sub("", "".join(side)) for side in (ours, ancestor))
        if feature == before:
            return [one.last_taken_as.sub(lambda match: with_number(match, last), line) for line in theirs]
    return None


def appended_entries(ours: list, ancestor: list, theirs: list) -> list | None:
    """Both sides appended entries at the same place of a numbered list: the base's entries, then the feature's,
    whose numbers now come after the base's. Before appending, both sides may have made the same change to the
    lines already there: in a JSON list the old last entry gains a comma. That change is kept, and the base's
    last new entry gains the same ending, because the feature's entries now follow it. None when the sides
    changed the existing lines differently."""
    shared = len(ancestor)
    if ours[:shared] != theirs[:shared] or len(ours) == shared or len(theirs) == shared:
        return None
    base_entries, feature_entries = theirs[shared:], ours[shared:]
    ending = added_ending(ancestor[-1], ours[shared - 1]) if shared else ""
    if ending and not base_entries[-1].rstrip("\n").endswith(ending):
        base_entries = base_entries[:-1] + [with_ending(base_entries[-1], ending)]
    return ours[:shared] + base_entries + feature_entries


def added_ending(old: str, new: str) -> str:
    """What `new` adds at the end of `old` ('{...}' to '{...},' adds ','), or '' when it is another change."""
    old, new = old.rstrip("\n"), new.rstrip("\n")
    return new[len(old):] if new.startswith(old) else ""


def with_ending(line: str, ending: str) -> str:
    return line.rstrip("\n") + ending + ("\n" if line.endswith("\n") else "")


# --- The report -------------------------------------------------------------------------------------------------


def report_text(feature_id: str, branch: str, base_branch: str, renumberings: list, renumbered: Renumbered,
                merged: Merged, say_next: bool = True) -> str:
    """What the step did, what must be re-approved, and what a person looks at."""
    lines = merge_lines(feature_id, branch, base_branch, merged) + renumbered_section(renumberings, renumbered)
    if say_next:
        lines.append(next_line(feature_id, base_branch, merged))
    return "\n".join(lines)


def merge_lines(feature_id: str, branch: str, base_branch: str, merged: Merged) -> list:
    """The report's opening: how the merge ended."""
    if merged.stopped_on:
        lines = [f"{feature_id} merge step stopped: merging {base_branch} into {branch} conflicted where the step "
                 "cannot decide, so the merge was taken back. A person resolves:",
                 *[f"- {path}" for path in merged.stopped_on]]
        if merged.resolved:
            lines += ["The step would have resolved:", *[f"- {entry}" for entry in merged.resolved]]
        return lines
    if merged.regeneration_stop:
        return [f"{feature_id} merge step stopped: the merge of {base_branch} was taken back because "
                f"{merged.regeneration_stop}"]
    if merged.records_refused:
        lines = [f"{feature_id} merge step stopped after the merge: merged {base_branch} into {branch} "
                 f"(commit {merged.commit}), but the driver wrote no seed record:", merged.records_refused]
    else:
        lines = [f"{feature_id} merge step: merged {base_branch} into {branch} (commit {merged.commit})."]
    if merged.resolved:
        lines += ["Conflicts the step resolved:", *[f"- {entry}" for entry in merged.resolved]]
    if merged.regenerated:
        shown = merged.regenerated[:REGENERATED_SHOWN]
        more = len(merged.regenerated) - len(shown)
        lines += [f"Regenerated from the merged code: {len(merged.regenerated)} generated files differ from the base's:",
                  *[f"- {path}" for path in shown], *([f"- and {more} more"] if more else [])]
    if merged.records:
        lines += ["Seed records (the driver's seed-record, WVR-SEED-01):", *[f"- {line}" for line in merged.records]]
    return lines


def next_line(feature_id: str, base_branch: str, merged: Merged) -> str:
    if merged.stopped_on:
        return (f"Next: merge {base_branch} by hand in the feature's worktree and resolve these files. "
                "Running the step again renumbers nothing more.")
    if merged.regeneration_stop:
        return f"Next: fix what the regeneration reported, then run the step again: sdd-cloud merge-step {feature_id}"
    if merged.records_refused:
        return ("Next: the product owner reviews the seed and records the review (WVR-SEED-01 does not cover it); "
                f"then run the feature's checks: sdd-cloud gate-suite {feature_id}")
    return f"Next: run the feature's checks on the merged branch: sdd-cloud gate-suite {feature_id}"


def renumbered_section(renumberings: list, renumbered: Renumbered) -> list:
    if not renumberings:
        return ["Renumbered: nothing; no number collided."]
    lines = [f"Renumbered (commit {renumbered.commit or 'none: no line the feature added names them'}):",
             *moves_lines(renumberings), f"Files renumbered: {len(renumbered.files)}"]
    if renumbered.reapprove:
        lines += ["Approved artifacts changed, to re-approve at the code gate:",
                  *[f"- {entry}" for entry in renumbered.reapprove]]
    if renumbered.look_at:
        lines += ["Never rewritten, but lines the feature added there name a renumbered number "
                  "(a person looks at these):", *[f"- {path}" for path in renumbered.look_at]]
    if renumbered.maybe:
        lines += ["Left as they were: lines the feature added that may name a renumbered number in a form that "
                  "may also mean something else, such as a bare section or version (a person checks these):",
                  *[f"- {entry}" for entry in renumbered.maybe]]
    return lines
