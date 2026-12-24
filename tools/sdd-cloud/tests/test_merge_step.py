"""The merge step: bring the base into a feature branch, renumbering what collides (spec FR-61; tasks T082 to T085).

Two synthetic features both took pack 2.19.0, architecture section 22, record-store rule RS-24 and seed rule
R10: F-901 merged into the base first, then F-900 runs the step. F-900 must end with 2.20.0, section 23, RS-25
and R11 in every line it added, and nowhere else. Names, numbers and texts are synthetic; the series match
the inventory in docs/phase5-numbers-inventory.md.
"""
import hashlib
import json
import re
import shutil
import sys

import pytest
import yaml
from conftest import FIXTURES
from gitrepo import BASE_BRANCH, FEATURE_BRANCH, FEATURE_ID, git, make_laptop_repo

from sdd_cloud.cli import main
from sdd_cloud.config import ConfigError, load_config
from sdd_cloud.layout import local_lease_copy
from sdd_cloud.merge_refs import merge_in_progress
from sdd_cloud.merge_step import MergeStepStopped, merge_step, number_pattern, renumber_plan

SPEC_FOLDER = "specs/900-sample-feature"
STAND_IN_MERGE = FIXTURES / "stand-in-merge"
APPROVALS = "governance/approvals/900-sample-feature"

MERGE_SETTINGS = {
    "never_rewrite": ["governance/approvals/", "governance/decisions/", "governance/packs/"],
    "generated": ["data/generated/"],
    "approvals": "governance/approvals/",
    "stop_for": ["G2"],
    "numbers": [
        {"series": "pack version", "rule": "minor", "set_in": ["data/config/pack.json"],
         "set_as": '"packVersion": "{n}"', "written_as": ['"packVersion": "{n}"', '"const": "{n}"', "pack {n}"],
         "last_taken_as": 'BASE_PACK_VERSION = "{n}"', "maybe_as": ["{n}"]},
        {"series": "architecture sections", "rule": "integer", "set_in": ["docs/architecture.md"],
         "set_as": "## {n}.", "written_as": ["architecture §{n}"], "maybe_as": ["§{n}"]},
        {"series": "record-store rules", "rule": "integer", "set_in": ["mocks/record-store/SPEC.md"],
         "set_as": "RS-{n}", "written_as": ["RS-{n}"]},
        {"series": "seed-routing rules", "rule": "integer", "set_in": ["data/config/seed-routing.json"],
         "set_as": '"ruleId": "R{n}"', "written_as": ['"ruleId": "R{n}"']},
    ],
}


def pack_json(version: str) -> str:
    return f'{{\n  "packId": "test-pack",\n  "packVersion": "{version}",\n  "fixedSeed": "2026-12-01"\n}}\n'


def pack_version_ts(base_version: str, comment: str = "The pack version the tests expect (synthetic).") -> str:
    return f'// {comment}\nexport const BASE_PACK_VERSION = "{base_version}";\n'


def schema(version: str) -> str:
    return f'{{\n  "title": "answer key (synthetic)",\n  "packVersion": {{"const": "{version}"}}\n}}\n'


def seed_routing(*added: str) -> str:
    rules = ['    {"ruleId": "R8", "kinds": ["note"]}', '    {"ruleId": "R9", "kinds": ["task"]}', *added]
    return '{\n  "itemRules": [\n' + ",\n".join(rules) + "\n  ]\n}\n"


ARCHITECTURE = "# Architecture (synthetic)\n\n## 21. F-801 an earlier feature\n\nText of section 21.\n"
RULES = "# Record-store rules (synthetic)\n\n| Rule | What it refuses |\n|---|---|\n| RS-23 | an earlier rule |\n"
HISTORY_LINE = "A note from before the merge base: pack 2.19.0 and RS-24 were once planned names.\n"

AT_MERGE_BASE = {
    "data/config/pack.json": pack_json("2.18.0"),
    "tests/helpers/pack-version.ts": pack_version_ts("2.17.0"),
    "docs/architecture.md": ARCHITECTURE,
    "mocks/record-store/SPEC.md": RULES,
    "data/config/seed-routing.json": seed_routing(),
    "data/generated/seed.json": '{"packVersion": "2.18.0"}\n',
    "contracts/answer-key.schema.json": schema("2.18.0"),
    "docs/notes.md": HISTORY_LINE,
}

# F-901 merged into the base after the merge base: it took 2.19.0, section 22, RS-24 and R10.
OTHER_FEATURE = {
    "data/config/pack.json": pack_json("2.19.0"),
    "tests/helpers/pack-version.ts": pack_version_ts("2.18.0"),
    "docs/architecture.md": ARCHITECTURE + "\n## 22. F-901 another feature\n\nText of section 22.\n",
    "mocks/record-store/SPEC.md": RULES + "| RS-24 | another feature's rule |\n",
    "data/config/seed-routing.json": seed_routing('    {"ruleId": "R10", "kinds": ["visit"]}'),
    "data/generated/seed.json": '{"packVersion": "2.19.0"}\n',
    "contracts/answer-key.schema.json": schema("2.19.0"),
}

SPEC_TEXT = "# Spec (synthetic)\n\nThe sample feature. No numbers here.\n"
PLAN_TEXT = ("# Plan (synthetic)\n\nAdds RS-24, architecture §22 and pack 2.19.0.\n"
             "Cites SIM §22 and the synthetic catalogue v2.19.0.\n")


def approval(gate: str, paths: list, texts: dict) -> str:
    """An approval record in the repository's shape (governance/approvals/<feature>/G#.yaml), synthetic."""
    artifacts = [{"path": path, "sha256": hashlib.sha256(texts[path].encode()).hexdigest()} for path in paths]
    return yaml.safe_dump({"gate": gate, "feature": "900-sample-feature", "decision": "approved",
                           "approver": "Test Person", "artifacts": artifacts}, sort_keys=False)


def this_feature(spec_text: str = SPEC_TEXT) -> dict:
    """F-900's own work since the merge base: the same numbers F-901 took."""
    texts = {f"{SPEC_FOLDER}/spec.md": spec_text, f"{SPEC_FOLDER}/plan.md": PLAN_TEXT}
    return {
        **texts,
        "data/config/pack.json": pack_json("2.19.0"),
        "tests/helpers/pack-version.ts": pack_version_ts("2.18.0"),
        "docs/architecture.md": ARCHITECTURE + "\n## 22. F-900 the sample feature\n\n### 22.1 Its parts\n\n"
                                               "See §22.1 and §21.\n",
        "mocks/record-store/SPEC.md": RULES + "| RS-24 | the sample feature's rule |\n",
        "mocks/record-store/sample-rule.ts": '// RS-24: refuses a sample change (synthetic).\n'
                                             'export const SAMPLE_RULE = "RS-24";\nexport const OLDER_RULE = "RS-23";\n',
        "data/config/seed-routing.json": seed_routing('    {"ruleId": "R10", "kinds": ["sample"]}'),
        "data/generated/seed.json": '{"packVersion": "2.19.0"}\n',
        "contracts/answer-key.schema.json": schema("2.19.0"),
        f"{APPROVALS}/G2.yaml": approval("G2", [f"{SPEC_FOLDER}/spec.md"], texts),
        f"{APPROVALS}/G3.yaml": approval("G3", [f"{SPEC_FOLDER}/plan.md"], texts),
        "governance/decisions/F-900.md": "| DEC-900-01 | RS-24 for the sample rule |\n",
        "governance/packs/900-sample-feature/G3-pack.md": "# G3 pack (synthetic)\n\nAdds RS-24.\n",
    }


def write(folder, files: dict) -> None:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)


def commit(folder, files: dict, message: str) -> None:
    write(folder, files)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", message)


def write_settings(repo, merge_settings: dict | None = None):
    """sdd-cloud.yaml in the laptop repository: the round-trip fixture's settings and these merge step settings."""
    text = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text()
    text += yaml.safe_dump({"merge_step": merge_settings or MERGE_SETTINGS}, sort_keys=False, allow_unicode=True)
    (repo / "sdd-cloud.yaml").write_text(text)
    return load_config(repo / "sdd-cloud.yaml")


def two_features(tmp_path, feature: dict | None = None, base_extra: dict | None = None):
    """The laptop repository after F-901 merged into the base, with F-900's worktree at its own work.
    Returns (repo, worktree, config)."""
    repo, worktree = make_laptop_repo(tmp_path)
    commit(repo, AT_MERGE_BASE, "base: the merge base (synthetic)")
    git(worktree, "merge", "-q", "--ff-only", BASE_BRANCH)
    commit(repo, {**OTHER_FEATURE, **(base_extra or {})}, "Merge F-901 (synthetic)")
    commit(worktree, this_feature() if feature is None else feature, "F-900: the sample feature (synthetic)")
    return repo, worktree, write_settings(repo)


def read(worktree, name: str) -> str:
    return (worktree / name).read_text()


def head(worktree) -> str:
    return git(worktree, "rev-parse", "HEAD")


# --- The renumbering rule -------------------------------------------------------------------------------------


def test_fr61_the_feature_block_moves_after_the_base_highest():
    # The F-024 case (e0fd59d0a5): F-025 took RS-24 on the base, so F-024's RS-24..RS-26 became RS-25..RS-27.
    plan = renumber_plan(before={"23"}, on_base={"23", "24"}, on_feature={"23", "24", "25", "26"}, rule="integer")
    assert plan == {"24": "25", "25": "26", "26": "27"}


def test_fr61_a_pack_version_takes_the_next_minor_after_the_base():
    assert renumber_plan({"2.18.0"}, {"2.19.0"}, {"2.19.0"}, "minor") == {"2.19.0": "2.20.0"}
    assert renumber_plan({"2.18.0"}, {"2.20.0"}, {"2.19.0"}, "minor") == {"2.19.0": "2.21.0"}
    assert renumber_plan({"2.9.0"}, {"2.10.0"}, {"2.10.0"}, "minor") == {"2.10.0": "2.11.0"}


def test_fr61_nothing_moves_without_a_collision():
    assert renumber_plan({"23"}, {"23"}, {"23", "24"}, "integer") == {}            # the base added nothing
    assert renumber_plan({"23"}, {"23", "24"}, {"23", "25"}, "integer") == {}      # already after the base
    assert renumber_plan({"23"}, {"23", "24"}, {"23"}, "integer") == {}            # the feature added nothing


def test_fr61_a_number_is_matched_whole():
    version = number_pattern(["{n}"], "minor")
    found = [match.group("n0") for match in version.finditer("pack 2.19.0. Not 12.19.0, 2.19.01 or 2.19.0.1.")]
    assert found == ["2.19.0", "12.19.0", "2.19.01"]      # whole versions; 2.19.0 is never found inside another
    rule = number_pattern(["RS-{n}"], "integer")
    assert [match.group("n0") for match in rule.finditer("RS-24's rule, RS-240, CRS-25")] == ["24", "240"]
    section = number_pattern(["## {n}.", "§{n}"], "integer")
    assert [match.group("n0") or match.group("n1") for match in section.finditer("### 22.1 see §22.1")] == ["22", "22"]


# --- The step on two features ---------------------------------------------------------------------------------


def test_fr61_the_second_feature_takes_the_next_numbers_in_every_line_it_added(tmp_path):
    repo, worktree, config = two_features(tmp_path)

    merge_step(repo, FEATURE_ID, config)

    assert json.loads(read(worktree, "data/config/pack.json"))["packVersion"] == "2.20.0"
    assert 'BASE_PACK_VERSION = "2.19.0"' in read(worktree, "tests/helpers/pack-version.ts")
    assert read(worktree, f"{SPEC_FOLDER}/plan.md") == (
        "# Plan (synthetic)\n\nAdds RS-25, architecture §23 and pack 2.20.0.\n"
        "Cites SIM §22 and the synthetic catalogue v2.19.0.\n")
    assert read(worktree, "mocks/record-store/sample-rule.ts") == (
        '// RS-25: refuses a sample change (synthetic).\nexport const SAMPLE_RULE = "RS-25";\n'
        'export const OLDER_RULE = "RS-23";\n')
    assert '"const": "2.20.0"' in read(worktree, "contracts/answer-key.schema.json")


def test_fr61_appends_to_a_numbered_list_keep_the_base_entries_then_the_feature_entries(tmp_path):
    repo, worktree, config = two_features(tmp_path)

    merge_step(repo, FEATURE_ID, config)

    assert read(worktree, "docs/architecture.md") == (
        ARCHITECTURE + "\n## 22. F-901 another feature\n\nText of section 22.\n"
        "\n## 23. F-900 the sample feature\n\n### 23.1 Its parts\n\nSee §22.1 and §21.\n")
    assert read(worktree, "mocks/record-store/SPEC.md") == (
        RULES + "| RS-24 | another feature's rule |\n| RS-25 | the sample feature's rule |\n")
    routing = json.loads(read(worktree, "data/config/seed-routing.json"))
    assert [rule["ruleId"] for rule in routing["itemRules"]] == ["R8", "R9", "R10", "R11"]
    assert routing["itemRules"][3]["kinds"] == ["sample"]


def test_fr61_the_base_is_merged_as_a_merge_commit_after_one_renumbering_commit(tmp_path):
    repo, worktree, config = two_features(tmp_path)
    before = head(worktree)

    merge_step(repo, FEATURE_ID, config)

    parents = git(worktree, "log", "-1", "--format=%P").split()
    assert parents[1] == git(repo, "rev-parse", BASE_BRANCH)
    assert git(worktree, "rev-parse", f"{parents[0]}^") == before          # one renumbering commit, then the merge
    assert git(worktree, "status", "--porcelain") == ""
    assert git(worktree, "rev-parse", "--abbrev-ref", "HEAD") == FEATURE_BRANCH


def test_fr61_lines_already_at_the_merge_base_and_generated_folders_are_left_as_they_were(tmp_path):
    repo, worktree, config = two_features(tmp_path)
    before = head(worktree)

    merge_step(repo, FEATURE_ID, config)

    assert read(worktree, "docs/notes.md") == HISTORY_LINE
    renumbered = git(worktree, "diff", "--name-only", before, "HEAD^1").splitlines()   # the renumbering commit
    assert "mocks/record-store/sample-rule.ts" in renumbered
    assert "data/generated/seed.json" not in renumbered
    assert read(worktree, "data/generated/seed.json") == '{"packVersion": "2.19.0"}\n'   # part C regenerates it


def test_fr61_a_never_rewritten_file_is_left_as_it_was_and_listed(tmp_path):
    repo, worktree, config = two_features(tmp_path)

    report = merge_step(repo, FEATURE_ID, config)

    assert read(worktree, "governance/decisions/F-900.md") == "| DEC-900-01 | RS-24 for the sample rule |\n"
    assert read(worktree, "governance/packs/900-sample-feature/G3-pack.md").endswith("Adds RS-24.\n")
    assert "governance/decisions/F-900.md" in report
    assert "governance/packs/900-sample-feature/G3-pack.md" in report


def test_fr61_the_report_says_what_was_renumbered_and_what_to_re_approve(tmp_path):
    repo, worktree, config = two_features(tmp_path)

    report = merge_step(repo, FEATURE_ID, config)

    for line in ("pack version: 2.19.0 to 2.20.0", "architecture sections: 22 to 23", "record-store rules: 24 to 25",
                 "seed-routing rules: 10 to 11"):
        assert line in report
    assert f"{SPEC_FOLDER}/plan.md (G3)" in report
    assert f"{SPEC_FOLDER}/spec.md" not in report


def test_fr62_where_the_base_rewrote_the_lines_around_the_base_last_number_the_base_lines_win(tmp_path):
    # The T089 replay on real code: F-024's merge rewrote the comment above BASE_PACK_VERSION (it names features),
    # and the feature changed only the version line below it. Both fall in one conflict.
    base_comment = "F-901 holds 2.19.0 on the base, so the next feature takes 2.20.0 (synthetic)."
    repo, worktree, config = two_features(
        tmp_path, base_extra={"tests/helpers/pack-version.ts": pack_version_ts("2.18.0", comment=base_comment)})

    report = merge_step(repo, FEATURE_ID, config)

    assert read(worktree, "tests/helpers/pack-version.ts") == pack_version_ts("2.19.0", comment=base_comment)
    assert "tests/helpers/pack-version.ts: the base's lines, with the base's last number set again" in report


def test_fr61_a_change_to_an_approved_spec_stops_the_step_before_any_commit(tmp_path):
    spec_with_rule = SPEC_TEXT + "It adds the rule RS-24.\n"
    repo, worktree, config = two_features(tmp_path, feature=this_feature(spec_text=spec_with_rule))
    before = head(worktree)

    with pytest.raises(MergeStepStopped, match=re.escape(f"{SPEC_FOLDER}/spec.md")):
        merge_step(repo, FEATURE_ID, config)

    assert head(worktree) == before
    assert git(worktree, "status", "--porcelain") == ""


def test_fr61_a_conflict_that_is_not_an_append_stops_the_step(tmp_path):
    feature = {**this_feature(), "README.md": "the feature's own first line\n"}
    repo, worktree, config = two_features(tmp_path, feature=feature, base_extra={"README.md": "the base's first line\n"})
    before = head(worktree)

    with pytest.raises(MergeStepStopped, match="README.md"):
        merge_step(repo, FEATURE_ID, config)

    assert not merge_in_progress(worktree)                                    # the merge was taken back
    assert git(worktree, "status", "--porcelain") == ""
    assert git(worktree, "rev-parse", "HEAD^") == before                     # the renumbering commit stays
    assert "RS-25" in read(worktree, "mocks/record-store/sample-rule.ts")


def test_fr61_running_the_step_twice_changes_nothing(tmp_path):
    repo, worktree, config = two_features(tmp_path)
    merge_step(repo, FEATURE_ID, config)
    after_first = head(worktree)

    report = merge_step(repo, FEATURE_ID, config)

    assert head(worktree) == after_first
    assert "already" in report


def test_fr61_a_stopped_step_run_again_renumbers_nothing_more(tmp_path):
    feature = {**this_feature(), "README.md": "the feature's own first line\n"}
    repo, worktree, config = two_features(tmp_path, feature=feature, base_extra={"README.md": "the base's first line\n"})
    with pytest.raises(MergeStepStopped):
        merge_step(repo, FEATURE_ID, config)
    after_first = head(worktree)

    with pytest.raises(MergeStepStopped, match="README.md"):
        merge_step(repo, FEATURE_ID, config)

    assert head(worktree) == after_first
    assert "RS-25" in read(worktree, "mocks/record-store/sample-rule.ts")


def test_fr61_without_a_collision_the_base_is_merged_and_nothing_is_renumbered(tmp_path):
    repo, worktree = make_laptop_repo(tmp_path)
    commit(repo, AT_MERGE_BASE, "base: the merge base (synthetic)")
    git(worktree, "merge", "-q", "--ff-only", BASE_BRANCH)
    commit(repo, {"docs/other.md": "another feature's page\n"}, "Merge F-901 (synthetic)")
    commit(worktree, this_feature(), "F-900: the sample feature (synthetic)")
    before = head(worktree)

    merge_step(repo, FEATURE_ID, write_settings(repo))

    assert git(worktree, "rev-parse", "HEAD^1") == before
    assert "RS-24" in read(worktree, "mocks/record-store/sample-rule.ts")
    assert read(worktree, "docs/other.md") == "another feature's page\n"


def test_fr61_a_bare_form_that_may_name_something_else_is_left_and_listed(tmp_path):
    # The F-008 replay: specs cite other documents' sections (SIM §13) and versions (catalogue v2.7.0) with the same
    # numbers as architecture sections and pack versions. Only forms that name the series are rewritten.
    own_heading = "# Data model (synthetic)\n\n## 22. Its own twenty-second part\n"
    repo, worktree, config = two_features(
        tmp_path, feature={**this_feature(), f"{SPEC_FOLDER}/data-model.md": own_heading})

    report = merge_step(repo, FEATURE_ID, config)

    assert "Cites SIM §22 and the synthetic catalogue v2.19.0." in read(worktree, f"{SPEC_FOLDER}/plan.md")
    assert read(worktree, f"{SPEC_FOLDER}/data-model.md") == own_heading   # a heading set only in docs/architecture.md
    assert f"- {SPEC_FOLDER}/plan.md: Cites SIM §22 and the synthetic catalogue v2.19.0." in report
    assert "- docs/architecture.md: See §22.1 and §21." in report     # its own section, but in a bare form


def test_fr61_a_conflict_in_a_never_rewritten_file_is_left_for_a_person(tmp_path):
    # Only numbers differ, and the feature's is higher, but the file is human-owned: a person resolves it.
    ledger = "governance/decisions/pack-ledger.md"
    feature = {**this_feature(), ledger: "| current pack | pack 2.21.0 |\n"}
    repo, worktree = make_laptop_repo(tmp_path)
    commit(repo, {**AT_MERGE_BASE, ledger: "| current pack | pack 2.18.0 |\n"}, "base: the merge base (synthetic)")
    git(worktree, "merge", "-q", "--ff-only", BASE_BRANCH)
    commit(repo, {**OTHER_FEATURE, ledger: "| current pack | pack 2.19.0 |\n"}, "Merge F-901 (synthetic)")
    commit(worktree, feature, "F-900: the sample feature (synthetic)")

    with pytest.raises(MergeStepStopped, match=re.escape(ledger)):
        merge_step(repo, FEATURE_ID, write_settings(repo))

    assert read(worktree, ledger) == "| current pack | pack 2.21.0 |\n"


# --- Part C: regeneration inside the merge (spec FR-62) -------------------------------------------------------

PART_C_SETTINGS = {**MERGE_SETTINGS, "regenerate": f"{sys.executable} {STAND_IN_MERGE / 'generate.py'}",
                   "seed_record": "seed-record"}


def generation_log(*taken_by: tuple) -> str:
    """The stand-in generator's log: GEN-1, GEN-2... with the pack version and who took each."""
    entries = [{"id": f"GEN-{index}", "packVersion": version, "by": by}
               for index, (version, by) in enumerate(taken_by, start=1)]
    return json.dumps({"entries": entries}, indent=2) + "\n"


def regenerating_features(tmp_path, feature_extra: dict | None = None):
    """two_features for part C: both features took GEN-2 for pack 2.19.0, so their generation logs conflict; the
    laptop has the stand-in driver at the settings' driver path. Returns (repo, worktree, config)."""
    seed = json.dumps({"packVersion": "2.19.0", "generationId": "GEN-2"}) + "\n"
    repo, worktree = make_laptop_repo(tmp_path)
    commit(repo, {**AT_MERGE_BASE, "data/generated/log.json": generation_log(("2.18.0", "F-801"))},
           "base: the merge base (synthetic)")
    git(worktree, "merge", "-q", "--ff-only", BASE_BRANCH)
    commit(repo, {**OTHER_FEATURE, "data/generated/seed.json": seed,
                  "data/generated/log.json": generation_log(("2.18.0", "F-801"), ("2.19.0", "F-901"))},
           "Merge F-901 (synthetic)")
    commit(worktree, {**this_feature(), "data/generated/seed.json": seed,
                      "data/generated/log.json": generation_log(("2.18.0", "F-801"), ("2.19.0", "F-900")),
                      **(feature_extra or {})}, "F-900: the sample feature (synthetic)")
    (repo / "tools").mkdir()
    shutil.copy(STAND_IN_MERGE / "driver.py", repo / "tools" / "sdd.py")
    return repo, worktree, write_settings(repo, PART_C_SETTINGS)


def test_fr62_without_regeneration_a_generated_conflict_stops_the_step(tmp_path):
    repo, worktree, _ = regenerating_features(tmp_path)

    with pytest.raises(MergeStepStopped, match=re.escape("data/generated/log.json")):
        merge_step(repo, FEATURE_ID, write_settings(repo, MERGE_SETTINGS))


def test_fr62_generated_files_take_the_base_copy_and_are_regenerated_in_the_merge_commit(tmp_path):
    repo, worktree, config = regenerating_features(tmp_path)

    report = merge_step(repo, FEATURE_ID, config)

    log = json.loads(read(worktree, "data/generated/log.json"))["entries"]
    assert [entry["id"] for entry in log] == ["GEN-1", "GEN-2", "GEN-3"]
    assert log[1]["by"] == "F-901"                                  # the base's GEN-2; the feature's next is GEN-3
    assert json.loads(read(worktree, "data/generated/seed.json")) == {"packVersion": "2.20.0", "generationId": "GEN-3"}
    merge = git(worktree, "rev-parse", "HEAD^")                     # HEAD is the seed record (below)
    assert len(git(worktree, "log", "-1", "--format=%P", merge).split()) == 2
    assert "data/generated/seed.json" in git(worktree, "diff", "--name-only", f"{merge}^1", merge).splitlines()
    assert "Regenerated" in report and "data/generated/seed.json" in report
    assert git(worktree, "status", "--porcelain") == ""


def test_fr62_the_driver_writes_the_seed_records_after_the_merge_commit(tmp_path):
    repo, worktree, config = regenerating_features(tmp_path)

    report = merge_step(repo, FEATURE_ID, config)

    record = "governance/approvals/900-sample-feature/seed-review-GEN-3.yaml"
    assert git(worktree, "log", "-1", "--format=%s") == "chore(F-900): seed review record under WVR-SEED-01"
    assert git(worktree, "show", "--name-only", "--format=", "HEAD").splitlines() == [record]
    assert f"wrote and committed {record}" in report


def test_fr62_a_refused_seed_stops_the_step_with_the_merge_committed(tmp_path):
    repo, worktree, config = regenerating_features(tmp_path, feature_extra={"data/config/seed-refused": ""})

    with pytest.raises(MergeStepStopped, match="product owner reviews it") as stopped:
        merge_step(repo, FEATURE_ID, config)

    assert len(git(worktree, "log", "-1", "--format=%P").split()) == 2   # HEAD is the merge commit
    assert "merged base" in str(stopped.value)
    assert git(worktree, "status", "--porcelain") == ""


def test_fr62_a_failed_regeneration_takes_the_merge_back(tmp_path):
    repo, worktree, config = regenerating_features(tmp_path, feature_extra={"data/config/generation-fails": ""})
    before = head(worktree)

    with pytest.raises(MergeStepStopped, match="a pack check failed"):
        merge_step(repo, FEATURE_ID, config)

    assert not merge_in_progress(worktree)
    assert git(worktree, "status", "--porcelain") == ""
    assert git(worktree, "rev-parse", "HEAD^") == before                 # the renumbering commit stays


def test_fr62_a_regeneration_that_writes_outside_the_generated_paths_stops_the_step(tmp_path):
    repo, worktree, config = regenerating_features(tmp_path, feature_extra={"data/config/generation-writes-outside": ""})

    with pytest.raises(MergeStepStopped, match=re.escape("docs/stray.md")):
        merge_step(repo, FEATURE_ID, config)

    assert not merge_in_progress(worktree)
    assert git(worktree, "status", "--porcelain") == ""                  # what the generator wrote is gone again


def test_fr62_running_the_regenerating_step_twice_changes_nothing(tmp_path):
    repo, worktree, config = regenerating_features(tmp_path)
    merge_step(repo, FEATURE_ID, config)
    after_first = head(worktree)

    report = merge_step(repo, FEATURE_ID, config)

    assert head(worktree) == after_first
    assert "already" in report


# --- Settings ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("change, message", [
    (lambda settings: settings.pop("approvals"), "missing approvals"),
    (lambda settings: settings.update(extra=1), "unknown key 'extra'"),
    (lambda settings: settings["numbers"][0].update(rule="roman"), "rule 'roman'"),
    (lambda settings: settings["numbers"][1].update(set_as="## section"), "set_as must contain {n} once"),
    (lambda settings: settings["numbers"][2].update(written_as=["RS-{n}-{n}"]), "written_as must contain {n} once"),
    (lambda settings: settings["numbers"][1].update(maybe_as=["§"]), "maybe_as must contain {n} once"),
    (lambda settings: settings.update(seed_record="seed-record"), "seed_record needs regenerate"),
    (lambda settings: settings.update(regenerate=""), "regenerate must be a command"),
    (lambda settings: settings["numbers"][3].pop("set_in"), "missing set_in"),
])
def test_fr61_merge_step_settings_that_could_not_work_are_refused(tmp_path, change, message):
    settings = json.loads(json.dumps(MERGE_SETTINGS))
    change(settings)
    with pytest.raises(ConfigError, match=re.escape(message)):
        write_settings(tmp_path, settings)


def test_fr61_the_repository_settings_list_their_series():
    # Installed into every product: at the engine root the settings are the sample product's and list its four
    # series; in a product (one with .sdd-engine.lock) they are the product's own, so only the form is checked:
    # at least one series, each with a name, a rule and the files it is set in (0.2.1).
    root = FIXTURES.parents[3]
    config = load_config(root / "sdd-cloud.yaml")
    series = config.merge_step["numbers"]
    if (root / ".sdd-engine.lock").is_file():
        assert series and all({"series", "rule", "set_in"} <= set(entry) for entry in series)
    else:
        assert [entry["series"] for entry in series] == [
            "fixture pack version", "architecture sections", "api rules", "routing rules"]


# --- The command --------------------------------------------------------------------------------------------------


def test_fr61_the_command_prints_the_report(tmp_path, monkeypatch, capsys):
    repo, worktree, _ = two_features(tmp_path)
    monkeypatch.chdir(repo)

    assert main(["merge-step", FEATURE_ID]) == 0

    out = capsys.readouterr().out
    assert "record-store rules: 24 to 25" in out
    assert git(worktree, "log", "-1", "--format=%P").count(" ") == 1


def test_fr61_the_command_refuses_a_worktree_with_uncommitted_changes(tmp_path, monkeypatch, capsys):
    repo, worktree, _ = two_features(tmp_path)
    (worktree / "docs/notes.md").write_text("changed, not committed\n")
    before = head(worktree)
    monkeypatch.chdir(repo)

    assert main(["merge-step", FEATURE_ID]) == 1

    assert "uncommitted" in capsys.readouterr().err
    assert head(worktree) == before


def test_fr61_the_command_refuses_a_feature_the_cloud_holds(tmp_path, monkeypatch, capsys):
    repo, worktree, _ = two_features(tmp_path)
    lease = local_lease_copy(repo, FEATURE_ID)
    lease.parent.mkdir(parents=True)
    lease.write_text('{"feature_id": "F-900", "state": "running"}\n')
    before = head(worktree)
    monkeypatch.chdir(repo)

    assert main(["merge-step", FEATURE_ID]) == 1

    assert "cloud" in capsys.readouterr().err
    assert head(worktree) == before
