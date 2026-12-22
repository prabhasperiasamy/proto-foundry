"""WVR-SEED-01: the review record for a version-only seed regeneration, written by the driver for the
coordinator agent (`sdd seed-record F-NNN`).

A generated seed is used only with an approved review record that names it by its hash (threat T-30,
mocks/shared/seed-review-check.ts). When a feature regenerates a seed only because the pack version
moved, the waiver lets a record written for claude-coordinator stand in for a new person review, if
the new seed is byte-identical to a seed a person approved, apart from the pack version and the
generation or review id. This module checks exactly that and writes the record. Anything else is
refused, writes nothing and stays with the product owner. The seed-review check itself is unchanged.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

WAIVER = "governance/decisions/WVR-SEED-01-version-only-seed-records.md"
WAIVER_LAST_DAY = dt.date(2027, 3, 31)   # "at F-036 (pilot readiness) G4, or 31 Mar 2027"
PILOT_READINESS_FOLDER = "036-"          # F-036's approvals folder: its G4 record ends the waiver
GENERATION_LOG = "data/synthetic/directory/generation-log.json"
APPROVALS = "governance/approvals"
REVIEWER = "claude-coordinator"
MASK = "<masked by WVR-SEED-01>"
# How far back in the feature's history to look for the bytes of the seed a person approved.
HISTORY_LIMIT = 200


@dataclass(frozen=True)
class Seed:
    path: str        # the seed file in the repository
    section: str     # its list in the generation log
    id_field: str    # the field that holds its generation or review id
    id_words: str    # the same, for messages and the record


SEEDS = (
    Seed("data/synthetic/seeds/sys-001.json", "entries", "generationId", "generation id"),
    Seed("data/synthetic/seeds/sys-001-changes.json", "changeRecordGenerations", "reviewRecordId", "review id"),
)


class SeedRefused(Exception):
    """Not version-only, or not verifiable by the driver: the product owner reviews the seed."""


@dataclass(frozen=True)
class Plan:
    """One record to write: the new generation and the approved generation it matches."""
    seed: Seed
    entry: dict            # the new generation's entry in the log
    earlier: dict          # the approved generation it was compared with
    earlier_record_sha256: str
    new_sha256: str


def record_version_only_seeds(worktree: Path, feature_id: str, base_ref: str, today: dt.date) -> list[str]:
    """Write and commit a record for each seed that is new, version-only and not yet reviewed.
    Every seed is checked before anything is written. Returns the records written, or [] if every
    seed already has its approved record."""
    worktree = Path(worktree)
    check_waiver_in_force(worktree, base_ref, today)
    log_file = worktree / GENERATION_LOG
    raw_log = log_file.read_text() if log_file.is_file() else ""
    log = json.loads(raw_log) if raw_log else {}
    if raw_log and generator_form(log) != raw_log:
        raise SeedRefused(f"{GENERATION_LOG} is not as the generator writes it. Run npm run generate first.")
    plans = [plan for seed in SEEDS if (plan := plan_for(worktree, seed, log, base_ref))]
    written = []
    for plan in plans:
        record = worktree / plan.entry["review"]["recordPath"]
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(record_text(plan, feature_id, today))
        # The values the generator's readReviewAt reads from the record, so the check accepts it.
        plan.entry["review"] = {"outcome": "approved", "recordPath": plan.entry["review"]["recordPath"],
                                "recordSha256": sha256(record.read_bytes())}
        written.append(plan.entry["review"]["recordPath"])
    if written:
        log_file.write_text(generator_form(log))
        commit(worktree, written + [GENERATION_LOG], feature_id)
    return written


def check_waiver_in_force(worktree: Path, base_ref: str, today: dt.date) -> None:
    """The waiver must be on the base branch and not yet over."""
    if git(worktree, "cat-file", "-e", f"{base_ref}:{WAIVER}", check=False) is None:
        raise SeedRefused(f"WVR-SEED-01 is not on {base_ref} ({WAIVER}).")
    if today > WAIVER_LAST_DAY:
        raise SeedRefused(f"WVR-SEED-01 ended on {WAIVER_LAST_DAY.isoformat()}.")
    folders = (git(worktree, "ls-tree", "--name-only", f"{base_ref}:{APPROVALS}", check=False) or "").split()
    for folder in folders:
        if folder.startswith(PILOT_READINESS_FOLDER) and \
                git(worktree, "cat-file", "-e", f"{base_ref}:{APPROVALS}/{folder}/G4.yaml", check=False) is not None:
            raise SeedRefused("WVR-SEED-01 ended at F-036's G4 (pilot readiness).")


def plan_for(worktree: Path, seed: Seed, log: dict, base_ref: str) -> Plan | None:
    """The record this seed needs, or None if it has its approved record (or the feature has no such
    seed). Raises SeedRefused if it needs one that the waiver does not cover."""
    file = worktree / seed.path
    if not file.is_file():
        return None
    new_bytes = file.read_bytes()
    new_id = seed_id(json.loads(new_bytes), seed)
    entries = log.get(seed.section) or []
    entry = next((candidate for candidate in entries if candidate["generationId"] == new_id), None)
    if entry is None:
        raise SeedRefused(f"{seed.path} ({new_id}) is not in the generation log. Run npm run generate first.")
    if entry["review"]["outcome"] == "approved":
        return None
    if entry.get("seedSha256") != sha256(new_bytes):
        raise SeedRefused(f"{seed.path} is not the seed the generation log records for {new_id}: it changed after generation.")
    if (worktree / entry["review"]["recordPath"]).exists():
        raise SeedRefused(f"{entry['review']['recordPath']} already exists but is not approved in the log. "
                          "The product owner decides.")
    earlier = approved_ancestor(entries, entry)
    if earlier is None:
        raise SeedRefused(f"{new_id} does not follow an approved generation of {seed.path}. The product owner reviews it.")
    earlier_record_sha256 = verified_record(worktree, earlier)
    old_bytes = reviewed_seed_bytes(worktree, seed.path, earlier["seedSha256"], base_ref)
    if masked(old_bytes, seed) != masked(new_bytes, seed):
        raise SeedRefused(f"{seed.path} ({new_id}) differs from the seed approved as {earlier['generationId']} in more "
                          f"than the pack version and the {seed.id_words}. The product owner reviews it.")
    return Plan(seed, entry, earlier, earlier_record_sha256, sha256(new_bytes))


def seed_id(data: dict, seed: Seed):
    """The generation or review id inside the seed: at the top, or in `generation` for the change records."""
    return data.get(seed.id_field) or (data.get("generation") or {}).get(seed.id_field)


def approved_ancestor(entries: list, entry: dict) -> dict | None:
    """Follow `regenerationOf` back to the newest generation whose review is approved."""
    by_id = {candidate["generationId"]: candidate for candidate in entries}
    seen = {entry["generationId"]}
    current = by_id.get(entry.get("regenerationOf"))
    while current is not None and current["generationId"] not in seen:
        if current["review"]["outcome"] == "approved":
            return current
        seen.add(current["generationId"])
        current = by_id.get(current.get("regenerationOf"))
    return None


def verified_record(worktree: Path, earlier: dict) -> str:
    """The approved record the waiver relies on, checked as the seed-review check checks it: it
    exists, its hash is the logged hash, it says approved and it names the approved seed. Returns
    its hash."""
    path = earlier["review"]["recordPath"]
    record = worktree / path
    if not record.is_file():
        raise SeedRefused(f"the approved record {path} is missing, so the driver cannot verify it.")
    data = record.read_bytes()
    text = data.decode("utf-8", errors="replace")
    approved = re.search(r"^outcome:\s*approved\s*$", text, re.M)
    named = re.search(r"^seedSha256:\s*([0-9a-f]{64})\s*$", text, re.M)
    if sha256(data) != earlier["review"].get("recordSha256") or not approved or \
            not named or named.group(1) != earlier.get("seedSha256"):
        raise SeedRefused(f"the record {path} does not match the generation log, so the driver cannot verify it.")
    return sha256(data)


def reviewed_seed_bytes(worktree: Path, path: str, wanted: str, base_ref: str) -> bytes:
    """The bytes of the seed a person approved, found by their hash: on the base branch, or else in the
    history that the feature's repository holds."""
    candidates = [base_ref] + (git(worktree, "log", "--all", "--format=%H", f"-n{HISTORY_LIMIT}", "--", path,
                                   check=False) or "").split()
    for revision in candidates:
        shown = subprocess.run(["git", "show", f"{revision}:{path}"], cwd=worktree, capture_output=True)
        if shown.returncode == 0 and sha256(shown.stdout) == wanted:
            return shown.stdout
    raise SeedRefused(f"the seed approved for {path} (sha256 {wanted[:12]}) is not in the repository, "
                      "so the driver cannot compare with it.")


def masked(data: bytes, seed: Seed) -> str:
    """The seed's text with the pack version and the generation or review id replaced by one mark.
    Each must appear exactly once; every other byte stays, so any other difference is still seen."""
    text = data.decode("utf-8")
    for field in ("packVersion", seed.id_field):
        pattern = re.compile(r'"' + field + r'"(\s*):(\s*)"[^"\\]*"')
        if len(pattern.findall(text)) != 1:
            raise SeedRefused(f"{seed.path} does not hold exactly one {field}, so the driver cannot compare it.")
        text = pattern.sub(lambda found: f'"{field}"{found.group(1)}:{found.group(2)}"{MASK}"', text)
    return text


def record_text(plan: Plan, feature_id: str, today: dt.date) -> str:
    """The record, in the form of the person records beside it. `outcome` and `seedSha256` stay
    unquoted, as the seed-review check reads them."""
    entry, earlier = plan.entry, plan.earlier
    folder = Path(entry["review"]["recordPath"]).parent.name
    checked = (f"Version-only regeneration for pack {entry.get('packVersion')}, for {feature_id}. The driver compared "
               f"{plan.seed.path} with the seed approved as {earlier['generationId']} (pack {earlier.get('packVersion')}): "
               f"identical apart from the pack version and the {plan.seed.id_words}.")
    lines = [
        f"generationId: {entry['generationId']}",
        "outcome: approved",
        f"seedSha256: {plan.new_sha256}",
        f"feature: {folder}",
        f"reviewer: {REVIEWER}",
        f"reviewer_github: {REVIEWER}",
        f"role: {json.dumps('coordinator agent, under WVR-SEED-01 (version-only seed regeneration)')}",
        f"date: {json.dumps(today.isoformat())}",
        "waiver: WVR-SEED-01",
        f"relies_on: {json.dumps(earlier['review']['recordPath'])}",
        f"relies_on_sha256: {plan.earlier_record_sha256}",
        f"earlier_seed_sha256: {earlier['seedSha256']}",
        f"compare: {json.dumps('identical apart from packVersion and ' + plan.seed.id_field)}",
        f"checked: {json.dumps(checked)}",
    ]
    return "\n".join(lines) + "\n"


def generator_form(log: dict) -> str:
    """The generation log as the generator writes it: compact JSON, keys sorted, one newline."""
    return json.dumps(log, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"


def commit(worktree: Path, paths: list, feature_id: str) -> None:
    """Commit only the records and the log, so nothing else in the worktree goes with them."""
    git(worktree, "add", "--", *paths)
    git(worktree, "commit", "-q", "-m", f"chore({feature_id}): seed review record under WVR-SEED-01 ({REVIEWER})",
        "--", *paths)


def git(worktree: Path, *args: str, check: bool = True) -> str | None:
    """Run git in the worktree. With check=False, a failure returns None instead of raising."""
    done = subprocess.run(["git", *args], cwd=worktree, capture_output=True, text=True)
    if done.returncode != 0:
        if check:
            raise SeedRefused(f"git {' '.join(args[:2])} failed: {done.stderr.strip()}")
        return None
    return done.stdout.strip()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
