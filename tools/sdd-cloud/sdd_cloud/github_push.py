"""The cloud's pushes to GitHub and each wave's pull request (phase 7, package P17; spec FR-89, FR-93,
SC-18; plan section 20, D23, D24; ADR-SDDC-19; tasks T164, T166).

Only the coordinator job may read the GitHub App's private key (T165). Terraform gives it the secret's
name in SDD_GITHUB_APP_KEY_SECRET, never its value; the job reads the key from Secret Manager only when
it pushes, so the key is never in any process's environment, and Claude, which the coordinator also
runs, never sees it. With `coordination.wave_approvals` on and `github` set in sdd-cloud.yaml, the
coordinator:
1. signs an app token, a JSON Web Token (RS256), with the image's `openssl`; it lasts ten minutes;
2. exchanges it for an installation token, which lasts an hour;
3. pushes `sdd/` branches only. The push guard refuses any other ref, and the base and `main` by
   name, before any network call; GitHub's branch rules refuse them again (runbook 10.1);
4. when a wave is done, opens one pull request from `sdd/W<n>` into the base, with the end pack as
   its text (T166).
The token never reaches a command line or a log: git reads it from its environment (GIT_CONFIG_*),
and the API from a request header.

The jobs never read GitHub (D24): the bucket stays what they work from, and the pushes are copies for
the owner to follow.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from sdd_cloud.config import ConfigError, load_config
from sdd_cloud.dispatch import compact
from sdd_cloud.backends.base import AlreadyExists, NotFound
from sdd_cloud.layout import queue_key, wave_end_pack_key, wave_pull_request_key
from sdd_cloud.waves import read_wave, rebuild_wave_base, wave_branch

KEY_SECRET_ENV = "SDD_GITHUB_APP_KEY_SECRET"   # the secret's name, which Terraform sets; never its value
API = "https://api.github.com"
METADATA_TOKEN = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
SECRET_MANAGER = "https://secretmanager.googleapis.com/v1"
PUSHABLE = "sdd/"
NEVER_PUSHED = ("main",)   # with the base: the owner's alone (SC-18)
BODY_LIMIT = 60000   # characters; GitHub takes at most 65536 in a pull request's text
TOKEN_LIFETIME = 540   # seconds; GitHub accepts an app token of at most ten minutes, and the clock may lag
CLOCK_ALLOWANCE = 60   # seconds; the token is dated a minute back, as GitHub advises


class PushRefused(RuntimeError):
    """The push or pull request cannot go ahead. The message says why."""


def push_after_gate(repo: Path, config, branch: str, environ: dict, now: int, post=None, remote: str | None = None,
                    read_secret=None) -> str:
    """After a gate the coordinator approved under wave approvals: push the feature's branch from the
    gate's rebuilt repository. The guard runs before the token is asked for."""
    refusal = push_refusal(config)
    if refusal:
        return f"nothing pushed: {refusal}"
    guard([branch], config.base_branch)
    token = installation_token(config.github, app_key(environ, read_secret), now, post)
    return push(repo, [branch], config.base_branch, remote or remote_url(config.github), token)


def push_wave(store, work: Path, wave: str, environ: dict, now: int, post=None, remote: str | None = None,
              read_secret=None) -> str:
    """The coordinator's `push` kind, after a wave merge: push the wave's newest base from the bucket."""
    record = read_wave(store, wave)
    if record is None:
        return f"{wave}: nothing pushed: the bucket has no base for it"
    repo = rebuild_wave_base(store, Path(work) / "push", wave, record)
    config = repository_settings(repo)
    refusal = push_refusal(config) if config is not None else "the wave's commit has no sdd-cloud.yaml that loads"
    if refusal:
        return f"{wave}: nothing pushed: {refusal}"
    branch = wave_branch(wave)
    guard([branch], config.base_branch)
    token = installation_token(config.github, app_key(environ, read_secret), now, post)
    said = f"{wave}: {push(repo, [branch], config.base_branch, remote or remote_url(config.github), token)} at {record['commit'][:12]}"
    try:
        opened = open_pull_request(store, repo, config, wave, token, post)
    except OSError as error:   # GitHub refused it, or the network failed: the push stands
        opened = f"pull request not opened: {error}"
    return f"{said}; {opened}" if opened else said


def open_pull_request(store, repo: Path, config, wave: str, token: str, post=None) -> str | None:
    """T166 (FR-93): once the wave is done, one pull request from `sdd/W<n>` into the base, with the end
    pack as its text, for the owner's end approval. The driver closes the wave when R-W<n> is merged
    into it. Returns a line, or None while the wave is not done."""
    if not wave_closed(repo, wave):
        return None
    try:
        opened = json.loads(store.read(wave_pull_request_key(wave))[0])
        return f"its pull request is open already (#{opened['number']})"
    except NotFound:
        pass
    if config.base_branch in NEVER_PUSHED:   # the owner's alone: never even a pull request from the cloud
        return (f"no pull request: the base is {config.base_branch}, and the cloud never opens one into main "
                f"(the owner reviews the end pack and runs: sdd-cloud wave land {wave})")
    answer = (post or post_json)(f"{API}/repos/{config.github['repository']}/pulls", token, {
        "title": f"Wave {wave}: end approval", "head": wave_branch(wave), "base": config.base_branch,
        "body": end_pack_text(store, wave), "maintainer_can_modify": False})
    try:
        store.create(wave_pull_request_key(wave), json.dumps({"number": answer["number"], "url": answer["html_url"]}).encode())
    except AlreadyExists:   # another push recorded it meanwhile
        pass
    return f"opened pull request #{answer['number']} into {config.base_branch}"


def wave_closed(repo: Path, wave: str) -> bool:
    """The driver's own record that the wave is closed, in the wave's state."""
    state = Path(repo) / ".sdd" / "state" / f"{wave}.json"
    return state.is_file() and bool(json.loads(state.read_text()).get("closed"))


def end_pack_text(store, wave: str) -> str:
    """The end pack the starter wrote when R-W<n> started (T162), cut to what a pull request's text can hold."""
    try:
        text = store.read(wave_end_pack_key(wave))[0].decode()
    except NotFound:
        return f"The end pack for {wave} is not in the bucket; `sdd-cloud status` shows the wave."
    if len(text) <= BODY_LIMIT:
        return text
    return text[:BODY_LIMIT] + f"\n\n(The end pack goes on: the whole of it is {wave_end_pack_key(wave)} in the bucket.)"


def enqueue_push(store, feature_id: str, run_id: str, wave: str, now: str) -> str:
    """After a wave merge, which runs in a step job without the app's key: a `push` entry, which the
    dispatcher starts at once as the coordinator's `push` kind, without a slot. Returns its key."""
    entry = {"kind": "push", "feature": feature_id, "run_id": run_id, "wave": wave, "class": "push",
             "priority": 0, "queued_at": now}
    key = queue_key(0, compact(now), f"{run_id}-push")
    store.put_bytes(key, json.dumps(entry, sort_keys=True).encode())
    return key


def push_refusal(config) -> str | None:
    """Why the cloud pushes nothing for this repository, or None: the switch, then the settings."""
    if not config.coordination.get("wave_approvals"):
        return "coordination.wave_approvals is off, so the cloud pushes nothing"
    if not config.github:
        return "sdd-cloud.yaml has no github settings, so the cloud pushes nothing (runbook 10.1)"
    return None


def guard(refs: list, base_branch: str) -> None:
    """The push guard: only `sdd/` branches, never the base or `main`. Raises PushRefused before
    anything leaves the job."""
    for ref in refs:
        name = ref.removeprefix("refs/heads/")
        if name == base_branch or name in NEVER_PUSHED or not name.startswith(PUSHABLE) or ":" in name:
            raise PushRefused(f"{name}: the cloud pushes only {PUSHABLE} branches, never the base or main (FR-89, SC-18)")


def app_token(app_id: int, key_pem: str, now: int) -> str:
    """Step 1: a JSON Web Token for the app, signed RS256 with `openssl`, so no new library is added.
    The key goes to a file only this process can read, deleted as soon as it is signed."""
    header = encode({"alg": "RS256", "typ": "JWT"})
    claims = encode({"iat": now - CLOCK_ALLOWANCE, "exp": now + TOKEN_LIFETIME, "iss": str(app_id)})
    signed = f"{header}.{claims}"
    with tempfile.TemporaryDirectory() as folder:
        key = Path(folder) / "app.pem"
        key.touch(mode=0o600)
        key.write_text(key_pem)
        done = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key)], input=signed.encode(),
                              capture_output=True)
    if done.returncode != 0:
        raise PushRefused("openssl could not sign the app token: the app's key in Secret Manager does not read "
                          "as a private key (runbook 10.1)")
    return f"{signed}.{base64url(done.stdout)}"


def installation_token(github: dict, key_pem: str, now: int, post=None) -> str:
    """Step 2: the hour-long installation token for this repository."""
    answer = (post or post_json)(f"{API}/app/installations/{github['installation_id']}/access_tokens",
                                 app_token(github["app_id"], key_pem, now), {})
    return answer["token"]


def post_json(url: str, bearer: str, body: dict) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": f"Bearer {bearer}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "sdd-cloud"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.loads(answer.read())


def push(repo: Path, refs: list, base_branch: str, remote: str, token: str | None) -> str:
    """Step 3: push `refs` from `repo` to `remote`, only forward (no force), after the guard."""
    guard(refs, base_branch)
    env = {**os.environ, **(git_auth(token) if token else {})}
    specs = [f"refs/heads/{name}:refs/heads/{name}" for name in (ref.removeprefix("refs/heads/") for ref in refs)]
    done = subprocess.run(["git", "push", "--porcelain", remote, *specs], cwd=repo, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        raise PushRefused(f"git push of {', '.join(refs)} failed: {(done.stderr or done.stdout).strip().splitlines()[-1:]}")
    return f"pushed {', '.join(refs)}"


def git_auth(token: str) -> dict:
    """The token as an HTTP header git reads from its environment, never from its command line."""
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
            "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}"}


def encode(value: dict) -> str:
    return base64url(json.dumps(value, separators=(",", ":")).encode())


def base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def app_key(environ: dict, read_secret=None) -> str:
    """The app's private key, read now from the secret whose name Terraform gave the coordinator job only
    (T165). Only that job's identity may read it. The key never goes into a message."""
    name = environ.get(KEY_SECRET_ENV)
    if not name:
        raise PushRefused(f"the GitHub App's key is not in this job ({KEY_SECRET_ENV} is not set); "
                          "only the coordinator job has it (T165)")
    try:
        return (read_secret or read_secret_manager)(environ.get("SDD_CLOUD_PROJECT", ""), name)
    except (OSError, KeyError, ValueError) as error:   # OSError: the network, as urllib raises it
        raise PushRefused(f"the GitHub App's key could not be read from the secret {name} "
                          f"({type(error).__name__}); store it as runbook 10.1 says") from None


def read_secret_manager(project: str, name: str) -> str:
    """The newest version of the secret `name`, through Secret Manager's API, as the job's own identity:
    the job asks the metadata server for that identity's token, as the Google libraries do."""
    with urllib.request.urlopen(urllib.request.Request(METADATA_TOKEN, headers={"Metadata-Flavor": "Google"}),
                                timeout=10) as answer:
        token = json.loads(answer.read())["access_token"]
    request = urllib.request.Request(f"{SECRET_MANAGER}/projects/{project}/secrets/{name}/versions/latest:access",
                                     headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return base64.b64decode(json.loads(answer.read())["payload"]["data"]).decode()


def remote_url(github: dict) -> str:
    return f"https://github.com/{github['repository']}.git"


def repository_settings(repo: Path):
    """sdd-cloud.yaml at the wave's commit, or None."""
    try:
        return load_config(Path(repo) / "sdd-cloud.yaml")
    except ConfigError:
        return None
