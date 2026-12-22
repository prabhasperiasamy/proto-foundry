"""The image's hook test runner: every guardrail hook test must pass, except the one test the
owner allowed to fail while DLG-001 relaxes the hook (spec FR-05; tasks T004; owner decision of
8 Dec 2026, implementation-notes.md T004).

Each test writes a small stand-in for `governance/scripts/test_hooks.py` into a temporary package
folder and runs the runner on it, as the image's self-test does.
"""
import subprocess
import sys
import textwrap

from conftest import MODULE_DIR

RUNNER = MODULE_DIR / "image" / "run_hook_tests.py"
ALLOWED = "GuardBashTests.test_an_agent_cannot_record_a_gate_decision"


def package_with_hook_tests(tmp_path, gate_test_passes, other_test_passes):
    """A package folder whose test_hooks.py has the allowed test and one other test."""
    scripts = tmp_path / "governance" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "test_hooks.py").write_text(textwrap.dedent(f"""\
        import unittest

        class GuardBashTests(unittest.TestCase):
            def test_an_agent_cannot_record_a_gate_decision(self):
                self.assertTrue({gate_test_passes}, "the hook let sdd approve through")

            def test_risky_commands_are_blocked(self):
                self.assertTrue({other_test_passes}, "the hook let git push --force through")
        """))
    return tmp_path


def run_runner(package, allowed=ALLOWED):
    return subprocess.run([sys.executable, str(RUNNER), str(package), allowed],
                          capture_output=True, text=True)


def test_the_allowed_test_may_fail_with_a_warning(tmp_path):
    result = run_runner(package_with_hook_tests(tmp_path, gate_test_passes=False, other_test_passes=True))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "WARNING" in result.stdout
    assert ALLOWED in result.stdout


def test_any_other_failing_hook_test_fails_the_self_test(tmp_path):
    result = run_runner(package_with_hook_tests(tmp_path, gate_test_passes=False, other_test_passes=False))
    assert result.returncode == 1
    assert "test_risky_commands_are_blocked" in result.stdout + result.stderr


def test_an_allowed_name_that_matches_no_test_fails_the_self_test(tmp_path):
    # A renamed test must not turn the allowance into a silent skip of nothing.
    package = package_with_hook_tests(tmp_path, gate_test_passes=False, other_test_passes=True)
    result = run_runner(package, allowed="GuardBashTests.test_renamed")
    assert result.returncode == 1
    assert "GuardBashTests.test_renamed" in result.stdout + result.stderr


def test_a_passing_allowed_test_says_the_allowance_can_go(tmp_path):
    result = run_runner(package_with_hook_tests(tmp_path, gate_test_passes=True, other_test_passes=True))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "WARNING" not in result.stdout
    assert "remove the allowance" in result.stdout
