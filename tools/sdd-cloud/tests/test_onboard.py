"""`sdd-cloud onboard` (sdd_cloud/onboard.py; docs/onboarding.md): the owner's commands for this product, from its
settings, printed without opening a bucket. Two cases: a foundry exists (both variables set) or nothing does."""
from pathlib import Path

from driver import REPO_ROOT
from sdd_cloud.config import load_config
from sdd_cloud.onboard import onboard_text

CONFIG = load_config(REPO_ROOT / "sdd-cloud.yaml")      # the sample product's settings


def with_lines(tmp_path, extra: str):
    path = tmp_path / "sdd-cloud.yaml"
    path.write_text((REPO_ROOT / "sdd-cloud.yaml").read_text() + extra)
    return load_config(path)


def test_the_text_carries_the_products_settings_not_the_environments_values():
    text = onboard_text(REPO_ROOT, CONFIG, {"SDD_CLOUD_PROJECT": "owners-project", "SDD_CLOUD_BUCKET": "owners-bucket"})
    assert f"region            {CONFIG.region}" in text or CONFIG.region in text
    assert "base branch" in text and CONFIG.base_branch in text
    assert f"gate_suite_shards must be {CONFIG.gate_suite['shards']}" not in text   # the foundry exists: no Terraform steps
    assert "owners-project" not in text and "owners-bucket" not in text          # names stay the owner's (spec Q3)
    assert "$SDD_CLOUD_PROJECT" not in text                                        # nothing to export when it is set


def test_with_a_foundry_the_product_only_joins_it():
    text = onboard_text(REPO_ROOT, CONFIG, {"SDD_CLOUD_PROJECT": "p", "SDD_CLOUD_BUCKET": "b"})
    assert "the product joins that foundry" in text
    assert "Make the foundry" not in text
    assert "runbook section 10.1" in text and "sdd-cloud sync-base" in text and "sdd-cloud run F-001" in text


def test_without_a_foundry_the_steps_make_one_first_with_the_settings_numbers(tmp_path):
    config = with_lines(tmp_path, "bucket_prefix: fieldnotes\n")
    text = onboard_text(REPO_ROOT, config, {})
    assert "Make the foundry" in text
    assert f"gate_suite_shards must be {config.gate_suite['shards']}" in text
    assert f"heavy_cpu and light_cpu must be {config.vcpu['heavy']} and {config.vcpu['light']}" in text
    assert f"--location={config.region}" in text
    assert "terraform -chdir=" in text and "apply -var-file=owner.tfvars -var=create_jobs=false" in text
    assert "registers repos/fieldnotes/ in the bucket on first use" in text
    assert "  9. GitHub App" in text        # the join steps continue the numbering


def test_a_product_without_a_prefix_is_told_so():
    text = onboard_text(REPO_ROOT, CONFIG, {"SDD_CLOUD_PROJECT": "p", "SDD_CLOUD_BUCKET": "b"})
    assert "uses the bucket's own keys" in text


def test_the_github_app_is_named_when_set_and_asked_for_when_not(tmp_path):
    text = onboard_text(REPO_ROOT, CONFIG, {})
    assert "not set: the cloud cannot push" in text
    config = with_lines(tmp_path, "github: {app_id: 12, installation_id: 34, repository: owner/fieldnotes}\n")
    assert "app 12, installation 34, owner/fieldnotes" in onboard_text(REPO_ROOT, config, {})


def test_nothing_is_run_and_the_path_is_the_repositorys(tmp_path):
    text = onboard_text(tmp_path, CONFIG, {})
    assert str(Path(tmp_path).resolve()) in text
    assert "Undo, in words" in text
