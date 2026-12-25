"""Where things live: object keys in the bucket (plan section 5.1) and sdd-cloud's files on the laptop.

One place for every name, so the laptop and the job never disagree about a path.
"""
from __future__ import annotations

from pathlib import Path


def run_folder(feature_id: str, run_id: str) -> str:
    return f"features/{feature_id}/runs/{run_id}"


def input_folder(feature_id: str, run_id: str) -> str:
    """Written by `sdd-cloud run`: the bundle, the state archive and their manifest."""
    return f"{run_folder(feature_id, run_id)}/input"


def attempt_folder(feature_id: str, run_id: str, attempt: int) -> str:
    """Written by one job attempt: its bundle, state archive, log, audit events and outcome."""
    return f"{run_folder(feature_id, run_id)}/attempt-{attempt}"


def progress_key(feature_id: str, run_id: str, attempt: int) -> str:
    """Rewritten by the job while the stage runs: step, tasks ticked, last change (spec FR-35)."""
    return f"{attempt_folder(feature_id, run_id, attempt)}/progress.json"


def checkpoint_key(feature_id: str, run_id: str, attempt: int) -> str:
    """Rewritten by the job while the stage runs: the worktree as it is, for `peek` (spec FR-45)."""
    return f"{attempt_folder(feature_id, run_id, attempt)}/checkpoint.bundle"


def peek_ref(feature_id: str) -> str:
    """Where `peek` puts the newest checkpoint on the laptop: a ref that is not a branch, so nothing
    can be committed onto it by accident (spec FR-45)."""
    return f"refs/sdd-cloud/peek/{feature_id}"


def result_key(feature_id: str, run_id: str) -> str:
    """Create-only marker naming the attempt whose outputs are the run's result."""
    return f"{run_folder(feature_id, run_id)}/result.json"


def requeue_request_key(feature_id: str, run_id: str) -> str:
    """Written once when the dispatcher queues a retry check for the run, so it is queued only once
    (phase 6, FR-73)."""
    return f"{run_folder(feature_id, run_id)}/requeue.requested.json"


def wave_pull_request_key(wave: str) -> str:
    """Phase 7, T166: the wave's pull request, once the coordinator has opened it: its number and address."""
    return f"{wave_folder(wave)}/pull-request.json"


def wave_end_pack_key(wave: str) -> str:
    """Phase 7, T162: the wave's end pack, written when R-W<n> starts; the wave's pull request carries it."""
    return f"{wave_folder(wave)}/end-pack.md"


def resolve_record_key(feature_id: str, run_id: str) -> str:
    """Phase 7, T161: written once, before `run_id` is queued as a resolve-merge run: its attempt (G04), the
    run whose stage the conflict stopped, the conflicting files, and the stage to run once resolved."""
    return f"{run_folder(feature_id, run_id)}/resolve-merge.json"


def retry_record_key(feature_id: str, run_id: str) -> str:
    """Written once by the coordinator when `run_id` is a retry: the run it retries and the step,
    so failed attempts at a step can be counted back along the retries (phase 6, FR-73, G04)."""
    return f"{run_folder(feature_id, run_id)}/retry-of.json"


def queue_key(priority: int, queued_at: str, run_id: str) -> str:
    """A run waiting for a slot (written by `run`, removed by the dispatcher when it starts it).
    `queued_at` is compact UTC, for example 20261210T104200."""
    return f"queue/{priority:03d}-{queued_at}-{run_id}.json"


def dispatch_settings_key() -> str:
    """The slot limits from sdd-cloud.yaml, written by `run` for the dispatch job, which has no
    checkout to read them from."""
    return "settings/dispatch.json"


# The newest base `sync-base` uploaded: its commit and branch (spec FR-40).
BASE_LATEST_KEY = "base/latest.json"
# Phase 6, FR-70 (ADR-SDDC-17): the laptop's driver state, and which snapshot is the newest.
STATE_LATEST_KEY = "state/latest.json"
# Phase 6, SC-14: one starter at a time; FR-72: what its newest pass started, and why not the rest.
# ENG-01 (the coordinator pass): the report of what waits for a person, replaced each pass (ENG1-FR-04), and
# the lock one pass holds (ENG1-FR-01).
PENDING_REPORT_KEY = "reports/pending.json"
PENDING_REPORT_MARKDOWN_KEY = "reports/pending.md"
PASS_LOCK_KEY = "locks/pass.json"
# 0.3.1: what a pass writes first, before it reads anything heavy. A pass killed outright (out of memory on
# 25 Dec 2026) runs no code at its end, so this mark is what status can read about it.
PASS_STARTED_KEY = "reports/pass-started.json"
# 0.3.1: the same for the nightly job; under nightly/ but not a result (nightly_results reads result.json only).
NIGHTLY_STARTED_KEY = "nightly/started.json"
STARTER_LOCK_KEY = "starter/lock.json"
STARTER_REPORT_KEY = "starter/latest.json"


def base_bundle_key(commit: str) -> str:
    """The base branch at `commit`, for the nightly suite."""
    return f"base/{commit}.bundle"


def state_snapshot_key(commit: str) -> str:
    """The laptop's `.sdd/state/` for the base at `commit` (phase 6, FR-70)."""
    return f"state/{commit}.tar.gz"


def nightly_folder(commit: str) -> str:
    """The nightly suite's result.json, log.txt and report.tar.gz for one base commit."""
    return f"nightly/{commit}"


def drafts_prefix(feature_id: str) -> str:
    """The coordinator's drafts for one feature (spec FR-49)."""
    return f"features/{feature_id}/drafts/"


def draft_key(feature_id: str, run_id: str, gate: str) -> str:
    """The draft for the gate run `run_id` stopped at."""
    return f"{drafts_prefix(feature_id)}{run_id}-{gate}.md"


def draft_request_key(feature_id: str, run_id: str, gate: str) -> str:
    """Written once when the dispatcher queues that draft, so it is queued only once."""
    return f"{drafts_prefix(feature_id)}{run_id}-{gate}.requested.json"


def suite_wait_key(feature_id: str, run_id: str, gate: str) -> str:
    """Phase 7, T157: the gate suite a pr decision waits for, written when the coordinator queues it.
    It sits beside the draft, not with the decisions: `pull` copies every decision object into the
    owner's decision log."""
    return f"{drafts_prefix(feature_id)}{run_id}-{gate}.suite.json"


def decide_request_key(feature_id: str, run_id: str, gate: str) -> str:
    """Written once when the dispatcher queues that decision again, after the suite ends."""
    return f"{drafts_prefix(feature_id)}{run_id}-{gate}.decide-requested.json"


def decisions_prefix(feature_id: str) -> str:
    """The coordinator job's delegated decisions for one feature (spec FR-50)."""
    return f"features/{feature_id}/decisions/"


def decision_key(feature_id: str, run_id: str, gate: str) -> str:
    """The log entry for the gate run `run_id` stopped at, approved in the cloud."""
    return f"{decisions_prefix(feature_id)}{run_id}-{gate}.md"


def decision_audit_key(feature_id: str, run_id: str, gate: str) -> str:
    """The driver's audit events from that approval, which `pull` keeps in `.sdd/audit.d/`."""
    return f"{decisions_prefix(feature_id)}{run_id}-{gate}.audit.jsonl"


def rejection_key(feature_id: str, run_id: str, gate: str) -> str:
    """Phase 7, T158: the log entry for a gate the coordinator rejected under wave approvals. Their
    number at one gate is its failed attempts (G04)."""
    return f"{decisions_prefix(feature_id)}{run_id}-{gate}-rejected.md"


def held_key(feature_id: str, run_id: str, gate: str) -> str:
    """Phase 7, T158: the log entry for a feature the coordinator held at a gate under wave approvals."""
    return f"{decisions_prefix(feature_id)}{run_id}-{gate}-held.md"


def hold_key(feature_id: str) -> str:
    """Present while the owner has put the feature on hold: no automatic next run (spec FR-52)."""
    return f"features/{feature_id}/hold.json"


def quarantine_folder(run_id: str, attempt: int) -> str:
    """Where one attempt's outputs go instead when the secret scan finds something (spec FR-34)."""
    return f"quarantine/{run_id}/attempt-{attempt}"


def gate_suite_folder(suite_id: str) -> str:
    """One gate suite: its request, the feature's bundle, and a folder per task (spec FR-59)."""
    return f"gate-suite/{suite_id}"


def gate_suite_queue_key(suite_id: str) -> str:
    """T080: a suite that waited in the queue: when it was queued and when the dispatcher started it."""
    return f"{gate_suite_folder(suite_id)}/queue.json"


def gate_suite_task_folder(suite_id: str, index: int) -> str:
    """One task of a gate suite: started.json, result.json, log.txt and vitest's report.json (FR-60)."""
    return f"{gate_suite_folder(suite_id)}/task-{index}"


def feature_branch(feature_id: str) -> str:
    return f"sdd/{feature_id}"


# Phase 7, FR-83, D24: a wave's own base, kept as the repository's base is (waves.py).
def wave_folder(wave: str) -> str:
    return f"waves/{wave}"


def wave_latest_key(wave: str) -> str:
    """Names the wave's newest commit, its bundle and its driver state; written last."""
    return f"{wave_folder(wave)}/latest.json"


def wave_bundle_key(wave: str, commit: str) -> str:
    return f"{wave_folder(wave)}/base/{commit}.bundle"


def wave_state_key(wave: str, commit: str) -> str:
    return f"{wave_folder(wave)}/state/{commit}.tar.gz"


def local_lease_copy(root: Path, feature_id: str) -> Path:
    """The laptop's copy of the lease. The driver reads it to show the feature as `cloud` (adapter A3)."""
    return Path(root) / ".sdd" / "cloud" / "leases" / f"{feature_id}.json"
