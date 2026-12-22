"""`sdd-cloud intake <intent.md>`, the laptop's half (phase 6, package P6; spec FR-64, FR-66; tasks T124).

Before an intent file leaves the laptop it must pass two checks, and a refusal names every reason:
- the real-data check: the owner's attestation line in the file (Q16: A);
- the secret scan: gitleaks with the base commit's rules.
Then the intent travels with the base branch as a bundle and a manifest, under a lease for I-<id>,
and a light `intake` run is queued. The job's half (the drafts) is T125.
"""
import json
import random
import re
import shutil
import string
import subprocess

import pytest

from driver import make_sdd_home
from gitrepo import git
from test_round_trip import CONFIG

from sdd_cloud.backends.localfs import FolderObjectStore
from sdd_cloud.cli import CliRefusal, command_line, intake
from sdd_cloud.dispatch import queue_entries
from sdd_cloud.intake import ATTESTATION
from sdd_cloud.layout import dispatch_settings_key, input_folder, local_lease_copy
from sdd_cloud.lease import read_lease

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

INTENT = f"# Intent\n\nA synthetic probe product, delivered in one wave.\n\n{ATTESTATION}\n"


def write_intent(tmp_path, text=INTENT):
    path = tmp_path / "my-intent.md"
    path.write_text(text)
    return path


def fake_secret_line():
    """A line gitleaks' default generic-api-key rule finds: a key name and a value made when the test
    runs, so no secret-like text sits in this file. The value is the same each run: a random one is
    missed about 1 time in 50, when it happens to contain one of the rule's stopwords (Observed,
    18 Dec 2026, gitleaks 8.30.1)."""
    value = "".join(random.Random(125).choices(string.ascii_letters + string.digits, k=32))
    return f'api_key = "{value}"\n'


def sent_nothing(store):
    return queue_entries(store) == [] and store.list("features/") == []


def test_fr64_intake_sends_the_intent_with_the_base_as_a_light_intake_run(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    intent = write_intent(tmp_path)

    report = intake(home, intent, CONFIG, store, runner=None)

    (intake_id,) = [entry["feature"] for _, _, entry in queue_entries(store)]
    assert re.fullmatch(r"I-\d{8}-[0-9a-f]{4}", intake_id)
    lease = read_lease(store, intake_id).data
    folder = input_folder(intake_id, lease["run_id"])
    inputs = json.loads(store.read(f"{folder}/manifest.json")[0])
    assert (inputs["action"], inputs["stage"], inputs["class"], lease["class"]) == ("intake", "intake", "light", "light")
    assert inputs["base_commit"] == git(home, "rev-parse", CONFIG.base_branch)
    assert sorted(inputs["files"]) == ["intent.md", "repo.bundle"]
    assert store.read(f"{folder}/intent.md")[0] == intent.read_bytes()
    store.get_file(f"{folder}/repo.bundle", tmp_path / "repo.bundle")
    heads = subprocess.run(["git", "bundle", "list-heads", str(tmp_path / "repo.bundle")], capture_output=True,
                           text=True, check=True).stdout
    assert f"refs/heads/{CONFIG.base_branch}" in heads
    assert json.loads(store.read(dispatch_settings_key())[0])["slots"] == CONFIG.slots   # a new repository's first run
    assert local_lease_copy(home, intake_id).is_file()
    assert report.startswith(f"{intake_id}: queued as run {lease['run_id']}.")


def test_fr66_an_intent_without_the_attestation_line_is_refused_with_the_line_to_add(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")

    with pytest.raises(CliRefusal) as refused:
        intake(home, write_intent(tmp_path, INTENT.replace(ATTESTATION, "")), CONFIG, store, runner=None)

    assert "no attestation line" in str(refused.value)
    assert ATTESTATION in str(refused.value)
    assert sent_nothing(store)


def test_fr66_an_intent_with_a_secret_is_refused_without_printing_it(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    secret_line = fake_secret_line()

    with pytest.raises(CliRefusal) as refused:
        intake(home, write_intent(tmp_path, INTENT + secret_line), CONFIG, store, runner=None)

    assert "the secret scan found generic-api-key at line 6" in str(refused.value)
    assert secret_line.split('"')[1] not in str(refused.value)
    assert sent_nothing(store)


def test_fr66_every_reason_is_given_at_once(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")

    with pytest.raises(CliRefusal) as refused:
        intake(home, write_intent(tmp_path, "# Intent\n" + fake_secret_line()), CONFIG, store, runner=None)

    assert "no attestation line" in str(refused.value) and "the secret scan found" in str(refused.value)


def test_fr64_a_missing_intent_file_is_refused(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")

    with pytest.raises(CliRefusal, match="no intent file at"):
        intake(home, tmp_path / "missing.md", CONFIG, store, runner=None)


def test_fr15_uncommitted_driver_inputs_are_refused_as_for_run(tmp_path):
    home = make_sdd_home(tmp_path)
    store = FolderObjectStore(tmp_path / "bucket")
    (home / "features.yml").write_text((home / "features.yml").read_text() + "# an edit not committed\n")

    with pytest.raises(CliRefusal, match="uncommitted changes under driver_inputs"):
        intake(home, write_intent(tmp_path), CONFIG, store, runner=None)
    assert sent_nothing(store)


def test_fr64_the_command_takes_the_intent_file():
    assert command_line().parse_args(["intake", "intent.md"]).intent == "intent.md"
