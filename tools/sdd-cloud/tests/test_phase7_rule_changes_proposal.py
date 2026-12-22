"""The owner's rule changes for phase 7's wave approvals (spec FR-84; plan 20.2, P11; tasks T146).

Two approvals per wave (FR-83 to FR-93) go against six human-owned rules as they stand: constitution
Article 2.1, AGENTS.md's G5 rule, A1 rule 8, guardrail GR-O1, the authority matrix's Git and
delivery row, and the context manifest, which loads no design inputs. This session cannot edit them,
so the change is one patch for the owner to apply (docs/proposals/phase7-rule-changes.patch).

These tests check that the patch applies to this branch (or is already in it), that it touches
those six files only, and that, applied to a copy, every exception it adds still keeps merging into
the base or `main`, and releasing, a person's act.

"Already in it" includes the patch as the owner applied it on 20 Dec 2026: the proposal asks them to set
the amendment's date to the day they apply it, so the constitution's two date fields may differ from
the patch's 2026-12-19.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import MODULE_DIR
from driver import REPO_ROOT

PATCH = MODULE_DIR / "docs" / "proposals" / "phase7-rule-changes.patch"
CONSTITUTION = ".specify/memory/constitution.md"
AGENTS = "AGENTS.md"
A1 = "governance/prompts/A1-system-baseline.md"
GUARDRAILS = "governance/harness/guardrails.md"
AUTHORITY = "governance/agentic/agent-authority-matrix.md"
CONTEXT = "governance/harness/context-manifest.yaml"
FILES = [CONSTITUTION, AGENTS, A1, GUARDRAILS, AUTHORITY, CONTEXT]


PATCH_DATE = "2026-12-19"   # the amendment date written in the patch
# The constitution's two fields that carry the amendment date (proposals/phase7-rule-changes.md, "Before you apply it").
AMENDMENT_DATES = [(re.compile(r"(\*\*Last amended:\*\* )\d{4}-\d{2}-\d{2}"), rf"\g<1>{PATCH_DATE}"),
                   (re.compile(r"(?m)^(\| 2\.0\.0 \| )\d{4}-\d{2}-\d{2}( \|)"), rf"\g<1>{PATCH_DATE}\g<2>")]


def patch_applies(*options: str, folder: Path = REPO_ROOT) -> bool:
    return subprocess.run(["git", "apply", "--check", *options, str(PATCH)], cwd=folder,
                          capture_output=True).returncode == 0


def copy_of_the_rules(folder: Path) -> Path:
    for name in FILES:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / name, folder / name)
    return folder


def applied_with_the_owner_s_date(folder: Path) -> bool:
    """The patch is in the copy once the amendment's date is put back to the patch's own."""
    constitution = folder / CONSTITUTION
    text = constitution.read_text(encoding="utf-8")
    for pattern, replacement in AMENDMENT_DATES:
        text = pattern.sub(replacement, text, count=1)
    constitution.write_text(text, encoding="utf-8")
    return patch_applies("--reverse", folder=folder)


@pytest.fixture(scope="module")
def patched(tmp_path_factory) -> Path:
    """A copy of the six files as they are once the patch is applied."""
    folder = copy_of_the_rules(tmp_path_factory.mktemp("rules"))
    if patch_applies(folder=folder):   # not applied yet: apply it to the copy
        subprocess.run(["git", "apply", str(PATCH)], cwd=folder, check=True, capture_output=True)
    return folder


def test_t146_the_patch_applies_to_this_branch_or_is_already_in_it(tmp_path):
    assert patch_applies() or patch_applies("--reverse") or applied_with_the_owner_s_date(copy_of_the_rules(tmp_path))


def test_t146_a_patch_applied_with_another_date_still_counts_as_in_it_and_nothing_else_does(tmp_path):
    """The check is not loose: a date the owner set passes, any other change to the six files does not."""
    applied = copy_of_the_rules(tmp_path / "applied")
    if patch_applies(folder=applied):
        subprocess.run(["git", "apply", str(PATCH)], cwd=applied, check=True, capture_output=True)
    constitution = applied / CONSTITUTION
    text = constitution.read_text(encoding="utf-8")
    constitution.write_text(text.replace(f"| 2.0.0 | {PATCH_DATE} |", "| 2.0.0 | 2026-12-24 |")
                            .replace(f"**Last amended:** {PATCH_DATE}", "**Last amended:** 2026-12-24"), encoding="utf-8")
    assert applied_with_the_owner_s_date(applied)

    changed = copy_of_the_rules(tmp_path / "changed")
    if patch_applies(folder=changed):
        subprocess.run(["git", "apply", str(PATCH)], cwd=changed, check=True, capture_output=True)
    agents = changed / AGENTS
    agents.write_text(agents.read_text(encoding="utf-8").replace("Every merge into the base branch or `main`",
                                                                 "Every merge into the base branch"), encoding="utf-8")
    assert not applied_with_the_owner_s_date(changed)


def test_t146_the_patch_touches_the_six_rule_files_only():
    touched = {line[6:].strip() for line in PATCH.read_text(encoding="utf-8").splitlines()
               if line.startswith("+++ b/")}
    assert touched == set(FILES)


def test_t146_article_2_1_keeps_the_base_main_and_releases_a_persons(patched):
    text = (patched / CONSTITUTION).read_text(encoding="utf-8")
    assert "Agents never approve, merge, release or change" in text
    assert "Merging into the base branch or `main`, and every release, stay a person's act" in text
    assert "**Version:** 2.0.0" in text
    assert re.search(r"(?m)^\| 2\.0\.0 \| 2026-12-\d{2} \|", text)   # the patch's date, or the day the owner applied it


def test_t146_agents_md_g5_covers_every_merge_into_the_base_or_main(patched):
    text = (patched / AGENTS).read_text(encoding="utf-8")
    assert "Every merge into the base branch or `main` needs a human code-owner review (G5)." in text
    assert "Every merge needs a human code-owner review (G5).\n" not in text


def test_t146_a1_guardrails_and_authority_name_the_same_exception(patched):
    a1 = (patched / A1).read_text(encoding="utf-8")
    guardrails = (patched / GUARDRAILS).read_text(encoding="utf-8")
    authority = (patched / AUTHORITY).read_text(encoding="utf-8")
    for text in (a1, guardrails, authority):
        assert "Article 2.1" in text and "`sdd/*`" in text
        assert "version: 2.8.0" in text
    assert "8. Never approve, merge, tag a release, change branch rules, or mark a gate passed." in a1
    assert "Merge into the base or `main`" in authority


def test_t146_screen_stages_may_load_the_design_inputs(patched):
    import yaml
    manifest = yaml.safe_load((patched / CONTEXT).read_text(encoding="utf-8"))
    assert manifest["version"] == "2.8.0"
    for stage in ("plan", "implement", "converge"):
        assert "design/**" in manifest["stages"][stage]
    assert "design/**" not in manifest["stages"]["specify"]
