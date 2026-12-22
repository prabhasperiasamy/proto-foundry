"""Under wave approvals the intake's DLG-001 draft names no wave (phase 7; spec FR-76, FR-85; tasks T173).

The owner's decision of 20 Dec 2026, in the sdd-cloud session, on the proposal T173's end-to-end test
raised ("The DLG-001 draft proposal - Yes"):
- Phase 6's rule (FR-76) has the draft add every new wave to `waves_named`. With wave approvals on, that
  names W2 before its start approval, and only W2's missing wave base keeps it from starting.
- So with wave approvals on, the draft adds no wave. Each `wave approve-start W<n>` names its own wave
  (wave_acts.name_wave), so `waves_named` holds only waves the owner has started.
- With wave approvals off, FR-76 stands: the draft adds exactly the new waves.
"""
import types

import pytest

from sdd_cloud.intake import fill_prompt, waves_problem

GOVERNED = types.SimpleNamespace(DELEGATION="governance/decisions/agent-delegation.yaml")
FOLDER = "drafts/intake/20261220-abcd"
SETTINGS = {"manifest": "features.yml", "driver": "tools/sdd.py", "worktree_ignored_keep": []}
# A new product: no manifest or DLG-001 on the base yet, and the drafted manifest has two waves.
DRAFT_MANIFEST = ("waves:\n  - {id: W1, name: First wave}\n  - {id: W2, name: Second wave}\nfeatures:\n"
                  "  - {id: F-900, title: Probe feature, wave: W1}\n  - {id: F-901, title: Second probe, wave: W2}\n")


def inputs(wave_approvals):
    return {"feature": "I-20261220-abcd", "settings": {**SETTINGS, "wave_approvals": wave_approvals}}


def worktree_with_drafts(tmp_path, waves_named):
    """The intake's worktree after Claude: the drafted manifest and a DLG-001 draft naming `waves_named`."""
    worktree = tmp_path / "worktree"
    drafts = worktree / FOLDER
    drafts.mkdir(parents=True)
    (drafts / "features.yml").write_text(DRAFT_MANIFEST)
    (drafts / "agent-delegation.yaml").write_text(
        f'id: DLG-001\ndelegate_github: claude-coordinator\nexpires: "2099-12-31"\nwaves_named: {waves_named}\n')
    (worktree / ".specify" / "memory").mkdir(parents=True)
    (worktree / ".specify" / "memory" / "constitution.md").write_text("# Constitution\n")
    return worktree, drafts


def test_under_wave_approvals_the_prompt_asks_the_draft_to_add_no_wave(tmp_path):
    worktree, _ = worktree_with_drafts(tmp_path, "[]")

    text = fill_prompt("I-20261220-abcd", FOLDER, inputs(True), GOVERNED, worktree)

    assert "{{" not in text
    assert "with no wave added to `waves_named`" in text
    assert "each start approval names its own wave" in text
    assert "with exactly the new waves" not in text


def test_without_wave_approvals_the_prompt_keeps_fr76(tmp_path):
    worktree, _ = worktree_with_drafts(tmp_path, "[]")

    text = fill_prompt("I-20261220-abcd", FOLDER, inputs(False), GOVERNED, worktree)

    assert "with exactly the new waves (waves in your `features.yml` that the current manifest does not have) " \
        "added to `waves_named` (FR-76)" in text
    assert "with no wave added to `waves_named`" not in text


def test_under_wave_approvals_a_draft_that_names_no_wave_passes(tmp_path):
    worktree, drafts = worktree_with_drafts(tmp_path, "[]")

    assert waves_problem(worktree, drafts, inputs(True), GOVERNED) is None


@pytest.mark.parametrize("named, added", [("[W1, W2]", "W1, W2"), ("[W2]", "W2")])
def test_under_wave_approvals_a_draft_that_names_a_wave_fails_the_run(tmp_path, named, added):
    worktree, drafts = worktree_with_drafts(tmp_path, named)

    assert waves_problem(worktree, drafts, inputs(True), GOVERNED) == (
        f"waves-named (the DLG-001 draft adds {added} to waves_named; under wave approvals it adds no wave: "
        "each start approval names its own)")


def test_without_wave_approvals_fr76_still_asks_for_exactly_the_new_waves(tmp_path):
    worktree, drafts = worktree_with_drafts(tmp_path, "[W1, W2]")
    assert waves_problem(worktree, drafts, inputs(False), GOVERNED) is None

    worktree, drafts = worktree_with_drafts(tmp_path / "none", "[]")
    assert waves_problem(worktree, drafts, inputs(False), GOVERNED) == (
        "waves-named (the DLG-001 draft adds no wave to waves_named; the new waves are W1, W2)")
