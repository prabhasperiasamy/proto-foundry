"""Tests for reading sdd-cloud.yaml (spec FR-53, NFR-05; tasks T001)."""
import pytest
from conftest import FIXTURES

from sdd_cloud.config import ConfigError, load_config


def test_fr53_reads_every_key_of_the_settings_file():
    config = load_config(FIXTURES / "sdd-cloud.full.yaml")

    assert config.base_branch == "chore/sample-base"
    assert config.driver == "tools/sdd.py"
    assert config.manifest == "features.yml"
    assert config.region == "australia-southeast1"
    assert config.driver_inputs == ["features.yml", "workflows/", "prompts/", "tools/"]
    assert config.snapshot_exclude == ["test-results/"]
    assert config.worktree_ignored_keep == [".specify/feature.json", ".specify/workflows/runs/", ".sdd-verify/"]
    assert config.heavy_stages == ["implement", "convergence"]
    assert config.light_stages == ["specify", "plan", "tasks"]
    assert config.timeout_seconds == {"heavy": 12 * 3600, "light": 90 * 60}
    assert config.slots == {"total": 4, "heavy": 1}
    assert config.records == [{"match": "directory-review-GEN-*.yaml", "to": "records/"}]
    assert config.nightly == {"command": "npm run test:e2e", "schedule": "0 1 * * *", "timezone": "Australia/Sydney"}
    assert config.coordination == {"mode": "delegated", "features_from": "governance/decisions/agent-delegation.yaml",
                                   "wave_approvals": False, "overdue_minutes": 30}
    assert config.laptop_only == ["test:e2e:shots-*"]


def test_a_retired_key_is_refused_with_what_to_do_instead(tmp_path):
    # image_extra_tools was read and never acted on; a product keeping it would expect a tool the image lacks.
    path = tmp_path / "sdd-cloud.yaml"
    path.write_text((FIXTURES / "sdd-cloud.minimal.yaml").read_text() + "image_extra_tools: [bicep]\n")
    with pytest.raises(ConfigError, match="retired key.*Delete the line"):
        load_config(path)


def test_fr53_applies_the_plan_defaults_to_keys_left_out():
    config = load_config(FIXTURES / "sdd-cloud.minimal.yaml")

    assert config.snapshot_exclude == []
    assert config.timeout_seconds == {"heavy": 24 * 3600, "light": 6 * 3600}
    assert config.slots == {"total": 3, "heavy": 2}
    assert config.records == []
    assert config.nightly is None
    assert config.coordination == {"mode": "draft", "features_from": None, "wave_approvals": False,
                                   "overdue_minutes": 30}   # ENG-01, ENG1-FR-05
    assert config.laptop_only == []


def test_fr53_refuses_a_file_missing_a_required_key():
    with pytest.raises(ConfigError, match="missing the key 'base_branch'"):
        load_config(FIXTURES / "sdd-cloud.missing-key.yaml")


def test_fr53_refuses_an_unknown_key():
    with pytest.raises(ConfigError, match="unknown key 'slot'"):
        load_config(FIXTURES / "sdd-cloud.unknown-key.yaml")


def test_fr53_refuses_a_stage_in_both_classes():
    with pytest.raises(ConfigError, match="'implement' is in both stage_classes.heavy and stage_classes.light"):
        load_config(FIXTURES / "sdd-cloud.both-classes.yaml")


def test_nfr05_refuses_a_file_with_no_region():
    with pytest.raises(ConfigError, match="missing the key 'region'"):
        load_config(FIXTURES / "sdd-cloud.no-region.yaml")


def test_nfr05_refuses_a_region_outside_australia():
    with pytest.raises(ConfigError, match="region 'us-central1' is outside Australia"):
        load_config(FIXTURES / "sdd-cloud.outside-australia.yaml")


def test_fr53_refuses_a_missing_file_with_the_path_in_the_message(tmp_path):
    with pytest.raises(ConfigError, match="no sdd-cloud.yaml at"):
        load_config(tmp_path / "sdd-cloud.yaml")
