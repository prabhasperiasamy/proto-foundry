"""`sdd-cloud land F-NNN`: the owner's merge and push, and the cloud's new base, in one command
(phase 6, package P7; spec FR-74, Q15: B; plan section 19.2; tasks T127).

Once the owner has approved a feature's pr gate (G5) and the feature is back on the laptop, land:
1. merges it into the base with the driver's `sdd merge`, with replanning deferred
   (SDD_DEFER_REPLAN=1, driver change DR1), so the cloud runs R-F-NNN (FR-69). A feature approved at
   its pr gate but not finished yet is first finished with `sdd advance`, the workflow's last step.
   A run the laptop has already merged goes straight on to step 2 (T139);
2. shows the commits the push would send and asks y/N, because the push is the owner's act;
3. pushes the base to its remote;
4. uploads the base bundle and the driver state, as `sync-base` does (FR-70), so the cloud's next
   start pass works from the new base.

The constitution run (C-0) and a replanning run (R-F-NNN) land the same way, each at its own last
gate. The driver merges them in `sdd advance`, which closes a finished run; `sdd merge` refuses them.

A refusal before step 1 changes nothing. After step 1, nothing is uploaded unless the push
succeeded, and each refusal says what is left to do.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from sdd_cloud.actions import CONSTITUTION_ID, REPLAN_PREFIX
from sdd_cloud.agent_context import in_agent_session
from sdd_cloud.gitops import GitError, run_git
from sdd_cloud.layout import local_lease_copy
from sdd_cloud.lease import read_lease
from sdd_cloud.nightly import sync_base

# What `sdd status` shows once a run is merged: a feature waits for its replanning, or is closed when
# replanning is off; the constitution and a replanning run are closed.
MERGED = ("replanning", "closed")


class LandRefused(RuntimeError):
    """land cannot go on. The message says what changed, if anything, and what to do."""


def land(repo: Path, run_id: str, config, store, driver: Path, confirm, environ=None) -> str:
    """Merge `run_id` into the base, push the base once `confirm` says yes, then upload it with the
    driver state. Returns land's report, or raises LandRefused."""
    repo = Path(repo)
    environ = os.environ if environ is None else environ
    base = config.base_branch
    refuse_before_merging(repo, run_id, store, base, environ)
    remote = base_remote(repo, base)
    said, already = merge_once(repo, run_id, base, config, driver, environ)

    to_push = run_git(repo, "log", "--oneline", "--no-decorate", base, "--not", f"--remotes={remote}")
    question = (f"{said}\n{run_id} is merged into {base} on this laptop. git push {remote} {base} sends:\n"
                + "\n".join(f"  {line}" for line in (to_push or "(no new commits)").splitlines())
                + f"\nPush {base} to {remote}, then send the new base to the cloud? [y/N] ")
    if not confirm(question):
        return (f"{run_id}: merged into {base} on this laptop only. Nothing was pushed or uploaded. "
                f"When you are ready:\n{finish_by_hand(remote, base)}")
    try:
        run_git(repo, "push", remote, base)
    except GitError as failure:
        raise LandRefused(f"{failure}\nNothing was uploaded. {run_id} is merged into {base} on this laptop only. "
                          f"Bring {base} up to date with {remote}, then:\n{finish_by_hand(remote, base)}") from None
    merged = f"already merged into {base} on this laptop;" if already else f"merged into {base} and"
    return f"{run_id}: {merged} pushed to {remote}.\n" + sync_base(repo, config, store)


def merge_once(repo: Path, run_id: str, base: str, config, driver: Path, environ) -> tuple[str, bool]:
    """Merge the run unless the laptop already has: an earlier land stopped at its question, or
    another driver command closed a finished C-0 or R-* on the way (its reconcile merges them;
    T139). Returns what to show before the push, and whether the merge was already done."""
    status, detail = run_status(repo, run_id, config, driver, environ)
    if status in MERGED:
        return f"{run_id} was already merged into {base} on this laptop.", True
    gate = last_gate(run_id)
    if status != "done" and (status, detail) != ("approved", gate):
        raise LandRefused(f"{run_id} is {status} {detail}".strip()
                          + f": land needs its {gate} gate approved first. Nothing changed.")
    said = merge(repo, run_id, status, config, driver, environ)
    after, _ = run_status(repo, run_id, config, driver, environ)
    if after not in MERGED:   # the driver reports a failed close of C-0 or R-* but exits 0
        raise LandRefused(f"{run_id} was not merged into {base}; sdd status shows it {after}. The driver said:\n"
                          f"{said}\nNothing was pushed or uploaded.")
    return said, False


def refuse_before_merging(repo: Path, run_id: str, store, base: str, environ) -> None:
    """The refusals that need no driver: each leaves everything as it was."""
    if in_agent_session(environ):   # A1 rule 8: an agent never merges; the push is the owner's act
        raise LandRefused("land merges and pushes the base, which only a person does. "
                          "Run it from your own terminal. Nothing changed.")
    if read_lease(store, run_id) is not None or local_lease_copy(repo, run_id).exists():
        raise LandRefused(f"{run_id}: the cloud still holds it. Bring it back first: sdd-cloud pull {run_id}. "
                          "Nothing changed.")
    if run_git(repo, "rev-parse", "--abbrev-ref", "HEAD") != base:   # the driver merges into the checkout
        raise LandRefused(f"{base} is not checked out. Check it out first: git -C {repo} switch {base}. "
                          "Nothing changed.")


def base_remote(repo: Path, base: str) -> str:
    """The remote the base is pushed to: its upstream's."""
    try:
        return run_git(repo, "config", f"branch.{base}.remote")
    except GitError:
        raise LandRefused(f"{base} has no upstream remote, so land cannot tell where to push it. Set one with "
                          "git branch --set-upstream-to, then run land again. Nothing changed.") from None


def last_gate(run_id: str) -> str:
    """The gate a person approves before the run can be merged: pr for a feature (G5)."""
    if run_id == CONSTITUTION_ID:
        return "constitution"
    if run_id.startswith(REPLAN_PREFIX):
        return "replan"
    return "pr"


def merge(repo: Path, run_id: str, status: str, config, driver: Path, environ) -> str:
    """Merge the run into the base with the driver. Returns what the driver printed."""
    if run_id == CONSTITUTION_ID or run_id.startswith(REPLAN_PREFIX):
        return run_driver(repo, config, driver, environ, "advance", run_id)   # it closes a finished run
    finished = run_driver(repo, config, driver, environ, "advance", run_id) if status == "approved" else ""
    return "\n".join(filter(None, [finished, run_driver(repo, config, driver, environ, "merge", run_id)]))


def run_status(repo: Path, run_id: str, config, driver: Path, environ) -> tuple[str, str]:
    """The run's status and detail in `sdd status`."""
    for row in json.loads(run_driver(repo, config, driver, environ, "status", "--json")):
        if row["id"] == run_id:
            return row["status"], row["detail"]
    raise LandRefused(f"{run_id} is not in sdd status. Check the id. Nothing changed.")


def run_driver(repo: Path, config, driver: Path, environ, *args: str) -> str:
    """Run one driver command for this repository with replanning deferred (DR1). Returns what it
    printed; a failure raises LandRefused with the driver's message."""
    env = {**environ, "SDD_HOME": str(repo), "SDD_MANIFEST": str(repo / config.manifest), "SDD_DEFER_REPLAN": "1"}
    done = subprocess.run([sys.executable, str(driver), *args], cwd=repo, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        raise LandRefused(f"sdd {' '.join(args)} failed:\n{(done.stdout + done.stderr).strip()}\n"
                          "Nothing was pushed or uploaded.")
    return done.stdout.strip()


def finish_by_hand(remote: str, base: str) -> str:
    """The two commands that do the rest of land."""
    return f"  git push {remote} {base}\n  sdd-cloud sync-base"
