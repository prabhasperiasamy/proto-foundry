"""Keeping a wave's running features up to date with the wave (phase 7, package P16; spec FR-88, FR-92;
plan section 20, D26; tasks T161).

Under wave approvals each stage of a wave feature starts by merging the wave's newest base into the
feature branch, so each gate sees the newest wave and the feature merged last meets no surprise:
1. The step job moves its copy of the wave branch to the newest base in the bucket, only forward
   (bring_newest_wave). A feature that has not started then starts from it.
2. If the feature branch lacks it, the job merges it before the stage (catch_up): with the merge step
   when the repository has its settings, which renumbers what collides and writes the seed records
   (FR-61, FR-62), or as a plain merge.
3. A conflict takes the merge back and runs no stage. The job queues a `resolve-merge` run
   (queue_resolve_merge). In that run Claude Code resolves the conflicting files with sdd-cloud's own
   prompt, prompts/resolve-merge.md, with file tools only (claude_resolver). The job keeps its work only
   if no conflict marker is left and no other file changed; then it commits the merge and queues the
   stage the conflict stopped.
4. A resolve-merge run that fails queues another, up to G04's three attempts; the third failure holds
   the feature, with its reason and the next command (FR-92). Only that feature stops.
"""
from __future__ import annotations

import dataclasses
import json
import re
import subprocess
from pathlib import Path

from sdd_cloud.actions import Choice, resolve_merge_choice
from sdd_cloud.agent_context import COORDINATOR
from sdd_cloud.cli import new_run_id
from sdd_cloud.delegated import G04_LIMIT, hold_feature, queue_run, repository_config
from sdd_cloud.gitops import fetch_from_bundle, is_ancestor, run_git
from sdd_cloud.intake import ask_claude_to_draft
from sdd_cloud.layout import feature_branch, resolve_record_key
from sdd_cloud.merge_refs import Conflict, files_with_markers
from sdd_cloud.merge_step import MergeStepStopped, merge_into
from sdd_cloud.state_archive import FeatureState
from sdd_cloud.wave_merge import install_packages, queue_wave_merge, use_run_identity
from sdd_cloud.waves import read_wave

WAVE_BRANCH = re.compile(r"sdd/W\d+")
NEWEST_WAVE_REF = "refs/remotes/wave/newest"   # where the job fetches the newest base before moving its branch
PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "resolve-merge.md"
RESOLVE_TOOLS = "Read,Grep,Glob,Edit"   # no Write or Bash: it edits the conflicting files; the job does git
RESOLVE_MAX_TURNS = "60"   # PROPOSAL: enough to read both sides and the rules for a few files


class CatchUpStopped(RuntimeError):
    """The merge stopped for a reason a resolver cannot fix: a failed regeneration, a refused seed
    record, or git failing without a conflict. The message says what happened."""


def is_wave_run(inputs: dict) -> bool:
    """A run of a wave feature under wave approvals: its base is the wave's branch (T156)."""
    return bool(inputs["settings"].get("wave_approvals")) and WAVE_BRANCH.fullmatch(inputs["base_branch"]) is not None


def catch_up_step(base_branch: str) -> str:
    """The step a stop in the catch-up is reported at, as `failed at <step>` says it."""
    return f"catch-up with {base_branch}"


def stop_reason(base_branch: str, stopped: CatchUpStopped) -> str:
    """How a stopped catch-up is reported: its step, then what stopped it, on one line."""
    said = "; ".join(line.strip() for line in str(stopped).splitlines() if line.strip())
    return f"{catch_up_step(base_branch)} ({said})"


def bring_newest_wave(store, repo: Path, inputs: dict, work: Path) -> str | None:
    """Step 1: move the job's wave branch, checked out in `repo`, to the wave's newest base in the bucket.
    Returns that commit, or None when the job already had it."""
    base = inputs["base_branch"]
    record = read_wave(store, base.removeprefix("sdd/"))
    if record is None or record["commit"] == run_git(repo, "rev-parse", base):
        return None
    bundle = Path(work) / "newest-wave.bundle"
    store.get_file(record["bundle"], bundle)
    fetch_from_bundle(repo, bundle, base, NEWEST_WAVE_REF)
    run_git(repo, "merge", "-q", "--ff-only", NEWEST_WAVE_REF)   # a wave only moves forward
    return record["commit"]


def catch_up(repo: Path, inputs: dict, env: dict, resolver=None) -> Conflict | None:
    """Step 2: merge the job's wave branch into the feature branch, if it lacks it. Returns the conflict,
    with the merge taken back, or None. `resolver(worktree, paths)` is offered the conflicts first, in a
    resolve-merge run. Raises CatchUpStopped."""
    feature_id, base = inputs["feature"], inputs["base_branch"]
    worktree = FeatureState(repo, feature_id, inputs["settings"]["worktree_ignored_keep"]).worktree
    if not worktree.exists() or is_ancestor(worktree, f"refs/heads/{base}", "HEAD"):
        return None
    use_run_identity(repo, inputs)
    config = repository_config(repo)
    if config is not None and config.merge_step:
        install_packages(worktree, env, config)
        try:
            merge_into(repo, worktree, feature_id, feature_branch(feature_id), base,
                       dataclasses.replace(config, base_branch=base), resolver=resolver)
        except MergeStepStopped as stopped:
            if not stopped.files:
                raise CatchUpStopped(f"the merge step stopped:\n{stopped}") from None
            return Conflict(base, stopped.files)
        return None
    return plain_merge(worktree, feature_id, base, inputs["stage"], resolver)


def plain_merge(worktree: Path, feature_id: str, base: str, stage: str, resolver) -> Conflict | None:
    """Step 2 for a repository with no merge-step settings: git's own merge, as a merge commit."""
    done = subprocess.run(["git", "merge", "--no-ff", "--no-commit", f"refs/heads/{base}"],
                          cwd=worktree, capture_output=True, text=True)
    conflicted = run_git(worktree, "diff", "--name-only", "--diff-filter=U").splitlines()
    if done.returncode != 0 and not conflicted:
        raise CatchUpStopped(f"git merge {base} failed without a conflict: {done.stderr.strip()}")
    left = resolver(worktree, conflicted) if conflicted and resolver else conflicted
    if left:
        run_git(worktree, "merge", "--abort")
        return Conflict(base, tuple(conflicted))
    if conflicted:
        run_git(worktree, "add", "--", *conflicted)
    run_git(worktree, "commit", "-q", "-m", f"Merge {base} into {feature_branch(feature_id)} before the {stage} stage (D26)")
    return None


def claude_resolver(inputs: dict, env: dict, log: Path):
    """Step 3's resolver: Claude Code resolves the conflicting files. It returns every file if Claude
    failed or changed a file outside them (nothing it did then counts), else the files still marked."""
    def resolve(worktree: Path, files: list) -> list:
        before = changed_paths(worktree)
        exit_code = ask_claude_to_draft(worktree, resolve_prompt(inputs, files), env, log,
                                        tools=RESOLVE_TOOLS, max_turns=RESOLVE_MAX_TURNS)
        outside = sorted(changed_paths(worktree) - before - set(files))
        if exit_code != 0 or outside:
            why = f"Claude Code exited {exit_code}" if exit_code else f"it also changed {', '.join(outside)}"
            with log.open("a") as out:
                out.write(f"\nsdd-cloud: the resolver's work is not kept: {why}\n")
            resolve.refused = why
            return list(files)
        return files_with_markers(worktree, files)
    resolve.refused = None
    return resolve


def changed_paths(worktree: Path) -> set:
    """Every path that differs from the index, and every new file: what an edit during the merge shows."""
    return set(run_git(worktree, "-c", "core.quotePath=false", "diff", "--name-only").splitlines()) | set(
        run_git(worktree, "-c", "core.quotePath=false", "ls-files", "--others", "--exclude-standard").splitlines())


def resolve_prompt(inputs: dict, files: list) -> str:
    values = {"FEATURE": inputs["feature"], "BRANCH": feature_branch(inputs["feature"]), "WAVE_BRANCH": inputs["base_branch"],
              "FILES": "\n".join(f"- `{path}`" for path in files)}
    text = PROMPT.read_text()
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    return text


def after_stage(store, repo: Path, inputs: dict, outcome, execution: str) -> str | None:
    """After a stage job of a wave feature has written its result: a run the driver finished goes to the
    wave merge (T162); a conflict with the wave queues the first resolve-merge run; a catch-up that stopped
    otherwise holds the feature. Returns a line for the log."""
    base = inputs["base_branch"]
    if outcome.result == "done":
        return queue_wave_merge(store, repo, inputs)
    if outcome.result == "merge-conflict" and outcome.detail == base:
        resume = {"action": inputs["action"], "stage": inputs["stage"], "class": inputs["class"]}
        return queue_resolve_merge(store, repo, inputs, list(outcome.conflicting_files), resume, 1, execution)
    if outcome.result == "failed" and outcome.detail.startswith(catch_up_step(base)):
        return hold_after_catch_up(store, inputs, outcome.detail, execution)
    return None


def queue_resolve_merge(store, repo: Path, inputs: dict, files: list, resume: dict, attempt: int, execution: str) -> str:
    """Steps 3 and 4: queue resolve-merge attempt `attempt` after this run, or hold the feature past G04's limit."""
    feature_id, run_id = inputs["feature"], inputs["run_id"]
    if attempt > G04_LIMIT:
        return hold_after_catch_up(store, inputs, f"{G04_LIMIT} resolve-merge attempts could not merge "
                                   f"{inputs['base_branch']} into {feature_branch(feature_id)} "
                                   f"(conflicting files: {', '.join(files)})", execution)
    config = dataclasses.replace(repository_config(repo), base_branch=inputs["base_branch"])
    next_run = new_run_id(feature_id)
    # The record first, so the run never starts without it.
    store.create(resolve_record_key(feature_id, next_run), json.dumps(
        {"attempt": attempt, "previous_run": run_id, "files": files, "resume": resume}).encode())
    queue_run(store, repo, config, inputs, feature_id, run_id, resolve_merge_choice(), next_run,
              f"wip({feature_id}): before run {next_run}, which resolves the merge of {inputs['base_branch']}")
    return f"{feature_id}: {', '.join(files)} conflict with {inputs['base_branch']}; queued resolve-merge run {next_run} " \
           f"(attempt {attempt} of {G04_LIMIT})"


def read_resolve_record(store, inputs: dict) -> dict:
    return json.loads(store.read(resolve_record_key(inputs["feature"], inputs["run_id"]))[0])


def queue_resumed_stage(store, repo: Path, inputs: dict, record: dict) -> str:
    """Step 3, once resolved: queue the stage the conflict stopped, from the resolved branch."""
    feature_id, run_id = inputs["feature"], inputs["run_id"]
    resume = record["resume"]
    choice = Choice(action=resume["action"], stage=resume["stage"], stage_class=resume["class"])
    config = dataclasses.replace(repository_config(repo), base_branch=inputs["base_branch"])
    next_run = new_run_id(feature_id)
    queue_run(store, repo, config, inputs, feature_id, run_id, choice, next_run,
              f"wip({feature_id}): {inputs['base_branch']} merged by {COORDINATOR} before run {next_run}")
    return f"{feature_id}: merged {inputs['base_branch']}; queued run {next_run} ({choice.stage}) again"


def hold_after_catch_up(store, inputs: dict, reason: str, execution: str) -> str:
    feature_id, base = inputs["feature"], inputs["base_branch"]
    return hold_feature(store, feature_id, inputs["run_id"], "resolve-merge", reason, execution,
                        where=f"its catch-up with {base}",
                        next_command=f"sdd-cloud pull {feature_id}, merge {base} into {feature_branch(feature_id)} "
                                     "yourself, then send it on")
