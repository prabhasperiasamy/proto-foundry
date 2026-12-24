"""The engine's two cloud-module changes (tools/sdd-cloud/docs/proposals/engine-repository.md, step 4):

1. `browser_channel_env` in sdd-cloud.yaml names the environment variable the product's browser tests read
   to pick a browser channel, in place of the first product's variable name, hard-wired before. The job
   removes that variable so the tests use Playwright's Chromium (spec Q14, FR-57), and the laptop pictures
   check names it in its review. Without the key nothing is removed and the review says so.
2. The product's `.sdd-engine.lock` (written by tools/sdd_engine.py): `run` refuses a main checkout whose
   engine files drifted from the lock, every outcome record names the engine version and commit, and
   `pull` prints them.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import FIXTURES  # noqa: E402
from driver import DRIVER, FEATURE_ID  # noqa: E402
from gitrepo import TEST_IDENTITY, git  # noqa: E402
from sdd_cloud.backends.localfs import FolderObjectStore  # noqa: E402
from sdd_cloud.cli import CliRefusal, pull, run, run_settings  # noqa: E402
from sdd_cloud.config import ConfigError, load_config  # noqa: E402
from sdd_cloud.engine_lock import LOCK, engine_drift, engine_record  # noqa: E402
from sdd_cloud.layout import attempt_folder  # noqa: E402
from sdd_cloud import pictures  # noqa: E402
from test_outcome import load_entrypoint  # noqa: E402
from test_round_trip import CONFIG, EXECUTION, feature_at_approved_spec, run_job  # noqa: E402

ROUND_TRIP_SETTINGS = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text()


def write_settings(tmp_path, extra: str):
    path = tmp_path / "sdd-cloud.yaml"
    path.write_text(ROUND_TRIP_SETTINGS + extra)
    return load_config(path)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def write_lock(repo: Path, files: dict, local_patches=()) -> None:
    lock = {"engine": "/engine", "version": "1.2.0", "commit": "abcdef1234567890", "installed": "2026-12-22",
            "files": {rel: sha((repo / rel).read_text()) for rel in files}, "seeded": {},
            "local_patches": [{"path": rel, "reason": "a fix"} for rel in local_patches]}
    (repo / LOCK).write_text(yaml.safe_dump(lock, sort_keys=False))


# --- 1. the browser channel variable ------------------------------------------------------------------------------

def test_browser_channel_env_is_read_and_checked(tmp_path):
    assert write_settings(tmp_path, "").browser_channel_env is None
    assert write_settings(tmp_path, "browser_channel_env: MY_BROWSER_CHANNEL\n").browser_channel_env == "MY_BROWSER_CHANNEL"
    with pytest.raises(ConfigError, match="browser_channel_env"):
        write_settings(tmp_path, "browser_channel_env: not a variable name\n")
    with pytest.raises(ConfigError, match="browser_channel_env"):
        write_settings(tmp_path, "browser_channel_env: 12\n")


def test_run_settings_carry_the_browser_channel_variable_to_the_job(tmp_path):
    assert run_settings(write_settings(tmp_path, "browser_channel_env: MY_BROWSER_CHANNEL\n"))["browser_channel_env"] == "MY_BROWSER_CHANNEL"
    assert run_settings(write_settings(tmp_path, ""))["browser_channel_env"] is None


def test_the_job_removes_the_configured_browser_channel_variable_only(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_BROWSER_CHANNEL", "chrome")
    monkeypatch.setenv("OLD_PRODUCT_BROWSER_CHANNEL", "chrome")
    entrypoint = load_entrypoint()
    settings = {"manifest": "features.yml", "browser_channel_env": "MY_BROWSER_CHANNEL"}
    env = entrypoint.job_environment(tmp_path, {"git_identity": list(TEST_IDENTITY), "settings": settings}, EXECUTION)
    assert "MY_BROWSER_CHANNEL" not in env
    assert env.get("OLD_PRODUCT_BROWSER_CHANNEL") == "chrome"            # no longer a name the module knows
    settings = {"manifest": "features.yml"}                      # no key: nothing is removed
    env = entrypoint.job_environment(tmp_path, {"git_identity": list(TEST_IDENTITY), "settings": settings}, EXECUTION)
    assert env.get("MY_BROWSER_CHANNEL") == "chrome"


def test_the_pictures_review_names_the_configured_variable_or_says_there_is_none(tmp_path):
    pictures.write_review(tmp_path, FEATURE_ID, "abc1234", ["shots"], {}, {"MY_BROWSER_CHANNEL": "chrome"}, "MY_BROWSER_CHANNEL")
    table = (tmp_path / ".sdd" / "review" / FEATURE_ID / pictures.TABLE).read_text()
    assert "MY_BROWSER_CHANNEL=chrome" in table and "OLD_PRODUCT" not in table
    pictures.write_review(tmp_path, FEATURE_ID, "abc1234", ["shots"], {}, {"MY_BROWSER_CHANNEL": "chrome"}, None)
    table = (tmp_path / ".sdd" / "review" / FEATURE_ID / pictures.TABLE).read_text()
    assert "no browser_channel_env" in table and "MY_BROWSER_CHANNEL" not in table


def test_the_module_no_longer_names_the_first_product():
    module = Path(pictures.__file__).resolve().parents[1]
    sources = list((module / "sdd_cloud").glob("*.py")) + list((module / "job").glob("*.py"))
    assert not [p.name for p in sources if "OLD_PRODUCT_BROWSER_CHANNEL" in p.read_text()]


# --- 2. the engine lock --------------------------------------------------------------------------------------------

def test_engine_record_reads_the_lock_or_none(tmp_path):
    assert engine_record(tmp_path) is None
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "sdd.py").write_text("driver\n")
    write_lock(tmp_path, ["tools/sdd.py"])
    assert engine_record(tmp_path) == {"version": "1.2.0", "commit": "abcdef1234567890"}


def test_engine_drift_lists_changed_and_missing_but_not_local_patches(tmp_path):
    for rel in ("tools/sdd.py", "tools/sdd_governed.py", "workflows/sdd-feature.yml", "prompts/replan.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(f"{rel}\n")
    write_lock(tmp_path, ["tools/sdd.py", "tools/sdd_governed.py", "workflows/sdd-feature.yml", "prompts/replan.md"],
               local_patches=["prompts/replan.md"])
    assert engine_drift(tmp_path) == []
    (tmp_path / "tools" / "sdd.py").write_text("edited\n")
    (tmp_path / "workflows" / "sdd-feature.yml").unlink()
    (tmp_path / "prompts" / "replan.md").write_text("patched on purpose\n")
    assert engine_drift(tmp_path) == ["changed: tools/sdd.py", "missing: workflows/sdd-feature.yml"]
    assert engine_drift(tmp_path / "nowhere") == []                  # no lock: nothing to compare


def test_fr15_run_refuses_a_main_checkout_whose_engine_files_drifted_from_the_lock(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path)
    (home / "ops").mkdir()
    (home / "ops" / "engine.py").write_text("engine file\n")
    write_lock(home, ["ops/engine.py"])
    git(home, "add", "-A")
    git(home, "commit", "-qm", "the engine installed")
    (home / "ops" / "engine.py").write_text("changed by hand\n")
    git(home, "commit", "-qam", "a hand change, committed")          # committed, so FR-15's dirty check passes

    with pytest.raises(CliRefusal, match=r"(?s)changed: ops/engine\.py.*sdd-engine check"):
        run(home, FEATURE_ID, CONFIG, FolderObjectStore(tmp_path / "bucket"), DRIVER)


def test_the_outcome_records_the_engine_version_and_pull_prints_it(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    (home / "ops").mkdir()
    (home / "ops" / "engine.py").write_text("engine file\n")
    write_lock(home, ["ops/engine.py"])
    git(home, "add", "-A")
    git(home, "commit", "-qm", "the engine installed")
    bucket = tmp_path / "bucket"
    store = FolderObjectStore(bucket)
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)

    job = run_job(tmp_path, bucket, run_id)
    assert job.returncode == 0, job.stdout + job.stderr

    outcome = json.loads(store.read(f"{attempt_folder(FEATURE_ID, run_id, 1)}/manifest.json")[0])
    assert outcome["engine"] == {"version": "1.2.0", "commit": "abcdef1234567890"}
    report = pull(home, FEATURE_ID, CONFIG, store, DRIVER)
    assert "engine: 1.2.0 (abcdef123456)" in report


def test_the_outcome_says_when_no_engine_lock_is_present(tmp_path):
    home, _ = feature_at_approved_spec(tmp_path / "cloud")
    bucket = tmp_path / "bucket"
    store = FolderObjectStore(bucket)
    run_id = run(home, FEATURE_ID, CONFIG, store, DRIVER)
    job = run_job(tmp_path, bucket, run_id)
    assert job.returncode == 0, job.stdout + job.stderr
    outcome = json.loads(store.read(f"{attempt_folder(FEATURE_ID, run_id, 1)}/manifest.json")[0])
    assert outcome["engine"] is None
    assert "engine:" not in pull(home, FEATURE_ID, CONFIG, store, DRIVER)


def test_the_repository_settings_name_the_browser_variable():
    # This test is installed into every product with the engine (engine-manifest.yaml, engine_code), so it reads
    # the settings of whichever repository it runs in. At the engine root they are the sample product's and must
    # name its variable; in a product (one with .sdd-engine.lock) they are the product's own, so only the form
    # is checked: the variable its Playwright config reads, named as the module expects (0.2.1).
    root = Path(__file__).resolve().parents[3]
    config = load_config(root / "sdd-cloud.yaml")
    if (root / ".sdd-engine.lock").is_file():
        assert config.browser_channel_env and config.browser_channel_env.endswith("_BROWSER_CHANNEL")
    else:
        assert config.browser_channel_env == "SAMPLE_BROWSER_CHANNEL"
