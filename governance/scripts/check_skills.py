#!/usr/bin/env python3
"""Check every skill against the Agent Skills specification and this project's own rules.

  python3 governance/scripts/check_skills.py                    # checks .github/skills
  python3 governance/scripts/check_skills.py path/to/skills     # checks another folder

Specification rules (the same ones `gh skill publish --dry-run` and `skills-ref validate` apply):
  - SKILL.md starts with YAML front matter holding `name` and `description`
  - `name` is lowercase letters, digits and hyphens, 64 characters at most, and equals the folder name
  - `description` is 1024 characters at most and has no angle brackets
  - only the allowed front-matter keys are used

Project rules:
  - the body is 500 lines at most (move detail into references/, scripts/ or assets/)
  - the skill has at least one test case under evals/<case>/ with prompt.md, case.yaml and a grader
  - the skill is listed in governance/harness/skills-register.md
  - the copy under .claude/skills is identical (edit under .github/skills only)

Needs PyYAML. Reads files only; changes nothing. Exit code 1 if any check fails.
"""
import filecmp
import os
import re
import sys

import yaml

ALLOWED_KEYS = {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}
NAME_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_NAME, MAX_DESCRIPTION, MAX_BODY_LINES = 64, 1024, 500
REGISTER = "governance/harness/skills-register.md"
CLAUDE_COPY = ".claude/skills"


def front_matter(text):
    """Split SKILL.md into (front matter as a dict, body). Returns (None, text) if there is none."""
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not match:
        return None, text
    return yaml.safe_load(match.group(1)), match.group(2)


def has_test_case(skill_folder):
    """True if the skill has at least one complete test case."""
    evals = os.path.join(skill_folder, "evals")
    if not os.path.isdir(evals):
        return False
    for case in os.listdir(evals):
        case_folder = os.path.join(evals, case)
        graders = os.path.join(case_folder, "graders")
        complete = (os.path.isfile(os.path.join(case_folder, "prompt.md"))
                    and os.path.isfile(os.path.join(case_folder, "case.yaml"))
                    and os.path.isdir(graders) and os.listdir(graders))
        if complete:
            return True
    return False


def same_tree(left, right):
    """True if two folders hold the same files with the same content."""
    comparison = filecmp.dircmp(left, right, ignore=[".DS_Store"])
    if comparison.left_only or comparison.right_only or comparison.diff_files:
        return False
    return all(same_tree(os.path.join(left, name), os.path.join(right, name)) for name in comparison.common_dirs)


def check_skill(skills_root, folder_name, register_text):
    """Return a list of problems for one skill folder."""
    skill_folder = os.path.join(skills_root, folder_name)
    skill_file = os.path.join(skill_folder, "SKILL.md")
    if not os.path.isfile(skill_file):
        return ["SKILL.md is missing"]

    try:
        meta, body = front_matter(open(skill_file).read())
    except yaml.YAMLError as error:
        return [f"front matter is not valid YAML ({str(error).splitlines()[0]}). Quote the description."]
    if not isinstance(meta, dict):
        return ["no YAML front matter at the top of SKILL.md"]

    problems = []
    name, description = meta.get("name"), meta.get("description")

    if set(meta) - ALLOWED_KEYS:
        problems.append(f"front-matter keys not allowed: {', '.join(sorted(set(meta) - ALLOWED_KEYS))}")
    if not isinstance(name, str) or not NAME_PATTERN.match(name) or len(name) > MAX_NAME:
        problems.append("name must be lowercase letters, digits and hyphens, 64 characters at most")
    elif name != folder_name:
        problems.append(f"name '{name}' does not match the folder name '{folder_name}'")
    if not isinstance(description, str) or not description.strip():
        problems.append("description is missing")
    elif len(description) > MAX_DESCRIPTION or "<" in description or ">" in description:
        problems.append("description must be 1024 characters at most with no angle brackets")

    if len(body.splitlines()) > MAX_BODY_LINES:
        problems.append(f"body is over {MAX_BODY_LINES} lines; move detail into references/, scripts/ or assets/")
    if not has_test_case(skill_folder):
        problems.append("no test case under evals/<case>/ (needs prompt.md, case.yaml and a grader)")
    if register_text is not None and f"| {folder_name} |" not in register_text:
        problems.append(f"not listed in {REGISTER}")

    claude_copy = os.path.join(CLAUDE_COPY, folder_name)
    if os.path.isdir(CLAUDE_COPY) and not (os.path.isdir(claude_copy) and same_tree(skill_folder, claude_copy)):
        problems.append(f"the copy under {CLAUDE_COPY} is missing or different")
    return problems


def main():
    skills_root = sys.argv[1] if len(sys.argv) > 1 else ".github/skills"
    if not os.path.isdir(skills_root):
        sys.exit(f"SKILL CHECK ERROR: {skills_root} not found. Run from the repo root.")
    register_text = open(REGISTER).read() if os.path.isfile(REGISTER) else None

    failed = 0
    folders = sorted(name for name in os.listdir(skills_root) if os.path.isdir(os.path.join(skills_root, name)))
    for folder_name in folders:
        for problem in check_skill(skills_root, folder_name, register_text):
            print(f"FAIL  {folder_name}: {problem}")
            failed += 1
    print(f"SKILL CHECK {'FAILED' if failed else 'PASSED'}: {len(folders)} skill(s), {failed} problem(s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
