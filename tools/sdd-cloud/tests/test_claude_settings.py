"""The repository's Claude Code settings apply in the job as on the laptop (tasks T067; spec FR-05).

The phase 1 probe (part C, 8 Dec 2026) logged: "Ignoring 17 permissions.allow entries from
.claude/settings.json: this workspace has not been trusted." On the laptop the owner trusts the
main checkout, so its allow list applies; in the job's fresh home nothing was trusted. The job
must record the same trust for the restored repository, and nothing wider, then check that Claude
Code no longer warns before the stage runs. The check starts Claude Code with no credential, so it
stops at sign-in and costs nothing.

A stub `claude` (tests/fixtures/stub-claude) copies the pinned version's behaviour; the image's
self-test checks the real one.
"""
import json
import os

import pytest
from conftest import FIXTURES
from gitrepo import TEST_IDENTITY, git

from sdd_cloud.claude_settings import RepositorySettingsIgnored, check_repository_settings_apply, trust_repository

STUB_CLAUDE_DIR = FIXTURES / "stub-claude"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository whose .claude/settings.json has allow entries, a worktree, and an empty home."""
    repo = tmp_path / "work" / "repo"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "base")
    git(repo, "config", "user.name", TEST_IDENTITY[0])
    git(repo, "config", "user.email", TEST_IDENTITY[1])
    (repo / ".claude").mkdir()
    (repo / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"allow": ["Bash(ls:*)"]}}))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "probe")
    git(repo, "worktree", "add", "-q", "-b", "sdd/F-900", str(repo / ".sdd" / "worktrees" / "F-900"), "base")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("STUB_CLAUDE_LOG", str(tmp_path / "claude-calls.jsonl"))
    return repo


def job_env(tmp_path, **extra):
    return {**os.environ, "PATH": f"{STUB_CLAUDE_DIR}:{os.environ['PATH']}", "HOME": str(tmp_path / "home"), **extra}


def claude_json(tmp_path) -> dict:
    return json.loads((tmp_path / "home" / ".claude.json").read_text())


def test_trust_records_exactly_the_restored_repository(repo, tmp_path):
    trust_repository(tmp_path / "home", repo)
    assert claude_json(tmp_path) == {"projects": {str(repo): {"hasTrustDialogAccepted": True}}}


def test_trust_keeps_what_the_home_already_holds(repo, tmp_path):
    existing = {"numStartups": 3, "projects": {"/elsewhere": {"hasTrustDialogAccepted": False, "allowedTools": []},
                                               str(repo): {"history": ["kept"]}}}
    (tmp_path / "home" / ".claude.json").write_text(json.dumps(existing))
    trust_repository(tmp_path / "home", repo)
    assert claude_json(tmp_path) == {
        "numStartups": 3,
        "projects": {"/elsewhere": {"hasTrustDialogAccepted": False, "allowedTools": []},
                     str(repo): {"history": ["kept"], "hasTrustDialogAccepted": True}}}


def test_the_check_refuses_when_claude_code_would_ignore_the_repository_settings(repo, tmp_path):
    with pytest.raises(RepositorySettingsIgnored, match="has not been trusted"):
        check_repository_settings_apply(repo, job_env(tmp_path))


def test_the_check_passes_once_the_repository_is_trusted(repo, tmp_path):
    trust_repository(tmp_path / "home", repo)
    check_repository_settings_apply(repo, job_env(tmp_path))


def test_trusting_the_repository_covers_its_worktrees(repo, tmp_path):
    # Claude Code asks about the main repository's path from a worktree (Observed in the image).
    trust_repository(tmp_path / "home", repo)
    check_repository_settings_apply(repo / ".sdd" / "worktrees" / "F-900", job_env(tmp_path))


def test_the_check_never_passes_a_credential_to_claude_code(repo, tmp_path):
    trust_repository(tmp_path / "home", repo)
    synthetic = {"ANTHROPIC_API_KEY": "synthetic-not-a-key", "CLAUDE_CODE_OAUTH_TOKEN": "synthetic-not-a-token",
                 "CLAUDE_CODE_USE_VERTEX": "1"}
    check_repository_settings_apply(repo, job_env(tmp_path, **synthetic))
    calls = [json.loads(line) for line in (tmp_path / "claude-calls.jsonl").read_text().splitlines()]
    assert calls == [{"credentials": []}]


def test_the_check_refuses_when_claude_code_is_missing(repo, tmp_path):
    with pytest.raises(RepositorySettingsIgnored, match="Claude Code"):
        check_repository_settings_apply(repo, {"PATH": str(tmp_path / "empty"), "HOME": str(tmp_path / "home")})
