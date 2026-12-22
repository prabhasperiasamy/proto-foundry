# sdd-cloud: plan

**Ready for review.** How the module described in [`spec.md`](spec.md) is built, with the owner's
answers of 8 December 2026 (spec section 9). Every ADR in [`adr/`](adr/README.md) is signed, and
the owner said to start phase 1. Spec Q13 is decided at the end of phase 1, from the screenshot comparison.

| | |
|---|---|
| Module | `tools/sdd-cloud/` |
| Status | Draft 2, 8 December 2026: the owner's answers applied (base `7203d19` on branch `chore/sdd-cloud`; see the spec's base row) |
| Language | Python 3.11 or later (the driver's language), standard library first |
| Cloud | Google Cloud, region `australia-southeast1` (variable) |
| Labels | **Source**, ASSUMPTION, PROPOSAL, as in the spec |

## 1. Summary

The laptop keeps the repository, the driver state and every human decision. To run a stage, the
`sdd-cloud` command packs the feature's branch, the base branch and the feature's driver state into
a private bucket in Sydney, takes a lease on the feature, and starts a Cloud Run job. The job
rebuilds the same folders the driver uses on the laptop, runs one driver action
(`tools/sdd.py start`, `advance` or `retry`) until the next gate, commits what changed, and puts the
result back in the bucket. `sdd-cloud pull` fast-forwards the local branch and restores the state.
`sdd-cloud decide` records a gate decision locally and sends the next stage. A small dispatcher
starts queued runs within slot limits; schedules keep work moving without the laptop being awake,
and events in the bucket let the owner (or the coordinator agent in the Claude Code chat) see
everything with `status` and `watch` (no push notifications: spec Q6).

## 2. Architecture

```mermaid
flowchart LR
  subgraph Laptop["Laptop (single source of truth)"]
    Owner["Owner / coordinator agent<br/>(Claude Code desktop)"]
    CLI["sdd-cloud CLI"]
    Driver["tools/sdd.py<br/>+ small adapter"]
    Repo[("main checkout<br/>.sdd/ state, worktrees")]
    Owner --> CLI
    CLI --> Driver
    Driver --> Repo
    CLI --> Repo
  end

  subgraph GCP["Google Cloud project (australia-southeast1)"]
    Bucket[("State bucket<br/>bundles, state, leases,<br/>queue, events, logs")]
    Step["Cloud Run jobs<br/>sdd-step (heavy)<br/>sdd-step-light"]
    Coord["Cloud Run job<br/>sdd-coordinate"]
    Disp["Cloud Run job<br/>sdd-dispatch"]
    Night["Cloud Run job<br/>sdd-nightly"]
    Sched["Cloud Scheduler"]
    Secrets["Secret Manager<br/>(no versions from Terraform)"]
    AR["Artifact Registry<br/>sdd image"]
    Build["Cloud Build"]
    Logs["Log bucket (Australia)"]
  end

  Claude["Claude<br/>(Anthropic API: Q5)"]

  CLI -- "upload inputs, lease, queue" --> Bucket
  CLI -- "execute with overrides" --> Disp
  CLI -- "pull results" --> Bucket
  Sched -- "every N minutes" --> Disp
  Sched -- "nightly" --> Night
  Disp -- "execute with overrides" --> Step
  Disp -- "execute" --> Coord
  Step <--> Bucket
  Coord <--> Bucket
  Night <--> Bucket
  Step -- "credential at run time" --> Secrets
  Step --> Claude
  Coord --> Claude
  AR --> Step
  Build --> AR
  Step --> Logs
  CLI -- "status, watch (no push notifications: Q6)" --> Bucket
```

Three rules shape it:

1. **One writer at a time.** A feature belongs either to the laptop or to the cloud. The lease
   object in the bucket says which. Ownership moves to the cloud at `run` and back at `pull`.
2. **One stage per execution.** Each execution ends at the next gate, failure or finish. Nothing
   waits for a person inside a job (spec SC-03).
3. **Thin cloud layer.** All Google Cloud calls go through three small interfaces: `ObjectStore`,
   `JobRunner` and `EventBus`. The rest of the code does not import Google libraries.

## 3. Components and files

```
sdd-cloud.yaml                      repository settings (repository root; spec FR-53)
tools/sdd-cloud/
  sdd-cloud.py                      launcher: a uv script with pinned dependencies, like tools/sdd.py
  README.md                         how to use it (phase 2)
  docs/spec.md, plan.md, tasks.md   these documents; runbook.md (phase 5)
  docs/adr/                         ADR-SDDC-01 to 16, signed by the owner (spec Q9)
  sdd_cloud/
    cli.py                          the commands: run (and run --ready), pull, decide, records, status, logs, watch,
                                    peek, audit, lease, hold, release, cancel, image, nightly
    config.py                       reads and checks sdd-cloud.yaml
    manifest.py                     input and output manifests, SHA-256 of every file
    gitops.py                       wip commit, bundle create and fetch, fast-forward, tree hash
    state_archive.py                packs and unpacks driver state and git-ignored worktree files;
                                    rewrites the worktree path
    lease.py                        the lease states and their allowed moves
    actions.py                      chooses the driver action and the stage class from `sdd status`
    outcome.py                      classifies a finished execution (spec FR-29)
    dispatch.py                     queue, slots, priorities, reconcile leases with executions
    events.py                       event records (bucket objects; no Pub/Sub, spec Q6)
    progress.py                     progress record and checkpoints during a stage
    agent_context.py                tells an agent session from the owner; DLG-001 checks, reusing
                                    tools/sdd_governed.delegated_agent
    redact.py                       removes the credential's value; runs gitleaks
    backends/base.py                ObjectStore, JobRunner, EventBus interfaces
    backends/gcp.py                 Google Cloud implementation (the only file importing Google libraries)
    backends/localfs.py             folder-based implementation for tests and the local container test
  job/entrypoint.py                 the program the container runs (section 6)
  hooks/pre-commit                  refuses commits in a worktree the cloud holds
  prompts/coordinator-draft.md      the coordinator job's prompt (phase 4)
  image/Dockerfile                  the image (section 11)
  image/cloudbuild.yaml             the regional build
  image/self-test.sh                prints tool versions, runs test_hooks.py, checks no credential is baked in
  terraform/                        the setup (section 10)
    versions.tf variables.tf apis.tf storage.tf registry.tf secrets.tf iam.tf jobs.tf
    scheduler.tf logging.tf build.tf outputs.tf
    .gitignore                      keeps the owner's *.tfvars (project, billing) out of git (spec Q3)
    tests/*.tftest.hcl              plan-time tests with a mock provider
    examples/owner.tfvars.example
  tests/                            pytest: unit, adapter, round trip with the folder backend
```

`sdd-cloud.yaml` (repository root) holds everything specific to this repository:

```yaml
base_branch: chore/sdd-factory-setup
driver: tools/sdd.py
manifest: features.yml
driver_inputs: [features.yml, workflows/, prompts/, tools/, agent.env, .specify/, .claude/, governance/]
snapshot_exclude: [test-results/]
worktree_ignored_keep: [.specify/feature.json, .specify/workflows/runs/, .sdd-verify/]
stage_classes:            # the stage that the next action runs -> heavy or light
  heavy: [implement, convergence, revise:pr, retry:implement, retry:verify, retry:fix, retry:converge]
  light: [specify, plan, tasks, revise:spec, revise:plan, revise:tasks, finish]
timeouts: {heavy: 24h, light: 6h}          # PROPOSAL (spec Q11)
slots: {total: 3, heavy: 2}                # PROPOSAL (spec Q11)
records:                                   # where `sdd-cloud records` puts owner records
  - {match: "directory-review-GEN-*.yaml", to: "<path set by the owner>"}
  - {match: "change-records-review-GEN-*.yaml", to: "<path set by the owner>"}
nightly: {command: "npm ci --silent && npm run test:e2e", schedule: "0 1 * * *", timezone: Australia/Sydney}
laptop_only: ["test:e2e:shots-*"]          # spec FR-58, Q13: refused to the agent in a job; empty once cloud pictures are accepted
coordination: {mode: delegated, features_from: governance/decisions/agent-delegation.yaml}  # spec Q8; drafts when DLG-001 does not cover
image_extra_tools: [bicep]                 # optional; npm run test:infra needs it
```

The `records` destinations are left for the owner: the GEN record folders were not confirmed while
writing this plan.

## 4. The round trip

```mermaid
sequenceDiagram
  autonumber
  participant O as Owner or coordinator agent
  participant L as sdd-cloud (laptop)
  participant B as State bucket
  participant D as Dispatcher
  participant J as sdd-step job
  participant S as Secret Manager
  participant C as Claude
  O->>L: sdd-cloud run F-NNN
  L->>L: sdd status --json, choose action and class
  L->>L: main checkout clean? wip commit in worktree
  L->>B: bundle, state archive, then input manifest
  L->>B: create lease if absent (queued), queue entry
  L->>D: dispatch now (same code, owner's credentials)
  D->>J: execute with overrides (SDD_RUN_ID, SDD_FEATURE)
  J->>B: lease: running, execution name
  J->>B: download inputs, check SHA-256
  J->>S: read the credential (api_key or oauth_token mode)
  J->>J: restore repository, worktree, state
  J->>C: sdd.py <action> F-NNN (Spec Kit runs the agents)
  J->>J: classify, wip commit, redact, secret scan
  J->>B: attempt outputs, then result marker (create only)
  J->>B: lease: held; event "awaiting plan"
  B-->>O: `status` or `watch`: "F-NNN awaiting plan: sdd-cloud pull F-NNN"
  O->>L: sdd-cloud pull F-NNN
  L->>B: read result, download, check SHA-256
  L->>L: fetch into refs/remotes/cloud/F-NNN, fast-forward only, restore state
  L->>B: delete lease (only if unchanged since read)
  O->>L: sdd-cloud decide F-NNN approve plan --by <login>
  L->>L: sdd approve (owner identity), then run the next stage
```

What each side does, in order:

**`sdd-cloud run F-NNN` (laptop)**

1. Read `sdd status --json`. Choose the action: `ready` → `start`; `approved` or `rejected` →
   `advance`; `failed` → `retry`. Refuse `awaiting`, `running` (a local `sdd` process on that
   feature, found the way `resume-1601.sh` finds one), `done`, `closed` and `cloud`.
2. Choose the stage class from the gate and `sdd-cloud.yaml` (`stage_classes`).
3. Refuse if the main checkout has uncommitted changes under `driver_inputs` (spec FR-15).
4. In the worktree, commit uncommitted changes (except `snapshot_exclude`) as
   `wip(F-NNN): local changes before cloud run <run-id>`, listing the files in the message body.
5. Create the bundle (`git bundle create` with the feature branch and the base branch, full
   history), the state archive (section 5.3) and the input manifest. Upload them; the manifest last.
6. Create the lease with state `queued` (create only if absent). Write the local lease copy
   `.sdd/cloud/leases/F-NNN.json` and set the worktree's commit guard
   (`git config --worktree core.hooksPath tools/sdd-cloud/hooks`). **Observed:** this repository
   already has `extensions.worktreeConfig = true` and no `core.hooksPath`, so this needs no
   repository-wide change.
7. Add the queue entry and run the dispatch step once with the owner's credentials.
8. Print the run ID and the next commands (`status`, `logs`, `pull`).

**The job** (section 6).

**`sdd-cloud pull F-NNN` (laptop)**

1. Read the lease. If it is `queued` or `running`, say so and stop (or wait with `--wait`).
2. Read the newest result marker for the lease's run and its output manifest. Download and check.
3. `git fetch <bundle> sdd/F-NNN:refs/remotes/cloud/F-NNN`. The local branch must be an ancestor of
   the cloud ref and the worktree must be clean; otherwise stop and show both sides (spec FR-20).
4. Fast-forward the branch in its worktree (`git merge --ff-only`).
5. Unpack the state archive. Rewrite `worktree` in the state file to the local path. Append the
   log to `.sdd/logs/F-NNN.log` under a header naming the execution. Put the audit events in
   `.sdd/audit.d/<execution>.jsonl`.
6. Remove the commit guard and the local lease copy. Delete the lease object, only if its
   generation is the one read in step 1.
7. Print `sdd status` for the feature, the run environment from the outcome (spec FR-57; the pack
   already states it), any laptop steps pending with their commands (spec FR-58), and the next
   command (for example the `decide` line).

`pull` is safe to repeat: if the branch already points at the cloud head and the lease is gone, it
reports "already pulled" and changes nothing.

## 5. State model

### 5.1 Bucket layout

```
gs://<bucket>/
  features/F-NNN/lease.json                         the lease (one per feature)
  features/F-NNN/runs/<run-id>/input/manifest.json  written last by `run`
  features/F-NNN/runs/<run-id>/input/repo.bundle
  features/F-NNN/runs/<run-id>/input/state.tar.gz
  features/F-NNN/runs/<run-id>/attempt-<n>/repo.bundle, state.tar.gz, log.txt,
                                          audit.jsonl, outcome.json, progress.json,
                                          checkpoint.bundle
  features/F-NNN/runs/<run-id>/result.json          create-only marker naming the attempt
  features/F-NNN/drafts/<run-id>-<gate>.md          coordinator drafts (phase 4)
  queue/<priority>-<queued-at>-<run-id>.json
  events/<yyyy-mm-dd>/<time>-<execution>-<kind>.json
  base/<commit>.bundle                              base for the nightly run
  nightly/<commit>/result.json, log.txt, report.tar.gz
  quarantine/<run-id>/...                           outputs held back by the secret scan
  locks/dispatch.json                               one dispatcher at a time
```

A run ID is `F-NNN-<UTC yyyymmddThhmmss>-<4 hex>`. The 4 hex characters only separate two runs in
the same second.

### 5.2 Lease

```mermaid
stateDiagram-v2
  [*] --> queued: run (create only if absent)
  queued --> running: dispatcher starts the execution
  running --> held: result written
  running --> failed: execution ended with no result (dispatcher check)
  held --> queued: delegated decision in the cloud (phase 4b only)
  held --> [*]: pull (delete if unchanged)
  failed --> queued: sdd-cloud run --retry-failed (owner)
  failed --> [*]: lease break (owner, confirmed)
  queued --> held: cancel
  running --> held: cancel (execution cancelled, last checkpoint kept)
```

The lease object holds: `feature`, `run_id`, `state`, `class`, `priority`, `started_by`,
`execution`, `attempt`, `updated_at` and `history` (the last moves). Every change uses the object's
generation number as a precondition, so two writers cannot both win. The capacity slot is not the
lease: a slot is used only while the lease is `running` (spec FR-24).

### 5.3 State archive

| Content | Direction | Why |
|---|---|---|
| `.sdd/state/F-NNN.json` | both ways | the driver's record of the run; `worktree` rewritten each way |
| `.sdd/state/{C-0,W*,R-W*,<dependencies>}.json` | laptop to job only, read-only | `sdd start` checks them (`unmet_before_start`) |
| `.sdd/approvals/F-NNN/` with `*.approved.md` and `_history/` | both ways | gate decisions and the copies used for stale checks |
| `.sdd/review/F-NNN/` with `.pending-*` markers | both ways | review packs; markers stop duplicate "pending" audit lines |
| worktree `.specify/feature.json` | both ways | git-ignored; `feature_dir` reads it first |
| worktree `.specify/workflows/runs/` | both ways | git-ignored; `specify workflow resume` needs it |
| worktree `.sdd-verify/` | both ways | git-ignored; the pr pack reads `verify.exit` and `verify.log` |
| the manifest file named by `SDD_MANIFEST`, if set outside the repository | laptop to job | the phase 1 probe uses a one-feature manifest |
| execution log, audit events, outcome, progress | job to laptop | separate objects, not in the archive |

The worktree's tracked and untracked (not ignored) files travel in the bundle as the `wip` commit.
`node_modules/` never travels: the job runs `npm ci` as the test command already does.

### 5.4 Manifests and outcome

The **input manifest** records: run ID, feature, action, class, base branch, base commit, feature
head, worktree tree hash, merge refs and conflict mode, each file with its size and SHA-256, who
started it (owner login, `claude-coordinator` or `dispatcher`), the previous run (when chained),
and the `sdd-cloud` version.

The **outcome file** records: the result (spec FR-29) with its gate or step, tasks ticked and total,
start and end times, attempt, whether the stage retry was used, the feature head and tree hash
after the stage, each output file's SHA-256, the image digest, the SHA-256 of `tools/sdd.py` and of
the workflow file that ran, the Claude Code version, the run environment (operating system, the
browser the end-to-end tests used and its version, the default sans-serif font; spec FR-57), any
laptop steps pending (spec FR-58), any stop note path, and any conflicting files.

## 6. The job entrypoint

`job/entrypoint.py` runs as the container's command. Steps:

1. Read `SDD_RUN_ID`, `SDD_FEATURE` and `SDD_JOB_KIND` (`step`, `coordinate` or `nightly`) from the
   execution's overrides, and the execution name and attempt from Cloud Run's variables
   (ASSUMPTION A3, checked by T006).
2. Move the lease from `queued` to `running` and record the execution. If the lease names another
   run, stop with `infrastructure-error` (someone else holds the feature).
3. Download the inputs; check every SHA-256 against the manifest.
4. Restore: clone the bundle into `/work/repo` and check out the base branch by name (the driver
   reads it with `git rev-parse --abbrev-ref HEAD`); add the worktree `.sdd/worktrees/F-NNN` on
   `sdd/F-NNN`; unpack the state archive; rewrite `worktree`; compare the worktree's tree hash with
   the manifest.
5. Set the credential for the chosen auth mode and remove every other Claude credential variable
   (as `resume-1601.sh` does today). Set `SDD_CLOUD_JOB=1`, `SDD_HOME=/work/repo`,
   `SDD_AUDIT_FILE=.sdd/audit.d/<execution>.jsonl`, and the variables that turn off Claude Code's
   auto-update (name from the Claude Code environment-variable page; checked at T004). Remove
   `SRIH_BROWSER_CHANNEL`, so the tests use Playwright's Chromium, and set `SDD_RUN_ENVIRONMENT`
   (for example `cloud job <execution>; Linux; browser: Playwright Chromium (Playwright 1.65.1);
   sans-serif: Roboto`) for the pack (adapter A6; spec FR-57, Q14). Write a
   deny rule for each `laptop_only` script into the container's user-level Claude Code settings,
   never into the repository's `.claude/settings.json` (spec FR-58). A setting in the environment
   cannot do this: the driver lets `agent.env` override the environment (`tools/sdd.py`
   `agent_env()`).
6. Start the progress thread: every `progress_minutes` (PROPOSAL: 5) write `progress.json`
   (Spec Kit step, tasks ticked, minutes since the last change); every `checkpoint_minutes`
   (PROPOSAL: 15, as `snapshot-all.sh` today) write a checkpoint bundle from a temporary index,
   without touching the branch (phase 3).
7. If `MERGE_REFS` is set, merge each ref into the feature branch. On conflict: `stop` aborts and
   ends with `merge-conflict`; `builder` (only at a rejected gate) leaves the conflicted files, adds
   their list to the feedback file the revise step reads, and checks after the stage that no
   conflict markers remain before committing the merge.
8. Run `uv run tools/sdd.py <action> F-NNN` from the restored commit, with output to
   `.sdd/logs/F-NNN.log` as the driver already does.
9. If the result is `failed at <step>`, the stage retry has not been used, and at least the
   class's minimum time remains, run `uv run tools/sdd.py retry F-NNN` once.
10. Classify (`outcome.py`): read `sdd status --json`, look for a new stop note under
    `governance/stops/`, and look for Claude's usage-limit or rate-limit message in the log.
11. Commit the worktree's changes as `wip(F-NNN): cloud <stage> <execution> (<outcome>)`, with the
    same exclusions as on the laptop.
12. Remove the credential's literal value from the log, audit and outcome files. Run gitleaks on
    the commits since the input head and on the state archive. A finding sends all outputs to
    `quarantine/<run-id>/` and makes the result `secret-found`.
13. Upload the attempt's outputs, then create `result.json` (create only: a second attempt cannot
    replace a first attempt's finished result).
14. Move the lease to `held`, write the event object and a structured log line.
15. Exit 0, or non-zero only for `infrastructure-error` (spec FR-30). Cloud Run then retries the
    task once (`max_retries = 1`); attempt 2 starts again at step 1 with the same inputs.

**Why the exit-code contract:** a gate reached, a failed agent step or a usage limit is a normal
answer, not a crash. Letting Cloud Run retry those would repeat an agent stage (tokens and time) or
hit the same usage limit again.

## 7. Security and access

### 7.1 Identities and permissions (least privilege)

| Identity | Used by | Permissions |
|---|---|---|
| `sdd-agent` service account | `sdd-step`, `sdd-step-light`, `sdd-coordinate` | Object read, write and delete in the state bucket only. Secret accessor on the one credential secret of the chosen mode. Vertex mode: Vertex AI user, and no secret. **No permission to run, change or cancel jobs.** |
| `sdd-dispatch` service account | `sdd-dispatch` | A custom role "job launcher": run a job, run with overrides, get a job, get, list and cancel executions, only on the step and coordinate jobs. Object access in the bucket. No secrets. |
| `sdd-nightly` service account | `sdd-nightly` | Object access in the bucket. No secrets: the nightly suite needs no Claude. |
| `sdd-scheduler` service account | Cloud Scheduler | The job launcher role on `sdd-dispatch` and `sdd-nightly` only. |
| `sdd-build` service account | Cloud Build | Writer on the Artifact Registry repository; write to the build staging prefix; log writer. |
| Owner (variable `operators`) | the CLI, Terraform | Job launcher on all jobs, object access, log viewer, secret version adder on the secrets. Project admin for Terraform is the owner's own role (out of the module). |

The exact permission names for "run with overrides" and whether the caller also needs
`iam.serviceAccounts.actAs` on the runtime account are checked in T008 before the role is written.

### 7.2 Threats and controls (short STRIDE)

| Threat | Control |
|---|---|
| **Spoofing:** an agent records a decision as the owner | Decisions are made on the laptop through `sdd approve`, which already refuses bot logins unless DLG-001 delegates them (`sdd_governed.approver`). `decide` and `records` also refuse in an agent session except as in spec FR-47 (`agent_context.py` reads the variable Claude Code sets in its shell; name checked at T031). |
| **Tampering:** a bundle or archive changed in the bucket | SHA-256 in the manifest; `run` keeps a local copy of the input manifest's hash, and `pull` checks that the output manifest names that input. Only the owner and the module's service accounts can write. Versioning keeps every overwritten object. |
| **Repudiation** | One audit file per execution; the lease's history; Cloud Audit Logs record each job execution and who started it. |
| **Information disclosure:** the agent reads the credential from its environment, or gets the service account's token from the metadata server, and sends it out | The service account can reach only the bucket, the topic and its one secret. Redaction and gitleaks before upload (spec FR-34). The bucket is private with public access prevention. **Option (phase 5): an egress allow list** (Direct VPC egress with firewall rules naming the Anthropic API, the npm registry and Google APIs). It adds fixed monthly cost and is the owner's choice. |
| **Denial of service and runaway cost** | Slot limits, task timeouts per class, one retry, `SDD_BUILD_MAX_RUNS` (already in `agent_stage.py`), a budget alert set by the owner. |
| **Elevation of privilege** | Agent jobs cannot start jobs. Residual risk: an agent with the service account's token could write another feature's objects. That feature's `pull` would refuse them (manifest chain), but the run is lost. Accepted for one owner; per-feature identities are the stronger option if more people share the setup. |

Claude Code runs with the same flags as on the laptop (`agent.env`: `--permission-mode acceptEdits`
with an allow list and `git push` and `git commit` denied) and the project's hooks. **Source**
(Claude Code headless page): headless runs load the project's `.claude/settings.json` hooks. No
bypass mode is used or offered (spec NFR-01). The container runs as a non-root user.

### 7.3 Credentials

| Mode | What the job gets | Where the value lives |
|---|---|---|
| `api_key` (default) | `ANTHROPIC_API_KEY` | Secret `sdd-claude-api-key`, value added by the owner |
| `oauth_token` | `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`) | Secret `sdd-claude-oauth-token`, value added by the owner |
| `vertex` | `CLAUDE_CODE_USE_VERTEX=1`, `CLOUD_ML_REGION`, `ANTHROPIC_VERTEX_PROJECT_ID` | no secret; the job's service account |

The job sets only the variables of the chosen mode and removes the others first. **Source** (Claude
Code authentication page): an API key in the environment is used in `-p` mode whenever present, so
leaving a second credential set would change which account pays.

The owner adds a value with `gcloud secrets versions add <secret> --data-file=-` and types or pipes
it on standard input, so it never appears in shell history or Terraform state.

## 8. Residency

| Item | Setting | Note |
|---|---|---|
| Cloud Run jobs | `location = var.region` | Terraform refuses a region that does not start with `australia-` |
| State bucket | single region `australia-southeast1` | versioning on; lifecycle (section 10) |
| Artifact Registry | regional repository | |
| Secret Manager | user-managed replicas in `australia-southeast1` and `australia-southeast2` | |
| Cloud Logging | a regional log bucket; a sink routes the jobs' logs there; an exclusion keeps them out of the `_Default` bucket | R8: the `_Default` bucket's location is set per project or organisation; checked at T008 |
| Cloud Build | regional build in `var.region`; source staged in the state bucket's `build/` prefix; logs to Cloud Logging only | R8: the defaults use other buckets; set explicitly |
| Cloud Scheduler | `var.region` | to confirm Scheduler offers it (T008) |
| Claude | Anthropic API, outside Australia, as today | owner decision, spec Q5; Vertex AI in `australia-southeast1` stays possible through `auth_mode = vertex` |
| npm registry, Playwright download, GitHub release downloads | at image build time, and `npm ci` at run time | public package downloads; no product data is sent |

PROPOSAL: the owner sets the organisation policy for resource locations to Australian locations on
the project, if UST's organisation allows it. That is the Google Cloud counterpart of the Azure
Policy the residency check relies on. The module also has its own check (T013), because
`check_residency.py` knows only Azure region names and cannot see a Google region.

## 9. Changes to `tools/sdd.py` (the adapter)

About 25 lines, all behind three environment variables (`SDD_AUDIT_FILE`, `SDD_CLOUD_JOB`,
`SDD_RUN_ENVIRONMENT`), so the laptop behaves exactly as today when `sdd-cloud` is not used.

| # | Where | Change | Why |
|---|---|---|---|
| A1 | `audit()` | Write to `SDD_AUDIT_FILE` when it is set, else `.sdd/audit.jsonl` as today. | One audit file per execution (spec FR-21). The in-process lock stays. |
| A2 | `reconcile()`, `entry_checks_due()` | Return an empty list when `SDD_CLOUD_JOB=1`. | A job never merges constitution or replanning runs into the base and never runs entry checks (spec FR-28, finding R6). |
| A3 | new `cloud_lease(fid)` | Read `.sdd/cloud/leases/<fid>.json`; always `None` when `SDD_CLOUD_JOB=1`. | The local copy of the lease. |
| A4 | `status_of()` | First line: if `cloud_lease(fid)` exists, return `("cloud", "<lease state> <run-id>")`. | `sdd status` shows cloud features. Because `approve`, `retry`, `merge`, `advance` and `start` already require another status, they then refuse by themselves. |
| A5 | `cmd_reject`, `cmd_reset`, `cmd_rebind`, `mark_merged` | Refuse when `cloud_lease(fid)` exists, naming `sdd-cloud pull <fid>`. | These four do not check the status first. |
| A6 | `build_pack()` | When `SDD_RUN_ENVIRONMENT` is set, add it as a line in the pack's header, and above the verification log in the pr pack (the tests the pack lists). | Every pack from a cloud run states `browser: Playwright Chromium` next to its tests (spec FR-57, Q14). The driver writes the pack once, at the gate, so the line stays with it. |

No other driver change. Path rewriting is done by `sdd-cloud`, not the driver. The adapter is one
commit with its own tests (T009, T010).

## 10. Terraform

### 10.1 Resources

| Resource | Purpose | Key settings |
|---|---|---|
| `google_project_service` (Run, Artifact Registry, Cloud Build, Storage, Secret Manager, Scheduler, Logging, IAM; Vertex AI only in vertex mode) | turn on the APIs | `disable_on_destroy = false` |
| `google_artifact_registry_repository` `sdd` | the image | Docker format, regional, cleanup policy keeping the newest `image_keep` versions |
| `google_storage_bucket` state | bundles, state, leases, queue, events | single region, uniform access, public access prevention enforced, versioning, lifecycle: delete non-current versions after `noncurrent_days`, delete `features/*/runs/` objects after `run_retention_days`, delete `events/` after `event_retention_days` |
| `google_secret_manager_secret` for the chosen auth mode | credentials | **no `google_secret_manager_secret_version`**; user-managed replication in Australia |
| `google_service_account` ×5 and their bindings | section 7.1 | bindings on the resource (bucket, secret, topic, job), not the project, wherever the API allows |
| `google_project_iam_custom_role` `sddJobLauncher` | run jobs with overrides, read executions | permission names confirmed at T008 |
| `google_cloud_run_v2_job` `sdd-step` | heavy stages | `cpu = var.heavy_cpu`, `memory = var.heavy_memory`, `timeout = var.heavy_timeout`, `max_retries = 1`, `task_count = 1`, image by digest, service account `sdd-agent`, credential from Secret Manager as an environment variable |
| `google_cloud_run_v2_job` `sdd-step-light` | light stages | same, with the light sizes and timeout |
| `google_cloud_run_v2_job` `sdd-coordinate` | coordinator drafts | light size; `SDD_JOB_KIND=coordinate` |
| `google_cloud_run_v2_job` `sdd-dispatch` | dispatcher | smallest size, short timeout, `max_retries = 1`, service account `sdd-dispatch` |
| `google_cloud_run_v2_job` `sdd-nightly` | full browser suite | heavy size, service account `sdd-nightly`, no secret |
| `google_cloud_scheduler_job` ×2 | dispatcher every `dispatch_interval`; nightly at `nightly_schedule` in `nightly_timezone` | POST to the Cloud Run Admin API `:run` endpoint with the `sdd-scheduler` identity (**Source:** Cloud Run "jobs on schedule" page) |
| `google_logging_project_bucket_config` and `google_logging_project_sink`, plus an exclusion on `_Default` | regional logs | retention `log_retention_days` |
| `google_cloudbuild_trigger` (optional, `enable_build_trigger = false`) | build on a pushed tag | needs a GitHub connection; off by default. The default is `sdd-cloud image build` (`gcloud builds submit`, run by the owner) |

No Pub/Sub topic, log metric, alert policy or notification channel: the owner chose no push
notifications (spec Q6, ADR-SDDC-09).

The budget alert ($25) is not in the module: it is set on the billing account, which the owner
manages (spec Q3). It reports spend; it does not stop jobs.

### 10.2 Variables

`project_id`, `region` (default `australia-southeast1`, validated), `secondary_region` (default
`australia-southeast2`, for secret replicas), `image_digest`, `heavy_cpu`, `heavy_memory`,
`heavy_timeout`, `light_cpu`, `light_memory`, `light_timeout`, `auth_mode` (`api_key`,
`oauth_token` or `vertex`), `vertex_region`, `operators` (list of members), `dispatch_interval`, `nightly_schedule`, `nightly_timezone`,
`bucket_name`, `noncurrent_days`, `run_retention_days`, `event_retention_days`,
`log_retention_days`, `image_keep`, `labels`, `enable_build_trigger`, `create_jobs` (see risk K9).
Slot limits and stage classes are not Terraform variables: they live in `sdd-cloud.yaml` and travel
to the dispatcher in its execution overrides, so a change needs no apply.

### 10.3 Repeatable setup (spec SC-06)

- Provider versions pinned, `.terraform.lock.hcl` committed.
- The image is referenced by digest, never by a moving tag.
- No `timestamp()`, `uuid()` or unkeyed `random_*`. Names come from variables.
- State in a GCS backend bucket in Australia that the owner creates once by hand (it cannot hold
  itself). The state holds no secret value (spec FR-12).
- Check: after the first apply, `terraform plan -detailed-exitcode` returns 0.

## 11. The image

PROPOSAL for pins, each read from the repository or the laptop on 8 Dec 2026:

| Tool | Version | Read from |
|---|---|---|
| Base | official Node image `24.18.0` on Debian, by digest | `.nvmrc`, `package.json` engines |
| npm | 11.16.0 | `package.json` engines |
| Playwright browsers | 1.65.1: Playwright's bundled Chromium with its system libraries. Google Chrome is not installed and the job does not set `SRIH_BROWSER_CHANNEL`, so `browserChannel()` falls back to it (spec R17, Q14; D16) | `package-lock.json`, `tests/e2e/playwright.config.ts` |
| Python | the Debian release's Python 3 (3.10 or later is required by `tools/sdd.py`) | `tools/sdd.py` header |
| PyYAML for the agent's `python3` | Debian package `python3-yaml` (added 8 Dec 2026, T074; ADR-SDDC-07 changed) | the governance scripts import it and the laptop's `python3` has it (**Observed**; phase1-evidence.md, defect 3) |
| uv | 0.9.18 | laptop (**Observed**) |
| Spec Kit CLI `specify` | 0.12.11 | `.specify/init-options.json`, laptop |
| Claude Code CLI | 2.1.334 | laptop (**Observed**) |
| gitleaks | 8.30.1 | laptop (**Observed**) |
| git, openssl, ca-certificates, jq | Debian packages | |
| Roboto, set as the default sans-serif font | Debian package | `design/design-system.md` version 2 font stack; spec R15 and Q13 (constitution P21 pictures) |
| Google client libraries for Python | pinned in the launcher's inline metadata | used only by `sdd-cloud` in its own virtual environment, not on the agent's `PATH` |
| bicep (optional) | per `image_extra_tools` | `npm run test:infra` |

Build steps, in order: system packages; uv and Python; `specify` (from the Spec Kit release tag);
Claude Code (a pinned release, checked against its published checksum; the install method is chosen
at T004, and never a piped shell script); gitleaks (release archive and checksum); Node modules and
the npm cache from the repository's `package.json` and `package-lock.json`, so `npm ci` at run time
installs from the cache (`npm_config_prefer_offline=true`); Playwright browsers into a fixed path;
the `sdd-cloud` code and a pinned copy of the SDD package (spec FR-02) into `/opt/sdd-cloud`; a
non-root user; `self-test.sh` as the last build step.

**Why the job does not run the image's copy of the driver:** a prompt or workflow merged into the
base would otherwise need an image rebuild, and the image could run a different driver from the one
the branch was built with. Each outcome records the SHA-256 of the driver and workflow that ran.

The build runs in Cloud Build in `var.region` (`image/cloudbuild.yaml`), started by the owner with
`sdd-cloud image build`. A local `docker build` is the same file, for the phase 1 test.

## 12. Scheduling, dispatch and monitoring

**Dispatch** (`dispatch.py`; runs in the `sdd-dispatch` job and inline in `sdd-cloud run`):

1. Take `locks/dispatch.json` (create only; take over an expired one by generation).
2. List running executions of the step and coordinate jobs. Count heavy and light slots in use.
3. Reconcile: a `running` lease whose execution has ended with no result becomes `failed`, with an
   event that `status` lists first. A queue entry with no lease is removed.
4. While a slot is free: take the queue entry with the highest priority, then the earliest
   queue time, whose class fits; execute the matching job with overrides; move the lease to
   `running`; remove the entry.
5. For each new `gate` event of a feature open to coordination, queue a `coordinate` run (phase 4).
6. Release the lock.

Why a schedule and not events: the agent jobs must not hold the right to start jobs (section 7.1),
and an event-driven chain needs two more services. Decision D4 compares the options.

**Dependent features** (spec R16, FR-56): the dispatcher does not read dependencies. A feature
whose dependencies are not merged is `blocked` in `sdd status` (`unmet_before_start`), and merges
happen only on the laptop. After each local merge the coordinator runs `sdd-cloud run --ready`. It
reads `sdd status --json` and runs the same checks as `run` for every `ready` feature that is not on
hold, queues those that pass, and prints each one it skipped with the reason.

**Progress:** `progress.json` every `progress_minutes`; `status` reads it. A checkpoint bundle every
`checkpoint_minutes` serves `peek` and, once T040 shows that `specify workflow resume` accepts a run
whose process was killed, a retry can start from it instead of from the stage's inputs.

**Monitoring:** `status` (bucket and Cloud Run API), `logs` (Cloud Logging while running, bucket
after), `watch` (polls `events/`, so it needs only bucket access). No push notifications (spec Q6):
`status` lists first what needs action (failures, usage limits, secret findings, a failed nightly,
gates waiting for a decision), and the coordinator agent reports them in the Claude Code chat.
While the laptop sleeps nobody is told; the work waits in the bucket for the next `status`.

**Nightly:** `sdd-cloud sync-base` uploads the base branch bundle (also done by every `run`). At the
scheduled time `sdd-nightly` runs the configured command on the newest `base/` bundle, unless that
commit already has a clean result. `sdd-cloud pull --nightly` copies results to
`.sdd/coordinator/nightly/`. WVR-E2E-01's merge stop stays the coordinator's job; `status` shows the
nightly result first.

## 13. Coordination

- **Owner decisions** are local: `decide` = `pull` (if needed) + `sdd approve` or `sdd reject` with
  the owner's `--by` + `run`. Nothing new is decided in the cloud under the owner's name.
- **Owner records** (`records`): the lease must be local; files go to the `records` destinations in
  `sdd-cloud.yaml`; one commit, under the laptop's git identity, named
  `chore(F-NNN): product owner records <names>`. A round that needs records is split (spec US-07).
- **Coordinator in Claude Code desktop:** uses `status --json`, `watch`, `pull`, `run`, `logs`, and
  `decide --by claude-coordinator` within DLG-001 (spec FR-47), and `run --ready` after each local
  merge (spec FR-56). After a `pull` that lists laptop steps pending (spec FR-58), it runs them on
  the laptop before the gate is decided.
- **Coordinator job** (phase 4, draft mode): restores the run's output read-only, runs Claude Code
  with `prompts/coordinator-draft.md` and read-only tools, and writes
  `features/F-NNN/drafts/<run-id>-<gate>.md` with a decision, the feedback text and the reasons.
  `status` and `watch` show the exact command, for example
  `sdd-cloud decide F-NNN reject plan -m "$(sdd-cloud draft F-NNN plan --feedback)"`.
- **Delegated mode** (phase 4b; the owner answered yes to spec Q8): the coordinator job runs
  `sdd.py approve F-NNN <gate> --by claude-coordinator` in the restored state, which passes only
  while DLG-001 names the agent and has not expired, logs the decision, and queues the next stage
  from the cloud state (lease `held` → `queued`). The laptop catches up with one `pull`. When
  DLG-001 has expired, does not name the feature, or excludes the gate or change, the job writes a
  draft instead, as in draft mode.

## 14. Cost drivers (reasoned; no prices)

The owner prices these with Google Cloud's pricing calculator and the Q11 sizes before phase 1.

1. **Job compute** is charged for the CPU and memory allocated for the whole execution. Heavy
   implement rounds run for hours at the heavy size and are the largest Google Cloud cost. Light
   stages spend most of their time waiting for Claude, which is why they get a small size
   (decision D6). **Source:** `australia-southeast1` is a Tier 2 pricing region (Cloud Run
   locations page), so the same size costs more there than in a Tier 1 region.
2. **Claude usage** (API tokens, plan limits, or Vertex AI billing) is likely larger than all
   Google Cloud costs together. The move does not change it, except that retries repeat agent work
   and a return to full test suites (spec Q7) puts more test output in the agent's context.
3. **Storage:** about 26 MiB of packed history (**Observed** `git count-objects`) per full bundle,
   twice per run, plus small state archives (**Observed:** 5.6 MB for all features' approvals
   folders). Versioning multiplies it; lifecycle rules bound it.
4. **Logging:** ingestion and retention of agent logs, which can be long. `log_retention_days`
   bounds it.
5. **Artifact Registry:** a few gigabytes per image (Node, Python, browsers); `image_keep` bounds it.
6. **Cloud Build** minutes per image build (rare).
7. **Dispatcher** executions every `dispatch_interval`: short runs, but many per day. A longer
   interval costs less and starts queued work later.
8. **Internet egress** for Claude calls and `npm ci`: small next to compute.
9. **Secret Manager** accesses (one per execution) and Scheduler jobs: small.
10. **Optional egress allow list** (phase 5): fixed monthly costs for NAT and firewall rules.

## 15. Test strategy

| Level | What | How | Runs where |
|---|---|---|---|
| Unit | manifest and hashes; lease moves with generation preconditions; action and class choice from `sdd status` fixtures; outcome classification from fixture logs and stop notes; path rewrite; config checks; dispatcher slot rules; agent-session detection; redaction | pytest with the folder backend and fakes | laptop, no cloud |
| Git | wip commit; bundle create, fetch and fast-forward; refusal when the branch moved or the worktree is dirty; tree-hash equality after a round trip | pytest on temporary repositories with real git | laptop |
| Adapter | A1 to A6 | pytest with a temporary `SDD_HOME`, a one-feature `SDD_MANIFEST`, and a stub `specify` on `PATH` that writes a fake run state | laptop |
| Round trip without cloud | `run` → entrypoint → `pull` with the folder backend and a stub agent | pytest | laptop |
| Container | the same round trip inside the built image (`docker run` with a mounted folder as the bucket and a stub `specify`); `self-test.sh` (versions, non-root, `test_hooks.py`, no credential in the image) | `docker` | laptop |
| Terraform | `terraform fmt -check`, `terraform validate`, `terraform test` with a mock Google provider: refuses a non-Australian region, no secret versions, `max_retries = 1`, image by digest, every location set | Terraform 1.14 (**Observed** on the laptop) | laptop, no credentials |
| Cloud probe (phase 1 exit) | one real stage, then a local decision, then a second real stage, on a probe feature in an isolated clone | the owner runs it (section 16) | Google Cloud |
| Security | gitleaks on the image file system, on a run's outputs, and on Terraform state after apply; a planted fake credential is redacted; a planted fake secret commit goes to quarantine | gitleaks 8.30.1 | laptop and job |
| Residency | list every created resource's location and assert `australia-*` | a script the owner runs after apply (T013) | Google Cloud |

No new lint tool is added; Python is checked with `python3 -m compileall` and the tests.

## 16. Rollout

| Phase | Goal | Exit criterion |
|---|---|---|
| 0 | Owner decisions (answered 8 Dec 2026, spec section 9; Q13 decided at the phase 1 stop). Done: project and billing ready; ADR-SDDC-01 to 16 accepted; the owner said to start phase 1. The owner's to manage: the $25 budget alert. Needed only before phase 4b: DLG-001 extended (Q8). The build folder the path guard accepts is done (risk K1) | Done, 8 Dec 2026 |
| 1 | **One real stage round trip** on a probe feature: minimal image, minimal Terraform (registry, bucket, `sdd-agent`, one secret, `sdd-step`), `run` and `pull` with lease and manifests, the entrypoint steps 1 to 5, 8, 11 and 13 to 15, the driver adapter | Spec SC-01 shown twice: the spec stage, a local decision, then the plan stage. One owner screenshot script run in a job and on the laptop, compared, with the browser of each recorded (spec Q13, Q14). The probe runs in a separate clone of the repository with `SDD_HOME` and `SDD_MANIFEST` pointing at it and one probe feature (`F-900`), so no real feature, branch or `.sdd/` folder is touched |
| 2 | Safe for real features: outcomes and run environment, exit-code contract, stage retry, usage limit, merge refs, `decide`, `records`, commit guard, laptop-only scripts, redaction and scan, light job, audit merge, lease break, regional logs | One real feature chosen by the owner (not running locally, and one that changes a screen) goes from spec to the pr gate in the cloud; its screenshot scripts run on the laptop after each `pull` (spec FR-58), or, if the owner accepted cloud pictures at phase 1 (spec Q13), its cloud pictures are compared once with laptop pictures of the same commit |
| 3 | Scheduling and monitoring: queue, dispatcher, `run --ready`, Scheduler, events, `status`, `logs`, `watch`, `peek`, progress, nightly | Three features run overnight with the laptop asleep; the nightly result is in `.sdd/coordinator/nightly/` |
| 4 | Coordinator job in draft mode, then 4b delegated mode (spec Q8: yes) | The owner judges the drafts before delegated mode is turned on, then the delegated decisions |
| 5 | Portability and hardening: `sdd-cloud.yaml` reference, a dry run on a small synthetic sample repository, the Azure adapter interface notes, optional build trigger, optional egress allow list, runbook | A second repository round-trips with no code change |

The coordinator's laptop scripts (`snapshot-all.sh`, keep-alive, resume) keep running for features
that are not in the cloud. Retiring them is the owner's decision after phase 3.

## 17. Risks

| # | Risk | Effect | Response |
|---|---|---|---|
| K1 | **The path guard blocks this worktree.** The hooks measure paths from the main checkout, so every file in a worktree under `.claude/worktrees/` counts as `.claude/**` | No file of the module can be written from a session in such a worktree (it stopped the first draft's session from writing these documents on its branch) | **Resolved 8 Dec 2026:** the module is built in a worktree beside the main checkout (`../srih-sdd-cloud`, branch `chore/sdd-cloud`), where the guard measures paths from that folder. Later build sessions use that folder or one like it. The module itself puts nothing under `.claude/` |
| K2 | Claude usage or rate limits with more features in parallel | Stages stop | Slot limits; `usage-limit` result; API key by default. Since 8 Dec 2026 the owner uses the subscription token (D8), so the jobs and the laptop share one set of limits |
| K3 | Spec Kit cannot resume a run killed mid-step | A retry repeats the whole stage | Retry from inputs (default); T040 tests resume from a checkpoint |
| K4 | The in-memory file system plus `npm ci`, browsers and tests exceed memory | The job is killed | Heavy size proposed at 16 GiB; phase 1 records peak memory; sizes are variables |
| K5 | Tool versions in the image drift from the laptop | Different results | Pins read from repository files; `self-test.sh` prints versions; each outcome records them |
| K6 | The agent leaks the credential | Account misuse | Section 7.2 controls; rotate the secret value; optional egress allow list |
| K7 | Local work on a feature while the cloud holds it | Forked branch | Lease, adapter refusals, commit guard, fast-forward-only pull |
| K8 | The coordinator's laptop scripts touch a feature the cloud holds | Forked branch or a refused commit | The commit guard refuses `snapshot-all.sh` commits there; the coordinator skips `cloud` features |
| K9 | A job that references a secret with no version may fail to deploy | `terraform apply` fails | Checked at T008; if so, `create_jobs = false` on the first apply, the owner adds the value, then apply again |
| K10 | Cost above expectation | Budget | Sizes, slots, timeouts, retention; review after phase 2. The budget alert is the owner's to manage (spec Q3). Note: nothing is spent before T020, the owner's first `terraform apply`, so the owner may want the alert in place by then |
| K11 | UST policy does not allow Google Cloud (Q4) | No build | The interfaces allow an Azure Container Apps jobs adapter instead |
| K12 | Some Google Cloud default puts data outside Australia (R8) | Residency breach | Every location set explicitly; residency check T013 |
| K13 | Linux behaves differently from macOS in tests (timeouts, fonts, and Playwright's Chromium instead of installed Chrome) and in P21 screen pictures (line breaks, cut-off text, anti-aliasing) | False failures, or a screen gap the cloud pictures do not show | The first nightly run on the base sets the baseline; compare with the laptop. Every run records its browser and fonts (spec FR-57, Q14). For P21: owner screenshot scripts stay on the laptop until the phase 1 comparison (spec FR-58, Q13); Roboto as the image's default sans-serif |
| K16 | A dependent feature becomes ready only after a local merge, and nothing queues it | Slots stay idle overnight | `sdd-cloud run --ready` after each local merge (spec FR-56, R16) |
| K14 | DLG-001 expires (9 Dec 2026; the owner is extending it to 11 Dec), probably before phase 4b exists | Delegated decisions stop | Delegated mode falls back to drafts; nothing else depends on delegation; the owner extends DLG-001 again when phase 4b is ready |
| K15 | A merge into the feature branch conflicts | Stage cannot start | `stop` by default; `builder` only at a rejected gate, with a marker check |

## 18. Decisions (ADR style)

Each is written as an ADR in [`adr/`](adr/README.md) (ADR-SDDC-01 to 16, numbered as D1 to D16)
for the owner to sign before phase 1 (spec Q9).

| ID | Decision | Options considered | Chosen and why |
|---|---|---|---|
| D1 | How work travels | (a) git bundles and a state archive in a bucket; (b) branches on GitHub; (c) a git repository on a mounted bucket | **(a).** No GitHub token in the cloud, no pushes by agents (DLG-001), data stays in Australia, the laptop stays the source of truth. (c) is unsafe: **Source** (Cloud Storage volume mounts page) no file locking and last write wins |
| D2 | How a stage's uncommitted work travels | (a) a `wip` commit on the branch; (b) a snapshot commit outside the branch, restored as uncommitted changes; (c) a tar of the worktree | **(a).** It is what `snapshot-all.sh` already does, it makes `pull` a plain fast-forward, and a person can read each cloud stage in `git log`. (b) keeps the branch free of tool commits but needs more restore code. (c) loses git's checks |
| D3 | Where the lease lives | (a) an object in the bucket with generation preconditions; (b) a Firestore document; (c) a git ref | **(a).** No extra service; atomic create and compare-and-swap are built in |
| D4 | What starts queued runs | (a) the CLI plus a Cloud Scheduler interval; (b) events through Eventarc and Workflows; (c) each job starts the next | **(a).** Simple, and agent jobs keep no right to start jobs. (b) is faster to react but adds two services. (c) breaks least privilege |
| D5 | How the code calls Google Cloud | (a) Google's Python client libraries, pinned; (b) the `gcloud` CLI from a subprocess; (c) plain REST with the standard library | **(a)**, inside `backends/gcp.py` only. (b) is large in the image and hands the agent a powerful tool. (c) is more code to read and keep |
| D6 | Job sizes | (a) a heavy and a light step job; (b) one job at the largest size | **(a).** CPU and memory cannot be set per execution (**Source:** "Execute jobs" page lists only arguments, environment, task count and timeout), and light stages mostly wait |
| D7 | What the image runs | (a) toolchain in the image, driver and prompts from the restored commit; (b) the image's copy of everything | **(a).** No drift, no rebuild for a prompt change |
| D8 | Claude credential | (a) API key; (b) subscription token; (c) Vertex AI | **(b) since 8 Dec 2026**, chosen by the owner (spec Q2; first (a)); all three behind `auth_mode`. The jobs share the subscription's usage limits with the laptop. Switching: `docs/runbook.md` |
| D9 | How the owner is told | (a) log-based alert policies to a Monitoring channel; (b) the job posts to a chat webhook; (c) no push notification: `status` and `watch` in the Claude Code chat | **(c)**, the owner's decision (spec Q6). No topic, channel or alert policy to run, and no webhook secret inside agent jobs |
| D10 | Language | Python, Go, TypeScript | **Python:** the driver's language and the standard library covers most of the work |
| D11 | Terraform state | (a) a GCS backend bucket in Australia; (b) a local state file | **(a).** A lost laptop does not lose the setup's record; it holds no secret |
| D12 | Where repository settings live | (a) `sdd-cloud.yaml` at the repository root; (b) inside `tools/sdd-cloud/` | **(a).** The module folder stays identical across repositories and can be updated by copying |
| D13 | Audit from jobs | (a) one file per execution, merged on read; (b) appending to one shared object | **(a).** Objects cannot be appended to safely, and today's lock works only within one process |
| D14 | Refusing commits on a feature the cloud holds | (a) a per-worktree hooks path; (b) making the files read-only | **(a).** **Observed:** per-worktree configuration is already on, no hooks path is set, and the repository has no other git hooks to bypass |
| D15 | Where the stage jobs run | (a) Google Cloud Run jobs in Australia, set up with Terraform; (b) Azure Container Apps jobs; (c) a larger machine or a CI runner | **(a)**, the owner's ask; UST policy allows it (spec Q4); Claude through the Anthropic API (spec Q5). (b) stays possible behind the interfaces (FR-54) |
| D16 | Browser for the end-to-end tests in the image | (a) Playwright's bundled Chromium, pinned with Playwright 1.65.1; (b) Google Chrome stable in the image, with `SRIH_BROWSER_CHANNEL=chrome` | **(a)**, the owner's decision (spec Q14). Pinned, so runs are reproducible. No Google Chrome in the image and no `SRIH_BROWSER_CHANNEL`; every pack from a cloud run states `browser: Playwright Chromium` next to its tests (adapter A6); the phase 1 probe records which browser actually ran. **(b) rejected:** Chrome stable is not pinned, so runs would not be reproducible |

## 19. Phase 6: from an intent file to pull requests ready for review (for G3)

**Approved (G3).** The owner approved phase 6's spec on 18 Dec 2026 (G2): "Approve it". The owner approved this plan on 18 Dec 2026 (G3): "Approve the plan".

- **The requirements** are spec SC-11 to SC-14, US-13 and FR-64 to FR-77.
- **The decisions:** D17 to D19 stand as proposed. ADR-SDDC-17 is accepted with this plan, and Q15 is answered: option B, `sdd-cloud land` (D18).
- **Not covered by the approval:** DR1, the driver change, waits for the owner's own OK, which is the rule for any edit to `tools/sdd.py`.
- **Still open:** Q16 to Q21, marked where the tasks wait on them.
- **The tasks** are T112 to T134 in `tasks.md`. Nothing is built.

### 19.1 The flow

```mermaid
sequenceDiagram
  participant O as Owner (laptop)
  participant B as Bucket
  participant D as Dispatcher
  participant C as Coordinator job
  participant S as Step jobs
  O->>B: sdd-cloud intake intent.md (FR-64)
  D->>S: intake run (light)
  S->>B: drafts on sdd/I-id (FR-65)
  O->>B: pull I-id; owner commits drafts, approves G0, land (human acts 1, 3, 5)
  D->>C: start pass (FR-71)
  C->>B: lease + inputs for C-0, queued
  D->>S: C-0 to its gate (FR-68)
  O->>B: decide C-0 constitution (human act 2)
  C->>B: C-0 finish; then ready features of the named waves
  D->>S: spec, plan, tasks, implement, convergence (delegated mode, FR-50)
  C->>B: failed or usage-limit: queued again within limits (FR-73)
  O->>B: pull --at-pr-gate (FR-75); review G5; land (human acts 4, 5)
  C->>B: replanning R-id after land (FR-69), then the next ready features
```

### 19.2 Work packages, in build order

Each is built tests first, with the stub Claude and the folder store the suite already uses, before any real run.

| # | Package | Requirements | What it adds | Where | Depends on |
|---|---|---|---|---|---|
| P0 | **A key prefix per repository** | SC-11 (isolation) | `bucket_prefix` in `sdd-cloud.yaml`. The laptop and every job open the store with it; the dispatcher passes it in each execution's overrides. Empty by default, so this repository is unchanged. The end-to-end run on the sample repository then cannot touch this repository's objects. | `config.py`, `backends/__init__.py`, `dispatch.py`, `job/entrypoint.py` | none |
| P1 | **The state of record** | FR-70 (ADR-SDDC-17) | `sync-base` (and `land`, P7) also uploads `state/<commit>.tar.gz` and then `state/latest.json`. `cloud_status()` rebuilds the base with that snapshot, lays the cloud's held features over it, and runs `sdd status --json`. A stale snapshot is refused. | new `sdd_cloud/state_of_record.py`; `nightly.py`; `layout.py` | P0 |
| P2 | **Local copies of cloud leases** | FR-72, SC-05 | Every sdd-cloud command on the laptop first copies any bucket lease it lacks into `.sdd/cloud/leases/`, so the driver shows the feature as `cloud` (adapter A3, A4). No driver change. | `cli.py`, `lease_commands.py` | none |
| P3 | **Automatic starts** | FR-71, FR-72, SC-14 | **Settings:** `auto_start` reaches the dispatcher in its settings object (as `slots` does today).<br>**Each pass, with slots free:** the dispatcher queues one `start` entry for the coordinator job, as it queues drafts today.<br>**The coordinator's `start` kind** calls `cloud_status()` and takes the constitution run, if G0 is approved and it has not run, then the ready features of the listed waves that DLG-001 names, up to `max_running`. For each, it creates the lease (create-only, so a feature the laptop holds is refused), uploads inputs from the rebuilt repository (`upload_run_inputs`, as delegated mode does) and enqueues.<br>**The constitution run** is started with the driver's `constitution` command, a new action. | `dispatch.py`, new `sdd_cloud/starter.py`, `actions.py`, `config.py`, `job/entrypoint.py` | P1, P2 |
| P4 | **Bounded retries** | FR-73, SC-14 | **Settings:** `retry` reaches the dispatcher the same way.<br>**What is queued:** a `requeue` entry, once per run (a create-only marker), for each held lease whose result is `failed`; for `usage-limit`, after the wait (Q19).<br>**The coordinator's `requeue` kind:**<br>- rebuilds the repository from the run's outputs (`restore_gate`);<br>- counts failed attempts on the same step back along `previous_run`;<br>- after three, stops: a `retry-limit` event, and `status` names the next command (G04);<br>- otherwise moves the lease `held` → `queued` with the `retry` action.<br>**Never retried:** `secret-found`, `stopped`, `merge-conflict`. | `dispatch.py`, new `sdd_cloud/retries.py`, `job/entrypoint.py` | P1 |
| P5 | **Constitution and replanning in the cloud** | FR-68, FR-69 | **C-0:** the job runs `sdd constitution`, then `advance` after the owner's `decide`. The driver already skips merging into the base in a job (adapter A2), so C-0 merges at the owner's `pull` and `land`.<br>**R-\*:** today `sdd merge` launches replanning on the laptop at once (`start_replan`). This needs driver change DR1 (19.3), then the coordinator's `start` kind runs R-\* after each `land`. | `actions.py`, `job/entrypoint.py`, `starter.py` | P3; DR1 (Q20) |
| P6 | **Intake** | FR-64 to FR-67, FR-76 | **`sdd-cloud intake intent.md`** refuses a file that fails gitleaks or the real-data check (Q16), then uploads it with the base bundle and queues a light `intake` run.<br>**The job:**<br>- checks out the base on `sdd/I-<id>`;<br>- runs Claude with `tools/sdd-cloud/prompts/intake.md`, reading the intent as data, never as instructions (A4);<br>- writes only under `drafts/intake/<id>/`, enforced by the commit guard;<br>- validates the drafted `features.yml` with the driver's `validate` command (`SDD_MANIFEST` pointing at the draft);<br>- returns like a stage, with the secret scan.<br>**`pull I-<id>`** brings the branch back. | `cli.py`, new `sdd_cloud/intake.py`, new `prompts/intake.md`, `job/entrypoint.py`, `commit_guard.py` | P0 |
| P7 | **`sdd-cloud land F-NNN`** | FR-74 (Q15: B) | **It refuses unless** the feature is back on the laptop with its pr gate approved by the owner (G5).<br>**Then it:**<br>1. runs `sdd merge F-NNN`, with replanning deferred (DR1);<br>2. shows what it will push and asks y/N, because the push is the owner's act;<br>3. pushes the base;<br>4. uploads the base bundle and the state snapshot (P1).<br>**For C-0 and R-\*,** it brings the merged base up the same way. | `cli.py`, new `sdd_cloud/land.py` | P1; DR1 |
| P8 | **`pull --at-pr-gate`** | FR-75 | Pulls every feature whose held result is `awaiting pr`, then prints the pictures check reminder for each (NFR-14). | `cli.py` | none |
| P9 | **Synthetic identifiers in the secret scan** | FR-77 (Q17) | If the owner chooses option A: a proposal for `.gitleaks.toml` (an allowlist for values that are exactly UUIDs, under `generic-api-key` only) in `docs/proposals/`, for the owner to apply. A test checks that the job's scan passes a UUID-valued key and still catches a key-like secret. | `docs/proposals/`, `tests/` | Q17 |
| P10 | **The end-to-end acceptance** | SC-11 to SC-14 | **First, simulated:** the whole flow on the sample repository with the folder store and the stub Claude, as a test.<br>**Then the owner's real run:** a synthetic intent file on the sample repository, under its own prefix (P0), on the real bucket, with every human act and every stop recorded in `docs/phase6-evidence.md`. | `tests/test_phase6_end_to_end.py`, `docs/phase6-evidence.md` | P0 to P9; the entry criteria |

### 19.3 Driver changes (each needs the owner's own OK first; Q20)

| # | Change | Why | Size |
|---|---|---|---|
| DR1 (OK by the owner, 18 Dec 2026: "DR1 -OK") | `sdd merge` defers replanning when `SDD_DEFER_REPLAN=1`: it records R-F-NNN as ready instead of launching it. A new `sdd replan F-NNN` starts it. Without the variable, the laptop behaves as today. | So replanning runs in the cloud (FR-69). Today `cmd_merge` calls `start_replan` at once (`tools/sdd.py`). | About 15 lines and their tests, in one commit |

- **None other expected.** C-0 in a job should need no change: `cmd_constitution` launches its workflow, and `reconcile()` already returns nothing in a job (A2). P5's tests confirm it. If one is needed, it is raised the same way.
- **If DR1 is refused,** R-\* stays on the laptop, and SC-11 records it as a sixth human act.

### 19.4 Terraform

- **No new job.**
  - Intake runs on the light step job.
  - `start` and `requeue` are new kinds of the coordinator job, chosen by its overrides, as `coordinate` is today.
- **No new permission is expected:** delegated mode already lets the coordinator write inputs, leases and queue entries (Inferred; P3's Terraform test checks it).
- **One lifecycle rule:** `state/` objects are deleted after `run_retention_days`, like runs.

### 19.5 Security and access

| Threat | Control |
|---|---|
| The intent file carries instructions (prompt injection) | **The prompt:** the intake prompt treats it as data (A4).<br>**The writes:** the job writes only drafts, enforced by the commit guard.<br>**The review:** a person reads every draft at G0 before anything is used. |
| The intent file carries real data or a secret | **On the laptop:** `intake` refuses it after gitleaks and the real-data check (Q16).<br>**In the job:** the secret scan runs again on the outputs. |
| The cloud starts a feature the laptop is working on | **The lease:** it is created only if absent.<br>**The laptop:** local lease copies make the driver show `cloud` (P2).<br>**A local process:** `run` already refuses a feature with one (`local_process`). |
| A stale snapshot starts the wrong features | The starter refuses unless the snapshot's commit is the base commit (ADR-SDDC-17). |
| A retry loop spends usage | **Limits:** at most one retry per step, and three failures on a check stop (G04).<br>**Usage-limit runs** wait (Q19).<br>**The cap:** `max_running` (Q21). |
| The cloud records a human act | SC-12's tests: the coordinator's kinds never call `approve` for constitution or pr, never merge, never push. |

### 19.6 Residency

With Q15's option B, phase 6 adds no service and no region. Option A, reading GitHub, would add a service hosted outside Australia; it needs its own ADR and the owner's decision.

### 19.7 Cost drivers (reasoned; no prices)

- **More Claude usage:**
  - one intake per intent file;
  - one C-0 run;
  - one R-\* run per merge.
- **Automatic starts keep slots full,** up to `max_running`, so the bill tracks the backlog rather than the owner's attention.
- **Retries add at most one execution per failed step.** Usage-limit retries spend the subscription's limit once it resets.
- **The quota (T080):** the worst case was 296 vCPU (10 heavy slots plus 3 gate suites). The owner's quota is 200 (Q29, 22 Dec 2026), so `vcpu: {max: 200}` bounds every start and the rest waits in the queue (`sdd_cloud/vcpu.py`). Phase 6 adds no parallelism beyond `max_running`.

### 19.8 Rollout

1. **Entry criteria first** (phase 6 draft, section 6): T036, T047, T057, T058, T062, T072, T080 closed or waived.
2. **Build and merge P0 to P9 with `auto_start.enabled: false` and retries off.** Nothing changes for this repository until the owner turns them on.
3. **The owner rebuilds the image and applies the Terraform** (runbook section 3).
4. **P10's simulated test, then the owner's real run** on the sample repository.
5. **The owner turns on `auto_start`** for this repository's next wave.

### 19.9 Risks

| Risk | Effect | Mitigation |
|---|---|---|
| DR1 is not approved | R-\* stays on the laptop | SC-11 records it; everything else still works |
| Intake drafts of the baseline are long and need heavy editing | G0 takes the owner longer | The drafts mirror the manifest's list; the owner edits before G0, as today |
| The snapshot and the laptop drift | Wrong features start | Refuse unless the commits match; P2 keeps the laptop's view current |
| gitleaks false positives (F-030) | Runs stop `secret-found` | Q17; P9 |
| Usage limits in a long unattended chain | Runs wait | Q19; `status` shows the next command |
| The sample repository has no product code to build | SC-11 proves the flow, not this product | The owner's first real wave under `auto_start` is the second proof |

### 19.10 Decisions (ADR style)

| ID | Decision | Options considered | Chosen and why |
|---|---|---|---|
| D17 | Where the driver's state of record lives | (a) the laptop's snapshot at each land, with the cloud's own features over it; (b) the cloud only; (c) a git branch | **(a), PROPOSAL** (ADR-SDDC-17): no new service, no driver change, and no push rights |
| D18 | How the base reaches the cloud after a merge | (a) the job reads GitHub; (b) `sdd-cloud land` on the laptop | **(b), PROPOSAL, pending Q15:** the push is already the owner's act, and no service outside Australia is added |
| D19 | What runs automatic starts and retries | (a) new kinds of the coordinator job; (b) a new job; (c) the dispatcher itself | **(a):** the coordinator already rebuilds repositories and queues runs (delegated mode); the dispatcher stays a 1 vCPU pass of seconds |

## 20. Phase 7: input files in many formats, two approvals per wave, design inputs for screens (for G3)

**Approved (G3).** The owner approved phase 7's spec on 19 Dec 2026 (G2): "Approve with proposals". That approval also answers Q22 to Q28 with their proposals. The owner approved this plan the same day (G3): "Approve the plan".

- **The requirements** are spec SC-15 to SC-19, US-14 and FR-78 to FR-98. The detail is in `phase7-waves-and-rich-inputs.md`.
- **The decisions:** D20 to D27 stand as proposed. ADR-SDDC-18 (D20) and ADR-SDDC-19 (D23) are written with their packages, P12 and P17.
- **D27 changes an earlier answer of the owner's,** and is approved with the plan: when wave approvals are on, the laptop pictures check runs in `wave land` instead of at each pr gate (Q13 in `spec.md` notes it).
- **Part B's code is built switched off.** It refuses to run until the owner's rule changes (P11) are in the base.
- **The tasks** are T145 to T174 in `tasks.md`, for the owner's G4. Nothing is built.

### 20.1 The flow

```mermaid
sequenceDiagram
  participant O as Owner (laptop)
  participant B as Bucket
  participant C as Coordinator job
  participant S as Step jobs
  participant G as GitHub
  O->>B: sdd-cloud intake folder (FR-78 to FR-81: converted, scanned, sent)
  S->>B: drafts: baseline, constitution, roadmap, features.yml, design reference, start pack (FR-82, FR-86, FR-96)
  O->>G: wave approve-start W1 (act 1): drafts into place, G0, constitution adopted, wave named, commit, push
  O->>B: sync-base; sdd/W1 made from the base (FR-83)
  C->>B: start W1's ready features from sdd/W1
  S->>B: stages; each starts by merging sdd/W1's newest commit (D26)
  C->>B: every gate decided by rule, pr included (FR-87); a reject queues a revise round
  C->>B: pr approved: merge into sdd/W1, seed records, mark merged (FR-88)
  C->>G: push sdd/W1 and sdd/F-NNN (FR-89)
  C->>B: R-F-NNN, then R-W1 once every feature is closed or held (FR-90)
  C->>G: the wave's pull request, sdd/W1 into the base, with the end pack (FR-93)
  O->>G: wave land W1 (act 2): pictures check, merge, push; sync-base
  C->>B: W2's start pack (FR-94)
```

### 20.2 Work packages, in build order

Each is built tests first, with the stub Claude and the folder store the suite already uses, before any real run.

| # | Package | Requirements | What it adds | Where | Depends on |
|---|---|---|---|---|---|
| P11 | **The owner's rule changes, as proposals** | FR-84; detail section 5 | The exact text of each change, for the owner to apply:<br>- constitution Article 2.1, as an amendment with its version row;<br>- AGENTS.md's G5 rule;<br>- DLG-001's new version: `wave_approvals: true`, the gates and acts it now delegates, and an expiry date the owner sets;<br>- the authority matrix;<br>- A1 rule 8;<br>- the context manifest (design inputs).<br>Runbook steps for the GitHub App (D23) and the branch rules on the base and `main`. | `docs/proposals/`, `docs/runbook.md` | none |
| P12 | **An intake folder: conversion and checks** | FR-78 to FR-81 | **The walk:** every file, typed by its first bytes as well as its name, so a renamed file cannot slip through.<br>**Refusals:** by type, by size (25 MB a file, 200 MB in all), macro-enabled, password-protected or archive. Each comes with its reason, and nothing is sent.<br>**Hidden content:** read from the Office file's own XML with the standard library. This lists:<br>- hidden sheets, rows and columns;<br>- hidden slides and speaker notes;<br>- comments, tracked changes and hidden text.<br>The uncompressed size is checked before reading.<br>**Conversion:** by the converter (D20), run on the laptop only (D21), as a pinned `uv run --with` subprocess, so the CLI's own dependencies do not grow.<br>**What is sent:** each original with its text, plus an index of file, kind, hash, size and hidden items. The cover file `intent.md` holds the attestation (Q16: A). | new `sdd_cloud/intake_files.py`; `intake.py`; `cli.py` | none |
| P13 | **Drafts from many files, and the design reference** | FR-82, FR-86, FR-95, FR-96 | **The intake prompt reads the index and every text.** It cites the file and page, slide or sheet, and lists conflicts.<br>**It also drafts:**<br>- the constitution and `docs/roadmap.md`;<br>- `design/reference.md` with the theme's tokens;<br>- `design/screens.yaml`: each sample screen's ID and file, and each screen-building feature's screens (D22);<br>- the start pack for W1, which holds the G0 pack.<br>**The job checks** that every required draft exists, and that every screen and feature named in `screens.yaml` exists. | `prompts/intake.md`; `intake.py` | P12 |
| P14 | **The wave branch and the switch** | FR-83, FR-84 | **The switch:** `coordination.wave_approvals`, off by default.<br>**The guard:** a check that the base's delegation record allows wave approvals and has not expired. Every part B action refuses without it.<br>**The wave's base:** the bucket keeps it as `waves/W<n>/` (bundle and state snapshot). The starter sends a wave's features with that base, not the repository's.<br>**`status`** shows each wave and its approvals. | `config.py`, `delegated.py`, `layout.py`, `starter.py`, `cloud_status.py` | P11 (to switch on) |
| P15 | **The orchestrator's gates** | FR-87, FR-90 to FR-92 | **With the guard passing,** the cloud's gates gain `pr` and `replan` (R-W<n>).<br>**A pr approval also needs:**<br>- the gate suite passing on the feature's head (the coordinator queues it on the gate suite job);<br>- the design check passing (P18).<br>**A reject draft becomes a decision,** which queues the revise round, counted against G04's three failed attempts. The third failure holds the feature with its reason.<br>**The end pack collects** every `ASSUMPTION:` from the wave's specs and plans. | `delegated.py`, `coordinate.py`, `retries.py`, `gate_suite.py` | P14 |
| P16 | **Merging into the wave branch, and seed data** | FR-88, FR-90 | **A new coordinator kind, `wave-merge`, after a pr approval:**<br>1. rebuilds the wave's base and the feature's head;<br>2. merges them with the merge step (FR-61);<br>3. writes seed records with `sdd seed-record --worktree`, as trains do;<br>4. runs `sdd mark-merged F-NNN` with `SDD_DEFER_REPLAN=1`;<br>5. uploads the new wave base and state snapshot.<br>**Keeping in step (D26):** before each stage, the step job merges the wave's newest base into the feature branch. A conflict queues a `resolve-merge` run with sdd-cloud's own prompt, within G04's limit.<br>**Replanning:** R-F-NNN starts as today. Once every feature of the wave is closed or held, R-W<n> is ready (DR2) and the starter runs it. | `coordinate.py`, `merge_step.py`, `job/entrypoint.py`, new `prompts/resolve-merge.md` | P15 |
| P17 | **Interim pushes and the wave's pull request** | FR-89, FR-93 | **The credential:** a GitHub App (D23), whose key is held in Secret Manager. Only the coordinator job reads it. The job signs the app's short-lived token with the image's `openssl`, so no new library is added; P17 checks that `openssl` is in the image.<br>**A push guard in code** refuses any ref outside `sdd/`.<br>**When it pushes:** after each wave merge and each approved gate.<br>**The pull request:** when the wave is done, the coordinator opens it from `sdd/W<n>` into the base, with the end pack as its text.<br>**ADR-SDDC-19** records this. | new `sdd_cloud/github_push.py`; `coordinate.py`; Terraform | P16; P11 (the app and branch rules) |
| P18 | **The design check** | FR-97, FR-98 | **Before a screen-building feature's pr gate,** a light step run with sdd-cloud's own `prompts/design-check.md` compares the feature's pictures with its sample screens, per screen, size and theme. The pictures come from the feature's own screenshot script.<br>**It writes `design-check.md`:** each difference, blocking or not, by named classes (missing element, wrong token, wrong order or layout, missing state). No pictures at all is a blocking difference.<br>**FR-97 needs no job code (D25):** the start approval commits the design reference into the base, and P11's context-manifest change lets the stages load it. | `actions.py`, `job/entrypoint.py`, new `prompts/design-check.md` | P13, P15 |
| P19 | **The two approvals** | FR-85, FR-86, FR-93, FR-94 | **`sdd-cloud wave approve-start W<n> -m`**, `wave land W<n> -m` and `wave reject W<n> F-NNN -m`. Each refuses in an agent session (`agent_context.py`), as `land` does.<br>**approve-start, first wave:**<br>1. brings back `sdd/I-<id>` and moves the drafts into place;<br>2. approves G0 with the governed approval (runbook 9.2, step 4);<br>3. adopts the constitution with `sdd constitution --skip`;<br>4. names the wave in DLG-001's `waves_named`;<br>5. commits as the owner, shows the push and asks y/N;<br>6. pushes and runs `sync-base`, then makes `sdd/W<n>`.<br>**For a later wave,** approve-start only names the wave and records the approval.<br>**wave land:**<br>1. brings back the wave branch;<br>2. runs the laptop pictures check for each screen-building feature (D27);<br>3. shows the end pack's summary and asks y/N;<br>4. merges into the base, pushes and runs `sync-base`;<br>5. records the approval with the owner's words.<br>**reject** sends the named features to a revise round. | `cli.py`, new `sdd_cloud/waves.py`, `land.py` | P13 to P18 |
| P20 | **The end-to-end acceptance** | SC-15 to SC-19 | **First, simulated:** the whole flow on the sample repository with the folder store and the stub Claude, as one test. Its intake folder holds one file of each accepted format, built by the test, and a `design/` folder. The two approvals are made by a stand-in for the owner, and the audit trail is checked for exactly two acts per wave.<br>**Then the owner's real run:** on the sample repository under its own prefix, with T134 folded in (Q28: B). Evidence goes in `docs/phase7-evidence.md`, including runbook section 4 (break a lease). | `tests/test_phase7_end_to_end.py`, `docs/phase7-evidence.md` | P11 to P19 |

### 20.3 Driver changes (each needs the owner's own OK first)

- **None expected:**
  - `base_branch()` falls back to the checked-out branch, and this repository's `features.yml` sets none. A wave's job therefore checks out `sdd/W<n>` and merges into it.
  - `sdd constitution --skip` records a constitution that is already in place (FR-86).
  - `sdd mark-merged` defers replanning under `SDD_DEFER_REPLAN=1` (DR1).
  - DR2 already defers R-W<n>.
- **DR3, only if a repository sets `defaults.base_branch`:** `base_branch()` would read the wave branch from the environment first. It would be raised then.
- **Checked by P16's tests:** `mark_merged` calls `refuse_if_cloud`, so the job must run it as the cloud's own act on a feature it holds.

### 20.4 Terraform

- **New:** a Secret Manager secret for the GitHub App's key, readable by the coordinator job's service account only.
- **No new job:**
  - `wave-merge` is a coordinator kind;
  - `design-check` and `resolve-merge` run on the light step job.
- **Kept longer:** `waves/` objects stay until the wave lands, then follow `run_retention_days`.

### 20.5 Security and access

| Threat | Control |
|---|---|
| Hidden instructions in an Office file (prompt injection) | **Hidden content** is listed and marked before sending (P12).<br>**The prompt** reads every file as data (A4).<br>**The writes:** the job writes only drafts, enforced by the commit guard.<br>**The review:** the owner reads the start pack before anything is used. |
| A file that floods the laptop (a zip bomb, a huge sheet) | **Before reading:** size limits on each file and on the uncompressed size.<br>**Refused outright:** archives, macro-enabled files and password-protected files. |
| A secret or real data in a picture or a scanned page | gitleaks cannot read pictures. The attestation covers every file (Q16: A); the pack says which pages had no text. |
| The push credential leaks | **Scope:** a GitHub App on one repository, with only contents and pull requests rights; its tokens last an hour.<br>**Storage:** its key is in Secret Manager, read by one service account.<br>**Limits:** the push guard in code, and branch rules on the base and `main`. |
| The orchestrator approves weak work | **Fixed rules in code,** never the model.<br>**Checks:** the independent review, the gate suite and the design check.<br>**Containment:** the base is untouched until the owner's end approval. |
| The cloud records a human act | **The commands:** approve-start and wave land refuse in an agent session.<br>**SC-12's tests, extended:** the coordinator never writes to the base, never pushes the base or `main` (the push guard's test), and never records either approval. |

### 20.6 Residency

- **Conversion runs on the laptop,** with no outside service. The files are stored in the bucket in Australia, and Claude reads them as it reads everything today (Q5).
- **The cloud now pushes to GitHub,** which is hosted outside Australia. The repository already lives there, and the laptop pushes to it today, so this adds a route for the same code, not a new place it is stored. ADR-SDDC-19 records it.
- **The cloud still never reads GitHub (D24),** so D18 stands.

### 20.7 Cost drivers (reasoned; no prices)

- **More Claude usage:**
  - an intake reads more text;
  - one design check per screen-building feature per pr attempt;
  - revise rounds after rejects, within G04;
  - `resolve-merge` runs.
- **Gate suites:** one per pr approval, as today, now queued by the coordinator.
- **Slots stay busier:** no feature waits for a person between the two approvals.

### 20.8 Rollout

1. **The owner applies P11's proposals,** creates the GitHub App and sets the branch rules.
2. **Build and merge P12 to P19 with `wave_approvals: false`.** P12 and P13 also serve phase 6's single-file intake, so nothing else changes for this repository.
3. **The owner rebuilds the image and applies the Terraform,** and stores the app's key (runbook sections 2 and 3).
4. **P20's simulated test, then the owner's real run** on the sample repository.
5. **The owner turns `wave_approvals` on** for this repository's next wave, if wanted.

### 20.9 Risks

| Risk | Effect | Mitigation |
|---|---|---|
| The rule changes are not applied | Part B cannot run | Parts A and C still work; part B refuses with the reason |
| One pull request for a whole wave is large | A long end review | **The end pack reads feature by feature,** each with its "How to read this change" note.<br>**The owner can reject named features only.** |
| The converter misses content, such as text inside pictures or diagrams | A gap in the drafts | **The pack shows** what each file gave (pages, slides, sheets) and which pages had no text.<br>**The owner sees it** at the start approval. |
| The intake's constitution differs in form from Spec Kit's | A constitution unlike other repositories' | **The prompt uses the repository's constitution template** if there is one.<br>**The owner reads it** at the start approval. |
| Merge conflicts between a wave's features | Repeated revise rounds | `resolve-merge` within G04; the third failure holds the feature (FR-92). |
| The design check is a judgment | Disagreements on what blocks | Only named classes block; the rest are recorded, and the owner sees them all at the end. |
| DLG-001 expires on 31 Dec 2026 | Part B stops | The new version (P11) carries an expiry the owner sets. |

### 20.10 Decisions (ADR style)

| ID | Decision | Options considered | Chosen and why |
|---|---|---|---|
| D20 | The document converter | (a) one library for PDF, Word, PowerPoint, Excel and HTML (Microsoft's MarkItDown, MIT licence), plus a standard-library reader for hidden content; (b) one library per format; (c) LibreOffice | **(a), PROPOSAL** (ADR-SDDC-18, with its version pinned): one dependency, run only by intake. Its coverage is Inferred, and the ADR checks it on a synthetic file of each format. |
| D21 | Where conversion runs | (a) the laptop, before sending; (b) the cloud job | **(a):** the secret scan must see the text before anything leaves (FR-66, FR-80). |
| D22 | Where each feature's screens are listed | (a) a new field in `features.yml`; (b) `design/screens.yaml` | **(b):** `features.yml` and the driver's `validate` stay as they are. |
| D23 | The cloud's push credential | (a) a GitHub App on one repository; (b) a machine user's token; (c) the owner's own token; (d) a deploy key | **(a), PROPOSAL** (ADR-SDDC-19): it acts as itself, never as the owner (DLG-001: "never as the product owner"); its tokens last an hour; and it can open the pull request, which a deploy key cannot. |
| D24 | Where a wave's branch lives | (a) the bucket, with GitHub copies for the owner to follow; (b) GitHub, read by the jobs | **(a):** the jobs keep working from the bucket as today, a GitHub outage does not stop a wave, and D18 stands. |
| D25 | How stages get the design inputs | (a) in the base under `design/`, named by the constitution and the context manifest; (b) the job adds them to each stage's prompt | **(a):** no change to the protected prompts or workflows, and the same path on the laptop and in the cloud. |
| D26 | How running features keep up with the wave | (a) each stage starts by merging the wave's newest base; (b) a separate refresh run after each wave merge | **(a):** no extra runs, and each gate sees the newest wave. |
| D27 | The laptop pictures check (Q13: "At each pr gate") | (a) at each feature's pr gate, as today; (b) at the wave's end, in `wave land` | **(b), PROPOSAL; it changes Q13's answer:** no person acts at a feature's pr gate any more. The check still runs on the laptop before anything reaches the base. |

## Sources used

The repository files and web pages are listed in `spec.md` ("Sources used"). Additionally read for
this plan, at commit `16097cf`, and re-checked unchanged at `7203d19` (this branch's base):

| Path | Version | SHA-256 (first 12) |
|---|---|---|
| `package.json` | 16097cf | f004294ac10b |
| `.nvmrc` | 16097cf | 55075b5ec4e8 |
| `.specify/init-options.json` | 16097cf | 41b36cbcfa32 |
| `governance/standards/technology-radar.yaml` | 16097cf | 9f509be5d13a |
| `governance/harness/guardrails.md` | 16097cf | f113299caf37 |

Observed on the laptop on 8 Dec 2026: Claude Code 2.1.334, `specify` 0.12.11, uv 0.9.18, gitleaks
8.30.1, git 2.50.1, Terraform 1.14.5, Google Cloud SDK 577.0.0, Docker 29.6.1; Playwright 1.65.1 in
`package-lock.json`; `git count-objects` size-pack 26.16 MiB; `node_modules` 224 MB on macOS;
`extensions.worktreeConfig = true` and no `core.hooksPath`; `check_gate.py --gate G0 --baseline`
printed GATE CHECK PASSED.
