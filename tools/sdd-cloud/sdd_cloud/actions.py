"""Choose the driver action a cloud run takes for one feature, and the stage class of its job.

`sdd-cloud run` reads `sdd status --json` and passes the feature's row here (plan section 4,
steps 1 and 2; spec FR-27). One execution runs one driver action and stops at the next gate:
`start` for a ready feature, `advance` for an approved or rejected gate, `retry` for a failed step.
Every other status is refused with the reason, so the person knows what to do on the laptop.
"""
from __future__ import annotations

from dataclasses import dataclass

from sdd_cloud.config import CloudConfig

ACTION_FOR_STATUS = {"ready": "start", "approved": "advance", "rejected": "advance", "failed": "retry"}

# Phase 6, FR-68: the driver's id for the constitution run (CONST_ID in tools/sdd.py), and its stage.
CONSTITUTION_ID = "C-0"
CONSTITUTION_STAGE = "constitution"
# Phase 6, FR-69: a replanning run is R-<feature> (tools/sdd.py), and its stage.
REPLAN_PREFIX = "R-"
REPLAN_STAGE = "replan"
# Phase 6, FR-64: the stage of an intake run, I-<id> (intake.py).
INTAKE_STAGE = "intake"
# Phase 7, FR-88: the run that merges a feature approved at its pr gate into its wave's branch
# (wave_merge.py). It is an action and a stage of its own; the driver has no such stage.
WAVE_MERGE = "wave-merge"
# Phase 7, FR-88 (D26): the run that resolves a conflict between a wave feature and its wave's newest
# base with sdd-cloud's own prompt (wave_catch_up.py). It builds nothing, so it runs on the light class.
RESOLVE_MERGE = "resolve-merge"
# Phase 7, FR-98: the run that compares a screen-building feature's pictures with its sample screens
# before its pr gate is drafted (design_check.py). It builds nothing, so it runs on the light class.
DESIGN_CHECK = "design-check"

# The stage the driver runs after a person approves each gate, in the order of the steps in
# workflows/sdd-feature-governed.yml, sdd-constitution.yml and sdd-replan.yml. After the
# convergence gate comes the second build round, which sdd-cloud.yaml names `convergence`.
NEXT_STAGE_AFTER_GATE = {
    "start": "specify",   # ADR-ENGINE-01: decided before the first run, so the feature shows as ready, never as approved
    "constitution": "finish",
    "spec": "plan",
    "plan": "tasks",
    "tasks": "implement",
    "convergence": "convergence",
    "pr": "finish",
    "replan": "finish",
}

# Why a status cannot run in the cloud. {detail} is the detail column of `sdd status`.
REFUSAL_FOR_STATUS = {
    "awaiting": "it is waiting for a person to decide the {detail} gate",
    "running": "a run is still in progress at {detail}",
    "done": "it is done ({detail}); merge it on the laptop",
    "closed": "it is closed",
    "cloud": "the cloud already holds it ({detail})",
    "blocked": "it is blocked ({detail})",
    "replanning": "it is being replanned ({detail})",
}


class ActionRefused(ValueError):
    """The feature cannot run in the cloud now. The message says why."""


@dataclass(frozen=True)
class Choice:
    """What one cloud execution runs: the driver action, the stage it reaches, and the job class."""
    action: str
    stage: str
    stage_class: str


def ready_features(rows: list[dict]) -> list[str]:
    """Spec FR-56: the features `sdd status` shows as `ready`, in its order. A `blocked` feature is
    not ready: whether its dependencies are merged is the driver's to judge, not the cloud's."""
    return [row["id"] for row in rows if row["status"] == "ready"]


def row_for(rows: list[dict], feature_id: str) -> dict:
    """The row of `sdd status --json` for one feature."""
    for row in rows:
        if row["id"] == feature_id:
            return row
    raise ActionRefused(f"{feature_id} is not in the sdd status. Check the feature ID in features.yml.")


def choose_action(row: dict, config: CloudConfig, local_process: str | None = None) -> Choice:
    """Choose the action and the stage class for the feature in `row`, or raise ActionRefused.

    `local_process` describes an sdd process already working on this feature on the laptop, if the
    caller found one: two drivers on one feature would fork its branch (plan risk K7).
    """
    feature_id, status, detail = row["id"], row["status"], row["detail"]
    if local_process:
        raise ActionRefused(f"{feature_id} cannot run in the cloud: "
                            f"a local sdd process is working on it: {local_process}")
    if status not in ACTION_FOR_STATUS:
        reason = REFUSAL_FOR_STATUS.get(status, "its status is {status} {detail}")
        raise ActionRefused(f"{feature_id} cannot run in the cloud: "
                            + reason.format(status=status, detail=detail))
    if status == "failed" and detail == "run state missing":
        # The driver's own words when it cannot find the run to retry: there is no step to resume.
        raise ActionRefused(f"{feature_id} cannot run in the cloud: its run state is missing. "
                            "Look at it on the laptop with sdd status first.")
    stage = stage_after(status, detail)
    return Choice(action=ACTION_FOR_STATUS[status], stage=stage, stage_class=class_of(stage, config))


def constitution_choice(config: CloudConfig) -> Choice:
    """The constitution run, which the starter queues once G0 is approved (starter.py). The driver
    starts it with `sdd constitution`, and it stops at the owner's constitution gate."""
    return Choice(action="constitution", stage=CONSTITUTION_STAGE,
                  stage_class=class_of(CONSTITUTION_STAGE, config))


def replan_choice(config: CloudConfig) -> Choice:
    """A replanning run that `land` left ready (driver change DR1), which the starter queues
    (starter.py). The driver starts it with `sdd replan F-NNN`, and it stops at the replan gate."""
    return Choice(action="replan", stage=REPLAN_STAGE, stage_class=class_of(REPLAN_STAGE, config))


def intake_choice(config: CloudConfig) -> Choice:
    """An intake run, which `sdd-cloud intake` queues (cli.py). It runs no driver stage: the job
    drafts the baseline from the intent (T125)."""
    return Choice(action="intake", stage=INTAKE_STAGE, stage_class=class_of(INTAKE_STAGE, config))


def wave_merge_choice(config: CloudConfig) -> Choice:
    """The wave merge the coordinator queues after a pr approval under wave approvals (T160). It needs
    the heavy class only to install the packages a merge step's `regenerate` command runs (FR-62)."""
    regenerates = bool((config.merge_step or {}).get("regenerate"))
    return Choice(action=WAVE_MERGE, stage=WAVE_MERGE, stage_class="heavy" if regenerates else "light")


def resolve_merge_choice() -> Choice:
    """The resolve-merge run a conflict with the wave's newest base queues (T161)."""
    return Choice(action=RESOLVE_MERGE, stage=RESOLVE_MERGE, stage_class="light")


def design_check_choice() -> Choice:
    """The design-check run the coordinator queues before a pr draft under wave approvals (T167)."""
    return Choice(action=DESIGN_CHECK, stage=DESIGN_CHECK, stage_class="light")


def driver_arguments(action: str, feature_id: str) -> list[str]:
    """The driver's command line for an action, after `tools/sdd.py`. `sdd constitution` takes no
    id: the driver has one constitution run, C-0 (FR-68). `sdd replan` takes the feature the
    replanning follows, F-NNN for R-F-NNN (FR-69, DR1). Every other action names its feature."""
    if action == "constitution":
        return [action]
    if action == "replan":
        return [action, feature_id.removeprefix(REPLAN_PREFIX)]
    return [action, feature_id]


def stage_after(status: str, detail: str) -> str:
    """The stage the action runs: the stage after an approved gate, the revision of a rejected
    gate, or the retried step of a failed run."""
    if status == "ready":
        return "specify"
    if status == "approved":
        return NEXT_STAGE_AFTER_GATE[detail]
    if status == "rejected":
        return f"revise:{detail}"
    # In a loop's second and later rounds the engine names a step <loop>:<step>:<round>. A resume
    # re-runs the loop from its start, so the retried stage is the loop's.
    loop = detail.split(":", 1)[0]
    return f"retry:{loop}"


def class_of(stage: str, config: CloudConfig) -> str:
    """heavy or light, from stage_classes in sdd-cloud.yaml (ADR-SDDC-06).

    A stage in neither class is refused rather than guessed: the person adds it to the file.
    """
    if stage in config.heavy_stages:
        return "heavy"
    if stage in config.light_stages:
        return "light"
    raise ActionRefused(f"stage {stage} is in neither class of stage_classes in sdd-cloud.yaml. "
                        "Add it to heavy or light, then run again.")
