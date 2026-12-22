"""The wave's pull request (phase 7, package P17; spec FR-93; plan section 20, P17; ADR-SDDC-19; tasks T166).

When a wave is done (the driver closed it, once R-W<n> was merged into the wave), the coordinator's push
of the wave branch also opens one pull request from `sdd/W<n>` into the base, with the end pack as its
text, for the owner's end approval. It is opened once. It is never opened with wave approvals off, and
never into `main`: there the owner reviews the end pack and runs `wave land` themselves.

The remote is a local bare repository, and GitHub's API a recording stand-in.
"""
import json
import subprocess

import yaml
from driver import make_sdd_home
from gitrepo import BASE_BRANCH, git
from test_github_push import GITHUB, KEY_SECRET, NOW, ON, bare_remote, secret_of
from test_round_trip import FIXTURES

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.github_push import KEY_SECRET_ENV, push_wave
from sdd_cloud.layout import wave_end_pack_key, wave_pull_request_key
from sdd_cloud.waves import save_wave_base, wave_branch

END_PACK = "Ready for review\n\n# Wave W1 end pack\n\n| Feature | Title | Result | Next |\n"


class GitHub:
    """Records each call; answers a token request with a synthetic token and a pull request with its number."""
    def __init__(self):
        self.calls = []

    def __call__(self, url, bearer, body):
        self.calls.append({"url": url, "bearer": bearer, "body": body})
        if url.endswith("/access_tokens"):
            return {"token": "synthetic-installation-token"}
        return {"number": 42, "html_url": "https://github.com/example-owner/example-repo/pull/42"}

    def pull_requests(self):
        return [call for call in self.calls if call["url"].endswith("/pulls")]


def wave_done(tmp_path, settings=ON, base_branch=BASE_BRANCH, closed=True):
    """W1 in the bucket with its end pack; with `closed`, the driver has closed the wave (R-W1 merged)."""
    home = make_sdd_home(tmp_path / "laptop")
    text = (FIXTURES / "sdd-cloud.round-trip.yaml").read_text().replace(f"base_branch: {BASE_BRANCH}", f"base_branch: {base_branch}")
    (home / "sdd-cloud.yaml").write_text(text + settings)
    git(home, "add", "sdd-cloud.yaml")
    git(home, "commit", "-q", "-m", "sdd-cloud settings")
    git(home, "checkout", "-q", "-b", wave_branch("W1"))
    if closed:
        (home / ".sdd" / "state" / "W1.json").write_text(json.dumps({"closed": True, "closed_at": "2026-12-19T05:00:00+00:00"}))
    store = FolderObjectStore(tmp_path / "bucket")
    save_wave_base(home, store, "W1", "2026-12-19T05:00:00+00:00")
    store.put_bytes(wave_end_pack_key("W1"), END_PACK.encode())
    return store


def push(tmp_path, store, github, key, work="job"):
    return push_wave(store, tmp_path / work, "W1", {KEY_SECRET_ENV: KEY_SECRET}, NOW, post=github,
                     remote=str(tmp_path / "github.git"), read_secret=secret_of(key))


def make_app_key(tmp_path):
    """A private key made for this test only, as the app's key in Secret Manager would read."""
    key = tmp_path / "app-key" / "app.pem"
    key.parent.mkdir()
    subprocess.run(["openssl", "genrsa", "-out", str(key), "2048"], check=True, capture_output=True)
    return key


def test_t166_a_done_wave_s_pull_request_goes_from_the_wave_branch_into_the_base_with_the_end_pack(tmp_path):
    store, github, key = wave_done(tmp_path), GitHub(), make_app_key(tmp_path)
    bare_remote(tmp_path)

    said = push(tmp_path, store, github, key)

    (request,) = github.pull_requests()
    assert request["url"] == f"https://api.github.com/repos/{GITHUB['repository']}/pulls"
    assert request["bearer"] == "synthetic-installation-token"
    assert request["body"] == {"title": "Wave W1: end approval", "head": wave_branch("W1"), "base": BASE_BRANCH,
                               "body": END_PACK, "maintainer_can_modify": False}
    assert said.endswith("; opened pull request #42 into base")
    record = json.loads(store.read(wave_pull_request_key("W1"))[0])
    assert (record["number"], record["url"]) == (42, "https://github.com/example-owner/example-repo/pull/42")


def test_t166_the_pull_request_is_opened_once(tmp_path):
    store, github, key = wave_done(tmp_path), GitHub(), make_app_key(tmp_path)
    bare_remote(tmp_path)
    push(tmp_path, store, github, key)

    said = push(tmp_path, store, github, key, work="job-again")

    assert len(github.pull_requests()) == 1
    assert said.endswith("; its pull request is open already (#42)")


def test_t166_a_wave_not_done_opens_no_pull_request(tmp_path):
    store, github, key = wave_done(tmp_path, closed=False), GitHub(), make_app_key(tmp_path)
    bare_remote(tmp_path)

    push(tmp_path, store, github, key)

    assert github.pull_requests() == []


def test_t166_with_the_switch_off_nothing_is_opened(tmp_path):
    off = "coordination: {mode: delegated}\n" + yaml.safe_dump({"github": GITHUB})
    store, github, key = wave_done(tmp_path, settings=off), GitHub(), make_app_key(tmp_path)
    bare_remote(tmp_path)

    said = push(tmp_path, store, github, key)

    assert github.calls == [] and said.startswith("W1: nothing pushed")


def test_t166_never_against_main(tmp_path):
    store, github, key = wave_done(tmp_path, base_branch="main"), GitHub(), make_app_key(tmp_path)
    bare_remote(tmp_path)

    said = push(tmp_path, store, github, key)

    assert github.pull_requests() == []
    assert said.endswith("; no pull request: the base is main, and the cloud never opens one into main "
                         "(the owner reviews the end pack and runs: sdd-cloud wave land W1)")
