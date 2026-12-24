# Onboarding a product to the cloud

How a product made with `sdd-engine init` gets its stages running as Cloud Run jobs. The engine supports one **foundry**, a cloud project with one bucket, one job image and one dispatcher, serving many products; each product keeps its objects under `repos/<bucket_prefix>/` (phase 6, spec SC-11). A product can also have a foundry of its own. Either way the steps are the same three for the product, and eight more the first time a foundry is made.

`sdd-cloud onboard`, run in the product, prints these steps with the product's own values filled in from `sdd-cloud.yaml`, and says which case applies from whether `SDD_CLOUD_PROJECT` and `SDD_CLOUD_BUCKET` are set in the shell. It opens no bucket and runs nothing.

```bash
cd /path/to/product && uv run tools/sdd-cloud/sdd-cloud.py onboard
```

## The shared decision

One foundry for all products is the default: cost and operations stay in one place, the image is built once, and a product's isolation is its prefix (a job refuses any prefix but the one it was started with). A product needs its own foundry only when its data may not share a bucket with another product's, or when its cloud project must be a client's. The engine itself does not decide this; the owner does, once, in `sdd-cloud.yaml` (`bucket_prefix`) and in the shell variables.

## Making a foundry (once per cloud project)

Runbook section 1, in order: the Terraform state bucket; `owner.tfvars` from `tools/sdd-cloud/terraform/examples/owner.tfvars.example` with the project, the bucket name and the retention numbers; the first `terraform apply` without the jobs; the model credential's value in Secret Manager (runbook section 2); the image (`sdd-cloud image build`); the second apply with the jobs; the residency check; the CPU quota read from the console and written to `vcpu.max`. Three numbers must agree between the Terraform values and `sdd-cloud.yaml`: `gate_suite_shards` with `gate_suite.shards`, and `heavy_cpu` and `light_cpu` with `vcpu.heavy` and `vcpu.light`. `onboard` prints them.

The project ID and the bucket name are the owner's and live in the shell (`SDD_CLOUD_PROJECT`, `SDD_CLOUD_BUCKET`) and in `owner.tfvars`, which git ignores. They are never in the repository (spec Q3).

## Adding a product (once per repository)

1. **The GitHub App and the branch rules** (runbook section 10.1): the cloud pushes `sdd/*` branches and opens each wave's pull request as an app, never as a person. Set `github.app_id`, `installation_id` and `repository` in `sdd-cloud.yaml`.
2. **Register and upload the base:** `sdd-cloud sync-base`. The first use of the store registers the product's prefix under `repositories/`, so the scheduled dispatcher finds its queue. Run it again whenever the base moves.
3. **The first feature:** approve its start gate on the laptop (`sdd approve F-001 start --by <owner login>`), then `sdd-cloud run F-001`; `sdd-cloud status` shows it queued, the dispatcher starts it on its schedule, and `sdd-cloud pull F-001` brings it back with the engine line in its report.

## The image

A foundry runs one job image for every product. It is built from the engine checkout at a tagged version
(`sdd-cloud image build --tfvars <the foundry's values file>` in the engine), because every file it copies is
engine code and its npm cache and Playwright's Chromium come from the engine root's sample `package.json` and
lock. A product never shapes the image: a tool a product's checks need is an engine change, and products follow
the Playwright version the engine pins (CHANGELOG 0.2.2). The retired `image_extra_tools` setting is refused.

## What stays on the laptop

The start and pull request decisions, the constitution gate, quarantine releases, the pictures check (Q13), the
pull and `land`. Since ENG-01 the gate watch is the cloud's: the `sdd-pass` job reports what waits, raises the
`gate-overdue` incident and queues the pr gate's suite (`tools/sdd-cloud/docs/runbook.md` section 11), so a
laptop session that coordinates is optional and keeps no list of its own.

## Leaving

A product leaves a shared bucket by deleting its `repos/<prefix>/` folder and its `repositories/` entry after its features are pulled. A foundry is torn down with runbook section 7.
