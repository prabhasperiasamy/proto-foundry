"""`sdd-cloud image build`: the owner's one command that repeats the cloud image build (tasks T064;
plan section 11; spec FR-07, FR-09, NFR-05, Q10). Part C steps 3 and 5 of the phase 1 evidence.

Owner, 8 Dec 2026: "One command I run" and "Pipeline plans, I apply". So the command:

1. refuses if a file the image copies has an uncommitted or untracked change, so every image
   matches a commit, and prints that commit;
2. checks the project, bucket and owner.tfvars before anything is submitted;
3. builds in Cloud Build in the Australian region from sdd-cloud.yaml, with the source staged in
   the state bucket, and waits for the result;
4. checks the digest's form, then changes only the image_digest line of owner.tfvars;
5. runs `terraform plan` and prints the apply command. It never applies: the owner does.

`--dry-run` checks the commit and the settings, then prints each command and runs and writes
nothing. Project and bucket come from SDD_CLOUD_PROJECT and SDD_CLOUD_BUCKET, as for `run` and
`pull` (spec Q3: they never go in a repository file).
"""
from __future__ import annotations

import json
import re
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from sdd_cloud.config import CloudConfig
from sdd_cloud.gitops import run_git

IMAGE_DIR = Path("tools/sdd-cloud/image")
TERRAFORM_DIR = Path("tools/sdd-cloud/terraform")
TFVARS_NAME = "owner.tfvars"
PLAN_COMMAND = ["terraform", "plan", f"-var-file={TFVARS_NAME}"]
APPLY_TEXT = f"cd {TERRAFORM_DIR} && terraform apply -var-file={TFVARS_NAME}"


def tfvars_path(repo: Path, chosen: str | None) -> Path:
    """The Terraform values file: owner.tfvars in the checkout's terraform folder, or the file --tfvars names.
    The engine root has no owner.tfvars by design, so a build from the engine (0.2.2: one image per foundry,
    built from the engine at a tagged version) names the foundry's file."""
    return Path(chosen).expanduser().resolve() if chosen else repo / TERRAFORM_DIR / TFVARS_NAME


def plan_command(tfvars: Path, repo: Path) -> list[str]:
    """terraform plan with the values file, run in the checkout's terraform folder; a file outside it is named
    by its full path."""
    if tfvars == repo / TERRAFORM_DIR / TFVARS_NAME:
        return PLAN_COMMAND
    return ["terraform", "plan", f"-var-file={tfvars}"]


def apply_text(tfvars: Path, repo: Path) -> str:
    if tfvars == repo / TERRAFORM_DIR / TFVARS_NAME:
        return APPLY_TEXT
    return f"cd {TERRAFORM_DIR} && terraform apply -var-file={tfvars}"

# Spec FR-09: Terraform takes the image by digest, never by tag (the same check as variables.tf).
DIGEST_FORM = re.compile(r"sha256:[0-9a-f]{64}")
# One `image_digest = "..."` line; a commented-out line does not count.
DIGEST_LINE = re.compile(r'^(\s*image_digest\s*=\s*")([^"]*)(".*)$')

# Cloud Build's final statuses. cloudbuild.yaml allows 2 hours; the wait stops 10 minutes later.
FINISHED = {"SUCCESS", "FAILURE", "INTERNAL_ERROR", "TIMEOUT", "CANCELLED", "EXPIRED"}
POLL_SECONDS = 15
WAIT_LIMIT_SECONDS = 2 * 60 * 60 + 10 * 60


class ImageBuildRefusal(Exception):
    """The image build cannot go ahead. The message says what to do instead."""


@dataclass(frozen=True)
class BuildSettings:
    project: str
    bucket: str
    region: str


def image_inputs(repo: Path) -> list[str]:
    """Every path the image build reads: the Dockerfile's allow list, the Dockerfile, its ignore
    file and the Cloud Build file."""
    ignore_file = repo / IMAGE_DIR / "Dockerfile.dockerignore"
    allowed = [line[1:] for line in ignore_file.read_text().splitlines() if line.startswith("!")]
    return allowed + [str(IMAGE_DIR / name) for name in ("Dockerfile", "Dockerfile.dockerignore", "cloudbuild.yaml")]


def commit_to_build(repo: Path) -> str:
    """The commit the image is built from. Refuses an uncommitted or untracked change to a file the
    image copies: Cloud Build uploads the folder as it is, so the image would match no commit."""
    changed = run_git(repo, "status", "--porcelain", "--untracked-files=all", "--", *image_inputs(repo))
    if changed:
        raise ImageBuildRefusal(f"files the image copies have uncommitted changes:\n{changed}\n"
                                "Commit them first, so the image matches a commit.")
    return run_git(repo, "rev-parse", "HEAD")


def build_settings(config: CloudConfig, environ) -> BuildSettings:
    """Project and bucket from the environment (spec Q3); region from sdd-cloud.yaml, which
    load_config has already checked is in Australia (spec NFR-05)."""
    missing = [name for name in ("SDD_CLOUD_PROJECT", "SDD_CLOUD_BUCKET") if not environ.get(name)]
    if missing:
        raise ImageBuildRefusal(f"set {' and '.join(missing)} to your project's values first.")
    return BuildSettings(environ["SDD_CLOUD_PROJECT"], environ["SDD_CLOUD_BUCKET"], config.region)


def current_digest(tfvars: Path) -> str:
    """The image_digest value in the values file. Refuses before the build if it cannot be changed."""
    if not tfvars.exists():
        raise ImageBuildRefusal(f"{tfvars} does not exist. Copy "
                                f"{TERRAFORM_DIR}/examples/owner.tfvars.example to it and fill it in first "
                                f"(or name your foundry's file with --tfvars).")
    lines = [line for line in tfvars.read_text().splitlines() if DIGEST_LINE.match(line)]
    if len(lines) != 1:
        raise ImageBuildRefusal(f"{tfvars} needs exactly one image_digest line; it has {len(lines)}.")
    return DIGEST_LINE.match(lines[0]).group(2)


def write_digest(tfvars: Path, digest: str) -> None:
    """Change only the image_digest line; every other line, and that line's comment, stay as they are."""
    text = tfvars.read_text()
    lines = [DIGEST_LINE.sub(lambda match: match.group(1) + digest + match.group(3), line)
             for line in text.splitlines()]
    tfvars.write_text("\n".join(lines) + ("\n" if text.endswith("\n") else ""))


def submit_command(settings: BuildSettings) -> list[str]:
    """Start the build and print only its ID (--async), so the result is read from `describe`."""
    return ["gcloud", "builds", "submit", f"--project={settings.project}", f"--region={settings.region}",
            f"--gcs-source-staging-dir=gs://{settings.bucket}/build/source",
            f"--config={IMAGE_DIR}/cloudbuild.yaml", f"--substitutions=_REGION={settings.region}",
            "--async", "--format=value(id)", "."]


def log_command(settings: BuildSettings, build_id: str) -> list[str]:
    return ["gcloud", "builds", "log", build_id, f"--project={settings.project}",
            f"--region={settings.region}", "--stream"]


def describe_command(settings: BuildSettings, build_id: str) -> list[str]:
    return ["gcloud", "builds", "describe", build_id, f"--project={settings.project}",
            f"--region={settings.region}", "--format=json"]


def image_name(settings: BuildSettings, build_id: str) -> str:
    """The name cloudbuild.yaml gives the image: its _IMAGE substitution and the build-<ID> tag."""
    return f"{settings.region}-docker.pkg.dev/{settings.project}/sdd/sdd-cloud:build-{build_id}"


def digest_from(build: dict, name: str) -> str:
    """The new image's digest from the finished build, checked for its form."""
    if build.get("status") != "SUCCESS":
        raise ImageBuildRefusal(f"build {build.get('id')} ended {build.get('status')}; owner.tfvars is unchanged.")
    digests = [image.get("digest", "") for image in build.get("results", {}).get("images", [])
               if image.get("name") == name]
    if len(digests) != 1:
        raise ImageBuildRefusal(f"the build result has no image named {name}; owner.tfvars is unchanged.")
    if not DIGEST_FORM.fullmatch(digests[0]):
        raise ImageBuildRefusal(f"the build gave '{digests[0]}', which is not a digest (sha256: and 64 hex "
                                "characters); owner.tfvars is unchanged.")
    return digests[0]


def wait_for_build(repo: Path, settings: BuildSettings, build_id: str) -> dict:
    """Follow the build's log, then read the build until it has finished."""
    if subprocess.run(log_command(settings, build_id), cwd=repo).returncode != 0:
        print("Could not follow the build log; waiting for the build to finish.")
    waited = 0
    while True:
        described = subprocess.run(describe_command(settings, build_id), cwd=repo, stdout=subprocess.PIPE, text=True)
        if described.returncode != 0:
            raise ImageBuildRefusal(f"could not read build {build_id}; owner.tfvars is unchanged.")
        build = json.loads(described.stdout)
        if build.get("status") in FINISHED:
            return build
        if waited >= WAIT_LIMIT_SECONDS:
            raise ImageBuildRefusal(f"build {build_id} has not finished after {waited // 60} minutes; "
                                    "owner.tfvars is unchanged.")
        time.sleep(POLL_SECONDS)
        waited += POLL_SECONDS


def build_image(repo: Path, config: CloudConfig, environ, dry_run: bool = False, tfvars_file: str | None = None) -> int:
    """Run the five steps in the module docstring. Returns 0; a refusal raises ImageBuildRefusal."""
    settings = build_settings(config, environ)
    tfvars = tfvars_path(repo, tfvars_file)
    old_digest = current_digest(tfvars)
    commit = commit_to_build(repo)
    print(f"Building the image from commit {commit}.")

    if dry_run:
        print("Dry run: nothing below is run or written.")
        for command in (submit_command(settings), log_command(settings, "<build ID>"),
                        describe_command(settings, "<build ID>")):
            print(f"  {shlex.join(command)}")
        print(f"  set image_digest in {tfvars}: {old_digest} -> <digest from the build>")
        print(f"  (in {TERRAFORM_DIR}) {shlex.join(plan_command(tfvars, repo))}")
        print(f"Then you would apply with:\n  {apply_text(tfvars, repo)}")
        return 0

    submitted = subprocess.run(submit_command(settings), cwd=repo, stdout=subprocess.PIPE, text=True)
    build_id = submitted.stdout.strip()
    if submitted.returncode != 0 or not build_id:
        raise ImageBuildRefusal("gcloud builds submit failed (its message is above); owner.tfvars is unchanged.")
    print(f"Cloud Build started build {build_id} in {settings.region}.")
    digest = digest_from(wait_for_build(repo, settings, build_id), image_name(settings, build_id))

    write_digest(tfvars, digest)
    print(f"image_digest in {tfvars}:\n  was {old_digest}\n  now {digest}")
    if subprocess.run(plan_command(tfvars, repo), cwd=repo / TERRAFORM_DIR).returncode != 0:
        raise ImageBuildRefusal(f"terraform plan failed (its message is above). {tfvars.name} now holds {digest}; "
                                f"the old value was {old_digest}.")
    print(f"Read the plan above. If it is right, apply it yourself:\n  {apply_text(tfvars, repo)}")
    return 0
