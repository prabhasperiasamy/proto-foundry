"""Read and check sdd-cloud.yaml, the one file of repository settings (spec FR-53, NFR-05).

Everything specific to a repository lives in that file (plan section 3, ADR-SDDC-12). This module
turns it into a CloudConfig, fills in the plan's defaults, and refuses a file it cannot trust with a
message that says what to fix.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from sdd_cloud.vcpu import DEFAULT_SIZES, budget_of

REQUIRED_KEYS = ("base_branch", "driver", "manifest", "region", "driver_inputs",
                 "worktree_ignored_keep", "stage_classes")
OPTIONAL_KEYS = ("snapshot_exclude", "timeouts", "slots", "records", "nightly", "coordination",
                 "laptop_only", "gate_suite", "merge_step", "train", "bucket_prefix",
                 "auto_start", "retry", "github", "vcpu", "browser_channel_env")
# Keys that existed once and did nothing; the settings refuse them so a product does not keep a promise the
# image never kept. The value says what to do instead.
RETIRED_KEYS = {
    "image_extra_tools": "no code ever acted on it: the image's Dockerfile decides what is installed, and the one "
                         "image a foundry runs is built from the engine (0.2.2). Delete the line; a tool a product's "
                         "checks need is an engine change (docs/onboarding.md, the image).",
}

# The engine (proposal step 4): the environment variable the product's browser tests read to pick a browser
# channel. The job removes it so the tests run in Playwright's Chromium (spec Q14, FR-57); the laptop
# pictures check names it. The first product's variable carried its own prefix; the module no longer knows any name.
ENV_NAME_PATTERN = re.compile(r"^[A-Z_][A-Z0-9_]*$")

# Defaults from plan section 3 (PROPOSAL values the owner accepted under spec Q11).
DEFAULT_TIMEOUTS = {"heavy": "24h", "light": "6h"}
DEFAULT_SLOTS = {"total": 3, "heavy": 2}
DEFAULT_COORDINATION = {"mode": "draft", "features_from": None, "wave_approvals": False,   # phase 7, FR-84
                        "overdue_minutes": 30}   # ENG-01, ENG1-FR-05: a gate waiting longer is an incident; 0 turns it off

# Phase 6, SC-11: a repository sharing the bucket keeps its objects under repos/<bucket_prefix>/. The name is
# one folder: lower-case letters, digits and hyphens, so it can never reach another repository's folder.
BUCKET_PREFIX_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")

# Phase 6, FR-71: automatic starts, off by default. max_running caps how many features the starter keeps
# running; it has no default, so turning automatic starts on always says how many.
DEFAULT_AUTO_START = {"enabled": False, "waves": [], "max_running": None}

# Phase 6, FR-73: retries, off by default. `failed` is how many times a failed step is sent again (at
# most once); `usage_limit` says whether a run stopped by a usage limit is sent again once it resets.
DEFAULT_RETRY = {"failed": 0, "usage_limit": False}

# Spec NFR-05: every resource is in an Australian region.
AUSTRALIAN_REGION_PREFIX = "australia-"

SECONDS_PER_UNIT = {"h": 3600, "m": 60}

# Spec FR-59: the gate suite's settings, and the placeholders the job fills in each command.
GATE_SUITE_KEYS = ("shards", "setup", "unit", "browser", "browser_folder", "browser_always")
GATE_SUITE_OPTIONAL_KEYS = ("deadline_minutes", "extra_branches", "balance", "known_cloud_failures")
GATE_SUITE_PLACEHOLDERS = {"unit": ("{shard}", "{shards}", "{report}"), "browser": ("{specs}",)}
DURATION_PATTERN = re.compile(r"^(\d+)([hm])$")

# Spec FR-61: the merge step's settings, and each numbered series in its `numbers` list. {n} marks where the
# number is in each pattern. An integer series counts up by one (RS-24, RS-25); a minor series is a version
# x.y.z whose minor part counts up (2.19.0, 2.20.0).
MERGE_STEP_KEYS = ("never_rewrite", "generated", "approvals", "stop_for", "numbers")
# Spec FR-62: the command that rebuilds the generated paths, and the driver command that records version-only seeds.
MERGE_STEP_OPTIONAL_KEYS = ("regenerate", "seed_record")
# Spec FR-63: the merge train. max_cars bounds how many gate suites run at once (the CPU quota); link names
# folders of the main checkout each car's folder borrows (node_modules, for the regenerate command).
TRAIN_KEYS = ("max_cars",)
# T080: the Cloud Run vCPU budget (sdd_cloud/vcpu.py). max is the project's Cloud Run CPU quota in the region;
# heavy and light are Terraform's heavy_cpu and light_cpu, and must say the same numbers.
VCPU_KEYS = ("max",)
VCPU_OPTIONAL_KEYS = ("heavy", "light")
TRAIN_OPTIONAL_KEYS = ("link",)
SERIES_KEYS = ("series", "rule", "set_in", "set_as", "written_as")
SERIES_OPTIONAL_KEYS = ("last_taken_as", "maybe_as")
NUMBER_RULES = ("integer", "minor")


class ConfigError(ValueError):
    """sdd-cloud.yaml is missing, malformed, or breaks a rule. The message says how to fix it."""


@dataclass(frozen=True)
class CloudConfig:
    """The repository settings, checked, with defaults applied."""
    base_branch: str
    driver: str
    manifest: str
    region: str
    driver_inputs: list
    worktree_ignored_keep: list
    heavy_stages: list
    light_stages: list
    snapshot_exclude: list
    timeout_seconds: dict
    slots: dict
    records: list
    nightly: dict | None
    coordination: dict
    laptop_only: list
    gate_suite: dict | None
    merge_step: dict | None
    train: dict | None = None
    bucket_prefix: str = ""   # empty: the bucket's own keys, as before phase 6
    auto_start: dict | None = None   # read_auto_start fills it; None only in a CloudConfig built by hand
    retry: dict | None = None        # read_retry fills it; None only in a CloudConfig built by hand
    github: dict | None = None       # phase 7, FR-89: the GitHub App the coordinator pushes as (T164)
    vcpu: dict | None = None         # T080: the Cloud Run vCPU budget; None counts nothing, as before
    browser_channel_env: str | None = None   # the engine: the product's browser channel variable; None removes nothing


def load_config(path: Path) -> CloudConfig:
    """Read sdd-cloud.yaml at `path` and return it checked. Raises ConfigError on any problem."""
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"no sdd-cloud.yaml at {path}. Write one from tools/sdd-cloud/docs/plan.md section 3.")
    raw = yaml.safe_load(path.read_text()) or {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{path} must be a set of key: value lines.")
    check_keys(raw)
    check_region(raw["region"])
    heavy, light = read_stage_classes(raw["stage_classes"])
    config = CloudConfig(
        base_branch=raw["base_branch"],
        driver=raw["driver"],
        manifest=raw["manifest"],
        region=raw["region"],
        driver_inputs=list(raw["driver_inputs"]),
        worktree_ignored_keep=list(raw["worktree_ignored_keep"]),
        heavy_stages=heavy,
        light_stages=light,
        snapshot_exclude=list(raw.get("snapshot_exclude") or []),
        timeout_seconds=read_timeouts(raw.get("timeouts") or DEFAULT_TIMEOUTS),
        slots={**DEFAULT_SLOTS, **(raw.get("slots") or {})},
        records=list(raw.get("records") or []),
        nightly=read_nightly(raw.get("nightly")),
        coordination=read_coordination(raw.get("coordination")),
        laptop_only=list(raw.get("laptop_only") or []),
        gate_suite=read_gate_suite(raw.get("gate_suite")),
        merge_step=read_merge_step(raw.get("merge_step")),
        train=read_train(raw.get("train")),
        bucket_prefix=read_bucket_prefix(raw.get("bucket_prefix")),
        auto_start=read_auto_start(raw.get("auto_start")),
        retry=read_retry(raw.get("retry")),
        github=read_github(raw.get("github")),
        vcpu=read_vcpu(raw.get("vcpu")),
        browser_channel_env=read_browser_channel_env(raw.get("browser_channel_env")),
    )
    check_vcpu_fits(config)
    return config


def read_browser_channel_env(name) -> str | None:
    """An environment variable name, or None when the key is absent."""
    if name is None:
        return None
    if not isinstance(name, str) or not ENV_NAME_PATTERN.match(name):
        raise ConfigError(f"browser_channel_env is '{name}': it must be an environment variable name, upper-case "
                          "letters, digits and underscores, such as MY_BROWSER_CHANNEL, or be left out.")
    return name


def check_keys(raw: dict) -> None:
    """Refuse a missing required key and any key the plan does not define (a misspelling would
    otherwise be ignored silently)."""
    for key in REQUIRED_KEYS:
        if key not in raw:
            raise ConfigError(f"sdd-cloud.yaml is missing the key '{key}'. Add it (plan section 3).")
    for key, reason in RETIRED_KEYS.items():
        if key in raw:
            raise ConfigError(f"sdd-cloud.yaml has '{key}', a retired key: {reason}")
    for key in raw:
        if key not in REQUIRED_KEYS and key not in OPTIONAL_KEYS:
            raise ConfigError(f"sdd-cloud.yaml has an unknown key '{key}'. Remove it or fix its spelling.")


def read_bucket_prefix(name) -> str:
    """Phase 6, SC-11: the repository's folder name in a shared bucket, or "" for none."""
    if name is None or name == "":
        return ""
    if not isinstance(name, str) or not BUCKET_PREFIX_PATTERN.match(name):
        raise ConfigError(f"bucket_prefix '{name}' is not a plain name. Use up to 40 lower-case letters, digits "
                          "and hyphens, starting with a letter or digit (for example: sample-repo).")
    return name


def read_nightly(settings):
    """`nightly: {command, schedule, timezone, deadline_minutes}` (FR-40; 0.3.1 for the deadline): the job
    stops the command after deadline_minutes and stores the stop as a failed result. Unset, the deadline is
    the task timeout less ten minutes."""
    if settings is None:
        return None
    if not isinstance(settings, dict):
        raise ConfigError("nightly is a map: command, schedule, timezone and, if wanted, deadline_minutes.")
    minutes = settings.get("deadline_minutes")
    if minutes is not None and (isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or minutes <= 0):
        raise ConfigError("nightly.deadline_minutes is a number of minutes above 0: the job stops the suite there and "
                          "stores the stop as a failed result. Leave it out for the task timeout less ten minutes.")
    return settings


def read_coordination(settings) -> dict:
    """`coordination: {mode, features_from, wave_approvals}`, with the defaults. Two approvals per
    wave (phase 7, FR-84) are off by default, and need delegated mode: the cloud decides a wave's
    gates itself."""
    coordination = {**DEFAULT_COORDINATION, **(settings or {})}
    if not isinstance(coordination["wave_approvals"], bool):
        raise ConfigError("coordination.wave_approvals is true or false.")
    if coordination["wave_approvals"] and coordination.get("mode") != "delegated":
        raise ConfigError("coordination.wave_approvals needs coordination.mode: delegated, because the cloud "
                          "decides a wave's gates itself.")
    minutes = coordination["overdue_minutes"]
    if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes < 0:
        raise ConfigError("coordination.overdue_minutes is a whole number of minutes, 0 or more (0 turns the "
                          "gate-overdue incident off). The pass raises the incident for a gate waiting longer.")
    return coordination


def read_auto_start(settings) -> dict:
    """Phase 6, FR-71: `auto_start: {enabled, waves, max_running}`, checked, with the defaults."""
    if settings is None:
        return dict(DEFAULT_AUTO_START)
    if not isinstance(settings, dict) or set(settings) - set(DEFAULT_AUTO_START):
        raise ConfigError("auto_start takes only enabled, waves and max_running, for example "
                          "{enabled: true, waves: [W2], max_running: 2}.")
    merged = {**DEFAULT_AUTO_START, **settings}
    if not isinstance(merged["enabled"], bool):
        raise ConfigError("auto_start.enabled is true or false.")
    if not isinstance(merged["waves"], list) or not all(isinstance(wave, str) for wave in merged["waves"]):
        raise ConfigError("auto_start.waves is a list of wave ids, for example [W2].")
    cap = merged["max_running"]
    if merged["enabled"] and (not isinstance(cap, int) or isinstance(cap, bool) or cap < 1):
        raise ConfigError("auto_start.max_running must be 1 or more when automatic starts are on: it caps "
                          "how many features the cloud keeps running by itself (spec SC-14).")
    return merged


def read_retry(settings) -> dict:
    """Phase 6, FR-73: `retry: {failed, usage_limit}`, checked, with the defaults (off)."""
    if settings is None:
        return dict(DEFAULT_RETRY)
    if not isinstance(settings, dict) or set(settings) - set(DEFAULT_RETRY):
        raise ConfigError("retry takes only failed and usage_limit, for example {failed: 1, usage_limit: true}.")
    merged = {**DEFAULT_RETRY, **settings}
    # type() rather than isinstance(): YAML gives true as a bool and 1.0 as a float, and both equal 1.
    if type(merged["failed"]) is not int or merged["failed"] not in (0, 1):
        raise ConfigError("retry.failed is 0 or 1: a failed step is sent again at most once (spec FR-73).")
    if not isinstance(merged["usage_limit"], bool):
        raise ConfigError("retry.usage_limit is true or false.")
    return merged


def check_region(region: str) -> None:
    """Spec NFR-05: refuse a region outside Australia before anything is uploaded or started."""
    if not str(region).startswith(AUSTRALIAN_REGION_PREFIX):
        raise ConfigError(f"region '{region}' is outside Australia. Use an australia-* region (spec NFR-05).")


def read_stage_classes(classes: dict) -> tuple[list, list]:
    """Return the heavy and light stage lists. A stage may be in one class only, because the
    class decides which job (and which size) runs it (ADR-SDDC-06)."""
    heavy = list(classes.get("heavy") or [])
    light = list(classes.get("light") or [])
    for stage in heavy:
        if stage in light:
            raise ConfigError(f"'{stage}' is in both stage_classes.heavy and stage_classes.light. Put it in one.")
    return heavy, light


def read_timeouts(timeouts: dict) -> dict:
    """Turn {'heavy': '24h', 'light': '90m'} into seconds per class."""
    merged = {**DEFAULT_TIMEOUTS, **timeouts}
    return {stage_class: duration_seconds(text) for stage_class, text in merged.items()}


def duration_seconds(text: str) -> int:
    """'24h' -> 86400, '90m' -> 5400. Hours and minutes only, to keep the file easy to read."""
    match = DURATION_PATTERN.match(str(text))
    if not match:
        raise ConfigError(f"timeout '{text}' is not a number followed by h or m (for example 24h or 90m).")
    return int(match.group(1)) * SECONDS_PER_UNIT[match.group(2)]


def read_gate_suite(settings: dict | None) -> dict | None:
    """Spec FR-59: the gate suite's shard count and commands, or None when the file has none. Refuses
    settings that could not work, so a mistake shows before a suite is sent, not in the job."""
    if settings is None:
        return None
    missing = [key for key in GATE_SUITE_KEYS if key not in settings]
    if missing:
        raise ConfigError(f"gate_suite in sdd-cloud.yaml is missing {', '.join(missing)}. Add it (spec FR-59).")
    unknown = [key for key in settings if key not in GATE_SUITE_KEYS + GATE_SUITE_OPTIONAL_KEYS]
    if unknown:
        raise ConfigError(f"gate_suite in sdd-cloud.yaml has an unknown key '{unknown[0]}'. Remove it or fix its spelling.")
    shards = settings["shards"]
    if isinstance(shards, bool) or not isinstance(shards, int) or shards < 1:
        raise ConfigError(f"gate_suite shards is '{shards}': it must be a whole number, 1 or more.")
    for key, placeholders in GATE_SUITE_PLACEHOLDERS.items():
        absent = [placeholder for placeholder in placeholders if placeholder not in str(settings[key])]
        if absent:
            raise ConfigError(f"gate_suite {key} must contain {', '.join(absent)}, which the job fills in.")
    deadline = settings.get("deadline_minutes")
    if deadline is not None and (isinstance(deadline, bool) or not isinstance(deadline, (int, float)) or deadline <= 0):
        raise ConfigError(f"gate_suite deadline_minutes is '{deadline}': it must be a number of minutes above 0, "
                          "under the job's timeout (T097).")
    if settings.get("balance", "time") != "time":
        raise ConfigError(f"gate_suite balance is '{settings['balance']}': the one way is time (T100), or leave it out "
                          "for vitest's own split.")
    known = settings.get("known_cloud_failures", [])
    if not isinstance(known, list) or not all(isinstance(item, dict) and set(item) == {"file", "why"}
                                              and all(str(value).strip() for value in item.values()) for item in known):
        raise ConfigError("gate_suite known_cloud_failures must be a list of {file, why}: the test file, and why it "
                          "fails only in the cloud job (T101).")
    extra = settings.get("extra_branches", [])
    if not isinstance(extra, list) or not all(isinstance(name, str) and name.strip() for name in extra):
        raise ConfigError("gate_suite extra_branches must be a list of branch names, such as [main] (T098).")
    return {**settings, "browser_always": list(settings["browser_always"]), "extra_branches": list(extra)}


def read_merge_step(settings: dict | None) -> dict | None:
    """Spec FR-61: the merge step's settings, or None when the file has none. Refuses settings that could not
    work, so a mistake shows before the step changes a branch."""
    if settings is None:
        return None
    check_known_keys("merge_step", settings, MERGE_STEP_KEYS, MERGE_STEP_KEYS + MERGE_STEP_OPTIONAL_KEYS)
    if "regenerate" in settings and not str(settings["regenerate"] or "").strip():
        raise ConfigError("merge_step regenerate must be a command, such as npm run generate (spec FR-62).")
    if "seed_record" in settings and "regenerate" not in settings:
        raise ConfigError("merge_step seed_record needs regenerate: seed records follow a regeneration (spec FR-62).")
    for series in settings["numbers"]:
        check_series(series)
    return settings


GITHUB_KEYS = ("app_id", "installation_id", "repository")
GITHUB_REPOSITORY = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")


def read_github(settings: dict | None) -> dict | None:
    """Phase 7, FR-89: the GitHub App the coordinator pushes `sdd/` branches as (runbook 10.1), or None.
    Its two numbers and the repository's name are not secrets; the app's key is in Secret Manager."""
    if settings is None:
        return None
    check_known_keys("github", settings, GITHUB_KEYS, GITHUB_KEYS)
    for key in ("app_id", "installation_id"):
        value = settings[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ConfigError(f"github {key} is '{value}': it must be the number GitHub shows (runbook 10.1).")
    if not isinstance(settings["repository"], str) or not GITHUB_REPOSITORY.match(settings["repository"]):
        raise ConfigError(f"github repository is '{settings['repository']}': it must be owner/name, as in the "
                          "repository's address on GitHub.")
    return {key: settings[key] for key in GITHUB_KEYS}


def read_train(settings: dict | None) -> dict | None:
    """Spec FR-63: the merge train's settings, or None when the file has none."""
    if settings is None:
        return None
    check_known_keys("train", settings, TRAIN_KEYS, TRAIN_KEYS + TRAIN_OPTIONAL_KEYS)
    cars = settings["max_cars"]
    if isinstance(cars, bool) or not isinstance(cars, int) or cars < 2:
        raise ConfigError(f"train max_cars is '{cars}': it must be a whole number, 2 or more (spec FR-63).")
    link = settings.get("link", [])
    if not isinstance(link, list) or not all(isinstance(path, str) and path for path in link):
        raise ConfigError("train link must be a list of folders in the main checkout, such as [node_modules].")
    return {"max_cars": cars, "link": list(link)}


def read_vcpu(settings: dict | None) -> dict | None:
    """T080: the vCPU budget's settings, with Terraform's default job sizes where none are given, or None."""
    if settings is None:
        return None
    if not isinstance(settings, dict):
        raise ConfigError("vcpu must be a set of keys, such as {max: 200}.")
    check_known_keys("vcpu", settings, VCPU_KEYS, VCPU_KEYS + VCPU_OPTIONAL_KEYS)
    vcpu = {**DEFAULT_SIZES, **settings}
    for key in ("max", "heavy", "light"):
        value = vcpu[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ConfigError(f"vcpu {key} is '{value}': it must be a whole number of vCPU, 1 or more (T080).")
    return {"max": vcpu["max"], "heavy": vcpu["heavy"], "light": vcpu["light"]}


def check_vcpu_fits(config) -> None:
    """T080: refuse a budget in which the biggest job could never start, or a merge train whose suites, which
    start together, could never run at once."""
    budget = budget_of(config)
    if budget is None:
        return
    most, kept, needs = budget["max"], budget["kept_free"], budget["needs"]
    biggest = max(needs.values())
    if kept + biggest > most:
        what = "one gate suite" if biggest == needs["suite"] else "one heavy stage"
        raise ConfigError(f"vcpu max is {most}: {what} needs {biggest} vCPU and {kept} stay free for a nightly run "
                          "and the dispatcher, so it could never start. Set max to the project's Cloud Run CPU quota "
                          "(runbook section 1, step 9).")
    if config.train and config.gate_suite:
        cars = config.train["max_cars"]
        if cars * needs["suite"] + kept > most:
            fitting = (most - kept) // needs["suite"]
            advice = (f"Set max_cars to {fitting}" if fitting >= 2
                      else "Remove the train settings: two of its gate suites cannot run at once")
            raise ConfigError(f"train max_cars is {cars}: its {cars} gate suites need {cars * needs['suite']} vCPU at "
                              f"once, and {kept} stay free for a nightly run and the dispatcher, but vcpu max is "
                              f"{most}. {advice}.")


def check_known_keys(where: str, settings: dict, required: tuple, allowed: tuple) -> None:
    """Refuse a missing required key and any key not allowed (a misspelling would otherwise be ignored)."""
    missing = [key for key in required if key not in settings]
    if missing:
        raise ConfigError(f"{where} in sdd-cloud.yaml is missing {', '.join(missing)}. Add it (spec FR-61).")
    unknown = [key for key in settings if key not in allowed]
    if unknown:
        raise ConfigError(f"{where} in sdd-cloud.yaml has an unknown key '{unknown[0]}'. "
                          "Remove it or fix its spelling.")


def check_series(series: dict) -> None:
    """One entry of merge_step.numbers: a known rule, and {n} exactly once in each pattern."""
    where = f"merge_step series '{series.get('series', '?')}'"
    check_known_keys(where, series, SERIES_KEYS, SERIES_KEYS + SERIES_OPTIONAL_KEYS)
    if series["rule"] not in NUMBER_RULES:
        raise ConfigError(f"{where} has rule '{series['rule']}': use {' or '.join(NUMBER_RULES)}.")
    patterns = {"set_as": [series["set_as"]], "written_as": list(series["written_as"]),
                "last_taken_as": [series["last_taken_as"]] if "last_taken_as" in series else [],
                "maybe_as": list(series.get("maybe_as") or [])}
    for key, templates in patterns.items():
        if any(str(template).count("{n}") != 1 for template in templates):
            raise ConfigError(f"{where}: {key} must contain {{n}} once, where the number is.")
