"""The merge train: several features' code-gate suites at once (spec FR-63; tasks T090 to T095).

`sdd-cloud train F-A F-B F-C`, on the laptop, builds one throwaway branch per feature, in the order they would merge
(a car, `sdd-train/<train>/<n>-F-NNN`). Car 1 is F-A's head with the base merged in; each later car is its feature's
head with the car before it merged in. Each is done by the merge step (FR-61, FR-62), in a folder of its own under
`.sdd/trains/`, so a later feature's numbers come after the earlier features', and its generated files and seed
records are what that combination gives. The driver writes the seed records (`seed-record --worktree`, the owner's
patch). The features' own branches and worktrees never change. Then one gate suite per car starts (FR-59); Cloud Run
runs them in parallel.

Each feature still gets its own gate decision. `sdd-cloud train --report` says, for each car, whether its result
counts for that decision: only while what it tested still stands (see `void_reasons`).
"""
from __future__ import annotations

import datetime as dt
import json
import secrets
from pathlib import Path

from sdd_cloud.gate_suite import send_suite, suite_report
from sdd_cloud.gitops import GitError, is_ancestor, run_git
from sdd_cloud.layout import feature_branch, local_lease_copy
from sdd_cloud.merge_step import MergeStepStopped, merge_into

TRAIN_BRANCHES = "sdd-train"                                  # refs/heads/sdd-train/<train>/<n>-F-NNN
CARS_FOLDER = Path(".sdd") / "trains"                         # each car's folder while it is built
RECORDS_FOLDER = Path(".sdd") / "coordinator" / "trains"      # train.json and report.md, one folder per train
DRIVER_PATCH = "tools/sdd-cloud/docs/proposals/seed-record-worktree.patch"


class TrainRefused(Exception):
    """The train cannot start, or there is no such train. The message says what to do instead."""


# --- Starting a train -------------------------------------------------------------------------------------------


def start_train(repo: Path, feature_ids: list, config, store, runner) -> str:
    """Build the cars, start a gate suite on each car that was built, and keep the train record. Returns what it
    did and the next command (NFR-15)."""
    repo = Path(repo)
    check_train(repo, feature_ids, config)
    train_id = new_train_id()
    train = {"train": train_id, "base_branch": config.base_branch,
             "base_head": run_git(repo, "rev-parse", f"refs/heads/{config.base_branch}"),
             "features": list(feature_ids), "started_at": now_text(),
             "cars": build_cars(repo, train_id, feature_ids, config)}
    write_record(repo, train)
    for car in train["cars"]:
        if car.get("head"):
            car["suite"], _ = send_suite(repo, car["feature"], car["branch"], config, store, runner,
                                         train={"train": train_id, "car": car["number"], "features": list(feature_ids)})
            write_record(repo, train)   # after each, so a failure part way still names the suites started
    return start_text(train)


def check_train(repo: Path, feature_ids: list, config) -> None:
    """Refuse, before anything is built, a train that could not work."""
    settings = config.train
    if settings is None:
        raise TrainRefused("sdd-cloud.yaml has no train settings. Add them (spec FR-63).")
    merge = config.merge_step or {}
    if not merge.get("regenerate") or not merge.get("seed_record"):
        raise TrainRefused("a train needs the merge step's regenerate and seed_record settings (spec FR-62): "
                           "each car regenerates what its combination of features gives.")
    if not config.gate_suite:
        raise TrainRefused("sdd-cloud.yaml has no gate_suite settings, which each car's suite uses (spec FR-59).")
    if len(feature_ids) < 2:
        raise TrainRefused("a train needs at least two features, in the order they would merge: "
                           "sdd-cloud train F-A F-B. For one feature: sdd-cloud gate-suite F-NNN")
    if len(feature_ids) > settings["max_cars"]:
        raise TrainRefused(f"a train holds at most {settings['max_cars']} features (train.max_cars: each car's suite "
                           "takes its own share of the Cloud Run CPU quota).")
    twice = sorted({feature_id for feature_id in feature_ids if feature_ids.count(feature_id) > 1})
    if twice:
        raise TrainRefused(f"{twice[0]} is in the train twice.")
    for feature_id in feature_ids:
        if local_lease_copy(repo, feature_id).exists():
            raise TrainRefused(f"the cloud holds {feature_id}. Bring it back first: sdd-cloud pull {feature_id}")
        if not branch_exists(repo, feature_branch(feature_id)):
            raise TrainRefused(f"there is no branch {feature_branch(feature_id)} here. Start the feature first.")
    for folder in settings["link"]:
        if not (repo / folder).exists():
            raise TrainRefused(f"train.link names {folder}, which this checkout does not have. Install it first "
                               "(npm ci); each car's folder borrows it.")


def branch_exists(repo: Path, branch: str) -> bool:
    try:
        run_git(repo, "rev-parse", "--verify", "-q", f"refs/heads/{branch}")
        return True
    except GitError:
        return False


def new_train_id() -> str:
    """train-<UTC time>-<4 hex>, so trains sort by when they started."""
    return f"train-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%S}-{secrets.token_hex(2)}"


def build_cars(repo: Path, train_id: str, feature_ids: list, config) -> list:
    """One car per feature, in order, each on the car before it. At the first car the merge step cannot prepare, the
    building stops: every later car would rest on it."""
    cars, previous, stopped_at = [], config.base_branch, None
    for number, feature_id in enumerate(feature_ids, start=1):
        car = {"number": number, "feature": feature_id,
               "feature_head": run_git(repo, "rev-parse", f"refs/heads/{feature_branch(feature_id)}"),
               "branch": f"{TRAIN_BRANCHES}/{train_id}/{number}-{feature_id}"}
        if stopped_at:
            car["stopped"] = (f"not built: car {stopped_at['number']} ({stopped_at['feature']}) stopped, and this car "
                              "would rest on it.")
        else:
            build_car(repo, train_id, car, previous, config)
            if car.get("stopped"):
                stopped_at = car
            else:
                previous = car["branch"]
        cars.append(car)
    folder = repo / CARS_FOLDER / train_id
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
    return cars


def build_car(repo: Path, train_id: str, car: dict, previous: str, config) -> None:
    """The car's branch from its feature's head, with `previous` merged in by the merge step, in a folder of its
    own. The folder goes afterwards; the branch stays, for the suite and for a person to look at."""
    folder = repo / CARS_FOLDER / train_id / f"{car['number']}-{car['feature']}"
    run_git(repo, "worktree", "add", "-q", "-b", car["branch"], str(folder), car["feature_head"])
    try:
        for name in config.train["link"]:   # the regenerate command needs the packages (npm run generate)
            (folder / name).symlink_to(repo / name)
        car["merge_step"] = merge_into(repo, folder, car["feature"], car["branch"], previous, config, train_car=True)
        car["head"] = run_git(folder, "rev-parse", "HEAD")
    except MergeStepStopped as stopped:
        car["stopped"] = with_driver_hint(str(stopped))
    finally:
        run_git(repo, "worktree", "remove", "--force", str(folder))


def with_driver_hint(said: str) -> str:
    """Before the owner applies the driver patch, the driver does not know `seed-record --worktree`."""
    if "unrecognized arguments: --worktree" not in said:
        return said
    return (said + "\nThe driver has no `seed-record --worktree` yet, so it cannot record this car's seeds. "
            f"The owner applies {DRIVER_PATCH} (spec FR-63).")


def write_record(repo: Path, train: dict) -> None:
    folder = repo / RECORDS_FOLDER / train["train"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "train.json").write_text(json.dumps(train, indent=2) + "\n")


def start_text(train: dict) -> str:
    lines = [f"train {train['train']}: {' then '.join(train['features'])} on {train['base_branch']} "
             f"at {train['base_head'][:12]}."]
    for car in train["cars"]:
        if car.get("suite"):
            lines.append(f"car {car['number']} {car['feature']}: {car['branch']} at {car['head'][:12]}; "
                         f"gate suite {car['suite']} started.")
        else:
            lines.append(f"car {car['number']} {car['feature']}: no suite.")
            lines += [f"  {line}" for line in car["stopped"].splitlines()]
    lines.append(f"Next, in about 20 minutes: sdd-cloud train --report {train['train']}")
    return "\n".join(lines)


def now_text() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# --- The report: which cars count -------------------------------------------------------------------------------


def train_report(repo: Path, train_id: str | None, config, store, statuses: dict) -> str:
    """Each car's verdict, and whether it counts for its feature's gate. `statuses` is the driver's `sdd status`
    rows by feature id. Writes report.md next to the train record and returns the same text."""
    repo = Path(repo)
    train = read_record(repo, train_id or latest_train(repo))
    lines = [f"train {train['train']}: {' then '.join(train['features'])} on {train['base_branch']} "
             f"at {train['base_head'][:12]}, started {train['started_at']}."]
    for car in train["cars"]:
        lines += car_lines(repo, train, car, store, statuses, config.base_branch)
    written = repo / RECORDS_FOLDER / train["train"] / "report.md"
    lines.append(f"What the merge step did in each car (renumbering, artifacts to re-approve, lines a person "
                 f"checks): {written}")
    text = "\n".join(lines)
    written.write_text(text + "\n" + merge_step_section(train))
    return text


def merge_step_section(train: dict) -> str:
    """For report.md: the merge step's own account of each car that was built."""
    parts = ["", "## What the merge step did in each car", ""]
    for car in train["cars"]:
        if car.get("merge_step"):
            parts += [f"### Car {car['number']}, {car['feature']}", "", car["merge_step"], ""]
    return "\n".join(parts)


def latest_train(repo: Path) -> str:
    """The newest train. Train ids start with the time, so the newest sorts last."""
    trains = sorted(path.parent.name for path in (repo / RECORDS_FOLDER).glob("*/train.json"))
    if not trains:
        raise TrainRefused("there is no train here. Start one: sdd-cloud train F-A F-B")
    return trains[-1]


def read_record(repo: Path, train_id: str) -> dict:
    path = repo / RECORDS_FOLDER / train_id / "train.json"
    if not path.is_file():
        raise TrainRefused(f"there is no train {train_id} here ({RECORDS_FOLDER}).")
    return json.loads(path.read_text())


def car_lines(repo: Path, train: dict, car: dict, store, statuses: dict, base_branch: str) -> list:
    """One car: its suite's verdict, then whether it counts for its feature's pr gate and what to do next."""
    feature, number = car["feature"], car["number"]
    on_its_own = f"sdd-cloud gate-suite {feature} on its own, after its merge step, or a new train"
    if not car.get("suite"):
        return [f"car {number} {feature}: not built, so no suite; it never counts. Next: {on_its_own}.",
                *[f"  {line}" for line in car["stopped"].splitlines()]]
    suite = suite_report(store, car["suite"])
    verdict = suite["verdict"]
    lines = [f"car {number} {feature}: gate suite {car['suite']} {verdict} at {car['head'][:12]} "
             f"({tested_text(train, car)})."]
    void = void_reasons(repo, train, car, statuses, base_branch)
    if void:   # whatever the suite says, or will say
        return lines + [f"  does not count: {'; '.join(void)}. Next: {on_its_own}."]
    if verdict == "failed":
        return lines + [f"  Next: read the failed tests: sdd-cloud gate-suite {feature} --report {car['suite']}"]
    if verdict == "running":
        return lines + [f"  still running: try again after {suite['try_again_after']}: sdd-cloud train --report {train['train']}"]
    if verdict != "passed":
        return lines + [f"  incomplete: a task or file has no result past its time. Next: {on_its_own}."]
    return lines + [f"  counts for {feature}'s pr gate: cite sdd-cloud gate-suite {feature} --report {car['suite']}"]


def tested_text(train: dict, car: dict) -> str:
    earlier = [other["feature"] for other in train["cars"][:car["number"] - 1]]
    return f"{car['feature']} on top of {', '.join(earlier)}" if earlier else f"{car['feature']} with the base merged in"


def void_reasons(repo: Path, train: dict, car: dict, statuses: dict, base_branch: str) -> list:
    """Why a passed car no longer stands for its feature's gate (FR-63). It counts only while:
    - its own feature's head is still the head it tested;
    - no car before it was rejected (the driver's status), since the car then holds code that will not merge;
    - every car before it is merged into the base, or has its head unchanged. A merged car is what this car
      assumed; a changed one is not."""
    reasons = []
    own = feature_head(repo, car["feature"])
    if own is None:
        reasons.append(f"its branch {feature_branch(car['feature'])} is gone")
    elif own != car["feature_head"]:
        reasons.append(f"{car['feature']} has changed since the train")
    for earlier in train["cars"][:car["number"] - 1]:
        status = statuses.get(earlier["feature"]) or {}
        if status.get("status") == "rejected":
            gate = f" at its {status['detail']} gate" if status.get("detail") else ""
            reasons.append(f"{earlier['feature']} was rejected{gate}")
        elif not is_ancestor(repo, earlier["feature_head"], f"refs/heads/{base_branch}") and \
                feature_head(repo, earlier["feature"]) != earlier["feature_head"]:
            reasons.append(f"{earlier['feature']} has changed since the train and is not merged")
    return reasons


def feature_head(repo: Path, feature_id: str) -> str | None:
    try:
        return run_git(repo, "rev-parse", "--verify", "-q", f"refs/heads/{feature_branch(feature_id)}")
    except GitError:
        return None
