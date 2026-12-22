"""The intake job (phase 6, package P6; spec FR-65, FR-76; tasks T125).

The step job runs an intake run instead of a driver stage. On a new branch sdd/I-<id> from the base,
Claude Code drafts from the intent with sdd-cloud's own prompt and no Bash tool. The job then checks
the drafts before it commits them, and the run fails, saying why, if:
- any file outside drafts/intake/<id>/ changed (nothing of the run is kept then);
- a draft is missing;
- the drafted features.yml fails the driver's `validate`;
- the DLG-001 draft does not add exactly the new waves to `waves_named` (FR-76).
Otherwise the run awaits G0. Then the usual secret scan and outputs.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from driver import make_sdd_home
from gitrepo import git
from test_intake import write_intent
from test_round_trip import CONFIG, ENTRYPOINT, FIXTURES, job_env

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import intake
from sdd_cloud.dispatch import queue_entries, retry_due
from sdd_cloud.layout import result_key
from sdd_cloud.lease import read_lease

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

STUB_INTAKE_DIR = FIXTURES / "stub-claude-intake"
# The base manifest (driver.PROBE_MANIFEST) has no waves, so the driver reads one wave, W1, with
# F-900 in it. The draft keeps that and adds W2, the one new wave.
DRAFT_MANIFEST = """\
project: {mission: A synthetic probe product.}
defaults:
  gate_policy: {medium: [spec, plan, tasks, convergence, pr]}
waves:
  - {id: W1, name: All features}
  - {id: W2, name: Second wave}
features:
  - {id: F-900, title: Probe feature, wave: W1, description: A synthetic probe feature for the sdd-cloud tests.}
  - {id: F-901, title: Second probe, wave: W2, description: A synthetic probe feature.}
"""
DRAFT_DELEGATION = 'id: DLG-001\ndelegate_github: claude-coordinator\nexpires: "2099-12-31"\nwaves_named: [W2]\n'


def good_drafts():
    return {"features.yml": DRAFT_MANIFEST, "agent-delegation.yaml": DRAFT_DELEGATION,
            "G0-pack.md": "**Ready for review**\n\n# G0 pack\n",
            "baseline/BASELINE-MANIFEST.md": "# Baseline manifest (draft)\n",
            "baseline/business-intent.md": "# Business intent (draft)\n"}


def sent_intake(tmp_path):
    """An intake sent from a laptop to a folder bucket: (the bucket, the intake id, its run id)."""
    home = make_sdd_home(tmp_path / "laptop")
    store = FolderObjectStore(tmp_path / "bucket")
    intake(home, write_intent(tmp_path), CONFIG, store, runner=None)
    (entry,) = [entry for _, _, entry in queue_entries(store)]
    return store, entry["feature"], entry["run_id"]


def claude_writes(tmp_path, intake_id, drafts, elsewhere=None):
    """The folder the stand-in Claude copies into the worktree: `drafts` under the drafts folder,
    `elsewhere` (path: text) anywhere."""
    folder = tmp_path / "claude-writes"
    files = {f"drafts/intake/{intake_id.removeprefix('I-')}/{name}": text for name, text in drafts.items()}
    files.update(elsewhere or {})
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    return folder


def run_intake_job(tmp_path, intake_id, run_id, writes, **extra):
    (tmp_path / "step").mkdir()
    env = job_env(tmp_path / "step", tmp_path / "bucket", run_id, SDD_FEATURE=intake_id,
                  STUB_INTAKE_WRITES=str(writes), STUB_CLAUDE_LOG=str(tmp_path / "claude.jsonl"), **extra)
    env["PATH"] = f"{STUB_INTAKE_DIR}{os.pathsep}{env['PATH']}"
    job = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)
    assert job.returncode == 0, job.stdout + job.stderr
    return job


def outcome_of(store, intake_id, run_id):
    result = json.loads(store.read(result_key(intake_id, run_id))[0])
    return result, json.loads(store.read(f"{result['outputs']}/manifest.json")[0])


def files_on_the_branch(tmp_path, store, result, intake_id, base_commit):
    """The files the intake branch changed since the base, from the run's output bundle."""
    store.get_file(f"{result['outputs']}/repo.bundle", tmp_path / "out.bundle")
    clone = tmp_path / "out.git"
    git(tmp_path, "clone", "-q", "--bare", str(tmp_path / "out.bundle"), str(clone))
    return git(clone, "diff", "--name-only", base_commit, f"sdd/{intake_id}").splitlines()


def test_fr65_the_job_drafts_on_the_intake_branch_and_awaits_g0(tmp_path):
    store, intake_id, run_id = sent_intake(tmp_path)
    folder = f"drafts/intake/{intake_id.removeprefix('I-')}"

    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, good_drafts()))

    result, outcome = outcome_of(store, intake_id, run_id)
    assert (result["result"], outcome["result_text"]) == ("awaiting", "awaiting g0")
    assert read_lease(store, intake_id).data["state"] == "held"
    changed = files_on_the_branch(tmp_path, store, result, intake_id, git(tmp_path / "laptop" / "home", "rev-parse", "HEAD"))
    assert sorted(changed) == sorted([f"{folder}/intent.md"] + [f"{folder}/{name}" for name in good_drafts()])
    (call,) = [json.loads(line) for line in (tmp_path / "claude.jsonl").read_text().splitlines()]
    assert call["cwd"].endswith(f"/.sdd/worktrees/{intake_id}")
    assert call["args"][call["args"].index("--tools") + 1] == "Read,Grep,Glob,Write,Edit"   # no Bash
    prompt = call["args"][call["args"].index("-p") + 1]
    assert f"{folder}/intent.md" in prompt and "{{" not in prompt


def test_fr65_a_write_outside_the_drafts_folder_fails_the_run_and_nothing_is_kept(tmp_path):
    store, intake_id, run_id = sent_intake(tmp_path)
    writes = claude_writes(tmp_path, intake_id, good_drafts(), elsewhere={"governance/charter.md": "changed\n"})

    run_intake_job(tmp_path, intake_id, run_id, writes)

    result, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == "failed at drafts-only (governance/charter.md changed)"
    base = git(tmp_path / "laptop" / "home", "rev-parse", "HEAD")
    assert files_on_the_branch(tmp_path, store, result, intake_id, base) == []


def test_fr65_a_features_yml_that_fails_validate_fails_the_run(tmp_path):
    store, intake_id, run_id = sent_intake(tmp_path)
    drafts = {**good_drafts(), "features.yml": DRAFT_MANIFEST.replace("wave: W2", "wave: W9")}

    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, drafts))

    _, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == "failed at validate (F-901 is in unknown wave W9)"


def test_fr76_a_delegation_draft_that_names_other_waves_fails_the_run(tmp_path):
    store, intake_id, run_id = sent_intake(tmp_path)
    drafts = {**good_drafts(), "agent-delegation.yaml": DRAFT_DELEGATION.replace("[W2]", "[W1, W2]")}

    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, drafts))

    _, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == ("failed at waves-named (the DLG-001 draft adds W1, W2 to waves_named; "
                                      "the new waves are W2)")


def test_fr65_a_missing_draft_fails_the_run_and_the_drafts_are_kept(tmp_path):
    store, intake_id, run_id = sent_intake(tmp_path)
    drafts = {name: text for name, text in good_drafts().items() if name != "features.yml"}

    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, drafts))

    result, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == "failed at drafts-missing (features.yml)"
    base = git(tmp_path / "laptop" / "home", "rev-parse", "HEAD")
    assert any(path.endswith("/G0-pack.md") for path in files_on_the_branch(tmp_path, store, result, intake_id, base))


def test_fr65_claude_failing_fails_the_run_at_intake(tmp_path):
    store, intake_id, run_id = sent_intake(tmp_path)

    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, {}), STUB_EXIT="1")

    _, outcome = outcome_of(store, intake_id, run_id)
    assert outcome["result_text"] == "failed at intake (Claude Code exited 1)"


def test_fr73_a_failed_intake_is_not_retried_automatically(tmp_path):
    store, intake_id, run_id = sent_intake(tmp_path)
    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, {}), STUB_EXIT="1")

    assert retry_due(store, read_lease(store, intake_id).data, {"failed": 1, "usage_limit": True}, None) is None
