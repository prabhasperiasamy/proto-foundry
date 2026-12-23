"""Tests for tools/sdd_engine.py: install, check, diff and upgrade with a lock file.

The engine is a small git repository built in tmp_path with its own engine-manifest.yaml; the product is
a plain folder. Every rule the proposal states (tools/sdd-cloud/docs/proposals/engine-repository.md,
section 4) has one test here, named for it.

Run from the repository root:
  uv run --quiet --python 3.11 --with pytest --with pyyaml pytest tests/test_sdd_engine.py -q
"""
import importlib.util
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "tools" / "sdd_engine.py"

spec = importlib.util.spec_from_file_location("sdd_engine", MODULE_PATH)
sdd_engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sdd_engine)

MANIFEST = """\
version: 1.0.0
engine_code:
  verbatim:
    - tools/sdd.py
    - workflows/**
  seeded:
    - agent.env
  product:
    - .sdd/**
library_files:
  verbatim:
    - .claude/hooks/guard_bash.py
  adapted_decision_pending:
    - .claude/settings.json
  library_installed:
    - path: governance/standards/frontend-standard.md
      library: K-standards-and-semantics/frontend-standard.md
  product:
    - AGENTS.md
"""

ENGINE_FILES = {
    "VERSION": "1.0.0\n",
    "engine-manifest.yaml": MANIFEST,
    "tools/sdd.py": "print('driver 1.0.0')\n",
    "workflows/sdd-feature.yml": "steps: [specify]\n",
    "workflows/sdd-replan.yml": "steps: [replan]\n",
    "agent.env": "SPECKIT_FLAG=1\n",
    ".claude/hooks/guard_bash.py": "BLOCKED = ['rm -rf']\n",
    ".claude/settings.json": '{"permissions": {}}\n',
}


def git(folder, *args):
    return subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()


def write(folder: Path, files: dict):
    for rel, text in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def make_engine(root: Path, files=ENGINE_FILES, name="engine") -> Path:
    engine = root / name
    write(engine, files)
    git(engine, "init", "-q", "-b", "main")
    git(engine, "config", "user.email", "t@example.com")
    git(engine, "config", "user.name", "tester")
    git(engine, "add", "-A")
    git(engine, "commit", "-qm", "engine")
    return engine


def make_product(root: Path, files=None) -> Path:
    product = root / "product"
    product.mkdir()
    write(product, files or {})
    return product


def lock_of(product: Path) -> dict:
    return yaml.safe_load((product / sdd_engine.LOCK).read_text())


def sha(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode()).hexdigest()


# --- install -----------------------------------------------------------------------------------------------------

def test_install_copies_verbatim_seeds_missing_skips_adapted_and_writes_the_lock(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    report = sdd_engine.install(engine, product)
    for rel in ("tools/sdd.py", "workflows/sdd-feature.yml", "workflows/sdd-replan.yml", ".claude/hooks/guard_bash.py"):
        assert (product / rel).read_text() == ENGINE_FILES[rel]
    assert (product / "agent.env").read_text() == ENGINE_FILES["agent.env"]
    assert not (product / ".claude/settings.json").exists()           # adapted: a decision is pending, so skipped
    assert not (product / "governance/standards/frontend-standard.md").exists()   # the library's installer's job
    assert sorted(report.copied) == sorted(["tools/sdd.py", "workflows/sdd-feature.yml", "workflows/sdd-replan.yml",
                                            ".claude/hooks/guard_bash.py"])
    assert report.seeded == ["agent.env"]
    assert report.skipped_adapted == [".claude/settings.json"]
    lock = lock_of(product)
    assert lock["version"] == "1.0.0"
    assert lock["commit"] == git(engine, "rev-parse", "HEAD")
    assert lock["engine"] == str(engine)
    assert lock["files"]["tools/sdd.py"] == sha(ENGINE_FILES["tools/sdd.py"])
    assert set(lock["files"]) == set(report.copied)
    assert lock["seeded"] == {"agent.env": sha(ENGINE_FILES["agent.env"])}
    assert lock["local_patches"] == []


def test_install_leaves_an_identical_file_and_a_present_seeded_file_alone(tmp_path):
    engine = make_engine(tmp_path)
    product = make_product(tmp_path, {"tools/sdd.py": ENGINE_FILES["tools/sdd.py"], "agent.env": "SPECKIT_FLAG=0\n"})
    report = sdd_engine.install(engine, product)
    assert "tools/sdd.py" in report.identical and "tools/sdd.py" not in report.copied
    assert (product / "agent.env").read_text() == "SPECKIT_FLAG=0\n"   # the product's own, kept
    assert report.seeded == [] and report.seeded_kept == ["agent.env"]
    assert lock_of(product)["seeded"] == {}                            # nothing seeded by the engine, so nothing recorded


def test_install_refuses_a_differing_existing_file_and_writes_nothing(tmp_path):
    engine = make_engine(tmp_path)
    product = make_product(tmp_path, {"workflows/sdd-feature.yml": "steps: [edited by hand]\n"})
    with pytest.raises(sdd_engine.EngineRefusal, match=r"workflows/sdd-feature\.yml"):
        sdd_engine.install(engine, product)
    assert not (product / "tools/sdd.py").exists()
    assert not (product / sdd_engine.LOCK).exists()
    assert (product / "workflows/sdd-feature.yml").read_text() == "steps: [edited by hand]\n"


def test_install_refuses_when_a_lock_exists(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    sdd_engine.install(engine, product)
    with pytest.raises(sdd_engine.EngineRefusal, match="upgrade"):
        sdd_engine.install(engine, product)


def test_install_copies_only_tracked_engine_files(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    (engine / "workflows" / "scratch.yml").write_text("untracked\n")   # in the working copy, not in git
    sdd_engine.install(engine, product)
    assert not (product / "workflows/scratch.yml").exists()


def test_install_refuses_a_manifest_path_the_engine_lacks(tmp_path):
    files = dict(ENGINE_FILES)
    del files[".claude/hooks/guard_bash.py"]
    engine, product = make_engine(tmp_path, files), make_product(tmp_path)
    with pytest.raises(sdd_engine.ManifestError, match=r"\.claude/hooks/guard_bash\.py"):
        sdd_engine.install(engine, product)
    assert not (product / sdd_engine.LOCK).exists()


# --- check -------------------------------------------------------------------------------------------------------

def test_check_passes_after_install_and_reports_changed_and_missing(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    sdd_engine.install(engine, product)
    assert sdd_engine.check(product).ok
    (product / "tools/sdd.py").write_text("print('edited in the product')\n")
    (product / "workflows/sdd-replan.yml").unlink()
    report = sdd_engine.check(product)
    assert not report.ok
    assert report.changed == ["tools/sdd.py"] and report.missing == ["workflows/sdd-replan.yml"]
    assert len(report.unchanged) == 2


def test_check_with_the_engine_reports_a_newer_seeded_template_without_changing_it(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    sdd_engine.install(engine, product)
    (engine / "agent.env").write_text("SPECKIT_FLAG=2\n")
    git(engine, "commit", "-qam", "newer template")
    report = sdd_engine.check(product, engine)
    assert report.ok                                        # a newer template never fails the check
    assert report.newer_seeded == ["agent.env"]
    assert (product / "agent.env").read_text() == "SPECKIT_FLAG=1\n"


def test_check_refuses_a_product_with_no_lock(tmp_path):
    with pytest.raises(sdd_engine.EngineRefusal, match="install"):
        sdd_engine.check(make_product(tmp_path))


# --- diff --------------------------------------------------------------------------------------------------------

def test_diff_lists_add_replace_unchanged_and_gone(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    sdd_engine.install(engine, product)
    files = dict(ENGINE_FILES)
    files["tools/sdd.py"] = "print('driver 1.1.0')\n"
    files["workflows/sdd-wave.yml"] = "steps: [wave]\n"
    del files["workflows/sdd-replan.yml"]
    files["VERSION"] = "1.1.0\n"
    newer = make_engine(tmp_path, files, name="engine-1.1.0")
    report = sdd_engine.diff(newer, product)
    assert report.add == ["workflows/sdd-wave.yml"]
    assert report.replace == ["tools/sdd.py"]
    assert sorted(report.unchanged) == sorted(["workflows/sdd-feature.yml", ".claude/hooks/guard_bash.py"])
    assert report.gone == ["workflows/sdd-replan.yml"]
    assert report.from_version == "1.0.0" and report.to_version == "1.1.0"
    assert (product / "tools/sdd.py").read_text() == ENGINE_FILES["tools/sdd.py"]   # diff changes nothing


# --- upgrade -----------------------------------------------------------------------------------------------------

def newer_engine(tmp_path):
    files = dict(ENGINE_FILES)
    files["tools/sdd.py"] = "print('driver 1.1.0')\n"
    files["workflows/sdd-wave.yml"] = "steps: [wave]\n"
    del files["workflows/sdd-replan.yml"]
    files["VERSION"] = "1.1.0\n"
    return make_engine(tmp_path, files, name="engine-1.1.0")


def test_upgrade_replaces_unchanged_files_adds_new_ones_and_moves_the_lock(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    sdd_engine.install(engine, product)
    newer = newer_engine(tmp_path)
    report = sdd_engine.upgrade(newer, product)
    assert (product / "tools/sdd.py").read_text() == "print('driver 1.1.0')\n"
    assert (product / "workflows/sdd-wave.yml").read_text() == "steps: [wave]\n"
    assert (product / "workflows/sdd-replan.yml").exists()             # gone from the engine: listed, never deleted
    assert report.replaced == ["tools/sdd.py"] and report.added == ["workflows/sdd-wave.yml"]
    assert report.gone == ["workflows/sdd-replan.yml"]
    lock = lock_of(product)
    assert lock["version"] == "1.1.0" and lock["commit"] == git(newer, "rev-parse", "HEAD")
    assert "workflows/sdd-replan.yml" not in lock["files"] and "workflows/sdd-wave.yml" in lock["files"]
    assert lock["seeded"] == {"agent.env": sha(ENGINE_FILES["agent.env"])}   # seeded files keep their record
    assert sdd_engine.check(product).ok


def test_upgrade_stops_on_a_locally_changed_file_and_changes_nothing(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    sdd_engine.install(engine, product)
    (product / "workflows/sdd-feature.yml").write_text("steps: [specify, extra]\n")
    newer = newer_engine(tmp_path)
    with pytest.raises(sdd_engine.EngineRefusal, match=r"workflows/sdd-feature\.yml"):
        sdd_engine.upgrade(newer, product)
    assert (product / "tools/sdd.py").read_text() == ENGINE_FILES["tools/sdd.py"]
    assert not (product / "workflows/sdd-wave.yml").exists()
    assert lock_of(product)["version"] == "1.0.0"


def test_upgrade_skips_a_local_patch_and_says_so(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    sdd_engine.install(engine, product)
    (product / "tools/sdd.py").write_text("print('driver 1.0.0 with a local fix')\n")
    lock = lock_of(product)
    lock["local_patches"] = [{"path": "tools/sdd.py", "reason": "hotfix awaiting the next engine release"}]
    (product / sdd_engine.LOCK).write_text(yaml.safe_dump(lock, sort_keys=False))
    newer = newer_engine(tmp_path)
    report = sdd_engine.upgrade(newer, product)
    assert (product / "tools/sdd.py").read_text() == "print('driver 1.0.0 with a local fix')\n"
    assert report.skipped_patched == ["tools/sdd.py"]
    assert (product / "workflows/sdd-wave.yml").exists()
    lock = lock_of(product)
    assert lock["local_patches"] == [{"path": "tools/sdd.py", "reason": "hotfix awaiting the next engine release"}]
    assert lock["files"]["tools/sdd.py"] == sha("print('driver 1.1.0')\n")   # the engine's hash, so check knows the patch


def test_check_treats_a_local_patch_as_patched_not_changed(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    sdd_engine.install(engine, product)
    (product / "tools/sdd.py").write_text("print('driver 1.0.0 with a local fix')\n")
    lock = lock_of(product)
    lock["local_patches"] = [{"path": "tools/sdd.py", "reason": "hotfix"}]
    (product / sdd_engine.LOCK).write_text(yaml.safe_dump(lock, sort_keys=False))
    report = sdd_engine.check(product)
    assert report.ok and report.patched == ["tools/sdd.py"] and report.changed == []


def test_upgrade_refuses_while_the_cloud_holds_a_feature_unless_told(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    sdd_engine.install(engine, product)
    lease = product / sdd_engine.LEASE_COPIES / "F-001.json"
    lease.parent.mkdir(parents=True)
    lease.write_text("{}")
    newer = newer_engine(tmp_path)
    with pytest.raises(sdd_engine.EngineRefusal, match="F-001"):
        sdd_engine.upgrade(newer, product)
    assert lock_of(product)["version"] == "1.0.0"
    sdd_engine.upgrade(newer, product, even_while_held=True)
    assert lock_of(product)["version"] == "1.1.0"


def test_upgrade_refuses_a_product_with_no_lock(tmp_path):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    with pytest.raises(sdd_engine.EngineRefusal, match="install"):
        sdd_engine.upgrade(engine, product)


# --- the command line --------------------------------------------------------------------------------------------

def test_cli_install_check_round_trip(tmp_path, capsys):
    engine, product = make_engine(tmp_path), make_product(tmp_path)
    assert sdd_engine.main(["install", "--from", str(engine), "--into", str(product)]) == 0
    out = capsys.readouterr().out
    assert "copied 4" in out and "seeded 1" in out and "skipped 1 adapted" in out
    assert sdd_engine.main(["check", "--in", str(product)]) == 0
    (product / "tools/sdd.py").write_text("edited\n")
    assert sdd_engine.main(["check", "--in", str(product)]) == 1
    assert "changed: tools/sdd.py" in capsys.readouterr().out
    assert sdd_engine.main(["install", "--from", str(engine), "--into", str(product)]) == 2
    assert "sdd-engine:" in capsys.readouterr().err


def test_a_library_file_listed_as_seeded_is_copied_once_and_then_left_alone(tmp_path):
    """Seeded files can come from library_files too (the owner's decision of 23 Dec 2026 made three library
    files seeded): copied when the product lacks them, kept when it has its own."""
    manifest = MANIFEST.replace("  adapted_decision_pending:", "  seeded:\n    - .github/CODEOWNERS\n  adapted_decision_pending:")
    files = {**ENGINE_FILES, "engine-manifest.yaml": manifest, ".github/CODEOWNERS": "* @engine-owner\n"}
    engine = make_engine(tmp_path, files)
    report = sdd_engine.install(engine, make_product(tmp_path))
    assert (tmp_path / "product" / ".github/CODEOWNERS").read_text() == "* @engine-owner\n"
    assert sorted(report.seeded) == [".github/CODEOWNERS", "agent.env"]
    assert lock_of(tmp_path / "product")["seeded"][".github/CODEOWNERS"] == sha("* @engine-owner\n")
    other = tmp_path / "other"
    write(other, {".github/CODEOWNERS": "* @product-owner\n"})
    report = sdd_engine.install(engine, other)
    assert (other / ".github/CODEOWNERS").read_text() == "* @product-owner\n"
    assert ".github/CODEOWNERS" in report.seeded_kept and ".github/CODEOWNERS" not in report.copied


# --- this repository's own manifest ------------------------------------------------------------------------------

def test_the_repository_manifest_names_only_files_the_engine_has():
    manifest = sdd_engine.read_manifest(ROOT)
    paths = sdd_engine.verbatim_paths(manifest, ROOT)
    assert "tools/sdd.py" in paths and "tools/sdd_engine.py" in paths
    assert any(p.startswith("tools/sdd-cloud/sdd_cloud/") for p in paths)
    assert not any(p.endswith(".tfvars") or "/.terraform/" in p or "__pycache__" in p for p in paths)
    for rel in paths:
        assert (ROOT / rel).is_file(), rel
    for rel in sdd_engine.seeded_paths(manifest):
        assert (ROOT / rel).is_file(), rel
