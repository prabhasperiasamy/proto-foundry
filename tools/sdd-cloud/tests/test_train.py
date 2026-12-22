"""The merge train: several features' code-gate suites at once (spec FR-63; tasks T090, T093, T094).

`sdd-cloud train F-A F-B` builds one throwaway branch per feature, in order (a car): car 1 is F-A with the base merged
in, car 2 is F-B with car 1 merged in, each by the merge step, so F-B's numbers come after F-A's. Seed records in a car
go through the driver's `seed-record --worktree` (the owner's patch). The features' own branches never change. Each
prepared car gets its own gate suite. `--report` says, for each car, whether its result counts for its feature's gate.

The repositories are synthetic. The generator and the driver are the merge step's stand-ins
(fixtures/stand-in-merge); the suites run through the job's entrypoint with the gate suite's stand-in vitest.
"""
import json
import shutil

import pytest
import yaml
from conftest import FIXTURES, MODULE_DIR
from fake_cloud_run import FakeJobRunner
from gitrepo import BASE_BRANCH, FEATURE_ID, git, make_laptop_repo
from test_gate_suite import SUITE_FILES, gate_suite_settings, run_every_task
from test_merge_step import (AT_MERGE_BASE, OTHER_FEATURE, PART_C_SETTINGS, STAND_IN_MERGE, commit, generation_log,
                             this_feature)

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import main
from sdd_cloud.config import ConfigError, load_config
from sdd_cloud.layout import local_lease_copy
from sdd_cloud.train import TrainRefused, start_train, train_report

OTHER_ID = "F-901"        # took pack 2.19.0, section 22, RS-24 and R10, like F-900: they collide
THIRD_ID = "F-902"        # touches nothing the others touch
SEED_RECORD = "governance/approvals/900-sample-feature/seed-review-GEN-3.yaml"


def seed(version: str, generation: str) -> str:
    return json.dumps({"packVersion": version, "generationId": generation}) + "\n"


def write_train_settings(repo, train: dict | None = None, merge_step: dict | None = None):
    """sdd-cloud.yaml: the round-trip fixture's settings, the merge step's part C settings, a gate suite of 2 shards
    and a train of at most 3 cars."""
    text = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text()
    settings = {"merge_step": merge_step or PART_C_SETTINGS, "gate_suite": gate_suite_settings(shards=2)}
    if train is not False:
        settings["train"] = train or {"max_cars": 3}
    text += yaml.safe_dump(settings, sort_keys=False, allow_unicode=True)
    (repo / "sdd-cloud.yaml").write_text(text)
    return load_config(repo / "sdd-cloud.yaml")


def feature_worktree(repo, feature_id: str):
    worktree = repo / ".sdd" / "worktrees" / feature_id
    git(repo, "worktree", "add", "-q", "-b", f"sdd/{feature_id}", str(worktree), BASE_BRANCH)
    return worktree


def three_features(tmp_path, other_extra: dict | None = None, feature_extra: dict | None = None):
    """A laptop repository whose base is at pack 2.18.0, with three features built from it: F-901 and F-900 both took
    2.19.0 (and GEN-2), F-902 took nothing. The stand-in driver is the driver. Returns (repo, config)."""
    repo, worktree = make_laptop_repo(tmp_path)
    commit(repo, {**AT_MERGE_BASE, "suite-files.txt": SUITE_FILES,
                  "data/generated/log.json": generation_log(("2.18.0", "F-801"))}, "base: the merge base (synthetic)")
    git(worktree, "merge", "-q", "--ff-only", BASE_BRANCH)
    commit(worktree, {**this_feature(), "data/generated/seed.json": seed("2.19.0", "GEN-2"),
                      "data/generated/log.json": generation_log(("2.18.0", "F-801"), ("2.19.0", "F-900")),
                      **(feature_extra or {})}, "F-900: the sample feature (synthetic)")
    commit(feature_worktree(repo, OTHER_ID),
           {**OTHER_FEATURE, "data/generated/seed.json": seed("2.19.0", "GEN-2"),
            "data/generated/log.json": generation_log(("2.18.0", "F-801"), ("2.19.0", "F-901")), **(other_extra or {})},
           "F-901: another feature (synthetic)")
    commit(feature_worktree(repo, THIRD_ID), {"docs/f902.md": "A third feature's page (synthetic).\n"},
           "F-902: a third feature (synthetic)")
    (repo / "tools").mkdir()
    shutil.copy(STAND_IN_MERGE / "driver.py", repo / "tools" / "sdd.py")
    return repo, write_train_settings(repo)


def heads(repo, *feature_ids: str) -> dict:
    return {feature_id: git(repo, "rev-parse", f"sdd/{feature_id}") for feature_id in feature_ids}


def started(tmp_path, *feature_ids: str, **features):
    """A train of these features. Returns (repo, config, store, runner, the train record)."""
    repo, config = three_features(tmp_path, **features)
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()
    start_train(repo, list(feature_ids), config, store, runner)
    (record,) = (repo / ".sdd" / "coordinator" / "trains").glob("*/train.json")
    return repo, config, store, runner, json.loads(record.read_text())


def car_file(repo, car: dict, name: str) -> str:
    return git(repo, "show", f"{car['branch']}:{name}")


# --- Building the cars ----------------------------------------------------------------------------------------


def test_fr63_the_cars_are_built_in_order_and_the_features_own_branches_never_change(tmp_path):
    repo, config = three_features(tmp_path)
    before = heads(repo, OTHER_ID, FEATURE_ID)
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    said = start_train(repo, [OTHER_ID, FEATURE_ID], config, store, runner)

    (record,) = (repo / ".sdd" / "coordinator" / "trains").glob("*/train.json")
    train = json.loads(record.read_text())
    first, second = train["cars"]
    assert [car["feature"] for car in train["cars"]] == [OTHER_ID, FEATURE_ID]
    assert first["branch"] == f"sdd-train/{train['train']}/1-{OTHER_ID}"
    assert second["branch"] == f"sdd-train/{train['train']}/2-{FEATURE_ID}"
    assert first["head"] == before[OTHER_ID]                       # it already had the base: nothing to merge
    assert git(repo, "merge-base", "--is-ancestor", first["head"], second["head"]) == ""
    assert heads(repo, OTHER_ID, FEATURE_ID) == before              # the features' own branches never change
    assert [car["feature_head"] for car in train["cars"]] == [before[OTHER_ID], before[FEATURE_ID]]
    assert git(repo / ".sdd" / "worktrees" / FEATURE_ID, "status", "--porcelain") == ""
    assert not (repo / ".sdd" / "trains" / train["train"]).exists()    # the cars' folders go once their suites start
    assert f"sdd-cloud train --report {train['train']}" in said     # NFR-15: the next command


def test_fr63_a_later_car_renumbers_after_the_cars_before_it_and_regenerates(tmp_path):
    repo, _, _, _, train = started(tmp_path, OTHER_ID, FEATURE_ID)
    second = train["cars"][1]

    assert json.loads(car_file(repo, second, "data/config/pack.json"))["packVersion"] == "2.20.0"
    assert "RS-25" in car_file(repo, second, "mocks/record-store/SPEC.md")
    log = json.loads(car_file(repo, second, "data/generated/log.json"))["entries"]
    assert [(entry["id"], entry["by"]) for entry in log][:2] == [("GEN-1", "F-801"), ("GEN-2", "F-901")]
    assert log[2]["id"] == "GEN-3" and log[2]["packVersion"] == "2.20.0"
    assert "Renumbered" in second["merge_step"] and "Regenerated" in second["merge_step"]
    assert "Next:" not in second["merge_step"]                      # the train says what comes next, not the step


def test_fr63_seed_records_in_a_car_go_through_the_drivers_seed_record_worktree(tmp_path):
    repo, _, _, _, train = started(tmp_path, OTHER_ID, FEATURE_ID)
    second = train["cars"][1]

    assert git(repo, "log", "-1", "--format=%s", second["branch"]) == "chore(F-900): seed review record under WVR-SEED-01"
    assert git(repo, "show", "--name-only", "--format=", second["branch"]).splitlines() == [SEED_RECORD]
    assert f"wrote and committed {SEED_RECORD}" in second["merge_step"]
    assert git(repo, "ls-tree", "-r", "--name-only", f"sdd/{FEATURE_ID}", "--", SEED_RECORD) == ""


def test_fr63_before_the_driver_patch_a_car_that_needs_seed_records_stops_before_its_suite(tmp_path):
    repo, config = three_features(tmp_path)
    (repo / "driver-before-the-patch").write_text("")
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    said = start_train(repo, [OTHER_ID, FEATURE_ID], config, store, runner)

    assert len(runner.runs) == 1                                     # car 1 runs; car 2 waits for the patch
    assert "seed-record-worktree.patch" in said and "car 2" in said


def test_fr63_the_train_stops_building_at_the_first_car_the_merge_step_cannot_prepare(tmp_path):
    clash = {"docs/notes.md": "Each feature wrote its own line here (synthetic): F-901.\n"}
    repo, config = three_features(tmp_path, other_extra=clash,
                                  feature_extra={"docs/notes.md": "Each feature wrote its own line here: F-900.\n"})
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    said = start_train(repo, [OTHER_ID, FEATURE_ID, THIRD_ID], config, store, runner)

    (record,) = (repo / ".sdd" / "coordinator" / "trains").glob("*/train.json")
    first, second, third = json.loads(record.read_text())["cars"]
    assert first["suite"] and not second.get("suite") and not third.get("suite")
    assert "docs/notes.md" in second["stopped"]
    assert "car 2" in third["stopped"]
    assert len(runner.runs) == 1
    assert "docs/notes.md" in said


def test_fr63_each_prepared_car_gets_its_own_gate_suite_on_its_own_branch(tmp_path):
    repo, _, store, runner, train = started(tmp_path, OTHER_ID, FEATURE_ID, THIRD_ID)

    assert [run["job"] for run in runner.runs] == ["sdd-gate-suite"] * 3
    for car, run in zip(train["cars"], runner.runs):
        suite = run["overrides"]["SDD_GATE_SUITE"]
        request = json.loads(store.read(f"gate-suite/{suite}/request.json")[0])
        assert car["suite"] == suite and suite.startswith(f"{car['feature']}-")
        assert (request["feature"], request["branch"], request["head"]) == (car["feature"], car["branch"], car["head"])
        assert request["train"] == {"train": train["train"], "car": car["number"],
                                    "features": [OTHER_ID, FEATURE_ID, THIRD_ID]}


@pytest.mark.parametrize("feature_ids, refusal", [
    ([FEATURE_ID], "at least two"),
    ([OTHER_ID, FEATURE_ID, THIRD_ID, "F-903"], "at most 3"),
    ([FEATURE_ID, FEATURE_ID], "twice"),
    ([FEATURE_ID, "F-999"], "sdd/F-999"),
])
def test_fr63_a_train_that_cannot_work_is_refused_before_anything_is_built(tmp_path, feature_ids, refusal):
    repo, config = three_features(tmp_path)
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    with pytest.raises(TrainRefused, match=refusal):
        start_train(repo, feature_ids, config, store, runner)

    assert runner.runs == [] and git(repo, "branch", "--list", "sdd-train/*") == ""


def test_fr63_a_feature_the_cloud_holds_is_refused(tmp_path):
    repo, config = three_features(tmp_path)
    lease = local_lease_copy(repo, OTHER_ID)
    lease.parent.mkdir(parents=True)
    lease.write_text('{"feature_id": "F-901", "state": "running"}\n')

    with pytest.raises(TrainRefused, match="sdd-cloud pull F-901"):
        start_train(repo, [OTHER_ID, FEATURE_ID], config, FolderObjectStore(tmp_path / "bucket"), FakeJobRunner())


def test_fr63_a_train_needs_its_settings_and_the_regenerating_merge_step(tmp_path):
    repo, _ = three_features(tmp_path)
    store, runner = FolderObjectStore(tmp_path / "bucket"), FakeJobRunner()

    with pytest.raises(TrainRefused, match="no train settings"):
        start_train(repo, [OTHER_ID, FEATURE_ID], write_train_settings(repo, train=False), store, runner)
    without_regeneration = {key: value for key, value in PART_C_SETTINGS.items()
                            if key not in ("regenerate", "seed_record")}
    with pytest.raises(TrainRefused, match="regenerate"):
        start_train(repo, [OTHER_ID, FEATURE_ID], write_train_settings(repo, merge_step=without_regeneration),
                    store, runner)


@pytest.mark.parametrize("train, refusal", [
    ({"max_cars": 1}, "max_cars"),
    ({"max_cars": "three"}, "max_cars"),
    ({"max_cars": 3, "speed": "fast"}, "unknown key 'speed'"),
    ({"max_cars": 3, "link": "node_modules"}, "link"),
])
def test_fr63_train_settings_that_could_not_work_are_refused(tmp_path, train, refusal):
    repo, _ = make_laptop_repo(tmp_path)

    with pytest.raises(ConfigError, match=refusal):
        write_train_settings(repo, train=train)


def test_fr63_a_linked_folder_the_checkout_does_not_have_is_refused(tmp_path):
    repo, _ = three_features(tmp_path)
    config = write_train_settings(repo, train={"max_cars": 3, "link": ["node_modules"]})

    with pytest.raises(TrainRefused, match="node_modules"):
        start_train(repo, [OTHER_ID, FEATURE_ID], config, FolderObjectStore(tmp_path / "bucket"), FakeJobRunner())


# --- The report: which cars count -----------------------------------------------------------------------------


def finished(tmp_path, *feature_ids: str, **features):
    """A train whose suites have run every task. Returns (repo, config, store, the train record)."""
    repo, config, store, _, train = started(tmp_path, *feature_ids, **features)
    for car in train["cars"]:
        (tmp_path / car["feature"]).mkdir()
        run_every_task(tmp_path / car["feature"], store, car["suite"])
    return repo, config, store, train


def lines_for(report: str, car: int) -> str:
    """The report's lines for one car: from its 'car N' line to the next car's."""
    found, keep = [], False
    for line in report.splitlines():
        if line.startswith("car "):
            keep = line.startswith(f"car {car} ")
        if keep:
            found.append(line)
    return "\n".join(found)


def test_fr63_a_passed_car_counts_while_nothing_it_rests_on_has_changed(tmp_path):
    repo, config, store, train = finished(tmp_path, OTHER_ID, FEATURE_ID)

    report = train_report(repo, train["train"], config, store, statuses={})

    for number, car in enumerate(train["cars"], start=1):
        assert "passed" in lines_for(report, number)
        assert f"counts for {car['feature']}'s pr gate" in lines_for(report, number)
        assert car["suite"] in lines_for(report, number)
    written = (repo / ".sdd" / "coordinator" / "trains" / train["train"] / "report.md").read_text()
    assert written.startswith(report + "\n")
    assert "### Car 2, F-900" in written and "pack version: 2.19.0 to 2.20.0" in written   # the merge step's account


def test_fr63_a_rejected_earlier_feature_voids_the_cars_after_it(tmp_path):
    repo, config, store, train = finished(tmp_path, OTHER_ID, FEATURE_ID)

    report = train_report(repo, train["train"], config, store,
                          statuses={OTHER_ID: {"id": OTHER_ID, "status": "rejected", "detail": "pr"}})

    assert "counts for F-901's pr gate" in lines_for(report, 1)
    second = lines_for(report, 2)
    assert "does not count" in second and "F-901 was rejected" in second
    assert f"sdd-cloud gate-suite {FEATURE_ID}" in second                # run again on its own


def test_fr63_an_earlier_feature_that_changed_without_merging_voids_the_cars_after_it(tmp_path):
    repo, config, store, train = finished(tmp_path, OTHER_ID, FEATURE_ID)
    commit(repo / ".sdd" / "worktrees" / OTHER_ID, {"docs/f901-fix.md": "A fix after the train (synthetic).\n"},
           "F-901: a fix after the train (synthetic)")

    report = train_report(repo, train["train"], config, store, statuses={})

    assert "does not count" in lines_for(report, 1) and "F-901 has changed since the train" in lines_for(report, 1)
    assert "does not count" in lines_for(report, 2) and "F-901 has changed since the train" in lines_for(report, 2)


def test_fr63_an_earlier_feature_merged_into_the_base_keeps_the_cars_after_it(tmp_path):
    repo, config, store, train = finished(tmp_path, OTHER_ID, FEATURE_ID)
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge F-901 (synthetic)", f"sdd/{OTHER_ID}")

    report = train_report(repo, train["train"], config, store, statuses={OTHER_ID: {"status": "replanning"}})

    assert "counts for F-900's pr gate" in lines_for(report, 2)


def test_fr63_a_car_whose_own_feature_changed_does_not_count(tmp_path):
    repo, config, store, train = finished(tmp_path, OTHER_ID, FEATURE_ID)
    commit(repo / ".sdd" / "worktrees" / FEATURE_ID, {"docs/f900-fix.md": "A fix after the train (synthetic).\n"},
           "F-900: a fix after the train (synthetic)")

    report = train_report(repo, train["train"], config, store, statuses={})

    assert "counts for F-901's pr gate" in lines_for(report, 1)
    assert "F-900 has changed since the train" in lines_for(report, 2)


def test_fr63_a_failed_or_unfinished_suite_never_counts(tmp_path):
    failing = {"suite-files.txt": SUITE_FILES.replace("tests/e.test.ts passed", "tests/e.test.ts failed")}
    repo, config, store, _, train = started(tmp_path, OTHER_ID, FEATURE_ID, feature_extra=failing)
    (tmp_path / "second").mkdir()
    run_every_task(tmp_path / "second", store, train["cars"][1]["suite"])

    report = train_report(repo, train["train"], config, store, statuses={})

    assert "running" in lines_for(report, 1) and "try again after" in lines_for(report, 1)   # just sent (T099)
    assert "counts" not in lines_for(report, 1)
    assert "failed" in lines_for(report, 2) and "counts" not in lines_for(report, 2)


def test_fr63_the_report_names_a_car_that_was_not_built(tmp_path):
    repo, config = three_features(tmp_path)
    (repo / "driver-before-the-patch").write_text("")
    store = FolderObjectStore(tmp_path / "bucket")
    start_train(repo, [OTHER_ID, FEATURE_ID], config, store, FakeJobRunner())
    (record,) = (repo / ".sdd" / "coordinator" / "trains").glob("*/train.json")

    report = train_report(repo, None, config, store, statuses={})   # no train named: the newest

    assert "not built" in lines_for(report, 2) and "seed-record-worktree.patch" in lines_for(report, 2)
    assert json.loads(record.read_text())["train"] in report


# --- The command line -----------------------------------------------------------------------------------------


def test_fr63_the_train_command_starts_and_reports(tmp_path, monkeypatch):
    repo, _ = three_features(tmp_path)
    runner = FakeJobRunner()
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))
    monkeypatch.setattr("sdd_cloud.cli.open_runner", lambda region: runner)
    (repo / "stand-in-status.json").write_text(json.dumps([{"id": OTHER_ID, "status": "rejected", "detail": "pr"}]))

    assert main(["train", OTHER_ID, FEATURE_ID]) == 0
    assert len(runner.runs) == 2
    assert main(["train", "--report"]) == 0          # the driver's status says F-901 was rejected

    (written,) = (repo / ".sdd" / "coordinator" / "trains").glob("*/report.md")
    assert "F-901 was rejected" in written.read_text()


def test_fr63_the_train_command_refuses_without_features(tmp_path, monkeypatch, capsys):
    repo, _ = three_features(tmp_path)
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SDD_CLOUD_FOLDER", str(tmp_path / "bucket"))

    assert main(["train"]) != 0
    assert "at least two" in capsys.readouterr().err


def test_fr63_the_repository_settings_have_a_train():
    config = load_config(MODULE_DIR.parent.parent / "sdd-cloud.yaml")

    # 2 cars since T080 (22 Dec 2026): 3 suites at once need 216 vCPU, over the owner's 200 vCPU quota.
    assert config.train["max_cars"] == 2 and config.train["link"] == ["node_modules"]
    assert config.vcpu == {"max": 200, "heavy": 8, "light": 2}
