"""`sdd-cloud pull I-<id>` (phase 6, package P6; spec FR-67; tasks T126).

Pull brings an intake back as it brings back a stage: its branch sdd/I-<id> into a worktree, its log,
and the lease given back. The driver has no row for an intake, so instead of the driver's status it
prints where the drafts are and the owner's next steps: read and move the drafts into place, approve
G0, commit, then push and sync the base. Every step is a human act; pull does none of them.
"""
import json

from driver import DRIVER
from gitrepo import git
from test_intake_job import DRAFT_MANIFEST, claude_writes, good_drafts, run_intake_job, sent_intake
from test_round_trip import CONFIG

from sdd_cloud.cli import driver_status, pull
from sdd_cloud.layout import local_lease_copy
from sdd_cloud.lease import read_lease


def laptop(tmp_path):
    return tmp_path / "laptop" / "home"


def pulled_after(tmp_path, drafts, elsewhere=None):
    """An intake run with what the stand-in Claude writes, then pulled: (the laptop, the id, the report)."""
    store, intake_id, run_id = sent_intake(tmp_path)
    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, drafts, elsewhere))
    report = pull(laptop(tmp_path), intake_id, CONFIG, store, DRIVER)
    assert read_lease(store, intake_id) is None
    return laptop(tmp_path), intake_id, report


def test_fr67_pull_brings_the_drafts_back_on_the_intake_branch(tmp_path):
    home, intake_id, report = pulled_after(tmp_path, good_drafts())

    worktree = home / ".sdd" / "worktrees" / intake_id
    drafts = worktree / "drafts" / "intake" / intake_id.removeprefix("I-")
    assert (drafts / "features.yml").read_text() == DRAFT_MANIFEST
    assert (drafts / "intent.md").is_file()
    assert git(worktree, "rev-parse", "--abbrev-ref", "HEAD") == f"sdd/{intake_id}"
    assert not local_lease_copy(home, intake_id).exists()
    assert "drafted" in (home / ".sdd" / "logs" / f"{intake_id}.log").read_text()   # the stand-in Claude's words
    assert all(row["id"] != intake_id for row in driver_status(home, CONFIG, DRIVER))   # the driver is unaffected
    assert report.splitlines()[:2] == [f"{intake_id}: awaiting g0",
                                       f"drafts: .sdd/worktrees/{intake_id}/drafts/intake/{intake_id.removeprefix('I-')}/"]


def test_fr67_pull_prints_the_owners_next_steps_with_this_repositorys_places(tmp_path):
    _, _, report = pulled_after(tmp_path, good_drafts())

    for line in ("1. Read the drafts, starting with G0-pack.md, and change what you need.",
                 "     baseline/*  ->  governance/baseline/",
                 "     features.yml  ->  features.yml",
                 "     agent-delegation.yaml  ->  governance/decisions/agent-delegation.yaml",
                 "     G0-pack.md  ->  governance/packs/baseline/G0-pack.md",
                 "   python3 governance/scripts/check_gate.py --gate G0 --baseline",
                 f"4. Commit them on {CONFIG.base_branch}.",
                 f"5. Push {CONFIG.base_branch}, then send the new base to the cloud:",
                 "   sdd-cloud sync-base"):
        assert line in report.splitlines(), line
    assert "governance/approvals/project/G0.yaml" in report


def test_fr67_a_failed_intake_comes_back_with_its_drafts_and_says_so(tmp_path):
    drafts = {**good_drafts(), "features.yml": DRAFT_MANIFEST.replace("wave: W2", "wave: W9")}

    home, intake_id, report = pulled_after(tmp_path, drafts)

    assert report.splitlines()[0] == f"{intake_id}: failed at validate (F-901 is in unknown wave W9)"
    assert "Fix the drafts yourself, or send the intent file again with sdd-cloud intake." in report
    assert "1. Read the drafts, starting with G0-pack.md, and change what you need." in report


def test_fr67_an_intake_that_kept_nothing_says_so_and_lists_no_steps(tmp_path):
    home, intake_id, report = pulled_after(tmp_path, good_drafts(), elsewhere={"governance/charter.md": "changed\n"})

    assert report.splitlines() == [
        f"{intake_id}: failed at drafts-only (governance/charter.md changed)",
        f"Nothing was kept from the run. Its log: .sdd/logs/{intake_id}.log",
        "Send the intent file again with sdd-cloud intake.",
    ]


def test_fr67_a_second_pull_changes_nothing(tmp_path):
    store, intake_id, run_id = sent_intake(tmp_path)
    run_intake_job(tmp_path, intake_id, run_id, claude_writes(tmp_path, intake_id, good_drafts()))
    pull(laptop(tmp_path), intake_id, CONFIG, store, DRIVER)

    assert pull(laptop(tmp_path), intake_id, CONFIG, store, DRIVER) == f"{intake_id}: already pulled. Nothing changed."
    assert json.loads((tmp_path / "claude.jsonl").read_text().splitlines()[0])["cwd"]   # one Claude call only
