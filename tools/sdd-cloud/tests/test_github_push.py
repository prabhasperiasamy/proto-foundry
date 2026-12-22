"""The cloud's pushes to GitHub (phase 7, package P17; spec FR-89, SC-18; plan D23, D24; ADR-SDDC-19;
tasks T164).

Only the coordinator job holds the GitHub App's key. It signs an app token with `openssl`, exchanges it
for an hour-long installation token, and pushes `sdd/` branches only: the push guard refuses the base,
`main` and anything outside `sdd/` before any network call. It pushes the feature branch after each
gate it approves, and the wave branch after each wave merge, which queues a `push` entry the dispatcher
starts at once. With wave approvals off, or no `github` settings, nothing is pushed.

The remote here is a local bare repository, and GitHub's API a recording stand-in. The app's key is
made for each test with `openssl` and never stored.
"""
import base64
import datetime as dt
import json
import subprocess
import sys

import pytest
import yaml
from driver import FEATURE_ID, make_sdd_home
from fake_cloud_run import FakeJobRunner
from gitrepo import BASE_BRANCH, git
from test_round_trip import CONFIG, ENTRYPOINT, FIXTURES, job_env
from test_wave_merge import merge, queue_wave_merge, wave_with_feature_at_pr

from sdd_cloud import github_push
from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.config import load_config
from sdd_cloud.dispatch import COORDINATE_JOB, dispatch, queue_entries
from sdd_cloud.events import read_events
from sdd_cloud.github_push import (KEY_SECRET_ENV, PushRefused, app_token, enqueue_push, guard, push, push_after_gate,
                                   push_refusal, push_wave)
from sdd_cloud.waves import read_wave, save_wave_base, wave_branch

GITHUB = {"app_id": 123456, "installation_id": 7654321, "repository": "example-owner/example-repo"}
ON = "coordination: {mode: delegated, wave_approvals: true}\n" + yaml.safe_dump({"github": GITHUB})
NOW = 1_797_000_000   # 19 Dec 2026, as seconds since 1970
SLOTS = {"total": 3, "heavy": 2}
KEY_SECRET = "sdd-github-app-key"   # the secret's name, as Terraform gives it to the coordinator job


def secret_of(key_file):
    '''A stand-in for Secret Manager: it holds one secret, the app's key, under its name.'''
    def read_secret(project, name):
        assert name == KEY_SECRET
        return key_file.read_text()
    return read_secret


@pytest.fixture
def app_key(tmp_path):
    """A private key made for this test only, as the app's key in Secret Manager would read."""
    key = tmp_path / "app-key" / "app.pem"
    key.parent.mkdir()
    subprocess.run(["openssl", "genrsa", "-out", str(key), "2048"], check=True, capture_output=True)
    return key


class GitHubStandIn:
    """Records each API call and answers with a synthetic installation token."""
    def __init__(self):
        self.calls = []

    def __call__(self, url, bearer, body):
        self.calls.append({"url": url, "bearer": bearer, "body": body})
        return {"token": "synthetic-installation-token"}


def bare_remote(tmp_path):
    remote = tmp_path / "github.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    return remote


def remote_branches(remote):
    return {line.split()[1].removeprefix("refs/heads/"): line.split()[0]
            for line in git(remote, "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads").splitlines()}


def wave_in_bucket(tmp_path, settings=ON):
    """A repository whose sdd-cloud.yaml has `settings`, with W1's branch and base saved in the bucket."""
    home = make_sdd_home(tmp_path / "laptop")
    (home / "sdd-cloud.yaml").write_text((FIXTURES / "sdd-cloud.round-trip.yaml").read_text() + settings)
    git(home, "add", "sdd-cloud.yaml")
    git(home, "commit", "-q", "-m", "sdd-cloud settings")
    git(home, "checkout", "-q", "-b", wave_branch("W1"))
    store = FolderObjectStore(tmp_path / "bucket")
    save_wave_base(home, store, "W1", "2026-12-19T01:00:00+00:00")
    return home, store


# The guard ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("ref", ["main", BASE_BRANCH, "refs/heads/main", "feature/x", "sdd/W1:main", "release/1"])
def test_t164_the_guard_refuses_the_base_main_and_anything_outside_sdd(ref):
    with pytest.raises(PushRefused, match="pushes only sdd/ branches, never the base or main"):
        guard([wave_branch("W1"), ref], BASE_BRANCH)


def test_t164_the_base_and_main_are_refused_before_any_network_call(tmp_path, app_key):
    home, _ = wave_with_feature_at_pr(tmp_path)
    github = GitHubStandIn()
    config = load_config_with(tmp_path, ON)

    for refused in ("main", BASE_BRANCH):
        with pytest.raises(PushRefused):
            push_after_gate(home, config, refused, {KEY_SECRET_ENV: KEY_SECRET}, NOW, post=github,
                            remote="https://example.invalid/never-reached.git", read_secret=secret_of(app_key))
    assert github.calls == []   # no token was asked for


def load_config_with(tmp_path, settings):
    path = tmp_path / "settings" / "sdd-cloud.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text((FIXTURES / "sdd-cloud.round-trip.yaml").read_text() + settings)
    return load_config(path)


# The token ---------------------------------------------------------------------------------------

def test_t164_the_app_token_is_signed_with_openssl_and_names_the_app(tmp_path, app_key):
    token = app_token(GITHUB["app_id"], app_key.read_text(), NOW)

    header, claims, signature = token.split(".")
    assert json.loads(unpadded(header)) == {"alg": "RS256", "typ": "JWT"}
    assert json.loads(unpadded(claims)) == {"iat": NOW - 60, "exp": NOW + 540, "iss": str(GITHUB["app_id"])}
    public = tmp_path / "app-key" / "public.pem"
    subprocess.run(["openssl", "rsa", "-in", str(app_key), "-pubout", "-out", str(public)], check=True, capture_output=True)
    (tmp_path / "signature").write_bytes(unpadded(signature))
    checked = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(public), "-signature", str(tmp_path / "signature")],
                             input=f"{header}.{claims}".encode(), capture_output=True)
    assert checked.returncode == 0, checked.stdout + checked.stderr


def test_t164_a_key_that_is_not_a_private_key_is_refused_without_showing_it():
    with pytest.raises(PushRefused, match="does not read as a private key") as refused:
        app_token(GITHUB["app_id"], "not a key\n", NOW)
    assert "not a key" not in str(refused.value)


def unpadded(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# The pushes --------------------------------------------------------------------------------------

def test_t164_sdd_w1_and_sdd_f900_are_pushed_to_the_remote(tmp_path):
    home, _ = wave_with_feature_at_pr(tmp_path)
    remote = bare_remote(tmp_path)

    push(home, [wave_branch("W1"), f"sdd/{FEATURE_ID}"], BASE_BRANCH, str(remote), None)

    assert remote_branches(remote) == {wave_branch("W1"): git(home, "rev-parse", wave_branch("W1")),
                                       f"sdd/{FEATURE_ID}": git(home, "rev-parse", f"sdd/{FEATURE_ID}")}


def test_t164_after_an_approved_gate_the_feature_branch_is_pushed_with_the_installation_token(tmp_path, app_key):
    home, _ = wave_with_feature_at_pr(tmp_path)
    remote, github = bare_remote(tmp_path), GitHubStandIn()

    said = push_after_gate(home, load_config_with(tmp_path, ON), f"sdd/{FEATURE_ID}", {KEY_SECRET_ENV: KEY_SECRET}, NOW,
                           post=github, remote=str(remote), read_secret=secret_of(app_key))

    assert said == f"pushed sdd/{FEATURE_ID}"
    assert list(remote_branches(remote)) == [f"sdd/{FEATURE_ID}"]
    (call,) = github.calls
    assert call["url"] == f"https://api.github.com/app/installations/{GITHUB['installation_id']}/access_tokens"
    assert json.loads(unpadded(call["bearer"].split(".")[1]))["iss"] == str(GITHUB["app_id"])


def test_t164_the_push_job_pushes_the_wave_s_newest_base(tmp_path, app_key):
    _, store = wave_in_bucket(tmp_path)
    remote, github = bare_remote(tmp_path), GitHubStandIn()

    said = push_wave(store, tmp_path / "job", "W1", {KEY_SECRET_ENV: KEY_SECRET}, NOW, post=github, remote=str(remote), read_secret=secret_of(app_key))

    assert remote_branches(remote) == {wave_branch("W1"): read_wave(store, "W1")["commit"]}
    assert said.startswith(f"W1: pushed {wave_branch('W1')}")


def test_t164_with_the_switch_off_nothing_is_pushed(tmp_path, app_key):
    off = "coordination: {mode: delegated}\n" + yaml.safe_dump({"github": GITHUB})
    _, store = wave_in_bucket(tmp_path, settings=off)
    remote, github = bare_remote(tmp_path), GitHubStandIn()

    said = push_wave(store, tmp_path / "job", "W1", {KEY_SECRET_ENV: KEY_SECRET}, NOW, post=github, remote=str(remote), read_secret=secret_of(app_key))

    assert said == "W1: nothing pushed: coordination.wave_approvals is off, so the cloud pushes nothing"
    assert remote_branches(remote) == {} and github.calls == []
    assert push_refusal(load_config_with(tmp_path, "coordination: {mode: delegated, wave_approvals: true}\n")) == (
        "sdd-cloud.yaml has no github settings, so the cloud pushes nothing (runbook 10.1)")
    assert push_refusal(CONFIG) == "coordination.wave_approvals is off, so the cloud pushes nothing"


# After a wave merge ------------------------------------------------------------------------------

def test_t164_a_wave_merge_queues_a_push_that_the_dispatcher_starts_without_a_slot(tmp_path):
    home, store = wave_with_feature_at_pr(tmp_path, merge_step=True)
    with (home / "sdd-cloud.yaml").open("a") as settings:
        settings.write(ON)
    git(home, "commit", "-q", "-am", "wave approvals and the GitHub App")
    save_wave_base(home, store, "W1", "2026-12-19T01:30:00+00:00")

    merge(home, store, tmp_path, queue_wave_merge(home, store, tmp_path))

    (entry,) = [entry for _, _, entry in queue_entries(store) if entry["kind"] == "push"]
    assert (entry["wave"], entry["feature"]) == ("W1", FEATURE_ID)
    runner = FakeJobRunner()
    for _ in range(SLOTS["total"]):
        runner.add("sdd-step", "running")   # every slot in use
    dispatch(store, runner, SLOTS, now=dt.datetime.now(dt.timezone.utc))
    (run,) = [run for run in runner.runs if run["job"] == COORDINATE_JOB]
    assert run["overrides"]["SDD_JOB_KIND"] == "push" and run["overrides"]["SDD_WAVE"] == "W1"
    assert not [entry for _, _, entry in queue_entries(store) if entry["kind"] == "push"]


def test_t164_with_the_switch_off_a_wave_merge_queues_no_push(tmp_path):
    home, store = wave_with_feature_at_pr(tmp_path, merge_step=True)

    merge(home, store, tmp_path, queue_wave_merge(home, store, tmp_path))

    assert not [entry for _, _, entry in queue_entries(store) if entry["kind"] == "push"]
    enqueue_push(store, FEATURE_ID, "run-1", "W1", "2026-12-19T02:00:00+00:00")   # the entry's shape, once
    (entry,) = [entry for _, _, entry in queue_entries(store) if entry["kind"] == "push"]
    assert entry["class"] == "push"


# The job's push kind -----------------------------------------------------------------------------

def test_t164_the_push_kind_without_the_app_s_key_refuses_before_any_network_call(tmp_path):
    _, store = wave_in_bucket(tmp_path)
    (tmp_path / "job").mkdir()
    env = job_env(tmp_path / "job", tmp_path / "bucket", "run-1", SDD_JOB_KIND="push", SDD_WAVE="W1")

    done = subprocess.run([sys.executable, str(ENTRYPOINT)], capture_output=True, text=True, env=env)

    assert done.returncode == 0, done.stdout + done.stderr
    assert "W1: not pushed: the GitHub App's key is not in this job (SDD_GITHUB_APP_KEY_SECRET is not set)" in done.stdout
    (event,) = [event for event in read_events(store) if event["kind"] == "push-refused"]
    assert event["details"]["wave"] == "W1"


# Reading the key ---------------------------------------------------------------------------------

class Answer:
    def __init__(self, value):
        self.value = value

    def read(self):
        return json.dumps(self.value).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_t164_the_key_is_read_from_secret_manager_as_the_job_s_own_identity(monkeypatch):
    asked = []

    def urlopen(request, timeout):
        asked.append(request)
        if "metadata.google.internal" in request.full_url:
            return Answer({"access_token": "synthetic-access-token"})
        return Answer({"payload": {"data": base64.b64encode(b"synthetic key text").decode()}})
    monkeypatch.setattr(github_push.urllib.request, "urlopen", urlopen)

    key = github_push.app_key({KEY_SECRET_ENV: KEY_SECRET, "SDD_CLOUD_PROJECT": "example-project"})

    assert key == "synthetic key text"
    token_request, secret_request = asked
    assert token_request.get_header("Metadata-flavor") == "Google"
    assert secret_request.full_url == ("https://secretmanager.googleapis.com/v1/projects/example-project/secrets/"
                                       f"{KEY_SECRET}/versions/latest:access")
    assert secret_request.get_header("Authorization") == "Bearer synthetic-access-token"


def test_t164_a_key_that_cannot_be_read_refuses_the_push_and_names_only_the_secret():
    def unreadable(project, name):
        raise OSError("no version of the secret is enabled")

    with pytest.raises(PushRefused, match=f"could not be read from the secret {KEY_SECRET} \\(OSError\\)"):
        github_push.app_key({KEY_SECRET_ENV: KEY_SECRET}, unreadable)
