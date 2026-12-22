"""Every stage `sdd-cloud run` can choose is in exactly one class of this repository's
sdd-cloud.yaml (tasks T065; spec FR-27; ADR-SDDC-06).

The phase 1 probe stopped at `retry:review-spec`, a stage in neither class. So the stages here are
not listed by hand: the workflows come from the driver's own `launch(...)` calls, and the step IDs
from those workflow files. A failed run reports the step it stopped at (any step, at any depth);
a gate step `gate-<name>` gives the approved and rejected stages for that gate. The revise
workflow never appears in the status: it runs beside the feature's run, which stays at its gate.
"""
import re

import pytest
import yaml
from driver import REPO_ROOT

from sdd_cloud.actions import (CONSTITUTION_STAGE, INTAKE_STAGE, REPLAN_STAGE, ActionRefused, choose_action,
                               class_of, stage_after)
from sdd_cloud.config import load_config

CONFIG = load_config(REPO_ROOT / "sdd-cloud.yaml")


def launched_workflows() -> list[str]:
    """The workflow files the driver starts as a feature's (or pseudo-feature's) run."""
    lines = [line for line in (REPO_ROOT / CONFIG.driver).read_text().splitlines() if "launch(" in line]
    return sorted({name for line in lines for name in re.findall(r'"(sdd-[a-z-]+\.yml)"', line)})


def step_ids(steps: list) -> list[str]:
    """Every step ID in a list of workflow steps, including steps nested in `then` and similar."""
    found = []
    for step in steps:
        found.append(step["id"])
        for value in step.values():
            if isinstance(value, list) and value and all(isinstance(item, dict) and "id" in item for item in value):
                found += step_ids(value)
    return found


def all_step_ids() -> set[str]:
    ids = set()
    for name in launched_workflows():
        ids |= set(step_ids(yaml.safe_load((REPO_ROOT / "workflows" / name).read_text())["steps"]))
    return ids


def possible_stages() -> set[str]:
    """Every stage choose_action can return, from the statuses the driver reports."""
    ids = all_step_ids()
    gates = {step[len("gate-"):] for step in ids if step.startswith("gate-")}
    steps = {step for step in ids if not step.startswith("gate-")}
    # The starter queues C-0 (T118) and each replanning run after a land (T123) itself, and
    # `sdd-cloud intake` queues an intake run (T124).
    return ({stage_after("ready", ""), CONSTITUTION_STAGE, REPLAN_STAGE, INTAKE_STAGE}
            | {stage_after("approved", gate) for gate in gates}
            | {stage_after("rejected", gate) for gate in gates}
            | {stage_after("failed", step) for step in steps})


def test_the_driver_launches_the_workflows_this_test_reads():
    assert launched_workflows() == ["sdd-constitution.yml", "sdd-feature-governed.yml", "sdd-feature.yml",
                                    "sdd-replan.yml", "sdd-wave-replan.yml"]


def test_every_possible_stage_is_in_a_class():
    unclassified = sorted(stage for stage in possible_stages()
                          if stage not in CONFIG.heavy_stages and stage not in CONFIG.light_stages)
    assert unclassified == []


def test_no_stage_is_in_both_classes():
    assert sorted(set(CONFIG.heavy_stages) & set(CONFIG.light_stages)) == []


def test_every_classified_stage_can_happen():
    # A name the driver can never hand out is a typo or a stage that no longer exists.
    assert sorted((set(CONFIG.heavy_stages) | set(CONFIG.light_stages)) - possible_stages()) == []


@pytest.mark.parametrize("stage, expected", [
    ("retry:review-spec", "light"),        # the probe's stage: a review, then the spec gate
    ("retry:clarify", "light"),
    ("retry:review-pr", "heavy"),          # the pr review runs the full test suite once
    ("retry:implement-2", "heavy"),
    ("retry:round2-needed", "heavy"),      # may start round 2's build
    # DEC-SDDC-PR80-01 (11 Dec 2026): a retry in round 3's block re-runs the whole block, which builds (T102)
    ("retry:round3-needed", "heavy"),
    ("retry:implement-3", "heavy"),
    ("retry:below-80-accepted", "heavy"),
    ("retry:pr-ready", "heavy"),
    ("revise:convergence", "heavy"),       # after the revision, round 2 builds
    ("revise:constitution", "light"),
])
def test_a_stage_is_heavy_when_its_run_builds_or_tests(stage, expected):
    assert class_of(stage, CONFIG) == expected


def test_a_failed_run_with_no_run_state_is_refused_with_its_reason():
    row = {"id": "F-900", "status": "failed", "detail": "run state missing"}
    with pytest.raises(ActionRefused, match="run state is missing"):
        choose_action(row, CONFIG)
