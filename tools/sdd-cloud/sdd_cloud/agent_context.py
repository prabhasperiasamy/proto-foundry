"""Who is running sdd-cloud: a person at a terminal, or an agent in a Claude Code session (spec
FR-47, FR-48; plan section 7.2, "Spoofing"; tasks T031, T032).

Claude Code sets CLAUDECODE=1 in the shells it starts (implementation-notes.md T031). In such a
session `decide` is allowed only to the coordinator, within the product owner's written delegation
DLG-001, and `records` not at all: records and decisions in the owner's name come from the owner.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml

AGENT_SESSION_VARIABLE = "CLAUDECODE"
COORDINATOR = "claude-coordinator"

# Gates DLG-001 does not delegate. Its not_delegated list starts "Constitution amendments"; the start
# gate (ADR-ENGINE-01) is the owner's approval of a feature's brief before any agent works on it.
NOT_DELEGATED_GATES = ("constitution", "start")


def in_agent_session(environ) -> bool:
    return environ.get(AGENT_SESSION_VARIABLE) == "1"


def delegation_refusal(repo: Path, driver: Path, feature_id: str, gate: str, by: str | None,
                       manifest: Path) -> str | None:
    """Why `decide` may not record this decision from an agent session, or None if DLG-001 allows
    it. The login and expiry rule is the driver's own (sdd_governed.delegated_agent). `manifest` is
    the repository's features.yml, which gives the feature's wave."""
    if by != COORDINATOR:
        return (f"in a Claude Code session, decide accepts only --by {COORDINATOR}, within DLG-001. "
                "The owner decides from their own terminal.")
    governed = load_sdd_governed(driver)
    text = delegation_text(repo, governed)
    if text is None:
        return f"there is no DLG-001 ({governed.DELEGATION}), so no decision is delegated to {COORDINATOR}."
    if not governed.delegated_agent(by, Path(repo)):
        return f"DLG-001 does not name {by}, or it has expired. The owner decides."
    wave = feature_waves(manifest).get(feature_id)
    if not named_by_dlg001(yaml.safe_load(text) or {}, feature_id, wave):
        return f"DLG-001 does not name {feature_id}" + (f" or its wave {wave}" if wave else "") + ". The owner decides."
    if gate in NOT_DELEGATED_GATES:
        return f"DLG-001 does not delegate the {gate} gate. The owner decides."
    return None


def named_by_dlg001(record: dict, feature_id: str, wave: str | None) -> bool:
    """DLG-001 names a feature by itself (`features_named`) or by its wave (`waves_named`): Q18: B,
    the proposal the owner applied on 18 Dec 2026 (docs/proposals/dlg-001-waves-named.md)."""
    return feature_id in (record.get("features_named") or []) or wave in (record.get("waves_named") or [])


def feature_waves(manifest: Path) -> dict[str, str]:
    """Each feature's wave as the driver reads it (tools/sdd.py, load_manifest): its `wave` or
    `phase`, else the first wave, which is W1 when the manifest lists none. Empty with no manifest."""
    data = yaml.safe_load(Path(manifest).read_text()) if Path(manifest).is_file() else None
    if not isinstance(data, dict):
        return {}
    first = (data.get("waves") or data.get("phases") or [{"id": "W1"}])[0]["id"]
    return {str(feature["id"]): feature.get("wave") or feature.get("phase") or first
            for feature in data.get("features") or []}


def delegation_text(repo: Path, governed) -> str | None:
    """DLG-001 as the driver reads it, or None if there is none. A driver with the owner's patch of 11 Dec 2026 reads it
    as committed at the main checkout's HEAD (sdd_governed.delegation_on_base), never from a working copy, so
    sdd-cloud reads the same copy and the two cannot disagree (T103). An older driver read the file in `repo`."""
    if hasattr(governed, "delegation_on_base"):
        return governed.delegation_on_base(Path(repo))
    path = Path(repo) / governed.DELEGATION
    return path.read_text() if path.is_file() else None


def load_sdd_governed(driver: Path):
    """The driver's sdd_governed module, from beside the driver, so both read DLG-001 the same way."""
    spec = importlib.util.spec_from_file_location("sdd_governed", Path(driver).parent / "sdd_governed.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
