"""The switch for two approvals per wave, and its guard (phase 7, P14; spec FR-84; tasks T155).

`coordination.wave_approvals` in sdd-cloud.yaml is off by default. Even when it is on, every part B
action (a wave's gates, merges, pushes, its pull request) is refused unless the base's delegation
record allows wave approvals, has not expired (by the owner's calendar, as the driver reads it) and
names the wave. Each refusal says why and what the owner does about it.
"""
import datetime as dt

import pytest
import yaml
from test_round_trip import CONFIG

from sdd_cloud.config import ConfigError, load_config
from sdd_cloud.delegated import wave_approvals_refusal, wave_refusal

TODAY = dt.date(2026, 12, 19)
ALLOWED = {"delegate_github": "claude-coordinator", "expires": "2027-03-31", "waves_named": ["W2"],
           "wave_approvals": True}
CONFIG_TEXT = """\
base_branch: main
driver: tools/sdd.py
manifest: features.yml
region: australia-southeast1
driver_inputs: [features.yml]
worktree_ignored_keep: []
stage_classes: {heavy: [implement], light: [specify]}
"""


def config_with(tmp_path, coordination: str):
    path = tmp_path / "sdd-cloud.yaml"
    path.write_text(CONFIG_TEXT + coordination)
    return load_config(path)


def test_t155_wave_approvals_are_off_by_default(tmp_path):
    assert config_with(tmp_path, "").coordination["wave_approvals"] is False


def test_t155_wave_approvals_need_delegated_mode_and_a_true_or_false(tmp_path):
    assert config_with(tmp_path, "coordination: {mode: delegated, wave_approvals: true}\n").coordination[
        "wave_approvals"] is True
    with pytest.raises(ConfigError, match="coordination.wave_approvals needs coordination.mode: delegated"):
        config_with(tmp_path, "coordination: {wave_approvals: true}\n")
    with pytest.raises(ConfigError, match="coordination.wave_approvals is true or false"):
        config_with(tmp_path, "coordination: {mode: delegated, wave_approvals: sometimes}\n")


def test_t155_todays_dlg001_does_not_allow_wave_approvals():
    record = {key: value for key, value in ALLOWED.items() if key != "wave_approvals"}
    assert wave_approvals_refusal(record, TODAY) == (
        "DLG-001 does not allow wave approvals: the owner applies "
        "tools/sdd-cloud/docs/proposals/dlg-001-wave-approvals.patch first")


def test_t155_an_allowing_record_passes_until_it_expires_by_the_owners_calendar():
    assert wave_approvals_refusal(ALLOWED, TODAY) is None
    assert wave_approvals_refusal(ALLOWED, dt.date(2027, 3, 31)) is None   # the last day counts, as in the driver
    assert wave_approvals_refusal(ALLOWED, dt.date(2027, 4, 1)) == "DLG-001 expired on 2027-03-31: the owner renews it"
    assert "does not name claude-coordinator" in wave_approvals_refusal({**ALLOWED, "delegate_github": "someone"}, TODAY)


def test_t155_the_switch_the_record_and_the_wave_must_all_allow_it(tmp_path):
    on = config_with(tmp_path, "coordination: {mode: delegated, wave_approvals: true}\n")

    assert wave_refusal(CONFIG, ALLOWED, "W2", TODAY) == (
        "wave approvals are off in sdd-cloud.yaml (coordination.wave_approvals)")
    assert wave_refusal(on, {**ALLOWED, "wave_approvals": False}, "W2", TODAY).startswith(
        "DLG-001 does not allow wave approvals")
    assert wave_refusal(on, ALLOWED, "W3", TODAY) == (
        "W3 is not in DLG-001's waves_named: the owner's start approval names it")
    assert wave_refusal(on, ALLOWED, "W2", TODAY) is None


def test_t155_the_setting_reaches_every_run(tmp_path):
    from sdd_cloud.cli import run_settings
    on = config_with(tmp_path, "coordination: {mode: delegated, wave_approvals: true}\n")
    assert run_settings(on)["wave_approvals"] is True
    assert run_settings(CONFIG)["wave_approvals"] is False


def test_t155_the_record_the_guard_reads_is_yaml():
    assert wave_approvals_refusal(yaml.safe_load(yaml.safe_dump(ALLOWED)), TODAY) is None
