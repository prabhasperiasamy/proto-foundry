"""The proposed allow rules for cloud build stages (docs/proposals/agent-rules-cloud-builds.md).

The repository's Claude Code settings are human-owned, so the change is a patch for the product
owner to apply. These tests apply it to a copy of this branch's settings and check that:
- every existing rule stays;
- no new rule meets a deny rule;
- each command the stage instructions name is allowed;
- every agent.env --allowedTools pattern is also in the settings, so a subagent gets it too.

The matching below imitates Claude Code's `Bash(...)` rules, where `*` matches anything and a rule
ending in " *" also matches the bare command. It is an imitation, not Claude Code itself.
"""
import fnmatch
import json
import re
import shlex
import shutil
import subprocess

import pytest
from conftest import MODULE_DIR
from driver import REPO_ROOT

PATCH = MODULE_DIR / "docs" / "proposals" / "agent-rules-cloud-builds.patch"
SETTINGS = ".claude/settings.json"

# The commands the stage instructions lead an agent to, as F-033's and F-020's logs showed them
# refused (10 Dec 2026), and the plain npm forms the checks use.
COMMANDS = [
    ".specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks",
    "bash .specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks",
    "python3 governance/scripts/check_gate.py --feature 033 --gate G4",
    "uv run governance/scripts/check_gate.py --feature 033 --gate G4",
    "npx vitest run --changed chore/sdd-factory-setup",
    "npx playwright test tests/e2e/sign-in.spec.ts",
    "npm ci",
    "npm test",
    "npm run build",
    "npm run lint",
    "npm run type-check",
]


def patch_applies(*options: str) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=REPO_ROOT,
                          capture_output=True).returncode == 0


def allowed(command: str, rules: list) -> bool:
    for rule in rules:
        pattern = re.fullmatch(r"Bash\((.*)\)", rule)
        if pattern and (fnmatch.fnmatchcase(command, pattern[1])
                        or (pattern[1].endswith(" *") and command == pattern[1][:-2])):
            return True
    return False


@pytest.fixture(scope="module")
def settings(tmp_path_factory) -> tuple[dict, dict]:
    """The settings as on this branch, and as they are once the patch is applied."""
    folder = tmp_path_factory.mktemp("agent-rules")
    (folder / SETTINGS).parent.mkdir(parents=True)
    shutil.copy(REPO_ROOT / SETTINGS, folder / SETTINGS)
    if patch_applies():
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True)
    return (json.loads((REPO_ROOT / SETTINGS).read_text())["permissions"],
            json.loads((folder / SETTINGS).read_text())["permissions"])


def agent_env_allowed_tools() -> list:
    """The --allowedTools patterns in agent.env's SPECKIT_INTEGRATION_CLAUDE_EXTRA_ARGS."""
    line = next(line for line in (REPO_ROOT / "agent.env").read_text().splitlines()
                if line.startswith("SPECKIT_INTEGRATION_CLAUDE_EXTRA_ARGS="))
    words = shlex.split(line.split("=", 1)[1])
    start = words.index("--allowedTools") + 1
    end = next(i for i in range(start, len(words)) if words[i].startswith("--"))
    return words[start:end]


def test_the_agent_rules_patch_applies_to_this_branch_or_is_already_applied():
    assert patch_applies() or patch_applies("--reverse")


def test_the_patch_keeps_every_rule_and_adds_none_that_a_deny_rule_meets(settings):
    current, patched = settings
    added = [rule for rule in patched["allow"] if rule not in current["allow"]]

    assert set(current["allow"]) <= set(patched["allow"])
    assert patched["deny"] == current["deny"] and patched.get("ask") == current.get("ask")
    assert not [rule for rule in added if rule in patched["deny"]]
    assert patched["defaultMode"] == "default"


@pytest.mark.parametrize("command", COMMANDS)
def test_each_command_the_stage_instructions_name_is_allowed_once_applied(settings, command):
    assert allowed(command, settings[1]["allow"])


def test_every_agent_env_rule_is_also_a_settings_rule_so_a_subagent_gets_it(settings):
    assert set(agent_env_allowed_tools()) <= set(settings[1]["allow"])


def test_push_and_installs_still_ask_after_the_patch(settings):
    rules = settings[1]["allow"]

    assert not allowed("git push origin chore/sdd-factory-setup", rules)
    assert not allowed("npm install left-pad", rules)
    assert not allowed("npx some-new-package", rules)
    assert not allowed("uv add requests", rules)
