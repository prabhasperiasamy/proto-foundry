# sdd-cloud

sdd-cloud runs the SDD driver's feature stages (`tools/sdd.py`) as Cloud Run jobs in an Australian region, one stage per run. It brings each finished stage back to the laptop, where people decide the gates.

From phase 6 on, it also takes one intent file to pull requests. The cloud drafts the baseline, starts the constitution, replanning and the features DLG-001 names, and retries within limits. Five acts stay with people: G0, the constitution gate, naming features in DLG-001, the pr review and merge and push.

From phase 7 on, with `coordination.wave_approvals` on, it takes an intake folder of many file kinds and design inputs, and runs each wave between two approvals of yours: its start and its end. Everything between them is the cloud's, under DLG-001.

- **What it must do:** [`docs/spec.md`](docs/spec.md)
- **How it is built:** [`docs/plan.md`](docs/plan.md), and the decisions in [`docs/adr/`](docs/adr/README.md)
- **The build tasks and their evidence:** [`docs/tasks.md`](docs/tasks.md)
- **Every setting in `sdd-cloud.yaml`:** [`docs/sdd-cloud-yaml.md`](docs/sdd-cloud-yaml.md)
- **How to set up, run, repair and remove it:** [`docs/runbook.md`](docs/runbook.md). Section 9 is the phase 6 flow; section 10 is phase 7's two approvals per wave.

## Running a command

From the repository root, after the sign-ins in the runbook's "Before any procedure":

```
uv run tools/sdd-cloud/sdd-cloud.py <command>
```

Each command prints what it did, or why it refused and what to do instead; a refusal exits with 1. `<command> --help` lists a command's options.

## Commands

### Send work and bring it back

| Command | What it does |
|---|---|
| `run F-NNN` | Sends the feature's next stage to the cloud. `--ready` sends every ready feature. `--merge BRANCH` merges a branch into the feature's branch first. |
| `pull F-NNN` | Brings a finished stage back to the laptop, by fast-forward only. |
| `pull --at-pr-gate` | Brings back every feature the cloud holds at its pr gate. Each report names the pictures check when the feature changes screens (phase 6). |
| `pull --nightly` | Copies the nightly suite's results to `.sdd/coordinator/nightly/`. |
| `decide F-NNN approve\|reject <gate>` | Records a gate decision on the laptop, then sends the next stage. `--no-run` records it only. |
| `sync-base` | Sends the base branch, the laptop's driver state and the dispatcher's settings to the cloud. |
| `onboard` | Prints the owner's steps for putting this product in the cloud, filled in from `sdd-cloud.yaml`; opens no bucket (`docs/onboarding.md` at the engine root). |

### Phase 6: from an intent file to pull requests

| Command | What it does |
|---|---|
| `intake <intent file>` | Sends one intent file, after the real-data and secret checks. An intake run drafts the baseline, `features.yml`, the DLG-001 change and a G0 pack on `sdd/I-<id>`. |
| `pull I-<id>` | Brings the drafts back and prints your next steps: move them into place, approve G0, commit, push, `sync-base`. |
| `land F-NNN` | After you approve the pr gate: merges the feature into the base, asks before it pushes, pushes, and sends the new base to the cloud. `land C-0` and `land R-F-NNN` do the same for the constitution and a replanning run. Only a person runs it. |

The settings `auto_start` (automatic starts) and `retry` (bounded retries) are in [`docs/sdd-cloud-yaml.md`](docs/sdd-cloud-yaml.md).

### Phase 7: two approvals per wave

| Command | What it does |
|---|---|
| `intake <folder>` | Sends an intake folder: `intent.md` at its top, files of many kinds (text, pictures, PDF, Word, PowerPoint, Excel) and a `design/` subfolder of themes, mockups and sample screens. Each file is checked, converted and indexed on the laptop first. |
| `wave approve-start W<n> -m "..."` | Your start approval. For the first wave it brings in the intake's drafts, records G0 and the constitution, names the wave in DLG-001, commits, asks before it pushes, and makes `sdd/W<n>`. A later wave waits for the one before it to land. Only a person runs it. |
| `wave land W<n> -m "..."` | Your end approval, once the cloud has closed the wave. It brings back `sdd/W<n>`, runs the pictures check, shows the end pack and asks, then merges into the base, pushes and writes the next wave's start pack. It waits while a revise feature from a rejection is not merged. Only a person runs it. |
| `wave reject W<n> F-NNN ... -m "..."` | The end approval's other answer. Each named feature gets a revise feature in the same wave, with your words as its description; the cloud builds it, and the wave stays open until it is merged. Asks before it pushes. Only a person runs it. |


### Watch the cloud

| Command | What it does |
|---|---|
| `status` | The coordinator pass's report first (what waits for a person, overdue gates marked; engine feature ENG-01, runbook 11), then every feature in the cloud, what needs action first with its next command, the slots in use, and the starter's newest report. `--json` for the same data as JSON. |
| `watch` | Prints each event as it arrives, with the next command; a `gate-overdue` event with the command that acts. |
| `peek F-NNN` | How far a running stage has got. |
| `logs F-NNN` | The stage's log: Cloud Logging while it runs, the bucket after. `--follow` keeps reading. |
| `draft F-NNN <gate>` | The coordinator's draft decision for a gate. |
| `audit [F-NNN]` | The driver's and the jobs' audit events, merged by time. |

The scheduled jobs: `sdd-dispatch` (the dispatcher), `sdd-nightly` (the full browser suite) and `sdd-pass` (the coordinator pass: the gate watch in code; runbook 11). None is a command here; Cloud Scheduler starts them. Pausing them by hand survives an apply; `schedules_paused` in the Terraform pins them (runbook 12). The nightly stops its suite at a deadline and stores the stop as a result (runbook 12).

### Code gates

| Command | What it does |
|---|---|
| `gate-suite F-NNN` | Runs the feature's full test suite in parallel shards, with gitleaks and its browser specs. `--report` joins the results. |
| `merge-step F-NNN` | Merges the base into the feature's branch on the laptop, after renumbering what both took. |
| `train F-NNN ...` | A merge train: each feature on top of the ones before it, with a gate suite on each. |
| `pictures check F-NNN` | At the pr gate: takes the feature's pictures again on the laptop and compares them with the cloud's. |
| `records F-NNN <files>` | Puts your records into the feature's worktree and commits them. |

### Leases and repairs

| Command | What it does |
|---|---|
| `hold F-NNN` / `release F-NNN` | Stops, or allows again, automatic next runs for the feature. |
| `cancel F-NNN` | Cancels a queued or running run; `pull` then gives the feature back. |
| `lease break F-NNN` | Gives a stuck feature back to the laptop. Asks first. |
| `release-quarantine F-NNN --reason "..."` | Brings back a `secret-found` result that a person has judged a false positive. Asks first. |

### The image

| Command | What it does |
|---|---|
| `image build` | Builds the job image in Cloud Build, sets its digest in your tfvars file and runs `terraform plan`. You apply. `--dry-run` prints each command only. `--tfvars FILE` names a values file outside the checkout: the image is built from the engine checkout at a tagged version (runbook section 3). |

## Tests

From the repository root:

```
uv run --python 3.11 --with pytest --with pyyaml --with google-cloud-storage==3.17.3 --with google-cloud-run==0.16.3 pytest tools/sdd-cloud/tests -q
```

The Terraform tests use a mock Google provider. From `tools/sdd-cloud/terraform`:

```
terraform init -backend=false
```
```
terraform test
```
