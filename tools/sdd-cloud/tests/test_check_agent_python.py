"""The image's agent-Python check: the agent's `python3` in a job can import every module the
repository's governance scripts and Claude Code hooks import (spec FR-05, SC-01; tasks T073, T074).

The phase 1 rerun (8 Dec 2026) found that the agent's `python3` in the image had no PyYAML, while
the laptop's has it, so the residency and Graph-scope checks ran on the laptop but failed in a job
(phase1-evidence.md, defect 3). A module the laptop's `python3` lacks too is named as allowed.

Each test writes small stand-in scripts into a temporary folder and runs the checker on it, as the
image's self-test does.
"""
import subprocess
import sys
import textwrap

from conftest import MODULE_DIR

CHECKER = MODULE_DIR / "image" / "check_agent_python.py"
NO_SUCH_MODULE = "sddc_no_such_module"


def folder_with_scripts(tmp_path, scripts):
    """A folder holding the given scripts, named as file name -> source text."""
    folder = tmp_path / "scripts"
    folder.mkdir()
    for name, source in scripts.items():
        (folder / name).write_text(textwrap.dedent(source))
    return folder


def run_checker(*arguments):
    return subprocess.run([sys.executable, str(CHECKER), *map(str, arguments)],
                          capture_output=True, text=True)


def test_fr05_a_module_the_agent_python_cannot_import_fails_the_check(tmp_path):
    folder = folder_with_scripts(tmp_path, {"check_residency.py": f"import {NO_SUCH_MODULE}\n"})

    result = run_checker(folder)

    assert result.returncode == 1
    assert f"missing: {NO_SUCH_MODULE} (imported by {folder / 'check_residency.py'})" in result.stdout


def test_fr05_standard_library_and_sibling_imports_pass(tmp_path):
    # protect_paths.py imports its sibling protected_paths.py, as the real hooks do.
    folder = folder_with_scripts(tmp_path, {
        "protect_paths.py": """\
            import json, os.path
            from pathlib import Path
            import protected_paths
            from . import nothing_relative
            """,
        "protected_paths.py": "PATHS = []\n",
    })

    result = run_checker(folder)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "missing" not in result.stdout


def test_fr05_a_module_inside_a_try_block_still_counts(tmp_path):
    # check_gate.py imports PyYAML inside try/except: the laptop has PyYAML, so the job must too.
    folder = folder_with_scripts(tmp_path, {"check_gate.py": f"""\
        try:
            import {NO_SUCH_MODULE}
        except ImportError:
            {NO_SUCH_MODULE} = None
        """})

    assert run_checker(folder).returncode == 1


def test_fr05_every_folder_given_is_checked(tmp_path):
    scripts = folder_with_scripts(tmp_path, {"check_gate.py": "import json\n"})
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    (hooks / "guard_bash.py").write_text(f"from {NO_SUCH_MODULE}.inner import thing\n")

    result = run_checker(scripts, hooks)

    assert result.returncode == 1
    assert f"missing: {NO_SUCH_MODULE} (imported by {hooks / 'guard_bash.py'})" in result.stdout


def test_fr05_an_allowed_module_is_a_warning_not_a_failure(tmp_path):
    folder = folder_with_scripts(tmp_path, {"check_registers.py": f"import {NO_SUCH_MODULE}\n"})

    result = run_checker("--allow", NO_SUCH_MODULE, folder)

    assert result.returncode == 0
    assert f"WARNING allowed: {NO_SUCH_MODULE}" in result.stdout


def test_fr05_an_allowance_no_longer_needed_says_so(tmp_path):
    folder = folder_with_scripts(tmp_path, {"check_registers.py": "import json\n"})

    result = run_checker("--allow", "json", folder)

    assert result.returncode == 0
    assert "allowed module json is found now: remove the allowance" in result.stdout


def test_fr05_a_folder_that_does_not_exist_fails_the_check(tmp_path):
    # A wrong path in the self-test must not pass by checking nothing.
    result = run_checker(tmp_path / "no-such-folder")

    assert result.returncode == 1
    assert "no Python scripts in" in result.stdout
