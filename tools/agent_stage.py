#!/usr/bin/env python3
"""Pick the model and effort for each stage, then run the real agent.

Spec Kit runs one command line per stage, for example `claude -p "/speckit-plan ..."`. It can set a
model per step but not an effort level, and the driver's own prompt steps (review, apply feedback)
have no stage name at all. So the driver points Spec Kit at this small wrapper instead of at the
agent. The wrapper reads the prompt, works out which stage it is, looks the stage up in
SDD_STAGE_MODELS, adds `--model` and `--effort`, and hands over to the real agent unchanged.

SDD_STAGE_MODELS is set in agent.env, as `stage=model:effort` pairs separated by commas:

    SDD_STAGE_MODELS=default=claude-opus-5-5:high,tasks=claude-opus-5-5:medium,implement=claude-sonnet-5-5:high

A stage that is not listed uses `default`. With no `default`, an unlisted stage is run as it came.
Standard library only.
"""
import json
import os
import re
import shutil
import subprocess
import sys

# Prompt steps written by the driver, recognised by the prompt file they cite.
PROMPT_STAGES = [
    ("review", "independent-review.md"),
    ("revise", "apply-feedback.md"),
    ("checklist-resolve", "checklist-resolve.md"),
    ("fix", "fix-failures.md"),
    ("roadmap", "roadmap.md"),
]


def stage_of(prompt: str) -> str:
    """Name the stage a prompt belongs to: `plan`, `implement`, `review`, `revise:pr` and so on."""
    command = re.match(r"\s*/speckit[.-]([a-z]+)", prompt)
    if command:
        return command.group(1)
    for stage, marker in PROMPT_STAGES:
        if marker in prompt:
            if stage in ("review", "revise"):
                # The gate tells us what is being reviewed or revised, e.g. "for the pr gate".
                gate = re.search(r"(?:for the|Gate under review:)\s*([a-z]+)", prompt)
                return f"{stage}:{gate.group(1)}" if gate else stage
            return stage
    return "other"


def feature_folder() -> str:
    """The active feature's folder (for example `specs/004-sign-in`), or "" when there is none."""
    try:
        with open(os.path.join(".specify", "feature.json")) as handle:
            return json.load(handle).get("feature_directory", "")
    except (OSError, ValueError):
        return ""


def later_pass(stage: str) -> str:
    """Rename a review to `rereview:<gate>` when this gate was reviewed before.

    A first review reads everything; a later one only checks that the named fixes landed, so it can
    run on a cheaper model. The earlier review file in the feature's own folder is the evidence.
    """
    if not stage.startswith("review:"):
        return stage
    gate = stage.split(":", 1)[1]
    folder = feature_folder()
    earlier = os.path.join(folder, "reviews", f"{gate}-review.md")
    return f"rereview:{gate}" if folder and os.path.isfile(earlier) else stage


# Stages that build the task list. One agent run often does part of a long list and stops to report,
# so these stages are run again until the list is done or a run makes no progress.
BUILD_STAGES = ("implement", "revise:pr")
CONTINUE_NOTE = (" This is a continuation run: earlier tasks are already ticked in tasks.md. Start at the first"
                 " unticked task and keep going in order. Do not stop to ask whether to continue or to offer to"
                 " split the work; stop only when every task is ticked or a task is truly blocked.")


def task_progress():
    """(ticked, total) task boxes in the active feature's tasks.md, or None when there is no task list."""
    try:
        with open(os.path.join(feature_folder(), "tasks.md")) as handle:
            boxes = re.findall(r"(?m)^\s*[-*]\s*\[([ xX])\]\s*T\d+", handle.read())
    except OSError:
        return None
    return (sum(1 for box in boxes if box != " "), len(boxes)) if boxes else None


def build_until_done(real: str, args: list, prompt: str) -> int:
    """Run the agent again and again while each run ticks more tasks. Returns the last run's exit code.

    It stops when every task is ticked, when a run ticks nothing (a real blocker, which a person must
    see), when a run fails, or after SDD_BUILD_MAX_RUNS runs (default 12).
    """
    limit = int(os.environ.get("SDD_BUILD_MAX_RUNS", "12") or "12")
    run = 1
    while True:
        before = task_progress()
        code = subprocess.call([real, *args])
        after = task_progress()
        if code != 0 or not before or not after:
            return code
        ticked, total = after
        if ticked >= total or ticked <= before[0] or run >= limit:
            return code
        run += 1
        print(f"[agent_stage] {ticked} of {total} tasks done; starting build run {run}", file=sys.stderr, flush=True)
        if "-p" in args:      # tell the next run where to pick up, once
            position = args.index("-p") + 1
            args = args[:position] + [prompt + CONTINUE_NOTE] + args[position + 1:]


def table() -> dict:
    """Read SDD_STAGE_MODELS into {stage: (model, effort)}."""
    pairs = {}
    for item in os.environ.get("SDD_STAGE_MODELS", "").split(","):
        if "=" not in item:
            continue
        stage, _, value = item.strip().partition("=")
        model, _, effort = value.partition(":")
        pairs[stage.strip()] = (model.strip(), effort.strip())
    return pairs


def choose(stage: str, pairs: dict):
    """The (model, effort) for a stage: an exact entry, then its family (`revise:pr` -> `revise`), then the default.

    A later-pass review with no entry of its own is treated as an ordinary review.
    """
    keys = [stage, stage.split(":")[0]]
    if stage.startswith("rereview"):
        keys += [stage.replace("rereview", "review", 1), "review"]
    for key in (*keys, "default"):
        if key in pairs:
            return pairs[key]
    return None


def without(args: list, flags: tuple) -> list:
    """Drop the named flags and their values, so a setting from elsewhere cannot contradict the table."""
    kept, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in flags:
            skip = True
        elif not arg.startswith(tuple(flag + "=" for flag in flags)):
            kept.append(arg)
    return kept


def main() -> int:
    args = sys.argv[1:]
    prompt = args[args.index("-p") + 1] if "-p" in args and args.index("-p") + 1 < len(args) else ""
    stage = later_pass(stage_of(prompt))
    # The driver sets SDD_SKIP_STAGES for a lower-risk feature (see child_env in sdd.py). A skipped
    # stage ends at once and successfully, so the workflow moves on without an agent run.
    skipped = [name.strip() for name in os.environ.get("SDD_SKIP_STAGES", "").split(",") if name.strip()]
    if stage in skipped:
        print(f"[agent_stage] stage={stage} skipped (not run for this feature's risk level)", file=sys.stderr, flush=True)
        return 0
    choice = choose(stage, table())
    if choice:
        model, effort = choice
        args = without(args, ("--model", "--effort"))
        args += ["--model", model] + (["--effort", effort] if effort else [])
        print(f"[agent_stage] stage={stage} model={model} effort={effort or '(agent default)'}", file=sys.stderr, flush=True)

    real = os.environ.get("SDD_AGENT_EXECUTABLE") or shutil.which("claude")
    if not real:
        print("[agent_stage] the agent executable was not found (set SDD_AGENT_EXECUTABLE)", file=sys.stderr)
        return 127
    if stage in BUILD_STAGES and task_progress():
        return build_until_done(real, args, prompt)
    os.execv(real, [real, *args])


if __name__ == "__main__":
    sys.exit(main())
