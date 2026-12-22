"""The owner's two acts per wave (phase 7, package P19; spec FR-85, FR-86, FR-93, FR-94; plan section 20,
P19; tasks T169 to T171).

Under wave approvals the owner acts twice per wave, each time with one command in their own terminal.
Each command refuses in an agent session: an agent never approves, merges or pushes the base (A1 rule 8).

`sdd-cloud wave approve-start W<n> -m "..."` (T169), the start approval. For the first wave, from the
intake waiting at G0, it:
1. brings back sdd/I-<id> (`pull`) and moves its drafts into place on the base. A draft that would
   replace a different file already on the base is refused before anything moves: the owner brings
   that one in by hand (runbook 9.2);
2. sets the baseline manifest's hashes, which the intake left as `[set when approved]`, and records G0
   for the manifest, and G1 for a drafted constitution, as the governed approvals do, with the owner's
   words (in a governed repository: one with governance/scripts/check_gate.py);
3. adopts the drafted constitution with `sdd constitution --skip` (Q25: one approval covers G0, the
   constitution and W1);
4. names the wave in DLG-001's `waves_named`;
5. commits as the owner, shows what the push sends and asks y/N;
6. pushes the base, runs `sync-base`, makes sdd/W<n> from the base, and puts it in the bucket with the
   start approval.
For a later wave, once the wave before it has landed (FR-94), it does steps 4 to 6 only, and commits the
start pack `wave land` wrote. Without a yes, the commit stays on the laptop; running the command again goes
on from the push.

`sdd-cloud wave land W<n> -m "..."` (T170), the end approval (the wave's G5), once the cloud has closed
the wave (R-W<n> merged into it). It:
1. brings back the wave branch and its driver state from the bucket, and refuses a wave not done;
2. runs the laptop pictures check over the wave's pictures, when a feature of the wave builds screens
   (D27: under wave approvals it runs here, not at each pr gate). A refused check stops the land;
3. shows the end pack and asks y/N;
4. merges the wave into the base as the owner, with their words, takes the wave's driver state, pushes
   the base and runs `sync-base`;
5. records the end approval, and writes the next wave's start pack for its own start approval (FR-94).
After a failed push, running the command again goes on from the push. While a revise feature from a
rejection is not merged into the wave yet, it refuses: the wave is open again.

`sdd-cloud wave reject W<n> F-NNN [F-NNN ...] -m "..."` (T171), the end approval's other answer (FR-93).
By then each named feature is merged into the wave and closed, and the driver revises only a run paused at a
gate, so on the owner's decision of 20 Dec 2026 ("Option 2: new feature", governance/stops/2026-12-19-
sdd-cloud-T171-wave-reject.md) it:
1. brings back the wave, and refuses a wave not done, or a named feature that is not merged into it;
2. appends a revise feature for each named one to the base's features.yml, in the same wave and depending
   on it, with the owner's words as its description (appended, so no feature's number moves), and gives it
   the screens of the feature it revises in design/screens.yaml; commits as the owner with their words;
3. merges the base into the wave branch, with the wave's own driver state, and asks y/N;
4. pushes the base, runs `sync-base` (so the dispatcher asks for the new feature's drafts), saves the new
   wave base, and records the rejection. The starter then starts each revise feature from the wave branch,
   and the cloud builds and merges it as any other; `wave land` waits until each is merged.
Without a yes, the commit stays on the laptop; running the command again goes on from the push.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import yaml

from sdd_cloud.agent_context import feature_waves, in_agent_session, load_sdd_governed
from sdd_cloud.audit_trail import log_owner_event
from sdd_cloud.cli import pull
from sdd_cloud.coordinate import waiting_gate
from sdd_cloud.dispatch import leases_in
from sdd_cloud.gitops import GitError, fetch_from_bundle, is_ancestor, run_git
from sdd_cloud.intake import BASELINE_FOLDER, G0_PACK_PLACE, SCREENS, drafts_folder
from sdd_cloud.layout import wave_end_pack_key
from sdd_cloud.land import base_remote
from sdd_cloud.lease import read_lease
from sdd_cloud.nightly import sync_base
from sdd_cloud.pictures import PicturesRefused, check_pictures
from sdd_cloud.state_of_record import unpack_driver_state
from sdd_cloud.waves import (read_wave, read_wave_and_generation, rebuild_wave_base, record_wave_approval,
                              record_wave_rejection, save_wave_base, wave_branch)

INTAKE_PREFIX = "I-"
UNSET_HASH = "[set when approved]"   # what the intake writes in each manifest row (prompts/intake.md)
ROADMAP = "docs/roadmap.md"          # the driver's ROADMAP
START_PACKS = "governance/packs/waves"   # PROPOSAL: each wave's start pack, beside the other gate packs (A6)
COMMIT_SUBJECT = "Start {wave} (wave approve-start)"
LAND_SUBJECT = "Land {wave} (wave land)"
REJECT_SUBJECT = "Reject in {wave}: {revisions} (wave reject)"
REVISION = re.compile(r"(F-\d+) to (F-\d+)")   # one revision in a reject commit's subject: the feature, then its revise feature


class WaveActRefused(RuntimeError):
    """The act cannot go on. The message says what changed, if anything, and what to do."""


def approve_start(repo: Path, wave: str, words: str, config, store, driver: Path, confirm, environ=None,
                  intake_id: str | None = None) -> str:
    """The start approval of `wave` (module docstring). `confirm(question)` is the owner's y/N before the
    push. Returns the report, or raises WaveActRefused."""
    repo = Path(repo)
    environ = os.environ if environ is None else environ
    refuse_unless_owner_terminal(environ, "only the owner approves a wave's start")
    base, governed = config.base_branch, load_sdd_governed(driver)
    refuse_unless_ready(repo, base, store, wave, config)
    remote = base_remote(repo, base)
    owner = owner_identity(repo, governed)
    said, touched = [], [governed.DELEGATION]
    if not committed_already(repo, base, remote, wave):
        intake_id = intake_id or waiting_intake(repo, store)
        if intake_id:
            lines, paths = bring_in_intake(repo, intake_id, wave, words, config, store, driver, governed, owner, environ)
            said, touched = said + lines, touched + paths
        else:
            refuse_before_the_previous_wave_lands(repo, config, store, wave)
            touched.append(start_pack_place(wave))   # written by the previous wave's land, if it ran
        said.append(name_wave(repo, governed, wave))
        commit_as_owner(repo, wave, words, touched)
    to_push = run_git(repo, "log", "--oneline", "--no-decorate", base, "--not", f"--remotes={remote}")
    question = ("\n".join(said + [f"git push {remote} {base} sends:"])
                + "\n" + "\n".join(f"  {line}" for line in (to_push or "(no new commits)").splitlines())
                + f"\nPush {base} to {remote}, then send the new base and {wave_branch(wave)} to the cloud? [y/N] ")
    if not confirm(question):
        return "\n".join(said + [f"{wave}: the start is committed on {base} on this laptop only. Nothing was pushed or "
                                 "uploaded. When you are ready, run the same command again: it goes on from the push."])
    try:
        run_git(repo, "push", remote, base)
    except GitError as failure:
        raise WaveActRefused(f"{failure}\nNothing was uploaded. The start is committed on {base} on this laptop only. "
                             f"Bring {base} up to date with {remote}, then run the same command again.") from None
    said.append(sync_base(repo, config, store))
    said.append(start_wave(repo, store, wave, words, owner, base))
    return "\n".join(said)


# The refusals --------------------------------------------------------------------------------------

def refuse_unless_owner_terminal(environ, what: str) -> None:
    if in_agent_session(environ):   # A1 rule 8: an agent never approves, merges or pushes the base
        raise WaveActRefused(f"{what}. Run it from your own terminal. Nothing changed.")


def refuse_unless_ready(repo: Path, base: str, store, wave: str, config) -> None:
    """The refusals that change nothing: the switch, the checkout, and a start already approved."""
    if not config.coordination.get("wave_approvals"):
        raise WaveActRefused("coordination.wave_approvals is off in sdd-cloud.yaml, so a wave has no start approval. "
                             "Nothing changed.")
    if run_git(repo, "rev-parse", "--abbrev-ref", "HEAD") != base:
        raise WaveActRefused(f"{base} is not checked out. Check it out first: git -C {repo} switch {base}. Nothing changed.")
    if run_git(repo, "status", "--porcelain", "--untracked-files=no"):
        raise WaveActRefused(f"{base} has changes not committed. Commit or put them aside first. Nothing changed.")
    started = ((read_wave(store, wave) or {}).get("approvals") or {}).get("start")
    if started:
        raise WaveActRefused(f"{wave}: its start was approved at {started['at']} by {started['by']}. Nothing changed.")


def refuse_before_the_previous_wave_lands(repo: Path, config, store, wave: str) -> None:
    """FR-94 (Q27: A): a wave starts from the base once the wave before it has landed. A wave before it that
    never had a start approval was built before wave approvals, so it does not hold this one up."""
    waves = [entry["id"] for entry in (yaml.safe_load((repo / config.manifest).read_text()) or {}).get("waves") or []]
    if wave not in waves:
        raise WaveActRefused(f"{wave} is not a wave of {config.manifest} ({', '.join(waves) or 'it names none'}). "
                             "Nothing changed.")
    earlier = waves[waves.index(wave) - 1] if waves.index(wave) else None
    approvals = ((read_wave(store, earlier) or {}).get("approvals") or {}) if earlier else {}
    if approvals.get("start") and not approvals.get("end"):
        raise WaveActRefused(f"{earlier} has not landed yet, and {wave} starts from the base once it has (FR-94): "
                             f"sdd-cloud wave land {earlier}. Nothing changed.")


def committed_already(repo: Path, base: str, remote: str, wave: str) -> bool:
    """A start the owner committed earlier and did not push yet (they said no at the push)."""
    ahead = run_git(repo, "log", "--format=%s", base, "--not", f"--remotes={remote}").splitlines()
    return bool(ahead) and ahead[0] == COMMIT_SUBJECT.format(wave=wave)


# Steps 1 to 3: the intake ----------------------------------------------------------------------------

def waiting_intake(repo: Path, store) -> str | None:
    """The intake the cloud holds at G0, or None. Two or more are refused: the owner names one with --intake.
    An intake already brought back to this laptop counts only when named, as it may be one an earlier start
    used."""
    found = {lease.data["feature"] for lease in leases_in(store, "held")
             if lease.data["feature"].startswith(INTAKE_PREFIX) and waiting_gate(store, lease.data) == "g0"}
    if len(found) > 1:
        raise WaveActRefused(f"more than one intake waits: {', '.join(sorted(found))}. Name one with --intake. "
                             "Nothing changed.")
    return next(iter(found), None)


def bring_in_intake(repo: Path, intake_id: str, wave: str, words: str, config, store, driver: Path, governed,
                    owner: tuple[str, str], environ) -> tuple[list[str], list[str]]:
    """Steps 1 to 3. Returns (a line for each, the paths they wrote on the base)."""
    lease = read_lease(store, intake_id)
    if lease is not None and waiting_gate(store, lease.data) != "g0":
        raise WaveActRefused(f"{intake_id} is not waiting at G0 in the cloud: sdd-cloud status {intake_id}. Nothing changed.")
    pulled = pull(repo, intake_id, config, store, driver) if lease is not None else f"{intake_id}: already on this laptop"
    drafts = repo / ".sdd" / "worktrees" / intake_id / drafts_folder(intake_id)
    if not drafts.is_dir():
        raise WaveActRefused(f"{intake_id} has no drafts on this laptop ({drafts.relative_to(repo)}). Nothing changed.")
    moves, left = draft_places(drafts, config, governed, wave)
    replaced = [place for draft, place in moves if (repo / place).is_file() and (repo / place).read_bytes() != draft.read_bytes()]
    if replaced:
        raise WaveActRefused(f"{pulled.splitlines()[0]}. Its drafts would replace files on {config.base_branch}: "
                             f"{', '.join(replaced)}. Bring those in by hand (runbook 9.2) and commit; then run "
                             f"approve-start again with --intake {intake_id}. Nothing was moved.")
    for draft, place in moves:
        (repo / place).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(draft, repo / place)
    said = [pulled.splitlines()[0], f"drafts moved into place: {len(moves)} files"
            + (f"; left in the intake's worktree: {', '.join(left)}" if left else "")]
    lines, records = approve_baseline(repo, governed, owner, words, constitution=(drafts / "constitution.md").is_file())
    said += lines
    if (drafts / "constitution.md").is_file():
        said.append(run_driver(repo, config, driver, environ, "constitution", "--skip"))
    return said, [place for _, place in moves] + records


def draft_places(drafts: Path, config, governed, wave: str) -> tuple[list[tuple[Path, str]], list[str]]:
    """(each draft with its place on the base, the drafts that have none). The places are the ones
    `pull I-<id>` prints, and the design reference (D25), the constitution, the roadmap and the start pack."""
    fixed = {"features.yml": config.manifest, Path(governed.DELEGATION).name: governed.DELEGATION,
             "G0-pack.md": G0_PACK_PLACE, "constitution.md": governed.CONSTITUTION, "roadmap.md": ROADMAP,
             "start-pack.md": start_pack_place(wave)}
    moves, left = [], []
    for draft in sorted(path for path in drafts.rglob("*") if path.is_file()):
        name = draft.relative_to(drafts).as_posix()
        if name in fixed:
            moves.append((draft, fixed[name]))
        elif name.startswith("baseline/"):
            moves.append((draft, f"{BASELINE_FOLDER}/{name.removeprefix('baseline/')}"))
        elif name.startswith("design/"):
            moves.append((draft, name))
        else:
            left.append(name)
    return moves, left


def approve_baseline(repo: Path, governed, owner: tuple[str, str], words: str,
                     constitution: bool) -> tuple[list[str], list[str]]:
    """Step 2: the manifest's hashes, then G0 (and G1), checked with the repository's own gate check.
    Returns (a line for each, the records written)."""
    manifest = repo / BASELINE_FOLDER / "BASELINE-MANIFEST.md"
    if manifest.is_file():
        set_manifest_hashes(repo, manifest, governed)
    if not governed.enabled(repo):
        return ["not a governed repository (no governance/scripts/check_gate.py): no G0 or G1 record"], []
    login, name = owner
    records = [write_g0(repo, governed, manifest, login, name, words)]
    said = [f"G0 recorded for {manifest.relative_to(repo).as_posix()}"]
    if constitution:
        records.append(governed.write_record(repo, "G1", None, login, name, None, words))
        said.append(f"G1 recorded for {governed.CONSTITUTION}")
    gates = ["--gate", "G0", "--baseline"] + (["--gate", "G1"] if constitution else [])
    checked = subprocess.run([sys.executable, "governance/scripts/check_gate.py", *gates], cwd=repo,
                             capture_output=True, text=True)
    if checked.returncode != 0:
        raise WaveActRefused(f"the gate check refused the new approvals:\n{(checked.stdout + checked.stderr).strip()}\n"
                             "The drafts and records are in place and not committed: fix them, or put them back with "
                             "git restore and git clean, then run approve-start again with --intake.")
    return said, [record.relative_to(repo).as_posix() for record in records]


def set_manifest_hashes(repo: Path, manifest: Path, governed) -> None:
    """Fill each `[set when approved]` with the SHA-256 of the file its row names (the row's second cell),
    as check_gate.py --hash prints it."""
    lines = []
    for line in manifest.read_text().splitlines():
        if UNSET_HASH in line:
            path = line.strip().strip("|").split("|")[1].strip().strip("`")
            if not (repo / path).is_file():
                raise WaveActRefused(f"the baseline manifest names {path}, which is not on the base. "
                                     "Fix the manifest, then run approve-start again with --intake. "
                                     "The drafts are in place, not committed.")
            line = line.replace(UNSET_HASH, governed.sha256(repo / path))
        lines.append(line)
    manifest.write_text("\n".join(lines) + "\n")


def write_g0(repo: Path, governed, manifest: Path, login: str, name: str, words: str) -> Path:
    """The G0 record, in the form the governed module writes the other gates' records. Returns its path."""
    quote = json.dumps   # a JSON string is also a valid double-quoted YAML string
    lines = ["gate: G0", "feature: project", "decision: approved", f"approver: {quote(name)}",
             f"approver_github: {quote(login)}", "role: product-owner", f"date: {quote(dt.date.today().isoformat())}",
             "conditions: []", "artifacts:", f"  - path: {manifest.relative_to(repo).as_posix()}",
             f"    sha256: {quote(governed.sha256(manifest))}", f"notes: {quote(words)}"]
    record = repo / governed.APPROVALS / "project" / "G0.yaml"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text("\n".join(lines) + "\n")
    return record


def run_driver(repo: Path, config, driver: Path, environ, *args: str) -> str:
    env = {**environ, "SDD_HOME": str(repo), "SDD_MANIFEST": str(repo / config.manifest)}
    done = subprocess.run([sys.executable, str(driver), *args], cwd=repo, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        raise WaveActRefused(f"sdd {' '.join(args)} failed:\n{(done.stdout + done.stderr).strip()}\n"
                             "The drafts and records are in place and not committed. Fix the cause, then run "
                             "approve-start again with --intake.")
    return done.stdout.strip()


# Steps 4 to 6 ------------------------------------------------------------------------------------

def name_wave(repo: Path, governed, wave: str) -> str:
    """Step 4: add the wave to DLG-001's `waves_named`, keeping the rest of the file as it is."""
    record = repo / governed.DELEGATION
    if not record.is_file():
        raise WaveActRefused(f"there is no DLG-001 at {governed.DELEGATION}, so the cloud may run no wave. "
                             "Nothing was committed.")
    text = record.read_text()
    named = (yaml.safe_load(text) or {}).get("waves_named") or []
    if wave in named:
        return f"DLG-001 already names {wave}"
    line = f"waves_named: {json.dumps([*named, wave])}"
    changed = re.sub(r"(?m)^waves_named:.*$", line, text, count=1) if re.search(r"(?m)^waves_named:", text) \
        else text.rstrip("\n") + "\n" + line + "\n"
    if (yaml.safe_load(changed) or {}).get("waves_named") != [*named, wave]:
        raise WaveActRefused(f"DLG-001's waves_named is not on one line, so {wave} could not be added safely. Add it "
                             "yourself, commit, then run approve-start again. Nothing was committed.")
    record.write_text(changed)
    return f"DLG-001 now names {wave}"


def start_pack_place(wave: str) -> str:
    return f"{START_PACKS}/{wave}/start-pack.md"


def commit_as_owner(repo: Path, wave: str, words: str, paths: list[str]) -> None:
    """Step 5: one commit of the paths the act wrote, with the laptop's own git identity and the owner's words
    as its body. It is made even when nothing changed (a later wave DLG-001 already names), so the approval
    is in the history."""
    run_git(repo, "add", "--", *sorted(path for path in set(paths) if (repo / path).exists()))
    run_git(repo, "commit", "-q", "--allow-empty", "-m", COMMIT_SUBJECT.format(wave=wave), "-m", words)


def start_wave(repo: Path, store, wave: str, words: str, owner: tuple[str, str], base: str) -> str:
    """Step 6, after the push and sync: sdd/W<n> from the base, in the bucket with the start approval."""
    branch, head = wave_branch(wave), run_git(repo, "rev-parse", base)
    try:
        made = run_git(repo, "rev-parse", "--verify", "--quiet", branch)
    except GitError:
        made = None
    if made and made != head:
        raise WaveActRefused(f"{base} is pushed and sent, but {branch} already exists at {made[:12]}, not at {head[:12]}. "
                             f"Look at it before you remove it; then run approve-start again.")
    if not made:
        run_git(repo, "branch", branch, base)
    at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    save_wave_base(repo, store, wave, at)
    approval = {"at": at, "by": owner[0] or owner[1], "words": words, "commit": head}
    record_wave_approval(store, wave, "start", approval)
    log_owner_event(repo, "wave_start_approved", wave, by=approval["by"], words=words, commit=head)
    return f"{wave}: started. The cloud builds it from {branch} at {head[:12]}."


def owner_identity(repo: Path, governed) -> tuple[str, str]:
    """(GitHub login, full name) as the governed approvals read them; in a repository that is not governed,
    the laptop's git name only. A bot or agent account is refused there."""
    try:
        return governed.approver(None, None, repo)
    except governed.Problem as problem:
        if governed.enabled(repo):
            raise WaveActRefused(f"{problem} Nothing changed.") from None
    return "", run_git(repo, "config", "user.name")


# wave land (T170) ----------------------------------------------------------------------------------

def land_wave(repo: Path, wave: str, words: str, config, store, driver: Path, confirm, environ=None) -> str:
    """The end approval of `wave` (module docstring). `confirm(question)` is the owner's y/N before the
    merge. Returns the report, or raises WaveActRefused."""
    repo = Path(repo)
    environ = os.environ if environ is None else environ
    refuse_unless_owner_terminal(environ, "only the owner lands a wave")
    base, governed = config.base_branch, load_sdd_governed(driver)
    refuse_unless_landable(repo, base, store, wave, config)
    remote = base_remote(repo, base)
    owner = owner_identity(repo, governed)
    branch, said = wave_branch(wave), []
    if not merged_already(repo, base, remote, wave):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "state.tar.gz"
            said.append(bring_back_wave(repo, store, wave, state))
            refuse_while_revising(state, store, wave)
            said.append(wave_pictures_check(repo, wave, config, environ))
            question = (end_pack(store, wave) + "\n" + "\n".join(revision_lines(store, wave) + said)
                        + f"\nMerge {branch} into {base}, push {base} to {remote} and send the new base to the cloud? [y/N] ")
            if not confirm(question):
                return "\n".join(said + [f"{wave}: Nothing was merged, pushed or uploaded. {branch} is on this laptop "
                                         "to look at; run the same command again when you are ready."])
            merge_wave(repo, base, wave, words)
            unpack_driver_state(state, repo)   # the wave's features closed, as the cloud left them
    elif not confirm(f"{wave} is merged into {base} on this laptop. Push {base} to {remote} and send the new base "
                     "to the cloud? [y/N] "):
        return f"{wave}: merged into {base} on this laptop only. Nothing was pushed or uploaded."
    try:
        run_git(repo, "push", remote, base)
    except GitError as failure:
        raise WaveActRefused(f"{failure}\nNothing was uploaded. {wave} is merged into {base} on this laptop only. "
                             f"Bring {base} up to date with {remote}, then run the same command again.") from None
    said.append(sync_base(repo, config, store))
    head = run_git(repo, "rev-parse", base)
    at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    approval = {"at": at, "by": owner[0] or owner[1], "words": words, "commit": head}
    record_wave_approval(store, wave, "end", approval)
    log_owner_event(repo, "wave_landed", wave, by=approval["by"], words=words, commit=head)
    said.append(f"{wave}: landed on {base} at {head[:12]}.")
    said.append(write_next_start_pack(repo, config, wave, head))
    return "\n".join(said)


def refuse_unless_landable(repo: Path, base: str, store, wave: str, config) -> None:
    """The refusals that change nothing: the switch, the checkout, a wave never started, or one landed."""
    if not config.coordination.get("wave_approvals"):
        raise WaveActRefused("coordination.wave_approvals is off in sdd-cloud.yaml, so there is no wave to land. "
                             "Nothing changed.")
    if run_git(repo, "rev-parse", "--abbrev-ref", "HEAD") != base:
        raise WaveActRefused(f"{base} is not checked out. Check it out first: git -C {repo} switch {base}. Nothing changed.")
    if run_git(repo, "status", "--porcelain", "--untracked-files=no"):
        raise WaveActRefused(f"{base} has changes not committed. Commit or put them aside first. Nothing changed.")
    approvals = (read_wave(store, wave) or {}).get("approvals") or {}
    if not approvals.get("start"):
        raise WaveActRefused(f"{wave} was never started under wave approvals: sdd-cloud wave approve-start {wave}. "
                             "Nothing changed.")
    if approvals.get("end"):
        raise WaveActRefused(f"{wave} landed at {approvals['end']['at']}. Nothing changed.")


def merged_already(repo: Path, base: str, remote: str, wave: str) -> bool:
    """A land the owner merged earlier whose push failed."""
    ahead = run_git(repo, "log", "--format=%s", base, "--not", f"--remotes={remote}").splitlines()
    return bool(ahead) and ahead[0] == LAND_SUBJECT.format(wave=wave)


def bring_back_wave(repo: Path, store, wave: str, state: Path) -> str:
    """Step 1: the wave branch from the bucket, by fast-forward only, and its driver state into `state`.
    A wave the driver has not closed (R-W<n> not merged into it) is refused."""
    record, branch = read_wave(store, wave), wave_branch(wave)
    with tempfile.TemporaryDirectory() as folder:
        bundle = Path(folder) / "wave.bundle"
        store.get_file(record["bundle"], bundle)
        fetch_from_bundle(repo, bundle, branch, f"refs/remotes/cloud/{branch}")
    store.get_file(record["state"], state)
    if not closed_in(state, wave):
        raise WaveActRefused(f"{wave} is not done yet: the cloud has not merged R-{wave} into it. sdd-cloud status "
                             f"shows where it is. Nothing changed on {branch} or the base.")
    fetched = run_git(repo, "rev-parse", f"refs/remotes/cloud/{branch}")
    try:
        local = run_git(repo, "rev-parse", "--verify", "--quiet", branch)
    except GitError:
        local = None
    if local and not is_ancestor(repo, local, fetched):
        raise WaveActRefused(f"{branch} on this laptop has commits the cloud's has not. Look at them first. "
                             "Nothing changed on the base.")
    run_git(repo, "branch", "-f", branch, fetched)
    return f"{branch} brought back at {fetched[:12]}"


def closed_in(state: Path, run_for: str) -> bool:
    """The driver's closed flag for a wave or feature in a driver state snapshot (state/<id>.json)."""
    with tarfile.open(state) as tar:
        try:
            member = tar.extractfile(f"state/{run_for}.json")
        except KeyError:
            return False
        return bool(json.loads(member.read()).get("closed"))


def refuse_while_revising(state: Path, store, wave: str) -> None:
    """T171: after a rejection the wave is open again until each revise feature is merged into it."""
    still = [f"{new} (revises {old})" for rejection in rejections_of(store, wave)
             for old, new in rejection["revisions"].items() if not closed_in(state, new)]
    if still:
        raise WaveActRefused(f"{wave} is open again: {', '.join(still)} {'is' if len(still) == 1 else 'are'} not merged "
                             "into it yet. sdd-cloud status shows where each is. Nothing changed on the base.")


def rejections_of(store, wave: str) -> list[dict]:
    return ((read_wave(store, wave) or {}).get("approvals") or {}).get("rejections") or []


def revision_lines(store, wave: str) -> list[str]:
    """For the land's question: what changed after each rejection, as the end pack predates it."""
    return [f"Revised after your rejection of {rejection['at']}: "
            + ", ".join(f"{new} revises {old}: merged" for old, new in rejection["revisions"].items())
            for rejection in rejections_of(store, wave)]


def wave_pictures_check(repo: Path, wave: str, config, environ) -> str:
    """Step 2 (D27): the laptop pictures check over every picture the wave changed, in a worktree of the
    wave branch, when a feature of the wave builds screens. The worktree is removed afterwards."""
    branch = wave_branch(wave)
    builders = screen_builders(repo, branch, wave, config)
    if not builders:
        return f"no feature of {wave} builds screens: no pictures check"
    worktree = repo / ".sdd" / "worktrees" / wave
    run_git(repo, "worktree", "add", "-q", "--detach", str(worktree), branch)
    try:
        return check_pictures(repo, wave, dataclasses.replace(config, base_branch=config.base_branch), environ=environ)
    except PicturesRefused as refusal:
        raise WaveActRefused(f"the pictures check refused: {refusal} Nothing was merged.") from None
    finally:
        run_git(repo, "worktree", "remove", "--force", str(worktree))


def screen_builders(repo: Path, branch: str, wave: str, config) -> list[str]:
    """The wave's features that the wave branch's design/screens.yaml names."""
    def read(path: str) -> dict:
        try:
            return yaml.safe_load(run_git(repo, "show", f"{branch}:{path}")) or {}
        except GitError:
            return {}
    members = {feature["id"] for feature in read(config.manifest).get("features") or [] if feature.get("wave") == wave}
    return sorted(members & set((read(SCREENS).get("features") or {})))


def end_pack(store, wave: str) -> str:
    try:
        return store.read(wave_end_pack_key(wave))[0].decode()
    except Exception:   # noqa: BLE001 - any store's NotFound: the question still goes on, saying so
        return f"(no end pack for {wave} in the bucket: sdd-cloud status shows the wave)"


def merge_wave(repo: Path, base: str, wave: str, words: str) -> None:
    """Step 4: the wave into the base, one merge commit as the owner with their words. A conflict is undone."""
    try:
        run_git(repo, "merge", "-q", "--no-ff", "-m", LAND_SUBJECT.format(wave=wave), "-m", words, wave_branch(wave))
    except GitError as failure:
        try:
            run_git(repo, "merge", "--abort")
        except GitError:
            pass
        raise WaveActRefused(f"{wave_branch(wave)} does not merge into {base} cleanly ({failure}). The merge is undone; "
                             "nothing was pushed.") from None


def write_next_start_pack(repo: Path, config, wave: str, head: str) -> str:
    """Step 5 (FR-94): the next wave's start pack, from the landed base: its features in order and the design
    inputs each uses. The owner reads it, then approves it with approve-start, which commits it."""
    manifest = yaml.safe_load((repo / config.manifest).read_text()) or {}
    waves = [entry["id"] for entry in manifest.get("waves") or []]
    if wave not in waves or waves.index(wave) == len(waves) - 1:
        return f"{wave} was the last wave of {config.manifest}."
    following = waves[waves.index(wave) + 1]
    screens_file = repo / SCREENS
    screens = (yaml.safe_load(screens_file.read_text()) or {}) if screens_file.is_file() else {}
    files, builds = screens.get("screens") or {}, screens.get("features") or {}
    rows = [f"| {number} | {feature['id']} | {feature.get('title', '')} | "
            f"{', '.join(f'{screen} ({files.get(screen)})' for screen in builds.get(feature['id']) or []) or 'none'} |"
            for number, feature in enumerate((entry for entry in manifest.get("features") or []
                                              if entry.get("wave") == following), start=1)]
    text = (f"**Ready for review**\n\n# Start pack: {following}\n\n"
            f"{wave} landed on {config.base_branch} at {head[:12]}. {following} starts from there once you approve "
            f"this pack (FR-94):\n\n    sdd-cloud wave approve-start {following} -m \"your words\"\n\n"
            "## Features, in order\n\n| # | Feature | Title | Design inputs |\n|---|---|---|---|\n"
            + "\n".join(rows) + "\n\n## Open clarifications\n\nNone yet. Each feature's specify stage raises its "
            "own; one it answers with the most restrictive option is listed in this wave's end pack (FR-91).\n")
    place = start_pack_place(following)
    (repo / place).parent.mkdir(parents=True, exist_ok=True)
    (repo / place).write_text(text)
    return f"{following}: its start pack is {place}. Approve it with: sdd-cloud wave approve-start {following} -m \"...\""


# wave reject (T171) --------------------------------------------------------------------------------

def reject_wave(repo: Path, wave: str, features: list[str], words: str, config, store, driver: Path, confirm,
                environ=None) -> str:
    """The end approval's other answer (module docstring). `confirm(question)` is the owner's y/N before the
    push. Returns the report, or raises WaveActRefused."""
    repo = Path(repo)
    environ = os.environ if environ is None else environ
    refuse_unless_owner_terminal(environ, "only the owner rejects a wave's end")
    base, governed = config.base_branch, load_sdd_governed(driver)
    refuse_unless_landable(repo, base, store, wave, config)
    remote = base_remote(repo, base)
    owner = owner_identity(repo, governed)
    branch = wave_branch(wave)
    with tempfile.TemporaryDirectory() as folder:
        revisions = unfinished_rejection(repo, base, store, wave)
        made_now = revisions is None
        if made_now:
            state = Path(folder) / "state.tar.gz"
            bring_back_wave(repo, store, wave, state)
            revisions, paths = add_revise_features(repo, config, wave, list(dict.fromkeys(features)), words, state)
            run_git(repo, "add", "--", *paths)
            subject = REJECT_SUBJECT.format(wave=wave, revisions=", ".join(f"{old} to {new}" for old, new in revisions.items()))
            run_git(repo, "commit", "-q", "-m", subject, "-m", words)
        words = run_git(repo, "log", "-1", "--format=%b", base).strip()   # the owner's words, as committed
        record, generation = read_wave_and_generation(store, wave)
        wave_repo = rebuild_wave_base(store, Path(folder) / "wave", wave, record)
        merge_base_into_wave(repo, wave_repo, base, branch, words, undo_commit=made_now)
        news = [f"{new} revises {old}" for old, new in revisions.items()]
        question = (f"{wave}: {', '.join(news)}, in the same wave; {branch} gets it by a merge of {base}.\n"
                    f"Push {base} to {remote}, then send the new base and {branch} to the cloud? [y/N] ")
        if not confirm(question):
            return (f"{wave}: Nothing was pushed or uploaded. The commit stays on {base} on this laptop; run the same "
                    "command again to push it.")
        try:
            run_git(repo, "push", remote, base)
        except GitError as failure:
            raise WaveActRefused(f"{failure}\nNothing was uploaded. The commit stays on {base} on this laptop. Bring {base} "
                                 f"up to date with {remote}, then run the same command again.") from None
        said = [sync_base(repo, config, store)]
        at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        if save_wave_base(wave_repo, store, wave, at, generation) is None:
            raise WaveActRefused(f"{wave} moved in the bucket while you rejected it. {base} is pushed; run the same "
                                 "command again to bring the revise features into the wave.")
    head = run_git(repo, "rev-parse", base)
    rejection = {"at": at, "by": owner[0] or owner[1], "words": words, "commit": head, "revisions": revisions}
    record_wave_rejection(store, wave, rejection)
    log_owner_event(repo, "wave_rejected", wave, by=rejection["by"], words=words, commit=head, revisions=revisions)
    said.append(f"{wave}: {', '.join(news)}. The starter starts each from {branch}, and the wave stays open until "
                f"each is merged into it. Then approve its end: sdd-cloud wave land {wave} -m \"...\"")
    return "\n".join(said)


def unfinished_rejection(repo: Path, base: str, store, wave: str) -> dict | None:
    """A rejection this command committed and did not finish (no yes, or a failed push or upload): the base's
    newest commit, if it rejects in `wave` and no recorded rejection names it. Its revisions, from its subject."""
    found = re.fullmatch(rf"Reject in {re.escape(wave)}: (.+) \(wave reject\)", run_git(repo, "log", "-1", "--format=%s", base))
    if not found or run_git(repo, "rev-parse", base) in {rejection["commit"] for rejection in rejections_of(store, wave)}:
        return None
    return dict(REVISION.findall(found.group(1)))


def add_revise_features(repo: Path, config, wave: str, features: list[str], words: str,
                        state: Path) -> tuple[dict, list[str]]:
    """Step 2: a revise feature for each named feature, appended to features.yml, and its screens. Returns
    ({feature: revise feature}, the paths changed). Refuses, changing nothing, for a feature that is not the
    wave's, not merged into it, or already being revised."""
    manifest = repo / config.manifest
    listed = (yaml.safe_load(manifest.read_text()) or {}).get("features") or []
    waves = feature_waves(manifest)
    for feature_id in features:
        if waves.get(feature_id) != wave:
            raise WaveActRefused(f"{feature_id} is not a feature of {wave} in {config.manifest}. Nothing changed.")
        if not closed_in(state, feature_id):
            raise WaveActRefused(f"{feature_id} is not merged into {wave_branch(wave)}, so there is nothing to revise: "
                                 f"only a merged feature gets a revise feature. A held one is released instead: "
                                 f"sdd-cloud release {feature_id}. Nothing changed.")
        pending = [str(entry["id"]) for entry in listed if str(entry.get("title", "")).startswith(f"Revise {feature_id}:")
                   and not closed_in(state, str(entry["id"]))]
        if pending:
            raise WaveActRefused(f"{pending[0]} already revises {feature_id} and is not merged into {wave_branch(wave)} "
                                 "yet. Nothing changed.")
    titles = {str(entry["id"]): str(entry.get("title", entry["id"])) for entry in listed}
    numbers = [int(found.group(1)) for entry in listed if (found := re.fullmatch(r"F-(\d+)", str(entry["id"])))]
    plain_words = " ".join(words.split())
    revisions, entries = {}, []
    for offset, feature_id in enumerate(features, start=1):
        new = f"F-{max(numbers, default=0) + offset:03d}"
        revisions[feature_id] = new
        entries.append({"id": new, "title": f"Revise {feature_id}: {titles[feature_id]}", "wave": wave,
                        "depends_on": [feature_id], "description": f"Change {feature_id} ({titles[feature_id]}) as the "
                        f"owner asked at {wave}'s end approval: {plain_words}"})
    manifest.write_text(appended_features(manifest.read_text(), entries, config.manifest))
    return revisions, [config.manifest, *screens_for_revisions(repo, revisions)]


def appended_features(text: str, entries: list[dict], name: str) -> str:
    """`text` (features.yml) with `entries` appended to its `features:` list as block items, its comments and
    layout kept. A layout this cannot extend is refused: the owner adds the feature by hand."""
    lines = text.splitlines(keepends=True)
    try:
        start = next(number for number, line in enumerate(lines) if re.match(r"features:\s*(#.*)?$", line))
        end = next((number for number in range(start + 1, len(lines)) if lines[number].strip()
                    and not lines[number][0].isspace() and not lines[number].startswith(("-", "#"))), len(lines))
        items = [line for line in lines[start + 1:end] if line.lstrip().startswith("- ")]
        last = max(number for number in range(start + 1, end)
                   if lines[number].strip() and not lines[number].lstrip().startswith("#"))
    except (StopIteration, ValueError):
        raise WaveActRefused(f"{name} has no block list under `features:` to add to. Nothing changed.") from None
    indent = items[0][:len(items[0]) - len(items[0].lstrip())]
    block = "".join(indent + line + "\n" for entry in entries
                    for line in yaml.safe_dump([entry], sort_keys=False, width=10_000, allow_unicode=True).splitlines())
    lines[last] = lines[last] if lines[last].endswith("\n") else lines[last] + "\n"
    changed = "".join(lines[:last + 1]) + block + "".join(lines[last + 1:])
    if (yaml.safe_load(changed) or {}).get("features", [])[-len(entries):] != entries:
        raise WaveActRefused(f"{name}'s layout is one this cannot add to safely. Nothing changed.")
    return changed


def screens_for_revisions(repo: Path, revisions: dict) -> list[str]:
    """Each revise feature builds the screens of the feature it revises (FR-97, FR-98: its stages load them
    and its design check compares them). design/screens.yaml is written again from its data."""
    path = repo / SCREENS
    if not path.is_file():
        return []
    data = yaml.safe_load(path.read_text()) or {}
    builds = data.get("features") or {}
    added = {new: list(builds[old]) for old, new in revisions.items() if old in builds}
    if not added:
        return []
    data["features"] = {**builds, **added}
    path.write_text(yaml.safe_dump(data, sort_keys=False, default_flow_style=None, width=10_000))
    return [SCREENS]


def merge_base_into_wave(repo: Path, wave_repo: Path, base: str, branch: str, words: str, undo_commit: bool) -> None:
    """Step 3: the base, with the revise features, merged into the wave branch rebuilt from the bucket, as the
    laptop's git identity. A conflict is undone, and so is the reject commit this run made."""
    run_git(wave_repo, "fetch", "-q", str(repo), f"+refs/heads/{base}:refs/remotes/laptop/{base}")
    identity = re.match(r"(.*) <(.*)>", run_git(repo, "var", "GIT_AUTHOR_IDENT"))
    try:
        run_git(wave_repo, "-c", f"user.name={identity.group(1)}", "-c", f"user.email={identity.group(2)}", "merge", "-q",
                "--no-ff", "-m", f"Bring the revise features into {branch} (wave reject)", "-m", words,
                f"refs/remotes/laptop/{base}")
    except GitError as failure:
        try:
            run_git(wave_repo, "merge", "--abort")
        except GitError:
            pass
        if undo_commit:
            run_git(repo, "reset", "-q", "--keep", "HEAD~1")
        raise WaveActRefused(f"{base} does not merge into {branch} cleanly ({failure}). Nothing changed: the reject "
                             "commit is undone. Bring the two together by hand first.") from None
