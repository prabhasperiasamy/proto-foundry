"""Two approvals per wave: the wave's own branch and base in the bucket (phase 7, package P14; spec
FR-83; plan D24; tasks T156). Later tasks add to it: the end pack (T159, T162), the wave merge (T160)
and the approval commands (T169 to T171).

T159 gathers the wave's assumptions for the end pack (wave_assumptions). T157 adds the pr gate's two extra conditions under wave approvals (FR-87): the design check, and
the gate suite on the feature's head (pr_gate_check).

Under wave approvals, each wave is built on its own branch, sdd/W<n>, which the owner's start
approval makes from the base. The bucket keeps that branch's newest commit, with the driver state
that goes with it, as it keeps the repository's base (ADR-SDDC-17):
- `waves/W<n>/base/<commit>.bundle`: the wave branch;
- `waves/W<n>/state/<commit>.tar.gz`: the driver state at that commit;
- `waves/W<n>/latest.json`: the newest commit, its two files and the wave's approvals. It is
  written last, so it never names a file that is not there yet.
The starter sends a wave's features with this base, so each branches from the wave and merges back
into it, never into the base. The bucket's copy is what the jobs work from; pushes to GitHub are
copies for the owner to follow (D24).
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from sdd_cloud.backends.base import GenerationMismatch, NotFound
from sdd_cloud.dispatch import enqueue_suite
from sdd_cloud.gate_suite import suite_for_head, suite_report, upload_suite
from sdd_cloud.gitops import create_bundle, run_git
from sdd_cloud.layout import (feature_branch, hold_key, suite_wait_key, wave_bundle_key, wave_end_pack_key,
                              wave_latest_key, wave_state_key)
from sdd_cloud.state_of_record import pack_driver_state, unpack_driver_state

# The design reference the start approval commits into the base (D25), and the design check's
# result for one feature, which T167's light step writes beside the driver's review packs.
SCREENS = "design/screens.yaml"
DESIGN_CHECK = "design-check.md"
BLOCKING_DIFFERENCES = "## Blocking differences: "
NO_BLOCKING_DIFFERENCES = BLOCKING_DIFFERENCES + "none"
COULD_NOT_RUN = BLOCKING_DIFFERENCES + "unknown"   # T167: the check could not run; the file says why
COMMIT_CHECKED = "Commit checked: "                 # T167: the feature's commit the check looked at


def wave_branch(wave: str) -> str:
    """The wave's own branch (FR-83)."""
    return f"sdd/{wave}"


def save_wave_base(repo: Path, store, wave: str, at: str, generation: int | None = None) -> dict | None:
    """Upload the newest commit of the wave branch in `repo`, and the driver state that goes with it,
    then name them in the wave's latest.json, last. The approvals already recorded are kept.
    Returns the new record. With `generation` (a wave merge, T160), latest.json is replaced only if
    it is still that generation: None means another merge moved the wave first."""
    branch = wave_branch(wave)
    commit = run_git(Path(repo), "rev-parse", branch)
    with tempfile.TemporaryDirectory() as folder:
        bundle, state = Path(folder) / "wave.bundle", Path(folder) / "state.tar.gz"
        create_bundle(Path(repo), bundle, [branch])
        pack_driver_state(Path(repo), state)
        store.put_file(wave_bundle_key(wave, commit), bundle)
        store.put_file(wave_state_key(wave, commit), state)
    earlier = read_wave(store, wave) or {}
    record = {"wave": wave, "branch": branch, "commit": commit, "bundle": wave_bundle_key(wave, commit),
              "state": wave_state_key(wave, commit), "saved_at": at, "approvals": earlier.get("approvals", {})}
    data = json.dumps(record, indent=2).encode()
    if generation is None:
        store.put_bytes(wave_latest_key(wave), data)
        return record
    try:
        store.replace(wave_latest_key(wave), data, generation)
    except GenerationMismatch:
        return None
    return record


def read_wave(store, wave: str) -> dict | None:
    """The wave's newest record, or None before its start approval."""
    found = read_wave_and_generation(store, wave)
    return found[0] if found else None


def read_wave_and_generation(store, wave: str) -> tuple[dict, int] | None:
    """The wave's newest record and its object's generation, for a save that must not overwrite a
    newer one (save_wave_base); None before the start approval."""
    try:
        data, generation = store.read(wave_latest_key(wave))
    except NotFound:
        return None
    return json.loads(data), generation


def record_wave_approval(store, wave: str, kind: str, approval: dict) -> dict:
    """Phase 7, T169, T170: add the owner's `start` or `end` approval to the wave's latest.json, which
    save_wave_base keeps from then on."""
    return change_approvals(store, wave, lambda approvals: {**approvals, kind: approval}, f"the {kind} approval")


def record_wave_rejection(store, wave: str, rejection: dict) -> dict:
    """Phase 7, T171: add one of the owner's rejections at the wave's end to `approvals.rejections`, so
    save_wave_base keeps it too, and `wave land` waits for its revise features."""
    return change_approvals(store, wave, lambda approvals: {**approvals, "rejections": [
        *(approvals.get("rejections") or []), rejection]}, "the rejection")


def change_approvals(store, wave: str, change, what: str) -> dict:
    """Apply `change` to the approvals in the wave's latest.json. A wave merge that saves at the same moment
    makes it read again."""
    for _ in range(3):
        record, generation = read_wave_and_generation(store, wave)
        record["approvals"] = change(record.get("approvals") or {})
        try:
            store.replace(wave_latest_key(wave), json.dumps(record, indent=2).encode(), generation)
            return record
        except GenerationMismatch:
            continue
    raise GenerationMismatch(f"{wave_latest_key(wave)} kept changing; {what} was not recorded")


def started_waves(store) -> list[str]:
    """Every wave with a base in the bucket, in order."""
    return sorted(key.split("/")[1] for key in store.list("waves/") if key.endswith("/latest.json"))


def rebuild_wave_base(store, work: Path, wave: str, record: dict | None = None) -> Path:
    """The wave branch's newest commit (or the one `record` names), checked out on its branch with its
    driver state unpacked into it, in `work`. Returns the checkout."""
    record = record or read_wave(store, wave)
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    bundle, repo = work / "wave.bundle", work / "wave"
    store.get_file(record["bundle"], bundle)
    run_git(work, "clone", "-q", "--branch", record["branch"], str(bundle), str(repo))
    store.get_file(record["state"], work / "state.tar.gz")
    unpack_driver_state(work / "state.tar.gz", repo)
    return repo


def config_for_wave(config, wave: str):
    """The settings a wave's feature is sent with: the wave branch as its base (FR-83). The job then
    starts the feature from that branch, and the driver merges it back there, as features.yml names
    no base branch of its own (plan section 20.3)."""
    return dataclasses.replace(config, base_branch=wave_branch(wave))


def wave_records(store) -> list[dict]:
    """Every started wave's newest record, for `sdd-cloud status`."""
    return [read_wave(store, wave) for wave in started_waves(store)]


def wave_line(record: dict) -> str:
    """A wave in `sdd-cloud status`: its branch, its newest commit and its two approvals."""
    approvals = record.get("approvals") or {}
    start, end = approvals.get("start"), approvals.get("end")
    revisions = [f"{new} revises {old}" for rejection in approvals.get("rejections") or []
                 for old, new in rejection["revisions"].items()]
    return (f"wave {record['wave']}: {record['branch']} at {record['commit'][:12]}, saved {record['saved_at']}; "
            f"start: {'approved ' + start['at'] if start else 'not recorded'}; "
            f"end: {'approved ' + end['at'] if end else 'waiting'}"
            + (f"; rejected at the end, so: {', '.join(revisions)}" if revisions and not end else ""))


# The pr gate under wave approvals (T157, FR-87) ------------------------------------------------------

@dataclass
class PrCheck:
    """What the pr gate's extra conditions say: wait (the gate suite is queued or running), refuse, or
    neither, when the decision goes on."""
    waiting: str | None = None
    refusal: str | None = None


def pr_gate_check(store, repo: Path, inputs: dict, config, feature_id: str, run_id: str, gate: str,
                  priority: int) -> PrCheck:
    """FR-87: a pr approval in the cloud also needs the design check passed (for a feature that builds
    screens) and the gate suite passed on the feature's head. With no suite for the head yet, one is
    uploaded and queued, and the decision waits for it. `repo` is the gate as restore_gate rebuilt it."""
    design = design_check_refusal(repo, feature_id)
    if design:
        return PrCheck(refusal=design)
    if not config.gate_suite:
        return PrCheck(refusal="sdd-cloud.yaml has no gate_suite settings, so the gate suite cannot run")
    head = run_git(Path(repo), "rev-parse", feature_branch(feature_id))
    suite_id = suite_for_head(store, feature_id, head)
    if suite_id is None:
        suite_id = queue_suite(store, repo, inputs, config, feature_id, run_id, priority)
        wait_for(store, feature_id, run_id, gate, suite_id, head)
        return PrCheck(waiting=f"the gate suite {suite_id} is queued for {head[:12]}; the decision follows when it ends")
    verdict = suite_report(store, suite_id)["verdict"]
    if verdict == "running":
        wait_for(store, feature_id, run_id, gate, suite_id, head)   # a suite the laptop started is waited for too
        return PrCheck(waiting=f"the gate suite {suite_id} is still running on {head[:12]}")
    if verdict != "passed":
        return PrCheck(refusal=f"the gate suite {suite_id} {verdict} on {head[:12]}: "
                               f"sdd-cloud gate-suite {feature_id} --report {suite_id}")
    return PrCheck()


def design_check_refusal(repo: Path, feature_id: str) -> str | None:
    """FR-87, FR-97: for a feature design/screens.yaml names, the design check must have run and found
    no blocking difference. None for a feature that builds no screen. A check that could not run (T167)
    is a stop for the owner, not a difference a revise round can fix."""
    builds = screens_built(repo, feature_id)
    if not builds:
        return None
    result = design_check_path(feature_id)
    if not (Path(repo) / result).is_file():
        return f"the design check has not run for {feature_id}, which builds screens {', '.join(builds)}"
    headings = [line.strip() for line in (Path(repo) / result).read_text().splitlines()
                if line.startswith(BLOCKING_DIFFERENCES.strip())]
    if headings and headings[-1].startswith(COULD_NOT_RUN):
        return f"the design check could not run for {feature_id}: {result.as_posix()} says why"
    if not headings or headings[-1] != NO_BLOCKING_DIFFERENCES:
        return f"the design check found blocking differences: {result.as_posix()}"
    return None


def screens_built(repo: Path, feature_id: str) -> dict:
    """The screens design/screens.yaml says the feature builds, each with its sample screen's file; empty
    for a feature that builds none."""
    screens_file = Path(repo) / SCREENS
    screens = (yaml.safe_load(screens_file.read_text()) or {}) if screens_file.is_file() else {}
    files = screens.get("screens") or {}
    return {screen: files.get(screen) for screen in (screens.get("features") or {}).get(feature_id) or []}


def design_check_path(feature_id: str) -> Path:
    """Where the design check's result sits, beside the pr gate's review pack, from the repository's root."""
    return Path(".sdd") / "review" / feature_id / DESIGN_CHECK


def checked_commit(repo: Path, feature_id: str) -> str | None:
    """The commit the feature's last design check looked at (T167), or None if it has none."""
    path = Path(repo) / design_check_path(feature_id)
    lines = path.read_text().splitlines() if path.is_file() else []
    return next((line.removeprefix(COMMIT_CHECKED).strip() for line in lines if line.startswith(COMMIT_CHECKED)), None)


def queue_suite(store, repo: Path, inputs: dict, config, feature_id: str, run_id: str, priority: int) -> str:
    """Upload the gate suite for the feature's head, measured from the branch it left (the wave's), and
    queue it for the dispatcher. Returns the suite id."""
    suite_config = dataclasses.replace(config, base_branch=inputs["base_branch"])
    suite_id, _ = upload_suite(Path(repo), feature_id, feature_branch(feature_id), suite_config, store)
    enqueue_suite(store, feature_id, run_id, suite_id, priority, now_text())
    return suite_id


def wait_for(store, feature_id: str, run_id: str, gate: str, suite_id: str, head: str) -> None:
    """Record the suite the decision waits for: the dispatcher queues the decision again once it ends."""
    store.put_bytes(suite_wait_key(feature_id, run_id, gate),
                    json.dumps({"suite": suite_id, "head": head, "at": now_text()}).encode())


def now_text() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# The end pack (T159, FR-91) ---------------------------------------------------------------------------

ASSUMPTION = "ASSUMPTION:"
SPEC_FILES = ("spec.md", "plan.md")


def wave_assumptions(repo: Path, base: str, branch: str) -> list[str]:
    """Every `ASSUMPTION:` line in the specs and plans the wave changed since it left the base, as
    `file:line: text`, for the end pack: a question a stage answered with the most restrictive option
    is recorded that way (FR-91)."""
    changed = run_git(Path(repo), "diff", "--name-only", f"{base}...{branch}", "--", "specs/").splitlines()
    found = []
    for path in sorted(name for name in changed if name.rsplit("/", 1)[-1] in SPEC_FILES):
        text = run_git(Path(repo), "show", f"{branch}:{path}")
        found += [f"{path}:{number}: {line.strip().lstrip('-* ').strip()}"
                  for number, line in enumerate(text.splitlines(), start=1) if ASSUMPTION in line]
    return found


# The end of the wave's build (T162) --------------------------------------------------------------

def record_wave_replan(repo: Path, wave: str) -> None:
    """R-<wave> as the driver's DR2 records it once every feature of the wave is closed: with no run, so
    `sdd status` shows it ready and `sdd replan <wave>` starts it. The starter writes it in its rebuilt
    copy of the wave's state only, when a held feature keeps the driver from writing it (FR-92)."""
    path = Path(repo) / ".sdd" / "state" / f"R-{wave}.json"
    if not path.exists():
        path.write_text(json.dumps({"id": f"R-{wave}", "title": f"Wave {wave} replanning", "origin": wave}, indent=2))


def write_end_pack(store, base_repo: Path, wave_repo: Path, wave: str, members: list[dict], replan_run: str) -> str:
    """The wave's end pack, in the bucket, when R-<wave> starts (FR-90 to FR-93). Each feature is merged
    or held, a held one with its reason and next command; then the wave's assumptions. The wave's pull
    request carries it, with the gate packs and pictures later tasks add (T166, T168). Returns the text."""
    record = read_wave(store, wave)
    branch = wave_branch(wave)
    wave_ref = f"refs/remotes/wave/{wave}"
    run_git(base_repo, "fetch", "-q", str(Path(wave_repo).resolve()), f"+refs/heads/{branch}:{wave_ref}")
    base = run_git(base_repo, "rev-parse", "--abbrev-ref", "HEAD")
    lines = ["Ready for review", "", f"# Wave {wave} end pack", "",
             f"- **Wave branch:** `{branch}` at {record['commit'][:12]}, saved {record['saved_at']}.",
             f"- **Written:** by the starter when every feature of {wave} was closed or held.", "",
             "## Features", "", "| Feature | Title | Result | Next |", "|---|---|---|---|"]
    lines += [feature_line(store, row) for row in members]
    lines += ["", "## Assumptions (FR-91)", "",
              "Each question a stage answered with the most restrictive option, from the specs and plans the wave changed:", ""]
    lines += [f"- {found}" for found in wave_assumptions(base_repo, base, wave_ref)] or ["- none recorded"]
    lines += ["", "## The wave's replanning (FR-90)", "",
              f"R-{wave} started as run {replan_run}. Its proposal follows at its replan gate.", ""]
    text = "\n".join(lines)
    store.put_bytes(wave_end_pack_key(wave), text.encode())
    return text


def feature_line(store, row: dict) -> str:
    """One feature's row in the end pack: closed, held (with where, why and the next command), or as `sdd status` says."""
    try:
        hold = json.loads(store.read(hold_key(row["id"]))[0])
    except NotFound:
        hold = None
    if hold is None:
        result = "merged and closed" if row["status"] == "closed" else f"{row['status']} {row['detail']}".strip()
        return f"| {row['id']} | {cell(row['title'])} | {result} |  |"
    where = hold.get("where") or (f"the {hold['gate']} gate" if hold.get("gate") else f"the hold {hold['by']} put on it")
    said = f"held at {where}" + (f": {hold['reason']}" if hold.get("reason") else "")
    next_command = hold.get("next") or f"sdd-cloud release {row['id']}"
    return f"| {row['id']} | {cell(row['title'])} | {cell(said)} | {cell(next_command)} |"


def cell(text: str) -> str:
    """Text for a Markdown table cell: one line, with its own bars escaped."""
    return " ".join(str(text).split()).replace("|", "\\|")
