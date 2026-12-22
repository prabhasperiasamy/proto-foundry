"""The design check before a screen-building feature's pr gate (phase 7, package P18; spec FR-98, FR-87;
plan section 20, P18; tasks T167).

Under wave approvals the cloud decides the pr gate (T157). A feature that design/screens.yaml names must
first pass the design check, which is a run of its own on the light step job:
1. When the coordinator is asked to draft a pr gate the cloud decides, and the feature builds screens but
   has no design check of its current commit, it queues a design-check run instead of drafting
   (queue_if_due). That run ends at the same pr gate, and the draft follows it.
2. The run (check_design) reads the pictures the feature's own screenshot script took: the PNG files its
   commits added or changed since it left its wave (pictures.changed_pictures). It reads the sample
   screens from design/screens.yaml. Claude Code, with read tools only and sdd-cloud's own
   prompts/design-check.md, lists the differences, each with a class.
3. The job writes `.sdd/review/<F>/design-check.md` beside the gate's review pack: the commit it checked,
   each difference and whether it blocks, and the line the pr decision reads (waves.design_check_refusal).
   Only the named classes block (BLOCKING_CLASSES): the model describes, the code decides. No pictures at
   all is a blocking difference the job records itself, without asking Claude.
A check that could not run (Claude failed, or its answer had no table) says so in that line. The pr
decision then holds the feature for the owner, as a stop no revise round can fix.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path

from sdd_cloud.actions import design_check_choice
from sdd_cloud.cli import new_run_id
from sdd_cloud.coordinate import READ_ONLY_TOOLS, ask_claude
from sdd_cloud.delegated import feature_cloud_gates, queue_run, repository_config
from sdd_cloud.events import publish
from sdd_cloud.gitops import run_git
from sdd_cloud.layout import feature_branch
from sdd_cloud.pictures import changed_pictures
from sdd_cloud.state_archive import FeatureState
from sdd_cloud.waves import (BLOCKING_DIFFERENCES, COMMIT_CHECKED, COULD_NOT_RUN, checked_commit, design_check_path,
                             screens_built)

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "design-check.md"
MAX_TURNS = "80"   # PROPOSAL: enough to open each sample screen, each picture and the design reference

# The classes that block a pr approval (plan section 20, P18). Any other class is recorded, and the owner
# sees it in the end pack. NO_PICTURES is the job's own: constitution P21 needs pictures of the started system.
BLOCKING_CLASSES = ("missing element", "wrong token", "wrong order or layout", "missing state")
NO_PICTURES = "no pictures"
TABLE_HEADER = ["screen", "picture", "class", "what differs"]


@dataclass(frozen=True)
class Difference:
    """One row of the check: the screen's ID, the picture's path (or `none`), the class, and what differs."""
    screen: str
    picture: str
    kind: str
    what: str

    @property
    def blocking(self) -> bool:
        return self.kind in BLOCKING_CLASSES or self.kind == NO_PICTURES


# 1. Before the pr draft ---------------------------------------------------------------------------------

def queue_if_due(store, repo: Path, inputs: dict, gate: str, driver: Path, execution: str) -> str | None:
    """Queue the design-check run in place of the pr draft, when the cloud decides this pr gate and the
    feature builds screens with no design check of its current commit. Returns a line for the log, or
    None to draft as usual. `repo` is the gate as restore_gate rebuilt it."""
    feature_id, run_id = inputs["feature"], inputs["run_id"]
    if gate != "pr":
        return None
    config = repository_config(repo)
    if config is None or config.coordination.get("mode") != "delegated":
        return None
    if "pr" not in feature_cloud_gates(repo, config, driver, feature_id):
        return None   # the owner decides this pr gate, after their own pictures check (NFR-14)
    screens = sorted(screens_built(repo, feature_id))
    head = run_git(Path(repo), "rev-parse", feature_branch(feature_id))
    if not screens or checked_commit(repo, feature_id) == head:
        return None
    next_run = new_run_id(feature_id)
    config = dataclasses.replace(config, base_branch=inputs["base_branch"])   # the run's own base, the wave's
    queue_run(store, repo, config, inputs, feature_id, run_id, design_check_choice(), next_run,
              f"wip({feature_id}): before run {next_run}, the design check of screens {', '.join(screens)}")
    publish(store, "design-check-queued", feature_id, run_id, execution, {"run": next_run, "screens": screens})
    return f"{feature_id}: the design check comes before the pr draft; queued run {next_run} (screens {', '.join(screens)})"


# 2 and 3. The run ----------------------------------------------------------------------------------------

def check_design(repo: Path, inputs: dict, env: dict, log: Path, execution: str, at: str) -> str:
    """The design-check run's work: compare, then write design-check.md. Returns a line for the log."""
    feature_id = inputs["feature"]
    worktree = FeatureState(repo, feature_id, inputs["settings"]["worktree_ignored_keep"]).worktree
    screens = screens_built(repo, feature_id)
    head = run_git(worktree, "rev-parse", "HEAD")
    pictures = [f"{worktree.relative_to(repo).as_posix()}/{path}" for path in changed_pictures(worktree, inputs["base_branch"])]
    if pictures:
        differences, why = ask_for_differences(repo, inputs, screens, pictures, env, log)
    else:
        what = (f"No pictures of the started system: the feature's commits add or change no PNG file since it "
                f"left {inputs['base_branch']}. Its own screenshot script takes them (constitution P21).")
        differences, why = [Difference(", ".join(sorted(screens)), "none", NO_PICTURES, what)], None
    text = check_text(feature_id, head, screens, pictures, differences, why, f"{inputs['run_id']}, by {execution} at {at}")
    path = Path(repo) / design_check_path(feature_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return f"{feature_id}: design check of {head[:12]}: {text.rstrip().splitlines()[-1].removeprefix('## ')}"


def ask_for_differences(repo: Path, inputs: dict, screens: dict, pictures: list, env: dict, log: Path):
    """Claude Code's review, read into rows. Its whole answer goes to the run's log."""
    answer = ask_claude(repo, fill_prompt(inputs, screens, pictures), env, max_turns=MAX_TURNS)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as out:
        out.write(f"==== design check: Claude Code ({READ_ONLY_TOOLS}) ====\n{answer.stdout}{answer.stderr}\n")
    return read_answer(answer.stdout, answer.returncode)


def fill_prompt(inputs: dict, screens: dict, pictures: list) -> str:
    feature_id = inputs["feature"]
    values = {"FEATURE": feature_id, "WORKTREE": f".sdd/worktrees/{feature_id}", "BASE_BRANCH": inputs["base_branch"],
              "SCREENS": "\n".join(f"- {screen}: `{screens[screen]}`" for screen in sorted(screens)),
              "PICTURES": "\n".join(f"- `{path}`" for path in pictures)}
    text = PROMPT.read_text()
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    return text


def read_answer(answer: str, exit_code: int) -> tuple[list[Difference], str | None]:
    """(the rows of the answer's table, None), or ([], why the check could not run). Only the table counts:
    any words around it are left out."""
    if exit_code != 0:
        return [], f"Claude Code exited {exit_code}"
    lines = answer.splitlines()
    starts = [index for index, line in enumerate(lines) if [cell.lower() for cell in cells(line) or []] == TABLE_HEADER]
    if not starts:
        return [], "its answer has no table of differences"
    rows = []
    for line in lines[starts[0] + 2:]:   # after the header and its separator line
        found = cells(line)
        if found is None:
            break
        if len(found) != len(TABLE_HEADER):
            return [], f"a row of its table has {len(found)} cells, not {len(TABLE_HEADER)}: {line.strip()[:200]}"
        screen, picture, kind, what = found
        rows.append(Difference(screen, picture, kind.lower(), what))
    return rows, None


def cells(line: str) -> list[str] | None:
    """The cells of a markdown table row, or None for a line that is not one."""
    line = line.strip()
    if len(line) < 2 or not (line.startswith("|") and line.endswith("|")):
        return None
    return [cell.strip() for cell in line[1:-1].split("|")]


def check_text(feature_id: str, head: str, screens: dict, pictures: list, differences: list, why: str | None,
               run: str) -> str:
    """design-check.md. Its last line is the one the pr decision reads."""
    blocking = sum(1 for difference in differences if difference.blocking)
    if why:
        last = f"{COULD_NOT_RUN} (the check could not run: {why})"
    else:
        last = f"{BLOCKING_DIFFERENCES}{blocking if blocking else 'none'}"
    rows = [f"| {d.screen} | {d.picture} | {d.kind} | {'yes' if d.blocking else 'no'} | {d.what} |" for d in differences]
    table = ("| Screen | Picture | Class | Blocking | What differs |\n|---|---|---|---|---|\n" + "\n".join(rows)
             if rows else ("None recorded." if why else "None found."))
    return (f"# Design check: {feature_id}\n\n"
            f"{COMMIT_CHECKED}{head}\n"
            f"Run {run}. Claude Code compared the pictures with the sample screens, with read tools only "
            f"(sdd-cloud's prompts/design-check.md). Which classes block is fixed in the job: "
            f"{', '.join(BLOCKING_CLASSES)}, and no pictures at all.\n\n"
            "## Screens\n" + "\n".join(f"- {screen}: `{screens[screen]}`" for screen in sorted(screens)) + "\n\n"
            "## Pictures\n" + ("\n".join(f"- `{path}`" for path in pictures) if pictures else "None.") + "\n\n"
            f"## Differences\n{table}\n\n"
            f"{last}\n")
