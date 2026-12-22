"""Tests for choosing the driver action and the stage class of a cloud run (spec FR-27; plan
section 4, steps 1 and 2; tasks T015).

The rows come from `sdd status --json` fixtures. The stage classes are the repository's own
sdd-cloud.yaml, so a gate the file does not cover fails here.
"""
import json

import pytest
from conftest import FIXTURES
from driver import REPO_ROOT, load_driver_module, make_sdd_home

from sdd_cloud.actions import NEXT_STAGE_AFTER_GATE, ActionRefused, choose_action, row_for
from sdd_cloud.config import load_config

CONFIG = load_config(REPO_ROOT / "sdd-cloud.yaml")


def status_rows(name):
    return json.loads((FIXTURES / f"status-{name}.json").read_text())


def status_row(status, detail):
    return {"id": "F-900", "wave": "W1", "risk": "low", "status": status, "detail": detail, "title": "Probe"}


@pytest.mark.parametrize("feature_id, action, stage, stage_class", [
    ("F-901", "start", "specify", "light"),
    ("F-902", "advance", "plan", "light"),
    ("F-903", "advance", "implement", "heavy"),
    ("F-904", "advance", "revise:pr", "heavy"),
    ("F-905", "retry", "retry:verify", "heavy"),
])
def test_fr27_chooses_the_action_and_the_class_from_the_status(feature_id, action, stage, stage_class):
    choice = choose_action(row_for(status_rows("runnable"), feature_id), CONFIG)

    assert (choice.action, choice.stage, choice.stage_class) == (action, stage, stage_class)


@pytest.mark.parametrize("feature_id, reason", [
    ("F-911", "waiting for a person to decide the plan gate"),
    ("F-912", "done"),
    ("F-913", "closed"),
    ("F-914", "the cloud already holds it"),
    ("F-915", "in progress at implement"),
    ("F-916", "blocked"),
    ("F-917", "being replanned"),
])
def test_fr27_refuses_a_feature_that_cannot_run_and_says_why(feature_id, reason):
    with pytest.raises(ActionRefused, match=f"{feature_id} cannot run in the cloud: .*{reason}"):
        choose_action(row_for(status_rows("refused"), feature_id), CONFIG)


def test_fr27_refuses_a_feature_that_a_local_sdd_process_is_working_on():
    row = row_for(status_rows("runnable"), "F-901")

    with pytest.raises(ActionRefused, match="a local sdd process is working on it: 4242 sdd advance F-901"):
        choose_action(row, CONFIG, local_process="4242 sdd advance F-901")


@pytest.mark.parametrize("gate, stage, stage_class", [
    ("constitution", "finish", "light"),
    ("spec", "plan", "light"),
    ("plan", "tasks", "light"),
    ("tasks", "implement", "heavy"),
    ("convergence", "convergence", "heavy"),
    ("pr", "finish", "light"),
    ("replan", "finish", "light"),
])
def test_fr27_an_approved_gate_runs_the_next_stage_in_its_class(gate, stage, stage_class):
    choice = choose_action(status_row("approved", gate), CONFIG)

    assert (choice.action, choice.stage, choice.stage_class) == ("advance", stage, stage_class)


@pytest.mark.parametrize("gate, stage_class", [("spec", "light"), ("plan", "light"), ("tasks", "light"), ("pr", "heavy")])
def test_fr27_a_rejected_gate_runs_its_revision_in_its_class(gate, stage_class):
    choice = choose_action(status_row("rejected", gate), CONFIG)

    assert (choice.action, choice.stage, choice.stage_class) == ("advance", f"revise:{gate}", stage_class)


@pytest.mark.parametrize("step", ["implement", "verify", "fix", "converge"])
def test_fr27_a_failed_build_step_is_retried_in_the_heavy_class(step):
    choice = choose_action(status_row("failed", step), CONFIG)

    assert (choice.action, choice.stage, choice.stage_class) == ("retry", f"retry:{step}", "heavy")


@pytest.mark.parametrize("step", ["build:implement:1", "build:converge-check:2", "build:repair:1"])
def test_fr27_a_step_that_fails_in_a_later_loop_round_retries_its_loop(step):
    # The engine names the steps of a loop's second and later rounds <loop>:<step>:<round>, and
    # a resume re-runs the loop from its start (docs/proposals/build-rounds.md).
    choice = choose_action(status_row("failed", step), CONFIG)

    assert (choice.action, choice.stage, choice.stage_class) == ("retry", "retry:build", "heavy")


@pytest.mark.parametrize("status, detail, stage", [
    # Names no workflow has: every real stage is classified (test_stage_classes.py, T065).
    ("rejected", "no-such-gate", "revise:no-such-gate"),
    ("failed", "no-such-step", "retry:no-such-step"),
])
def test_fr27_a_stage_missing_from_stage_classes_is_refused(status, detail, stage):
    with pytest.raises(ActionRefused, match=f"stage {stage} is in neither class of stage_classes"):
        choose_action(status_row(status, detail), CONFIG)


def test_fr27_every_gate_of_the_driver_has_a_next_stage(tmp_path, monkeypatch):
    sdd = load_driver_module(make_sdd_home(tmp_path), monkeypatch)

    assert set(NEXT_STAGE_AFTER_GATE) == set(sdd.GATES)


def test_fr27_a_feature_missing_from_the_status_is_refused():
    with pytest.raises(ActionRefused, match="F-999 is not in the sdd status"):
        row_for(status_rows("runnable"), "F-999")
