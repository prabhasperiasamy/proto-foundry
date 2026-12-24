"""`sdd-cloud image build`: the owner's one command that repeats the cloud image build (tasks
T063; part C steps 3 and 5 of the phase 1 evidence; plan section 11; spec FR-07, FR-09, NFR-05, Q10).

Owner, 8 Dec 2026: "can you add these commands all into one executable CI pipeline file so I can
repeat the build when there are changes to image in future?" The owner runs it and applies.

Stub `gcloud` and `terraform` (tests/fixtures/stub-cloud) stand first on PATH and log each call,
so no test reaches Google Cloud. Project, bucket and digests are synthetic.
"""
import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import FIXTURES, MODULE_DIR
from driver import REPO_ROOT
from gitrepo import BASE_BRANCH, TEST_IDENTITY, git

from sdd_cloud.cli import main
from sdd_cloud.image_build import image_inputs

STUB_CLOUD_DIR = FIXTURES / "stub-cloud"
BUILD_ID = "0000-probe-build"
OLD_DIGEST = "sha256:" + "a" * 64
NEW_DIGEST = "sha256:" + "0123456789abcdef" * 4
TFVARS = (
    'project_id   = "probe-project"\n'
    'bucket_name  = "probe-bucket"\n'
    f'image_digest = "{OLD_DIGEST}" # from the last build\n'
    "noncurrent_days = 30\n"
)
TERRAFORM = Path("tools/sdd-cloud/terraform")
SUBMIT = ["builds", "submit", "--project=probe-project", "--region=australia-southeast1",
          "--gcs-source-staging-dir=gs://probe-bucket/build/source",
          "--config=tools/sdd-cloud/image/cloudbuild.yaml", "--substitutions=_REGION=australia-southeast1",
          "--async", "--format=value(id)", "."]


def make_image_repo(root: Path) -> Path:
    """A repository with a stand-in for every file the image copies, the real ignore files,
    sdd-cloud.yaml and the owner's (git-ignored) owner.tfvars."""
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", BASE_BRANCH)
    git(repo, "config", "user.name", TEST_IDENTITY[0])
    git(repo, "config", "user.email", TEST_IDENTITY[1])
    for line in (MODULE_DIR / "image" / "Dockerfile.dockerignore").read_text().splitlines():
        if line.startswith("!"):
            entry = repo / line[1:]
            target = entry if entry.suffix else entry / "stand-in.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("stand-in\n")
    image = repo / "tools" / "sdd-cloud" / "image"
    shutil.copy(MODULE_DIR / "image" / "Dockerfile.dockerignore", image / "Dockerfile.dockerignore")
    (image / "Dockerfile").write_text("FROM scratch\n")
    (image / "cloudbuild.yaml").write_text("steps: []\n")
    (repo / TERRAFORM).mkdir(parents=True)
    shutil.copy(MODULE_DIR / "terraform" / ".gitignore", repo / TERRAFORM / ".gitignore")
    shutil.copy(FIXTURES / "sdd-cloud.round-trip.yaml", repo / "sdd-cloud.yaml")
    (repo / "README.md").write_text("probe repository\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "probe image repository")
    (repo / TERRAFORM / "owner.tfvars").write_text(TFVARS)
    return repo


@pytest.fixture
def repo(tmp_path, monkeypatch):
    repo = make_image_repo(tmp_path)
    monkeypatch.chdir(repo)
    monkeypatch.delenv("SDD_CLOUD_FOLDER", raising=False)
    monkeypatch.setenv("SDD_CLOUD_PROJECT", "probe-project")
    monkeypatch.setenv("SDD_CLOUD_BUCKET", "probe-bucket")
    monkeypatch.setenv("PATH", f"{STUB_CLOUD_DIR}:{os.environ['PATH']}")
    monkeypatch.setenv("STUB_CLOUD_LOG", str(tmp_path / "cloud-calls.jsonl"))
    monkeypatch.setenv("STUB_BUILD_ID", BUILD_ID)
    monkeypatch.setenv("STUB_DIGEST", NEW_DIGEST)
    return repo


def cloud_calls(tmp_path) -> list[dict]:
    log = tmp_path / "cloud-calls.jsonl"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def tfvars(repo) -> str:
    return (repo / TERRAFORM / "owner.tfvars").read_text()


def assert_refused(capsys, tmp_path, repo, *words):
    assert main(["image", "build"]) == 1
    error = capsys.readouterr().err
    for word in words:
        assert word in error
    assert cloud_calls(tmp_path) == []
    assert tfvars(repo) == TFVARS


# --- the commit the image is built from ---

def test_an_uncommitted_change_to_a_file_the_image_copies_is_refused(repo, tmp_path, capsys):
    (repo / "tools" / "sdd.py").write_text("changed\n")
    assert_refused(capsys, tmp_path, repo, "tools/sdd.py", "commit")


def test_an_untracked_file_in_a_folder_the_image_copies_is_refused(repo, tmp_path, capsys):
    (repo / "tools" / "sdd-cloud" / "sdd_cloud" / "new_module.py").write_text("new\n")
    assert_refused(capsys, tmp_path, repo, "tools/sdd-cloud/sdd_cloud/new_module.py")


def test_a_change_to_the_build_file_is_refused(repo, tmp_path, capsys):
    (repo / "tools" / "sdd-cloud" / "image" / "cloudbuild.yaml").write_text("steps: [changed]\n")
    assert_refused(capsys, tmp_path, repo, "tools/sdd-cloud/image/cloudbuild.yaml")


def test_a_change_the_image_does_not_copy_does_not_stop_the_build(repo, tmp_path, capsys):
    (repo / "README.md").write_text("edited\n")
    assert main(["image", "build"]) == 0, capsys.readouterr().err


# --- settings and the owner's variables file, checked before anything is submitted ---

@pytest.mark.parametrize("name", ["SDD_CLOUD_PROJECT", "SDD_CLOUD_BUCKET"])
def test_a_missing_project_or_bucket_is_refused(repo, tmp_path, capsys, monkeypatch, name):
    monkeypatch.delenv(name)
    assert_refused(capsys, tmp_path, repo, name)


def test_a_region_outside_australia_is_refused(repo, tmp_path, capsys):
    config = repo / "sdd-cloud.yaml"
    config.write_text(config.read_text().replace("australia-southeast1", "us-central1"))
    git(repo, "commit", "-q", "-am", "probe: region outside Australia")
    assert_refused(capsys, tmp_path, repo, "us-central1")


def test_no_owner_tfvars_is_refused(repo, tmp_path, capsys):
    (repo / TERRAFORM / "owner.tfvars").unlink()
    assert main(["image", "build"]) == 1
    assert "owner.tfvars" in capsys.readouterr().err
    assert cloud_calls(tmp_path) == []


@pytest.mark.parametrize("text", [TFVARS.replace(f'image_digest = "{OLD_DIGEST}" # from the last build\n', ""),
                                  TFVARS + f'image_digest = "{OLD_DIGEST}"\n'])
def test_owner_tfvars_without_exactly_one_image_digest_line_is_refused(repo, tmp_path, capsys, text):
    (repo / TERRAFORM / "owner.tfvars").write_text(text)
    assert main(["image", "build"]) == 1
    assert "image_digest" in capsys.readouterr().err
    assert cloud_calls(tmp_path) == []
    assert tfvars(repo) == text


# --- the build, the digest and the plan ---

def test_the_build_submits_writes_the_digest_and_plans_but_never_applies(repo, tmp_path, capsys):
    assert main(["image", "build"]) == 0
    output = capsys.readouterr().out
    calls = cloud_calls(tmp_path)

    assert [(call["tool"], call["args"][:2]) for call in calls] == [
        ("gcloud", ["builds", "submit"]), ("gcloud", ["builds", "log"]), ("gcloud", ["builds", "describe"]),
        ("terraform", ["plan", "-var-file=owner.tfvars"])]
    assert calls[0]["args"] == SUBMIT
    assert Path(calls[0]["cwd"]).resolve() == repo.resolve()
    assert calls[3]["args"] == ["plan", "-var-file=owner.tfvars"]
    assert Path(calls[3]["cwd"]).resolve() == (repo / TERRAFORM).resolve()

    assert tfvars(repo) == TFVARS.replace(OLD_DIGEST, NEW_DIGEST)
    assert git(repo, "rev-parse", "HEAD") in output
    assert OLD_DIGEST in output and NEW_DIGEST in output
    assert "terraform apply -var-file=owner.tfvars" in output


def test_a_failed_build_is_refused_and_owner_tfvars_is_unchanged(repo, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("STUB_BUILD_STATUS", "FAILURE")
    assert main(["image", "build"]) == 1
    assert "FAILURE" in capsys.readouterr().err
    assert [call["tool"] for call in cloud_calls(tmp_path)] == ["gcloud", "gcloud", "gcloud"]
    assert tfvars(repo) == TFVARS


@pytest.mark.parametrize("digest", ["latest", "sha256:" + "a" * 63, "sha256:" + "A" * 64])
def test_a_digest_of_the_wrong_form_is_refused_and_owner_tfvars_is_unchanged(repo, tmp_path, capsys,
                                                                             monkeypatch, digest):
    monkeypatch.setenv("STUB_DIGEST", digest)
    assert main(["image", "build"]) == 1
    assert "digest" in capsys.readouterr().err
    assert "terraform" not in [call["tool"] for call in cloud_calls(tmp_path)]
    assert tfvars(repo) == TFVARS


def test_dry_run_prints_every_command_and_runs_and_writes_nothing(repo, tmp_path, capsys):
    assert main(["image", "build", "--dry-run"]) == 0
    output = capsys.readouterr().out
    assert shlex.join(["gcloud", *SUBMIT]) in output     # quoted, so the owner can paste it
    assert "terraform plan -var-file=owner.tfvars" in output
    assert "terraform apply -var-file=owner.tfvars" in output
    assert cloud_calls(tmp_path) == []
    assert tfvars(repo) == TFVARS


# --- what the upload to Cloud Build leaves out (.gcloudignore at the repository root) ---

def ignored_by(rules: str, paths: list[str], folder: Path) -> list[str]:
    """The paths that these gitignore-style rules leave out (gcloudignore uses the same syntax)."""
    folder.mkdir()
    git(folder, "init", "-q")
    (folder / ".gitignore").write_text(rules)
    result = subprocess.run(["git", "check-ignore", "--no-index", "--stdin"], cwd=folder, input="\n".join(paths),
                            capture_output=True, text=True)
    return result.stdout.split()


def test_gcloudignore_keeps_the_gitignore_rules():
    assert "#!include:.gitignore" in (REPO_ROOT / ".gcloudignore").read_text().splitlines()


def test_gcloudignore_leaves_out_the_owners_variables_and_terraform_working_files(tmp_path):
    private = ["tools/sdd-cloud/terraform/owner.tfvars", "tools/sdd-cloud/terraform/owner.tfvars.json",
               "tools/sdd-cloud/terraform/.terraform/providers/registry.terraform.io/x",
               "tools/sdd-cloud/terraform/terraform.tfstate", "tools/sdd-cloud/terraform/terraform.tfstate.backup"]
    rules = (REPO_ROOT / ".gcloudignore").read_text()
    assert ignored_by(rules, private, tmp_path / "rules") == private


def test_gcloudignore_and_gitignore_keep_every_file_the_image_copies(tmp_path):
    tracked = git(REPO_ROOT, "ls-files", "--", *image_inputs(REPO_ROOT)).splitlines()
    assert "tools/sdd-cloud/image/Dockerfile" in tracked
    rules = (REPO_ROOT / ".gitignore").read_text() + "\n" + (REPO_ROOT / ".gcloudignore").read_text()
    assert ignored_by(rules, tracked, tmp_path / "rules") == []


def test_every_path_the_dockerfile_copies_is_sent_to_the_build():
    # Dockerfile.dockerignore sends nothing unless a "!" line lists it, so a COPY of an unlisted
    # path fails in Cloud Build (T036, 10 Dec: build 3fcf9400 failed on tools/sdd-cloud/prompts).
    image = MODULE_DIR / "image"
    sent = [line[1:] for line in (image / "Dockerfile.dockerignore").read_text().splitlines() if line.startswith("!")]
    copied = []
    for line in (image / "Dockerfile").read_text().splitlines():
        if not line.startswith("COPY "):
            continue
        words = shlex.split(line)
        if not words[1].startswith(("--from=", "<<")):
            copied += words[1:-1]   # every source; the last word is the destination

    assert copied, "no COPY lines found"
    unsent = [path for path in copied if not any(path == item or path.startswith(item + "/") for item in sent)]
    assert unsent == [], f"the Dockerfile copies paths the ignore file does not send: {unsent}"


# --- 0.2.2: the image is built from the engine, with the foundry's values file named ------------------------------

def test_the_engine_root_has_the_package_files_the_image_copies():
    """The Dockerfile warms npm and installs Playwright's Chromium from package.json and its lock at the root; the
    engine root carries the sample's, so the image is built from the engine, not from a product."""
    for name in ("package.json", "package-lock.json"):
        assert (REPO_ROOT / name).is_file(), name
    package = json.loads((REPO_ROOT / "package.json").read_text())
    assert package["private"] is True
    pinned = package["devDependencies"]["@playwright/test"]
    lock = json.loads((REPO_ROOT / "package-lock.json").read_text())
    assert lock["packages"]["node_modules/@playwright/test"]["version"] == pinned


def test_a_values_file_outside_the_checkout_is_read_written_and_planned_by_its_path(repo, tmp_path, capsys):
    """A build from the engine root names the foundry's owner.tfvars, which lives elsewhere."""
    (repo / TERRAFORM / "owner.tfvars").unlink()
    elsewhere = tmp_path / "foundry" / "owner.tfvars"
    elsewhere.parent.mkdir()
    elsewhere.write_text(TFVARS)

    assert main(["image", "build", "--tfvars", str(elsewhere)]) == 0

    assert elsewhere.read_text() == TFVARS.replace(OLD_DIGEST, NEW_DIGEST)
    calls = cloud_calls(tmp_path)
    assert calls[3]["args"] == ["plan", f"-var-file={elsewhere.resolve()}"]
    assert Path(calls[3]["cwd"]).resolve() == (repo / TERRAFORM).resolve()
    assert f"terraform apply -var-file={elsewhere.resolve()}" in capsys.readouterr().out


def test_dry_run_with_a_values_file_elsewhere_names_it_and_writes_nothing(repo, tmp_path, capsys):
    elsewhere = tmp_path / "owner.tfvars"
    elsewhere.write_text(TFVARS)
    assert main(["image", "build", "--dry-run", "--tfvars", str(elsewhere)]) == 0
    assert f"set image_digest in {elsewhere.resolve()}" in capsys.readouterr().out
    assert cloud_calls(tmp_path) == []
    assert elsewhere.read_text() == TFVARS

