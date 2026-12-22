"""Test helpers: run the real SDD driver against a temporary SDD_HOME (tasks T009, T017).

The temporary home is a small git repository with a one-feature manifest (F-900) and a closed
constitution, so `sdd start F-900` is allowed. The stub `specify` stands in for Spec Kit.
"""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

from gitrepo import BASE_BRANCH, TEST_IDENTITY, git

REPO_ROOT = Path(__file__).resolve().parents[3]
DRIVER = REPO_ROOT / "tools" / "sdd.py"
STUB_SPECIFY_DIR = Path(__file__).resolve().parent / "fixtures" / "stub-specify"
FEATURE_ID = "F-900"
PROBE_MANIFEST = """\
defaults:
  gate_policy: {medium: [spec, plan, tasks, convergence, pr]}
features:
  - id: F-900
    title: Probe feature
    description: A synthetic probe feature for the sdd-cloud tests.
"""


def make_sdd_home(root: Path) -> Path:
    """A git repository on the base branch with features.yml and a closed constitution."""
    home = root / "home"
    home.mkdir(parents=True)
    git(home, "init", "-q", "-b", BASE_BRANCH)
    git(home, "config", "user.name", TEST_IDENTITY[0])
    git(home, "config", "user.email", TEST_IDENTITY[1])
    # Per-worktree settings are on, as in the product repository (Observed; plan decision D14), so
    # `sdd-cloud run` can set a feature worktree's commit guard (tasks T029).
    git(home, "config", "extensions.worktreeConfig", "true")
    (home / "features.yml").write_text(PROBE_MANIFEST)
    (home / ".gitignore").write_text(".sdd/\n.specify/feature.json\n.specify/workflows/runs/\n.sdd-verify/\n")
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "probe repository")
    (home / ".sdd" / "state").mkdir(parents=True)
    (home / ".sdd" / "state" / "C-0.json").write_text(json.dumps({"id": "C-0", "closed": True, "merged": True}))
    return home


def driver_env(home: Path, **extra: str) -> dict:
    """The environment for a driver run: this home, its manifest, the stub specify first on PATH."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("SDD_")}
    env.update(SDD_HOME=str(home), SDD_MANIFEST=str(home / "features.yml"),
               PATH=f"{STUB_SPECIFY_DIR}{os.pathsep}{env['PATH']}")
    env.update(extra)
    return env


def run_driver(home: Path, *args: str, driver: Path = DRIVER, **extra: str) -> subprocess.CompletedProcess:
    """Run `sdd <args>` with the test interpreter (it has PyYAML) and return the finished process."""
    return subprocess.run([sys.executable, str(driver), *args], cwd=home, capture_output=True, text=True,
                          env=driver_env(home, **extra))


def load_driver_module(home: Path, monkeypatch, driver: Path = DRIVER, **extra: str):
    """Import the driver as a module whose ROOT is `home`, for calling one function directly."""
    for key, value in driver_env(home, **extra).items():
        monkeypatch.setenv(key, value)
    monkeypatch.syspath_prepend(str(driver.parent))
    spec = importlib.util.spec_from_file_location(f"sdd_under_test_{abs(hash((str(home), str(driver))))}", driver)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
