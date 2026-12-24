"""`sdd-cloud onboard`: the owner's commands for putting this product in the cloud, filled in from its
settings (docs/onboarding.md). It reads sdd-cloud.yaml and the environment, opens no bucket and runs nothing,
so it works before any cloud exists. Two cases, and it prints the one that applies:

- a foundry already exists (SDD_CLOUD_PROJECT and SDD_CLOUD_BUCKET are set): the product joins it under its
  `bucket_prefix`, which the first command registers; only the GitHub App, the base sync and a first run are new;
- nothing exists yet: Terraform from the example values, the credential, the image, the second apply, the
  residency check and the CPU quota, then the same three steps.

Values printed come from the settings, never from the environment (the project and bucket names stay the
owner's, spec Q3): the commands name the variables and the owner's shell fills them in.
"""
from __future__ import annotations

from pathlib import Path

from sdd_cloud.config import CloudConfig

TERRAFORM = "tools/sdd-cloud/terraform"
EXAMPLE_VALUES = f"{TERRAFORM}/examples/owner.tfvars.example"
OWNER_VALUES = f"{TERRAFORM}/owner.tfvars"


def onboard_text(repo: Path, config: CloudConfig, env: dict) -> str:
    repo = Path(repo).resolve()
    cloud_exists = bool(env.get("SDD_CLOUD_PROJECT")) and bool(env.get("SDD_CLOUD_BUCKET"))
    lines = [f"Onboarding {repo.name} to sdd-cloud (settings: {repo / 'sdd-cloud.yaml'})", ""]
    lines += settings_summary(config)
    lines.append("")
    if cloud_exists:
        lines.append("SDD_CLOUD_PROJECT and SDD_CLOUD_BUCKET are set in this shell: the product joins that foundry.")
        lines.append("")
        lines += join_existing(repo, config)
    else:
        lines.append("SDD_CLOUD_PROJECT or SDD_CLOUD_BUCKET is not set: these steps make the foundry first, then add "
                     "the product. If a foundry exists, export both and run this command again.")
        lines.append("")
        lines += make_foundry(repo, config)
        lines += join_existing(repo, config, numbered_from=9)
    lines.append("")
    lines += checks(repo, config)
    return "\n".join(lines)


def settings_summary(config: CloudConfig) -> list[str]:
    prefix = config.bucket_prefix or "(none: this product uses the bucket's own keys, as the first product did)"
    shards = config.gate_suite.get("shards") if config.gate_suite else None
    github = config.github or {}
    rows = [("base branch", config.base_branch), ("region", config.region), ("bucket prefix", prefix),
            ("gate suite shards", str(shards) if shards else "(no gate suite settings)"),
            ("vCPU budget", f"max {config.vcpu['max']}, heavy {config.vcpu['heavy']}, light {config.vcpu['light']}"
             if config.vcpu else "(none)"),
            ("GitHub App", f"app {github['app_id']}, installation {github['installation_id']}, {github['repository']}"
             if github else "(not set: the cloud cannot push or open pull requests until runbook 10.1 is done)")]
    width = max(len(name) for name, _ in rows)
    return [f"  {name.ljust(width)}  {value}" for name, value in rows]


def make_foundry(repo: Path, config: CloudConfig) -> list[str]:
    tf = repo / TERRAFORM
    return [
        "Make the foundry (runbook section 1; once per cloud project):",
        f"  1. Terraform's state bucket, by hand, in {config.region}:",
        f"       gcloud storage buckets create gs://$SDD_CLOUD_STATE_BUCKET --project=$SDD_CLOUD_PROJECT "
        f"--location={config.region} --uniform-bucket-level-access --public-access-prevention",
        "       gcloud storage buckets update gs://$SDD_CLOUD_STATE_BUCKET --versioning",
        f"  2. Your values: cp {repo / EXAMPLE_VALUES} {repo / OWNER_VALUES}, then fill project_id, bucket_name and "
        "the retention numbers (owner.tfvars is ignored by git; never a secret in it).",
        f"     gate_suite_shards must be {config.gate_suite.get('shards') if config.gate_suite else 'the shards in sdd-cloud.yaml'}; "
        f"heavy_cpu and light_cpu must be {config.vcpu['heavy']} and {config.vcpu['light']} (sdd-cloud.yaml vcpu).",
        "  3. First apply, without the jobs (the image and the secret do not exist yet):",
        f"       terraform -chdir={tf} init -backend-config=\"bucket=$SDD_CLOUD_STATE_BUCKET\"",
        f"       terraform -chdir={tf} apply -var-file=owner.tfvars -var=create_jobs=false",
        "  4. The model credential's value: runbook section 2 (gcloud secrets versions add; the value never touches a file).",
        f"  5. The image: cd {repo} && sdd-cloud image build --dry-run, then sdd-cloud image build (writes image_digest).",
        f"  6. Second apply, with the jobs: terraform -chdir={tf} apply -var-file=owner.tfvars",
        f"  7. Residency: terraform -chdir={tf} show -json > /tmp/sdd-cloud-show.json && "
        f"python3 {tf}/tests/check_locations.py /tmp/sdd-cloud-show.json  (must say every location is allowed)",
        f"  8. CPU quota: read Cloud Run CPU for {config.region} in the console's Quotas page and set vcpu.max in "
        f"sdd-cloud.yaml to it (now {config.vcpu['max'] if config.vcpu else '?'}). Export SDD_CLOUD_PROJECT and "
        "SDD_CLOUD_BUCKET (the bucket_name you chose) in your shell profile.",
        "",
    ]


def join_existing(repo: Path, config: CloudConfig, numbered_from: int = 1) -> list[str]:
    n = numbered_from
    prefix_note = (f"registers repos/{config.bucket_prefix}/ in the bucket on first use; nothing else shares it"
                   if config.bucket_prefix else "uses the bucket's own keys: set bucket_prefix in sdd-cloud.yaml "
                                                "first if another product already uses this bucket")
    return [
        "Add the product (once per repository):",
        f"  {n}. GitHub App and branch rules: runbook section 10.1 (the app pushes sdd/* branches and opens the wave's "
        "pull request; set github.app_id, installation_id and repository in sdd-cloud.yaml).",
        f"  {n + 1}. Register and upload the base: cd {repo} && sdd-cloud sync-base   ({prefix_note}).",
        f"  {n + 2}. First feature: sdd approve F-001 start --by <owner login> on the laptop, then sdd-cloud run F-001; "
        "sdd-cloud status shows it queued, the dispatcher starts it on its schedule, sdd-cloud pull F-001 brings it back.",
    ]


def checks(repo: Path, config: CloudConfig) -> list[str]:
    return [
        "Check:",
        f"  terraform -chdir={repo / TERRAFORM} plan -var-file=owner.tfvars -detailed-exitcode exits 0 (nothing left to change)",
        "  sdd-cloud status lists this repository's queue under its prefix",
        "  the first pull report shows the engine line (engine: <version>) and the stage result",
        "Undo, in words: tear down with runbook section 7 (protect_jobs=false, then terraform destroy); a product leaves a shared "
        "bucket by deleting its repos/<prefix>/ folder and its repositories/ entry after its features are pulled.",
    ]
