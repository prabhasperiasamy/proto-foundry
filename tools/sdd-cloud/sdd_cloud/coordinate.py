"""The coordinator in draft mode (spec FR-49, FR-50; plan sections 12 and 13; tasks T048, T049).

When a stage stops at a gate in the cloud, for a feature open to coordination, the dispatcher
queues a `coordinate` run (dispatch.py). The `sdd-coordinate` job then:

1. rebuilds the gate as the laptop would see it after `pull`: the base branch, the feature's
   worktree on the branch the stage left, and the driver state with the gate's review pack;
2. runs Claude Code with `prompts/coordinator-draft.md` and only the Read, Grep and Glob tools;
3. writes the answer as a draft, `features/F-NNN/drafts/<run-id>-<gate>.md`, and a `draft` event.

This module never moves the lease, records no decision and uploads nothing else. In draft mode the
copy it rebuilt is thrown away with the container, and a person (or the coordinator agent within
DLG-001) decides on the laptop with the `decide` command that `status`, `watch` and
`sdd-cloud draft` print. In delegated mode the job hands the rebuilt copy to delegated.py, which
may approve the gate within DLG-001 (spec FR-50).

The features open to coordination are the ones the delegation record names (`coordination` in
sdd-cloud.yaml). `run` passes them to the dispatcher, which has no checkout to read them from.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

from sdd_cloud.agent_context import feature_waves, named_by_dlg001
from sdd_cloud.backends.base import AlreadyExists, NotFound
from sdd_cloud.credentials import keep_only, mode_in
from sdd_cloud.events import publish
from sdd_cloud.gitops import fetch_from_bundle, run_git
from sdd_cloud.layout import draft_key, drafts_prefix, feature_branch, input_folder, result_key
from sdd_cloud.lease import read_lease
from sdd_cloud.manifest import download_with_manifest
from sdd_cloud.redact import credential_values, redact_text
from sdd_cloud.state_archive import TO_LAPTOP, FeatureState, unpack_state

# Beside sdd_cloud/ in the repository, and at /opt/sdd-cloud/prompts in the image.
PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "coordinator-draft.md"
READ_ONLY_TOOLS = "Read,Grep,Glob"
MAX_TURNS = "40"   # PROPOSAL: enough to read a pack, its review and the files they name
DECISION_LINE = re.compile(r"^decision:\s*(approve|reject|owner)\s*$", re.M)
ANSWER_LINES_KEPT = 20   # of an answer that is not a draft, for the owner to read


def coordination_features(repo: Path, config) -> list[str]:
    """The features open to coordination: those the delegation record names, by feature or by wave
    (spec FR-49, FR-53; Q18: B). None when coordination is off, no record is set, or the record does
    not exist yet: a new repository names it before its intake drafts it (T140)."""
    settings = config.coordination
    if settings.get("mode") == "off" or not settings.get("features_from"):
        return []
    path = Path(repo) / settings["features_from"]
    if not path.is_file():
        return []
    record = yaml.safe_load(path.read_text()) or {}
    named = [str(feature) for feature in record.get("features_named") or []]
    waves = feature_waves(Path(repo) / config.manifest)
    # Phase 7, FR-90 (found by T173): under wave approvals each named wave's own replanning is decided in
    # the cloud too, so the dispatcher asks for its draft. The guard still checks the wave at the decision.
    replans = [f"R-{wave}" for wave in record.get("waves_named") or []] if settings.get("wave_approvals") else []
    return named + [feature for feature, wave in waves.items()
                    if feature not in named and named_by_dlg001(record, feature, wave)] + replans


def waiting_gate(store, lease_data: dict) -> str | None:
    """The gate a run stopped at while the cloud still holds it, or None."""
    if lease_data["state"] != "held":
        return None
    result = read_json(store, result_key(lease_data["feature"], lease_data["run_id"]))
    if not result or result["result"] != "awaiting":
        return None
    manifest = read_json(store, f"{result['outputs']}/manifest.json") or {}
    return manifest.get("detail") or (manifest.get("result_text") or "").removeprefix("awaiting ").strip() or None


# The job --------------------------------------------------------------------------------------------

@dataclass
class Drafted:
    """What `write_draft` did. `repo` and `inputs` are set only when it wrote a draft now, for the
    delegated step (delegated.py), which acts on the same rebuilt gate."""
    line: str
    repo: Path | None = None
    inputs: dict | None = None
    decision: str | None = None
    key: str | None = None


def write_draft(store, feature_id: str, run_id: str, gate: str, work: Path, environ: dict, execution: str,
                first=None) -> Drafted:
    """The `sdd-coordinate` job: draft the decision for the gate run `run_id` stopped at. `first(repo, inputs)`
    runs on the rebuilt gate before Claude is asked; a line from it means something else comes first, and
    nothing is drafted now (phase 7, T167: the design check before a pr draft)."""
    key = draft_key(feature_id, run_id, gate)
    if store.list(key):   # an earlier attempt wrote it (spec FR-32): it stands
        return Drafted(f"{feature_id}: the {gate} gate of run {run_id} already has a draft ({key}); nothing to do")
    lease = read_lease(store, feature_id)
    if lease is None or lease.data["run_id"] != run_id or waiting_gate(store, lease.data) != gate:
        return Drafted(f"{feature_id}: run {run_id} is not at the {gate} gate in the cloud now, so no draft")

    repo, inputs = restore_gate(store, feature_id, run_id, work)
    said = first(repo, inputs) if first else None
    if said:
        return Drafted(said)
    env = keep_only(dict(environ), mode_in(environ))   # one credential only (plan section 7.3)
    env.update(DISABLE_UPDATES="1", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
    answer = ask_claude(repo, fill_prompt(feature_id, run_id, gate), env)
    body, decision = draft_body(answer, feature_id, gate)
    stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    text = (f"# Coordinator draft: {feature_id}, {gate} gate\n\n"
            f"Run {run_id}; drafted by {execution} at {stamp}. Draft only: nothing was approved or rejected.\n\n"
            + redact_text(body, credential_values(env)))
    try:
        store.create(key, text.encode())
    except AlreadyExists:
        return Drafted(f"{feature_id}: another attempt drafted the {gate} gate first; its draft stands")
    publish(store, "draft", feature_id, run_id, execution, {"gate": gate, "decision": decision, "draft": key})
    return Drafted(f"{feature_id}: drafted {decision} for the {gate} gate: {key}", repo, inputs, decision, key)


def draft_to_decide(store, feature_id: str, run_id: str, gate: str, work: Path) -> Drafted:
    """Phase 7, T157: the draft already written for this gate, on the gate rebuilt again, so the delegated step
    can decide on it once the gate suite it waited for has ended. Claude Code is not asked again."""
    key = draft_key(feature_id, run_id, gate)
    lease = read_lease(store, feature_id)
    if not store.list(key):
        return Drafted(f"{feature_id}: the {gate} gate of run {run_id} has no draft to decide on")
    if lease is None or lease.data["run_id"] != run_id or waiting_gate(store, lease.data) != gate:
        return Drafted(f"{feature_id}: run {run_id} is not at the {gate} gate in the cloud now, so no decision")
    repo, inputs = restore_gate(store, feature_id, run_id, work)
    decision = draft_decision(store.read(key)[0].decode())
    return Drafted(f"{feature_id}: deciding the {gate} gate on its draft {key}", repo, inputs, decision, key)


def restore_gate(store, feature_id: str, run_id: str, work: Path) -> tuple[Path, dict]:
    """The repository as `pull` would leave it on the laptop: the base branch, the feature's worktree
    on the branch the stage left, and the driver state with the gate's review pack."""
    inputs = download_with_manifest(store, input_folder(feature_id, run_id), work / "inputs")
    result = json.loads(store.read(result_key(feature_id, run_id))[0])
    download_with_manifest(store, result["outputs"], work / "outputs")
    repo = work / "repo"
    run_git(work, "clone", "-q", "--branch", inputs["base_branch"], str(work / "inputs" / "repo.bundle"), str(repo))
    branch = feature_branch(feature_id)
    fetch_from_bundle(repo, work / "outputs" / "repo.bundle", branch, f"refs/heads/{branch}")
    feature = FeatureState(repo, feature_id, inputs["settings"]["worktree_ignored_keep"])
    run_git(repo, "worktree", "add", "-q", str(feature.worktree), branch)
    unpack_state(work / "outputs" / "state.tar.gz", feature, TO_LAPTOP)
    return repo, inputs


def fill_prompt(feature_id: str, run_id: str, gate: str) -> str:
    values = {"FEATURE": feature_id, "GATE": gate, "RUN_ID": run_id,
              "REVIEW_PACK": f".sdd/review/{feature_id}/{gate}.md", "WORKTREE": f".sdd/worktrees/{feature_id}",
              "DELEGATION": "governance/decisions/agent-delegation.yaml"}
    text = PROMPT.read_text()
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    return text


def ask_claude(repo: Path, prompt: str, env: dict, max_turns: str = MAX_TURNS) -> subprocess.CompletedProcess:
    """Claude Code with read tools only: no Bash, Edit or Write, and no MCP server's tools. The design
    check (T167) passes its own `max_turns`."""
    return subprocess.run(["claude", "-p", prompt, "--tools", READ_ONLY_TOOLS, "--strict-mcp-config",
                           "--max-turns", max_turns, "--output-format", "text"],
                          cwd=repo, env=env, capture_output=True, text=True)


def draft_body(answer: subprocess.CompletedProcess, feature_id: str, gate: str) -> tuple[str, str]:
    """(the draft from its decision line on, the decision). An answer that is not a draft becomes a
    question for the owner, with the answer's last lines."""
    found = DECISION_LINE.search(answer.stdout)
    if answer.returncode == 0 and found:
        return answer.stdout[found.start():], found.group(1)
    said = (answer.stdout + answer.stderr).strip().splitlines()[-ANSWER_LINES_KEPT:]
    why = (f"Claude Code exited {answer.returncode}" if answer.returncode
           else "Claude Code's answer had no decision line")
    body = ("decision: owner\n\n## Feedback\nnone\n\n## Reasons\n"
            f"The coordinator job could not draft a decision: {why}. Its answer ended:\n\n"
            + "".join(f"> {line}\n" for line in said)
            + f"\n## Questions for the owner\nDecide this gate from its review pack: sdd-cloud pull {feature_id}, "
              f"then sdd review {feature_id} {gate}.\n")
    return body, "owner"


# Reading drafts on the laptop (FR-50) --------------------------------------------------------------

def decide_command(feature_id: str, gate: str, decision: str) -> str:
    """The exact command for a draft's decision."""
    if decision == "approve":
        return f"sdd-cloud decide {feature_id} approve {gate}"
    if decision == "reject":
        return f'sdd-cloud decide {feature_id} reject {gate} -m "$(sdd-cloud draft {feature_id} {gate} --feedback)"'
    return (f"sdd-cloud draft {feature_id} {gate} (it asks you a question), "
            f"then sdd-cloud decide {feature_id} approve|reject {gate}")


def draft_decision(text: str) -> str:
    found = DECISION_LINE.search(text)
    return found.group(1) if found else "owner"


def draft_feedback(text: str) -> str:
    """The draft's "Feedback" section: the text `decide ... reject -m` passes to the builder."""
    found = re.search(r"^## Feedback\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return found.group(1).strip() if found else ""


def newest_draft(store, feature_id: str, gate: str) -> tuple[str, str] | None:
    """(key, text) of the feature's newest draft for `gate`. Run IDs start with their time, so the
    newest key sorts last."""
    keys = sorted(key for key in store.list(drafts_prefix(feature_id)) if key.endswith(f"-{gate}.md"))
    return (keys[-1], store.read(keys[-1])[0].decode()) if keys else None


def read_json(store, key: str) -> dict | None:
    try:
        return json.loads(store.read(key)[0])
    except NotFound:
        return None
