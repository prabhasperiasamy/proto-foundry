"""Working out `sdd status` in the cloud, from the bucket alone (phase 6, package P1; spec FR-70;
ADR-SDDC-17; tasks T115).

The cloud's starter (T118) must know which features are ready without the laptop. `cloud_status`:
1. refuses unless the laptop's newest snapshot goes with the newest base (`state/latest.json` and
   `base/latest.json` name the same commit), saying to run `sdd-cloud sync-base`;
2. rebuilds the base from its bundle and unpacks the snapshot into it (state_of_record.py);
3. lays the newest outputs of every feature the cloud holds over it, as `pull` would;
4. runs the driver's `status --json` as a job does (`SDD_CLOUD_JOB=1`).

A feature queued or running in the cloud has no outputs yet, so it shows as `cloud` with its lease
state and run, as the laptop shows it from its lease copy. A held feature whose outputs cannot be
used (a secret was found, or the job kept nothing) shows the same way.

Its own module, not state_of_record.py: nightly.py imports state_of_record for `sync-base`, and
this needs nightly's base checkout, so one module holding both would import itself.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from sdd_cloud.credentials import keep_only
from sdd_cloud.layout import BASE_LATEST_KEY, STATE_LATEST_KEY, attempt_folder, result_key
from sdd_cloud.manifest import download_one_with_manifest
from sdd_cloud.monitoring import all_leases
from sdd_cloud.nightly import read_json, restore_base
from sdd_cloud.state_archive import TO_LAPTOP, FeatureState, unpack_state
from sdd_cloud.state_of_record import unpack_driver_state

SYNC_BASE = "sdd-cloud sync-base"


class SnapshotStale(RuntimeError):
    """The bucket has no snapshot that goes with its newest base, so no status can be worked out."""


def cloud_status(store, work: Path, config, driver: Path | None = None) -> list[dict]:
    """The rows of `sdd status --json`, worked out from the bucket in the empty folder `work`."""
    repo = rebuild_base(store, work)
    return status_rows(store, repo, config, work, driver)


def rebuild_base(store, work: Path) -> Path:
    """Steps 1 and 2: the newest base, with the laptop's driver state unpacked into it, in `work`.
    The starter reads sdd-cloud.yaml from it before it works out the status (starter.py)."""
    work = Path(work)
    base, snapshot = read_json(store, BASE_LATEST_KEY), read_json(store, STATE_LATEST_KEY)
    check_snapshot_goes_with_base(base, snapshot)
    repo = restore_base(store, work, base)
    store.get_file(snapshot["snapshot"], work / "state.tar.gz")
    unpack_driver_state(work / "state.tar.gz", repo)
    return repo


def status_rows(store, repo: Path, config, work: Path, driver: Path | None = None) -> list[dict]:
    """Steps 3 and 4, in the repository rebuild_base made."""
    leases = {lease.data["feature"]: lease.data for lease in all_leases(store)}
    laid = {feature_id for feature_id, lease in leases.items()
            if lease["state"] == "held" and lay_outputs(store, repo, config, feature_id, lease["run_id"], Path(work))}
    rows = driver_rows(repo, config, Path(driver) if driver else repo / config.driver)
    for row in rows:
        lease = leases.get(row["id"])
        if lease is not None and row["id"] not in laid:   # the cloud holds it, with nothing to lay yet
            row.update(status="cloud", detail=f"{lease['state']} {lease['run_id']}".strip())
    return rows


def check_snapshot_goes_with_base(base: dict | None, snapshot: dict | None) -> None:
    """ADR-SDDC-17: a stale snapshot could start the wrong features, so it is refused, never used."""
    if base is None:
        raise SnapshotStale(f"the bucket has no base yet. On the laptop, run: {SYNC_BASE}")
    if snapshot is None or snapshot["commit"] != base["commit"]:
        found = snapshot["commit"][:12] if snapshot else "none"
        raise SnapshotStale(f"the laptop's driver state in the bucket ({found}) does not go with the newest base "
                            f"({base['commit'][:12]}). On the laptop, run: {SYNC_BASE}")


def lay_outputs(store, repo: Path, config, feature_id: str, run_id: str, work: Path) -> bool:
    """Restore the driver state a held run brought back, as `pull` does; False if it has none to use."""
    result = read_json(store, result_key(feature_id, run_id))
    if result is None or result.get("result") == "secret-found" or result.get("as_sent"):
        return False   # cancelled, quarantined, or the job kept nothing from the stage
    archive = download_one_with_manifest(store, attempt_folder(feature_id, run_id, result["attempt"]),
                                         "state.tar.gz", work / "outputs" / feature_id)
    unpack_state(archive, FeatureState(repo, feature_id, config.worktree_ignored_keep), TO_LAPTOP)
    return True


def driver_rows(repo: Path, config, driver: Path) -> list[dict]:
    """The driver's `status --json` in the rebuilt repository, as a job runs it. No Claude credential
    is passed: status needs none."""
    env = {**keep_only(dict(os.environ), None), "SDD_CLOUD_JOB": "1", "SDD_HOME": str(repo),
           "SDD_MANIFEST": str(repo / config.manifest)}
    done = subprocess.run([sys.executable, str(driver), "status", "--json"], cwd=repo, env=env,
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"sdd status failed in the rebuilt repository:\n{done.stderr}")
    return json.loads(done.stdout)
