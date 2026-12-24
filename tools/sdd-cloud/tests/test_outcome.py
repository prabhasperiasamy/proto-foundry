"""Classifying what a stage left, and the run environment the outcome records (spec FR-29, FR-30,
FR-57; plan section 6, steps 5, 10 and 15; tasks T021, T022).

The classification reads three things the stage leaves: the feature's row of `sdd status --json`,
the driver's log for this execution, and any stop note the agent added under `governance/stops/`.
The logs are fixtures (tests/fixtures/outcome/); the limit messages in them are the ones seen in
the phase 1 probe or found in the pinned Claude Code binary.
"""
import importlib.util
import json
import os
import platform

import pytest
from conftest import FIXTURES
from driver import DRIVER, FEATURE_ID
from gitrepo import TEST_IDENTITY
# The round trip's helpers: the same laptop feature and the same job run as T017's test.
from test_round_trip import CONFIG, ENTRYPOINT, feature_at_approved_spec, run_job

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import pull, run
from sdd_cloud.layout import attempt_folder
from sdd_cloud.outcome import RESULT_KINDS, Outcome, classify, run_environment, stop_notes

LOGS = FIXTURES / "outcome"
LIMIT_LOGS = ["log-credit-balance.txt", "log-usage-limit.txt", "log-weekly-limit.txt",
              "log-usage-credit-limit.txt", "log-spend-limit.txt", "log-rate-limit-error.txt"]
STOP_NOTE = "governance/stops/2026-12-08-900-missing-input.md"
EXECUTION = "sdd-step-abc12"


def log(name):
    return (LOGS / name).read_text()


def row(status, detail):
    """A feature's row of `sdd status --json`, as the job reads it after the stage."""
    return {"id": FEATURE_ID, "status": status, "detail": detail}


def test_fr29_the_result_kinds_are_the_spec_list():
    assert RESULT_KINDS == ("awaiting", "failed", "done", "stopped", "usage-limit", "merge-conflict",
                            "secret-found", "infrastructure-error")


@pytest.mark.parametrize("kind", RESULT_KINDS)
def test_fr30_every_result_exits_0_except_an_infrastructure_error(kind):
    assert Outcome(kind).exit_code() == (1 if kind == "infrastructure-error" else 0)


def test_fr29_a_stage_that_reached_its_gate_is_awaiting_that_gate():
    outcome = classify(row("awaiting", "plan"), log("log-gate-reached.txt"), [])

    assert (outcome.result, outcome.detail, outcome.text()) == ("awaiting", "plan", "awaiting plan")


def test_fr29_a_failed_step_is_failed_at_that_step():
    outcome = classify(row("failed", "review-spec"), log("log-plain-failure.txt"), [])

    assert outcome.text() == "failed at review-spec"


def test_fr29_a_finished_run_is_done():
    assert classify(row("done", "ready to merge"), log("log-gate-reached.txt"), []).text() == "done"


@pytest.mark.parametrize("name", LIMIT_LOGS)
def test_fr29_a_failure_with_a_claude_limit_message_is_usage_limit(name):
    outcome = classify(row("failed", "implement"), log(name), [])

    assert outcome.result == "usage-limit"
    assert outcome.detail == "implement"   # where to retry once the limit resets


def test_fr29_a_limit_message_does_not_count_when_the_stage_reached_its_gate():
    # A spec or a pack may talk about limits; the stage still ended at its gate.
    assert classify(row("awaiting", "plan"), log("log-usage-limit.txt"), []).text() == "awaiting plan"


def test_fr29_a_failure_with_a_new_stop_note_is_stopped():
    outcome = classify(row("failed", "specify"), log("log-plain-failure.txt"), [STOP_NOTE])

    assert (outcome.result, outcome.stop_note) == ("stopped", STOP_NOTE)


def test_fr29_a_stop_note_comes_before_a_usage_limit():
    # A stop note asks a person to decide; a usage limit alone could just be run again later.
    assert classify(row("failed", "implement"), log("log-usage-limit.txt"), [STOP_NOTE]).result == "stopped"


def test_fr29_a_stop_note_left_at_a_gate_is_kept_with_the_gate_result():
    outcome = classify(row("awaiting", "plan"), log("log-gate-reached.txt"), [STOP_NOTE])

    assert (outcome.text(), outcome.stop_note) == ("awaiting plan", STOP_NOTE)


def test_fr29_a_driver_that_ended_at_neither_a_gate_nor_a_failed_step_is_an_infrastructure_error():
    # The action did not move the feature (it is still approved at the spec gate): the stage did
    # not run, so Cloud Run's one retry from the same inputs is the right next step (FR-30).
    outcome = classify(row("approved", "spec"), log("log-plain-failure.txt"), [])

    assert outcome.result == "infrastructure-error"
    assert "approved spec" in outcome.detail
    assert outcome.exit_code() == 1


def test_fr29_stop_notes_are_the_markdown_files_in_governance_stops(tmp_path):
    stops = tmp_path / "governance" / "stops"
    stops.mkdir(parents=True)
    (stops / "2026-12-08-900-missing-input.md").write_text("Synthetic stop note.\n")
    (stops / "README.txt").write_text("Not a stop note.\n")

    assert stop_notes(tmp_path) == {STOP_NOTE}
    assert stop_notes(tmp_path / "no-such-folder") == set()


def fake_browser_and_font(tmp_path):
    """A Playwright browsers folder holding a stand-in Chromium, and a stand-in fc-match."""
    browsers = tmp_path / "ms-playwright"
    chrome = browsers / "chromium-1234" / "chrome-linux" / "chrome"
    chrome.parent.mkdir(parents=True)
    chrome.write_text("#!/bin/sh\necho 'Google Chrome for Testing 159.0.8154.6'\n")
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "fc-match").write_text("#!/bin/sh\necho 'Roboto-Regular.ttf: \"Roboto\" \"Regular\"'\n")
    for script in (chrome, tools / "fc-match"):
        script.chmod(0o755)
    return browsers, tools


def test_fr57_the_run_environment_names_the_system_browser_and_font(tmp_path):
    browsers, tools = fake_browser_and_font(tmp_path)
    environ = {"PATH": f"{tools}{os.pathsep}/usr/bin{os.pathsep}/bin",
               "PLAYWRIGHT_BROWSERS_PATH": str(browsers), "SDD_PIN_PLAYWRIGHT": "1.65.1"}

    environment = run_environment(EXECUTION, environ)

    assert environment == {
        "execution": EXECUTION,
        "os": platform.system(),
        "browser": "Playwright Chromium",
        "browser_version": "Google Chrome for Testing 159.0.8154.6",
        "playwright": "1.65.1",
        "sans_serif": 'Roboto-Regular.ttf: "Roboto" "Regular"',
        "summary": (f"cloud job {EXECUTION}; {platform.system()}; browser: Playwright Chromium "
                    "(Google Chrome for Testing 159.0.8154.6; Playwright 1.65.1); "
                    'sans-serif: Roboto-Regular.ttf: "Roboto" "Regular"'),
    }


def test_fr57_a_missing_browser_or_font_tool_is_named_not_guessed(tmp_path):
    environment = run_environment(EXECUTION, {"PATH": str(tmp_path), "PLAYWRIGHT_BROWSERS_PATH": str(tmp_path)})

    assert environment["browser_version"] == "not found"
    assert environment["playwright"] == "not recorded"
    assert environment["sans_serif"] == "not checked"


def load_entrypoint():
    spec = importlib.util.spec_from_file_location("sdd_cloud_entrypoint_under_test", ENTRYPOINT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fr57_the_stage_runs_without_the_browser_channel_and_with_the_run_environment(tmp_path, monkeypatch):
    browsers, tools = fake_browser_and_font(tmp_path)
    monkeypatch.setenv("OLD_PRODUCT_BROWSER_CHANNEL", "chrome")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(browsers))
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    inputs = {"git_identity": list(TEST_IDENTITY),
              "settings": {"manifest": "features.yml", "browser_channel_env": "OLD_PRODUCT_BROWSER_CHANNEL"}}

    env = load_entrypoint().job_environment(tmp_path, inputs, EXECUTION)

    assert "OLD_PRODUCT_BROWSER_CHANNEL" not in env
    assert env["SDD_RUN_ENVIRONMENT"] == run_environment(EXECUTION, os.environ)["summary"]


def test_fr29_fr57_pull_prints_the_result_and_environment_and_leaves_the_pack_as_the_job_wrote_it(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    bucket = tmp_path / "bucket"
    store = FolderObjectStore(bucket)
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)

    # SDD_STUB_DRIVER: the stub Spec Kit writes the plan gate's pack through the driver, as the real
    # workflow does, so the pack carries the run environment (adapter A6).
    job = run_job(tmp_path, bucket, run_id, SDD_STUB_DRIVER=str(DRIVER), OLD_PRODUCT_BROWSER_CHANNEL="chrome")
    assert job.returncode == 0, job.stdout + job.stderr

    outcome = json.loads(store.read(f"{attempt_folder(FEATURE_ID, run_id, 1)}/manifest.json")[0])
    assert (outcome["result"], outcome["detail"], outcome["stop_note"]) == ("awaiting", "plan", None)
    environment = outcome["run_environment"]
    assert (environment["execution"], environment["browser"]) == (EXECUTION, "Playwright Chromium")
    job_pack = (tmp_path / "job-work" / "repo" / ".sdd" / "review" / FEATURE_ID / "plan.md").read_bytes()
    assert f"- run environment: {environment['summary']}" in job_pack.decode()

    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)

    assert "result: awaiting plan" in report
    assert f"run environment: {environment['summary']}" in report
    assert (home / ".sdd" / "review" / FEATURE_ID / "plan.md").read_bytes() == job_pack   # R17
