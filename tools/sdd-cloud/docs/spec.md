# sdd-cloud: specification

**Ready for review.** The owner answered the open questions on 8 December 2026 (section 9), signed
every ADR in [`adr/`](adr/README.md), and said to start phase 1. Q13 is decided at the end of
phase 1, from the screenshot comparison.

| | |
|---|---|
| Module | `tools/sdd-cloud/`: run the SDD driver's feature stages as Google Cloud Run jobs |
| Status | Draft 2, 8 December 2026: the owner's answers recorded (section 9). Draft 1.1 brought draft 1 up to date with the new base. Phase 6 added on 18 December 2026, after the owner's G2 (SC-11 to SC-14, US-13, FR-64 to FR-77, Q15 to Q21). Phase 7 added on 19 December 2026, after the owner's G2 (SC-15 to SC-19, US-14, FR-78 to FR-98, Q22 to Q28) |
| Base | branch `chore/sdd-cloud`, cut from `chore/sdd-factory-setup` at `7203d19`: constitution 1.5.0 (adds P21) and DEC-F016-CR10. Draft 1 was written at `16097cf`; "Sources used" lists what changed since |
| Owner | Product owner. Drafted by a coding agent |
| Companion documents | [`plan.md`](plan.md) (how), [`tasks.md`](tasks.md) (build order) |

## How to read this document

- **Source:** a fact taken from a named file or web page. The table at the end lists every source.
- **ASSUMPTION:** something taken to be true that no source states.
- **PROPOSAL:** a suggestion for the owner to accept or change. Numbers such as CPU sizes and slot
  counts are proposals, never facts.
- `[NEEDS CLARIFICATION: ...]` marks a decision only the owner can make. Each has a recommended default.
- IDs (`SC-`, `FR-`, `NFR-`, `US-`) are local to this module. They do not refer to the product's
  requirement IDs.

---

## 1. Problem

**Source (coordinator brief, 8 Dec 2026; WVR-E2E-01 "Why the rule cannot be met now"):**

- One 8-core, 16 GB laptop runs the SDD driver (`tools/sdd.py`) for up to three features at once.
  The machine reached a load of 14. Full test runs time out under load and are run again.
- Features take too long. F-051 took about 25 hours.
- The coordinator's background scripts (snapshots, keep-alive, resume after a usage limit) stop
  when the session or the laptop sleeps.
- A stage that has finished its work still holds the machine while a person decides at a gate.

The owner wants each feature stage to run in its own Cloud Run job, with the result brought back
and merged into the local checkout, which stays the single source of truth.

## 2. Users and actors

| Who | What they do here |
|---|---|
| **Product owner** (the only human user) | Decides every gate that is not delegated, under their own GitHub login. Creates the Google Cloud project, runs `terraform apply`, builds the image, adds secret values, and starts or stops runs. |
| **Coordinator agent** | Runs in Claude Code desktop on the laptop and uses the `sdd-cloud` command line as its tools. It can also run as a cloud job that reads a gate's review and drafts a decision (or decides, within DLG-001, if the owner allows it; see Q8). |
| Builder agents | Claude Code, started by Spec Kit inside a job. Not users of this module; they see no difference from a local run. |
| SDD driver | `tools/sdd.py`, unchanged apart from a small adapter (`plan.md` section 9). |

## 3. Success criteria

| ID | Success criterion |
|---|---|
| SC-01 | One real stage of a feature runs in a Cloud Run job. After `sdd-cloud pull`, the local branch, the worktree content (compared by git tree hash), `sdd status`, the review pack and the approval files match what the same stage would have left on the laptop. This is the exit test for phase 1. |
| SC-02 | While a feature's stage runs in the cloud, the laptop runs no agent and no test process for it, and the laptop may sleep. |
| SC-03 | No job waits for a person. Each execution stops at the next gate, at a failure, or at the end of the run, and frees its slot. |
| SC-04 | Every execution leaves a complete record (inputs, outputs, log, audit events and outcome, each with a SHA-256). `pull` adds them to the local record. |
| SC-05 | Nothing is lost or silently overwritten. A local change made while the cloud holds a feature is refused or detected. A retry never replaces a result that was already completed. |
| SC-06 | `terraform plan` run twice with the same variables shows no changes after the first apply. A destroy and a re-apply give the same setup; only the secret values must be added again by the owner. |
| SC-07 | No secret value is found in Terraform state, the image, the repository, a log, a bundle or a state archive (secret-scan evidence for each). |
| SC-08 | Every resource and every stored object is in an Australian region. The only exception is where Claude processes prompts: the Anthropic API, outside Australia, as today (owner decision Q5). |
| SC-09 | Another repository that uses the same SDD driver can use the module by editing only its `sdd-cloud.yaml` and the Terraform variables. |
| SC-10 | One command shows, for every feature in the cloud, its stage, progress, last outcome and the next action, at most one refresh interval old. |
| SC-11 | **Phase 6, end to end:** on a sample repository with a synthetic intent file and no constitution yet, one `sdd-cloud intake` leads to every first-wave feature at its pr gate. The only human acts are the five in FR-64's list of human acts (section 5, phase 6), counted from the audit trail; no laptop process runs a stage (as SC-02). |
| SC-12 | **Phase 6:** the cloud never records any of the five human acts; a test asserts it for each. |
| SC-13 | **Phase 6:** every stop the cloud cannot clear itself appears in `status` and `watch` with its next command (US-03, FR-43, NFR-15). |
| SC-14 | **Phase 6:** automatic starts never exceed the free slots or the `auto_start` cap, and automatic retries never exceed their limits (G04: three failed attempts on the same check stop). |
| SC-15 | **Phase 7, two acts per wave:** on a sample repository, one intake folder leads to the first wave landed in the base. The audit trail holds exactly two human acts for that wave, its start approval and its end approval, each with the owner's words. No laptop process runs a stage. |
| SC-16 | **Phase 7, every file accounted for:** for a synthetic intake folder with one file of each accepted format, the start pack lists every file, either converted (with its hidden content marked) or refused with the reason. Nothing is sent when any file is refused. |
| SC-17 | **Phase 7, screens match their samples:** each screen-building feature's evidence has its pictures next to its sample screens, with each difference fixed or recorded. |
| SC-18 | **Phase 7, the base stays the owner's:** nothing reaches the base or `main` without the owner's end approval, and a test shows the cloud's credential cannot push to either. |
| SC-19 | **Phase 7, a stop holds one feature, never the wave:** a held feature appears in the end pack with its reason and the next command; the rest of the wave goes on. |

## 4. User stories and acceptance scenarios

### US-01 Run one stage in the cloud and get it back (priority P1)

The owner (or the coordinator agent) sends a feature's next stage to the cloud and later brings
the result back, as if it had run on the laptop.

1. **Given** feature F-NNN is `ready`, `approved` or `rejected` in `sdd status`, **when** the owner
   runs `sdd-cloud run F-NNN`, **then** the command uploads the feature branch, the base branch and
   the feature's driver state, takes the feature's lease, starts one job execution, and prints the
   run ID and the commands to follow it.
2. **Given** the job finished at the next gate, **when** the owner runs `sdd-cloud pull F-NNN`,
   **then** the local branch fast-forwards to the job's result, the driver state, review pack,
   approval files, Spec Kit run state, verification output, log and audit events are restored, the
   lease is released, and `sdd status` shows `awaiting <gate>`.
3. **Given** F-NNN is `awaiting`, `running` locally or `done`, **when** the owner runs
   `sdd-cloud run F-NNN`, **then** it refuses and says why (decide first, a local process is
   running it, or merging is done locally).
4. **Given** the local worktree has uncommitted changes, **when** `run` starts, **then** it commits
   them as one `wip(F-NNN)` commit that lists the files, so the cloud starts from exactly what the
   laptop holds.

### US-02 Decide a gate and continue (P1)

1. **Given** F-NNN waits at a gate after a pull, **when** the owner runs
   `sdd-cloud decide F-NNN approve plan --by <login>`, **then** the decision is recorded locally
   through `sdd approve` under the owner's identity, and the next stage is sent to the cloud.
2. **Given** the owner rejects with feedback (`-m`), **then** the next execution runs the revise
   workflow first and stops again at the same gate, as `sdd advance` does today.
3. **Given** the feature is still held by the cloud, **when** the owner decides, **then** `decide`
   pulls first.

### US-03 See status, progress and logs (P2)

1. **When** the owner runs `sdd-cloud status`, **then** they see each cloud feature's lease state,
   stage, current Spec Kit step, tasks ticked out of total, last outcome, age, queue position, and
   the slots in use.
2. **When** they run `sdd-cloud logs F-NNN --follow`, **then** they see the running execution's
   log as it is written.
3. **When** they run `sdd-cloud watch`, **then** they see each gate, failure and finish as it
   happens, with the exact next command.

### US-04 Queue many features within limits (P2)

1. **Given** the total-slot or heavy-slot limit is reached, **when** a feature is sent with `run`,
   **then** it is queued by priority and starts when a slot frees, without the laptop being on.
2. **Given** two features have the same priority, **then** the one queued first starts first.
3. **Given** a feature was merged into the base on the laptop, **when** the owner or the
   coordinator runs `sdd-cloud run --ready`, **then** every feature that `sdd status` now shows as
   `ready` and that is not on hold is queued, with the same refusals as `run`. A `blocked` feature
   is never queued.

### US-05 Failures retry once and are reported (P2)

1. **Given** a job fails for an infrastructure reason (network, upload, container crash), **then**
   it is retried once from the same inputs, and if the retry fails too, `status` and `watch` show
   the failure before anything else (no push notification: owner decision Q6).
2. **Given** a Spec Kit step fails inside the job (an agent error), **then** the job runs
   `sdd retry` once in the same execution, and reports `failed at <step>` if that fails too.
3. **Given** the agent reports a usage or rate limit, **then** the job stops without retrying,
   reports `usage-limit`, and the feature is held until the owner or a set time releases it.

### US-06 Merge a ref before the builder starts (P2)

1. **Given** the owner runs `sdd-cloud run F-NNN --merge <ref>`, **then** the job merges `<ref>`
   into the feature branch before the stage starts and commits the merge.
2. **Given** the merge conflicts, **then** by default the job aborts the merge, runs no stage, and
   reports the conflicting files.
3. **Given** the owner chose `--on-conflict builder` and the feature is at a rejected gate, **then**
   the conflicting files are added to the feedback, the revise round resolves them, and the job
   commits the merge only when no conflict markers remain.

### US-07 Owner records between rounds (P2)

1. **Given** a builder round needs owner records (for example the GEN data-review records each
   pack version needs), **then** the round is split: the job regenerates and stops, the owner adds
   the records locally with `sdd-cloud records F-NNN <files>`, and a later run continues.
2. **Given** `records` is run from an agent session, **then** it refuses: only the owner places
   owner records.

### US-08 Nightly full browser suite (P3)

1. **Given** the nightly schedule fires and the base branch in the bucket has changed since the
   last clean run, **then** `sdd-nightly` runs the full `npm run test:e2e` on it and stores the
   result for `.sdd/coordinator/nightly/` (WVR-E2E-01 compensating control).
2. **Given** the nightly run fails, **then** `status` shows it first, with the commit tested and the
   failing files.

### US-09 Coordinator agent at a gate (P3)

1. **Given** a feature reaches a gate, **then** the coordinator job reads the review pack and the
   independent review, and drafts a decision: approve, or reject with feedback.
2. **Given** draft mode, **then** the draft is stored, and `status` and `watch` show it with the
   exact `decide` command.
3. **Given** delegated mode (the owner allowed cloud decisions, Q8), the feature is named in
   DLG-001, DLG-001 has not expired, the gate is not excluded by DLG-001 and the review has 0
   blocking findings, **then** the coordinator job approves as `claude-coordinator`, logs the
   decision, and queues the next stage. If any of these does not hold, it writes a draft instead.

### US-10 Repeatable setup (P1)

1. **Given** a Google Cloud project and a variables file, **when** the owner runs
   `terraform apply`, **then** the artifact registry, state bucket, secrets (without values),
   service accounts, jobs, schedules and log routing exist as described.
2. **When** they run `terraform plan` again with the same variables, **then** no change is shown.

### US-11 Choose the Claude credential (P1)

1. **Given** `auth_mode = api_key` (the module's default; the owner chose it first and switched to `oauth_token` on 8 Dec 2026: Q2), **then** jobs read the Anthropic API key from
   Secret Manager at run time and pass only that credential to Claude Code.
2. **Given** `auth_mode = oauth_token`, **then** jobs pass `CLAUDE_CODE_OAUTH_TOKEN` instead.
3. **Given** `auth_mode = vertex`, **then** jobs use Claude on Vertex AI through the job's own
   service account, with no secret.
4. **In every mode,** no credential is in the image, the repository or Terraform state.

### US-12 Use the module in another repository (P3)

1. **Given** another repository with the same driver, **when** its owner copies `tools/sdd-cloud/`,
   writes `sdd-cloud.yaml` and sets the Terraform variables, **then** a stage round-trip works
   with no code change.

### US-13 From an intent file to pull requests ready for review (P1; phase 6)

1. **Given** a repository with an approved baseline process and no features yet, **when** the
   owner runs `sdd-cloud intake intent.md`, **then** the cloud drafts the baseline, `features.yml`
   and the DLG-001 change, and the owner gets them with one `pull`.
2. **Given** the owner has approved G0 and committed the drafts, **when** automatic starts are on,
   **then** the cloud runs the constitution to its gate, and after the owner's decision, every
   ready feature of the named waves from its spec stage to its pr gate, with no laptop process.
3. **When** a step fails or a usage limit is reached, **then** the cloud sends it again within
   its limits, and stops with the next command once a limit is reached.
4. **When** features reach their pr gates, **then** one `pull --at-pr-gate` brings them all back.
   After the owner's review (G5), one `land` merges, pushes and gives the cloud the new base,
   and replanning runs in the cloud.

### US-14 Two approvals per wave, from files in any format (P1; phase 7)

1. **Given** a folder of intent, scope, NFR, architecture and design files in the accepted formats,
   **when** the owner runs `sdd-cloud intake <folder>`, **then** the laptop turns each file into text,
   checks it and sends it. The cloud drafts the baseline, the constitution, `features.yml` and the
   design reference, and writes the first wave's start pack.
2. **Given** the owner's start approval of a wave, **when** the wave runs, **then** the orchestrator
   decides every gate, merges each feature into the wave branch, keeps seed data in step, pushes
   `sdd/*` branches and replans, with no other act by a person.
3. **When** a feature hits a stop that the rules keep for a person, **then** only that feature is held,
   and the rest of the wave goes on.
4. **When** the wave is done, **then** the owner reviews one end pack and one pull request. The owner's
   `wave land` merges the wave into the base and pushes it.

## 5. Functional requirements

### Container image (owner capability 1)

| ID | Requirement |
|---|---|
| FR-01 | One image carries everything a stage needs: git, Python with uv, the Spec Kit CLI (`specify`), Node and npm at the versions in `.nvmrc` and `package.json`, Playwright's bundled Chromium for the version in `package-lock.json` (no Google Chrome; Q14), the fonts for screen pictures (constitution P21; section 10, R15; Q13), the Claude Code CLI, gitleaks, openssl, and the `sdd-cloud` job entrypoint. Every tool is pinned to a version, and the base image to a digest. |
| FR-02 | The job runs the driver (`tools/sdd.py`, `tools/agent_stage.py`), the workflows, the prompts, `.specify/` and `.claude/` from the commit it restored, not from copies in the image, so a change merged into the base takes effect without a new image. The image also holds a pinned copy of the SDD package for its self-test and for a repository that lacks one; each run records which copy it used, and, when the product carries `.sdd-engine.lock`, the engine version and commit that copy came from (`engine` in the outcome record; `pull` prints it; the engine, 22 Dec 2026). (This refines the owner's ask; see section 10, R4.) |
| FR-03 | The image pre-fills the npm cache for the lock file it was built from, and the Node modules are built for Linux. |
| FR-04 | The Claude credential is a run-time setting with three modes (`api_key` default, `oauth_token`, `vertex`). Secret values come from Secret Manager at run time and are never baked into the image. |
| FR-05 | The image runs as a non-root user, and the project's `.claude/settings.json` permissions and hooks apply inside it exactly as on the laptop. The image's self-test runs `governance/scripts/test_hooks.py`. |

### Infrastructure (owner capability 2)

| ID | Requirement |
|---|---|
| FR-06 | Terraform creates the setup once. Runs are started by the CLI, Cloud Scheduler or the dispatcher, never by Terraform. |
| FR-07 | Terraform creates: an Artifact Registry repository; a Cloud Build configuration for the image; the state bucket with versioning and lifecycle rules; Secret Manager secrets without versions; least-privilege service accounts; the jobs `sdd-step` (heavy), `sdd-step-light`, `sdd-dispatch`, `sdd-coordinate` and `sdd-nightly`; Cloud Scheduler entries; and regional log storage. No event topic, notification channel or alert policy (owner decision Q6). |
| FR-08 | Variables include project, region (default `australia-southeast1`), job sizes, task timeouts, slot limits, the auth mode and the schedules. Repository specifics live only in `sdd-cloud.yaml`. |
| FR-09 | The same variables always give the same setup: pinned provider versions with a committed lock file, the image referenced by digest, and no time-based or random values without a fixed key. |
| FR-10 | A region outside Australia is refused by a Terraform validation rule. |
| FR-11 | The jobs retry a failed task at most once (`max_retries = 1`). |
| FR-12 | No Terraform resource holds a secret value. The owner adds each value with `gcloud secrets versions add`, reading from standard input. |

### Transport and state (the round trip)

| ID | Requirement |
|---|---|
| FR-13 | `run` uploads to the state bucket: a git bundle with the feature branch and the base branch, a state archive, and an input manifest that lists every file with its SHA-256. The manifest is written last. |
| FR-14 | Before uploading, `run` commits any uncommitted change in the feature's worktree as one `wip(F-NNN)` commit that names the files, leaving out paths listed in `sdd-cloud.yaml` (for example `test-results/`). |
| FR-15 | `run` stops if the main checkout has uncommitted changes to files the driver reads from it (`features.yml`, `workflows/`, `prompts/`, `tools/`, `agent.env`, `.specify/`, `.claude/`, `governance/`), and names them. The engine (22 Dec 2026): when the product carries `.sdd-engine.lock` (written by the engine's installer, `tools/sdd_engine.py`), `run` and the intake also stop if an engine file differs from the lock, apart from files the lock lists under `local_patches`, and name them; without a lock nothing is compared. |
| FR-16 | The state archive holds: `.sdd/state/F-NNN.json`; read-only copies of the other state files the start check reads (constitution, waves, dependencies); `.sdd/approvals/F-NNN/` (including the `*.approved.md` copies used for stale checks); `.sdd/review/F-NNN/` (including `.pending-*` markers); and the git-ignored files in the worktree that the driver needs: `.specify/feature.json`, `.specify/workflows/runs/`, `.sdd-verify/`. |
| FR-17 | The job restores the base branch as the driver root and the feature branch as its worktree under `.sdd/worktrees/F-NNN`, rewrites the `worktree` path in the state file, and checks that the restored tree matches the manifest before it starts. |
| FR-18 | After the stage, the job commits the worktree's changes as one `wip(F-NNN): cloud <stage> <execution> (<outcome>)` commit, then uploads a bundle of the feature branch, a state archive with only this feature's files, the execution's log, its audit events and an outcome file. A result marker is written last and only once per run. |
| FR-19 | `pull` fetches the bundle into `refs/remotes/cloud/F-NNN`, checks that the local branch has not moved since the upload, fast-forwards it, restores the state archive (rewriting the worktree path to the local one), appends the log to `.sdd/logs/F-NNN.log`, and stores the audit events. |
| FR-20 | `pull` never overwrites a local change. If the local branch moved or the worktree has changes since the upload, it stops and shows both sides. |
| FR-21 | Audit events from a job go to one file per execution. They are merged with `.sdd/audit.jsonl` when read (`sdd-cloud audit`). The local `.sdd/audit.jsonl` is never rewritten. |
| FR-22 | Every uploaded object and every restored file is checked against its SHA-256. A mismatch stops the run or the pull. |

### Lease (one writer at a time)

| ID | Requirement |
|---|---|
| FR-23 | A feature has one lease object in the bucket. `run` creates it only if none exists (an atomic create). It records the run ID, who started it, when, and its state: `queued`, `running`, `held` (in the cloud, waiting for a decision or a pull) or `failed`. |
| FR-24 | The lease is not released when a job ends. Ownership stays with the cloud until `pull` brings the result back, so nothing can change the branch in between. (Refinement; see section 10, R2.) |
| FR-25 | While a lease exists, the local driver refuses `approve`, `reject`, `advance`, `retry`, `rebind`, `reset` and `merge` for that feature, `sdd status` shows it as `cloud`, and a commit in its worktree is refused by a guard hook. |
| FR-26 | `sdd-cloud lease break F-NNN` releases a stuck lease. It asks for confirmation, refuses while an execution is still running, and logs who broke it. |

### Job behaviour

| ID | Requirement |
|---|---|
| FR-27 | One execution runs one driver action and stops at the next gate: `start` for a ready feature, `advance` for an approved or rejected gate, `retry` for a failed step. The CLI chooses the action from `sdd status`. |
| FR-28 | The job never merges into the base branch, never runs the constitution, replanning or wave entry checks, never pushes, and holds no GitHub credential. |
| FR-29 | The job classifies its result as one of: `awaiting <gate>`, `failed at <step>`, `done`, `stopped` (the agent left a stop note), `usage-limit`, `merge-conflict`, `secret-found` or `infrastructure-error`. |
| FR-30 | The job exits with status 0 for every classified result except `infrastructure-error`, so Cloud Run's single retry is used only for infrastructure faults. |
| FR-31 | For `failed at <step>`, the job runs `sdd retry` once in the same execution if enough of its time remains. |
| FR-32 | A retry attempt starts again from the same inputs and writes its outputs under its own attempt number. It never overwrites a completed result. |
| FR-33 | The job accepts `MERGE_REFS` (refs to merge into the feature branch first) and `MERGE_ON_CONFLICT` (`stop`, the default, or `builder`), as in US-06. |
| FR-34 | Before uploading, the job removes the Claude credential's literal value from every log and file it uploads, and runs gitleaks on the commits it made. If a secret is found, the outputs go to a quarantine folder, the result is `secret-found`, and `status` shows it first. |
| FR-35 | While the stage runs, the job writes a progress record at a fixed interval: the Spec Kit step, the tasks ticked and the time since the last change. |
| FR-57 | The job runs the browser tests in Playwright's bundled Chromium and removes the variable `browser_channel_env` names in `sdd-cloud.yaml` from the stage's environment (Q14; the engine, 22 Dec 2026: the module no longer carries a product's variable name; without the key nothing is removed). It gives the driver the run environment in `SDD_RUN_ENVIRONMENT` (cloud job and execution, operating system, `browser: Playwright Chromium` with the Playwright version, default sans-serif font), and every review pack from a cloud run states it in its header and next to the tests it lists (driver adapter A6, plan section 9). The outcome records the same, and `pull` prints it. The module never edits a pack after the driver writes it (R17). |
| FR-58 | Scripts listed under `laptop_only` in `sdd-cloud.yaml` are refused to the agent inside a job, by a deny rule in the container's user-level Claude Code settings (never in the repository's `.claude/settings.json`). The outcome lists them as laptop steps pending, and `pull` prints the commands to run them on the laptop before the gate is decided. Until the owner accepts cloud pictures (Q13), the list holds the owner screenshot scripts `test:e2e:shots-*` (R18). The owner accepted them on 8 Dec 2026, so the list is now empty and a laptop check runs at each pr gate instead (Q13). |

### Scheduling and monitoring (owner capability 3)

| ID | Requirement |
|---|---|
| FR-36 | The dispatcher starts queued runs within a total-slot limit and a heavy-slot limit, by priority and then queue time. With a vCPU budget (Q29), it also starts nothing that would take the vCPU in use over it. A stage is heavy or light by the class set for it in `sdd-cloud.yaml` (for example implement and convergence rounds are heavy). |
| FR-37 | The dispatcher runs when the CLI queues a run and on a Cloud Scheduler interval, so queued work starts while the laptop is off. Only one dispatcher acts at a time. |
| FR-38 | The dispatcher compares leases with Cloud Run's list of executions, marks a lease whose execution ended without a result as `failed`, and writes an event. |
| FR-39 | Each execution writes its events (started, gate reached, failed, done, usage limit) as objects in the bucket. |
| FR-40 | `sdd-nightly` runs the full browser suite on the newest base in the bucket, skips a commit that already has a clean result, and stores the result for `.sdd/coordinator/nightly/`. |
| FR-41 | `sdd-cloud status` shows the table in US-03. `--json` gives the same data for the coordinator agent. |
| FR-42 | `sdd-cloud logs F-NNN [--follow] [--execution <name>]` shows an execution's log from Cloud Logging while it runs, and from the bucket afterwards. |
| FR-43 | `sdd-cloud watch` prints events as they arrive, with the next command for each. |
| FR-44 | No push notification (owner decision Q6). `status` lists first, and `watch` prints as it happens: a failed execution, a lease marked failed, a secret found, a usage limit hit, a failed nightly suite, and a gate reached. The coordinator agent reports them in the Claude Code chat. |
| FR-45 | `sdd-cloud peek F-NNN` fetches the newest progress checkpoint of a running execution into a read-only ref for inspection. It changes no local branch or state. |
| FR-56 | `sdd-cloud run --ready` queues every feature that `sdd status --json` shows as `ready` and that is not on hold (FR-52), with the same checks and refusals as `run` for each, and prints what it queued and what it skipped and why. Dependencies stay with the driver (`unmet_before_start`); the dispatcher does not read them. The coordinator runs it after each local merge (R16). |

### Coordination and approvals (owner capability 4)

| ID | Requirement |
|---|---|
| FR-46 | `sdd-cloud decide F-NNN approve|reject <gate> [-m ...] [--by ...]` pulls if needed, records the decision locally through `sdd approve` or `sdd reject` with the same identity rules, and then queues the next stage unless `--no-run` is given. |
| FR-47 | When run from an agent session, `decide` accepts only `--by claude-coordinator`, only for a feature named in DLG-001, only before DLG-001 expires, and never for a gate or change that DLG-001 does not delegate. |
| FR-48 | `sdd-cloud records F-NNN <files>` places owner records into the feature's worktree at the destinations set in `sdd-cloud.yaml` and commits them under the owner's git identity. It refuses while the cloud holds the feature, and refuses in an agent session. |
| FR-49 | `sdd-coordinate` runs after a gate event for a feature listed for coordination. It writes a decision draft (approve or reject, with the feedback text and its reasons) to the bucket. |
| FR-50 | In draft mode, `status` and `watch` show the exact `decide` command and the draft's location. In delegated mode (allowed by the owner, Q8; set in `sdd-cloud.yaml`) the coordinator job approves as `claude-coordinator` within DLG-001 and queues the next stage, and writes a draft instead whenever DLG-001 has expired or does not cover the feature or gate. Every coordinator decision is logged like `.sdd/coordinator/overnight-decisions.md` and in the audit events. |
| FR-51 | `sdd-cloud run|pull|status|logs|watch|decide|records|audit|lease|image|nightly` work the same for the owner in a terminal and for the coordinator agent in Claude Code desktop, which uses them as its tools. |
| FR-52 | `sdd-cloud hold F-NNN` and `release F-NNN` stop and allow automatic next runs for a feature; `cancel F-NNN` cancels a queued or running execution and leaves the lease `held` for a pull. |

### Portability

| ID | Requirement |
|---|---|
| FR-53 | Everything specific to this repository is in one `sdd-cloud.yaml`: base branch, driver paths, stage classes, paths left out of snapshots, owner-record destinations, the nightly command, features open to coordination, and tools the image must add. |
| FR-54 | Cloud calls go through two small interfaces (object store and job runner). Google Cloud is one implementation. An Azure Container Apps jobs implementation can be added later without changing the CLI or the job entrypoint. |
| FR-55 | The Terraform module takes no value from this repository except through its variables. |

### Parallel code gates, part A (the owner's brief and DEC-SDDC-GATE-01, 11 Dec 2026)

| ID | Requirement |
|---|---|
| FR-59 | `sdd-cloud gate-suite F-NNN` sends the head commit of the feature's branch and starts `sdd-gate-suite`, one execution of shards + 1 tasks. Task *i* (for *i* below the shard count) installs the packages and runs the unit and integration suite's shard *i+1* of *N*; the last task runs gitleaks over merge base..head and the feature's browser specs. `sdd-cloud gate-suite F-NNN --report <suite id>` joins the tasks' results into one report. The verdict is `passed` only when every task reported and nothing failed; a task with no result makes it `incomplete`, and any failure makes it `failed`. While a task with no result is still within its time (its deadline and a minute, or the job's timeout), the verdict is `running`, never `failed`, and the report says when to try again. The commands and the shard count come from `gate_suite` in `sdd-cloud.yaml`. With `balance: time`, each shard gets about the same seconds of test files, longest first, from the newest times in the laptop's earlier reports; without earlier times, vitest splits the files by count. A task stops its command at the suite's deadline (`gate_suite.deadline_minutes`, under the job's timeout) or when Cloud Run sends SIGTERM, and stores what it has. While it runs, it uploads its progress and log, so a task killed outright still leaves where it was. A shard that ends early is `incomplete`, unless something it ran failed. |
| FR-60 | The gate suite's report is evidence a person can check: the commit tested and its merge base; each test file's result and time, with the failed tests named; the gitleaks range and findings; the browser specs run (the feature's new or changed specs under the browser test folder, and the always-run set); and where each task's log is kept in the state bucket; `--report` brings each task's log back next to the report. For a shard that ended early or went quiet: why it ended, the files with no result, the file or files running then, and the container's memory. Failed files named in `gate_suite.known_cloud_failures`, each with why it fails only in the cloud job, are shown apart from the other failures; they still fail the suite. No Claude credential reaches the suite. |

### Parallel code gates, part B (the owner's OK of the inventory, 11 Dec 2026: "Approve both")

| ID | Requirement |
|---|---|
| FR-61 | `sdd-cloud merge-step F-NNN` brings the base into a feature branch on the laptop. The numbered series are listed under `merge_step.numbers` in `sdd-cloud.yaml` (here: the pack version, architecture sections, record-store rules, seed-routing rules). When the base added numbers of a series since the merge base, and the numbers the feature added do not all come after the base's highest, the feature's added numbers move, in order, to follow the base's highest; a line that names the base's last number (the tests' base pack version) is set to it. The step rewrites a number only in lines the feature added, never in a path it must not rewrite (human-owned files, packs) or a generated folder, and only in forms that surely name the series; a bare form that may name something else (a bare §22 may be another document's section) is left and listed for a person. It commits the renumbering. Then it merges the base: where both sides appended to a numbered list it keeps the base's entries, then the feature's, and where the two sides differ only in a series' number it keeps the feature's newer one; it never resolves a conflict in a never-rewrite or generated path. It lists every approved artifact it changed and every never-rewritten file whose added lines name a renumbered number. It stops for a person when a change would touch an artifact approved at the spec gate, or a conflict is of any other kind. Running it twice changes nothing. Inventory: `docs/phase5-numbers-inventory.md`. |

### Parallel code gates, part C (the owner, 11 Dec 2026: "Start part C")

| ID | Requirement |
|---|---|
| FR-62 | When `merge_step.regenerate` is set, the merge step never merges a generated file by hand. While the merge of the base is in progress, every path under `merge_step.generated` is set to the base's copy and the regenerate command runs on the merged code, so the generator gives the next free generation ids from the base's log. The regenerated files go into the merge commit. A failed regeneration, or one that changes a file outside the generated paths, takes the merge back and stops for a person. After the merge commit, the driver's `seed_record` command (`sdd seed-record F-NNN`, WVR-SEED-01) writes the review records of seeds regenerated only for a new version; a seed it refuses stops the step for the product owner, with the merge committed and the refusal in the report. One more conflict rule, found in the T089 replay (DEC-F028-01: on a merge, only BASE_PACK_VERSION changes): where the feature changed nothing in a conflict but the line of a series' `last_taken_as` and the base changed more (the comment above it names features), the base's lines win, with that line set to the base's highest number, as the renumbering set it. |

### Parallel code gates, part D (the owner, 11 Dec 2026: "Start part D"; seed records: "Driver patch")

| ID | Requirement |
|---|---|
| FR-63 | `sdd-cloud train F-A F-B [F-C]` runs several features' code-gate suites at once, on the laptop. It builds one throwaway branch per feature, in order (a car, `sdd-train/<train>/<n>-F-NNN`, in a folder under `.sdd/trains/`): car 1 is F-A's head with the base merged in, and each later car is its feature's head with the car before it merged in, each by the merge step (FR-61, FR-62), so a later feature's numbers come after the earlier features'. Seed records in a car are written by the driver, `sdd seed-record F-NNN --worktree <the car's folder>`, a driver change the owner applies (`docs/proposals/seed-record-worktree.patch`). The features' own branches and worktrees never change. The train stops building at the first car the merge step cannot prepare; the cars before it still run. It starts one gate suite per prepared car (FR-59), all at once, and keeps a train record. A train holds at most `train.max_cars` cars. `sdd-cloud train --report [TRAIN]` gives each car's verdict and whether it counts for its feature's code gate: only when its suite passed, the feature's head is still the head the train tested, and every earlier car's feature is merged into the base or unchanged, and none is rejected. Otherwise that feature runs again on its own. Each feature still gets its own gate decision. |

### Phase 6: from an intent file to pull requests ready for review (the owner's G2, 18 Dec 2026: "Approve it"; detail in [`phase6-intent-to-pr.md`](phase6-intent-to-pr.md))

| ID | Requirement |
|---|---|
| FR-64 | `sdd-cloud intake <intent.md>` uploads one intent file; the dispatcher queues an intake run in the cloud. **The human acts that stay** (each with its rule): (1) G0, the baseline; (2) the constitution gate (DLG-001 `not_delegated`); (3) naming features in DLG-001 (human-owned); (4) the pr review, G5, after the pictures check (AGENTS.md, NFR-14); (5) merge and push (DLG-001 `not_delegated`). |
| FR-65 | The intake job drafts the baseline documents and their manifest entries, `features.yml`, the DLG-001 change and a G0 pack, under `drafts/intake/<id>/` on branch `sdd/I-<id>`, with sdd-cloud's own prompt. It never writes a human-owned path. |
| FR-66 | The intake refuses an intent file that fails the secret scan or the real-data check (Q16), and says why. |
| FR-67 | `pull` brings the intake drafts to the laptop; the owner moves them into place, approves G0 and commits. |
| FR-68 | The constitution run (C-0) runs in the cloud to its gate. After the owner's decision it finishes in the cloud; it merges into the base at the owner's `land` (FR-74). |
| FR-69 | Replanning (R-*) runs in the cloud after each `land`, the same way. |
| FR-70 | The bucket keeps the driver's state of record: the laptop's state at each `land` or `sync-base`, and the cloud's own state for the features it holds, so the cloud works out `sdd status` without the laptop. `pull` stays the one way to bring a feature back. (ADR-SDDC-17.) |
| FR-71 | `auto_start: {enabled: false, waves: [], max_running: N}` in `sdd-cloud.yaml`. When enabled, the cloud starts the constitution once G0 is approved, and every ready feature of the listed waves that DLG-001 names, within the free slots and `max_running`. Off by default. |
| FR-72 | A feature that DLG-001 does not name is never started automatically; `status` says why. The laptop shows every feature the cloud started as `cloud`, as it does for a feature it sent. |
| FR-73 | `retry: {failed: 1, usage_limit: true}` in `sdd-cloud.yaml`. A failed step is sent again at most once; a usage-limit run after a wait (Q19); three failed attempts on the same check stop (G04). `secret-found`, `stopped` and `merge-conflict` are never retried. |
| FR-74 | After the owner's merge and push, the cloud gets the new base without a separate step: `sdd-cloud land F-NNN` merges, pushes and uploads the base and the laptop's state together (Q15: the PROPOSAL, option B). |
| FR-75 | `sdd-cloud pull --at-pr-gate` brings back every feature at its pr gate in one command, with the pictures check reminder (NFR-14). |
| FR-76 | The intake's DLG-001 draft names exactly the new waves in `waves_named` (Q18: B), so naming them takes one review and one commit.<br>**Under wave approvals (phase 7),** the draft names no wave, and each start approval names its own (FR-85), so no wave is named before the owner starts it. The owner's decision of 20 Dec 2026, in the sdd-cloud session: "The DLG-001 draft proposal - Yes" (raised by T173's end-to-end test). |
| FR-77 | A `secret-found` result caused only by synthetic identifiers does not stop a run, once the owner decides how (Q17; `.gitleaks.toml` is human-owned). Until then, the release stays the owner's (runbook section 5). |

### Phase 7: input files in many formats, two approvals per wave, design inputs for screens (the owner's G2, 19 Dec 2026: "Approve with proposals"; detail in [`phase7-waves-and-rich-inputs.md`](phase7-waves-and-rich-inputs.md))

| ID | Requirement |
|---|---|
| FR-78 | `sdd-cloud intake <folder>` takes every file in a folder and its subfolders; a single file still works. |
| FR-79 | Accepted: Markdown, plain text, YAML, JSON, CSV, HTML, CSS, PDF, `.docx`, `.pptx`, `.xlsx`, PNG, JPEG, SVG and WebP. Refused, each with its reason: macro-enabled Office files, password-protected files, archives, programs, older Office formats (Q23: B, "save as `.docx`, `.xlsx` or `.pptx`") and any other type. One refused file stops the intake, and nothing is sent. |
| FR-80 | On the laptop, before anything leaves, each document becomes Markdown text. This covers every slide with its speaker notes, every sheet with hidden ones included, comments and tracked changes. Hidden content is marked as hidden, and pictures inside a document are saved as picture files. No outside service is used. |
| FR-81 | Before sending: a cover file holds the attestation line, covering every file (Q16: A); gitleaks scans every text and converted text; a file that cannot be converted is refused; limits of 25 MB a file and 200 MB an intake (Q24). The originals and their text are sent together. |
| FR-82 | The intake run drafts from all the files (as FR-65). Each draft cites its file and page, slide or sheet. Where two files disagree, the draft does not choose: the start pack lists both texts. Every file is data; text that tries to instruct is flagged `INJECTION-SUSPECT`. |
| FR-83 | Each wave is built on its own branch, `sdd/W<n>`, made from the base when the wave starts. Its features branch from it and merge back into it. Nothing merges into the base or `main` before the end approval. |
| FR-84 | `coordination.wave_approvals` in `sdd-cloud.yaml`, off by default. With it on, the orchestrator still refuses to start a wave unless the base's delegation record allows wave approvals. |
| FR-85 | **Start approval (owner's act 1 of 2 per wave):** the start pack lists the wave's features in order, the design inputs each screen-building feature uses, and the open clarifications with proposed answers. `sdd-cloud wave approve-start W<n> -m "…"` runs only in the owner's own terminal. It commits as the owner what the approval covers, pushes, and starts the wave. |
| FR-86 | For a new product, the intake also drafts the constitution, so the first start pack covers G0, the constitution and W1 in one approval (Q25: A). A later constitution amendment stays a separate decision of the owner's. |
| FR-87 | Between the two approvals, the orchestrator decides every gate, the pr gate included, by fixed rules in code. **It approves only when** checks and the gate suite pass, the independent review has no blocking finding, the design check (FR-98) has no blocking difference, and no human-owned file changed. **Otherwise it rejects** with the findings, and a revise round runs, within G04's three failed attempts. |
| FR-88 | After a feature's pr gate is approved, the orchestrator merges it into the wave branch. It brings the wave's other running features up to date before their next gate and runs their seed-data and answer-key checks again. A merge conflict sends the feature a revise round. |
| FR-89 | After each merge or approved gate, the orchestrator pushes the wave branch and the feature branch. It can push only `sdd/*` branches: its credential and the remote's branch rules refuse the base and `main` (Q26: A). |
| FR-90 | Each feature's replanning (R-F-NNN) and the wave's replanning (R-W<n>) run and are decided by the orchestrator. R-W<n>'s proposal goes in the end pack. |
| FR-91 | When a stage asks something the inputs do not answer, the orchestrator takes the most restrictive option, records it as an `ASSUMPTION:`, and lists it in the end pack. It never invents. |
| FR-92 | Stops kept for a person (a secret found, conflicting sources, a change to security, data handling, residency or cost, a human-owned file changed, the same failure three times) hold only their feature. The feature goes to the end pack with its reason and next command; the rest of the wave goes on. Releasing a quarantine stays the owner's. |
| FR-93 | **End approval (owner's act 2 of 2 per wave; the wave's G5):** one pull request from the wave branch into the base, with an end pack. Feature by feature, it holds the gate packs and evidence, the "How to read this change" notes, every orchestrator decision with its rule, every assumption, the pictures beside their sample screens, the held features and R-W<n>'s proposal. `sdd-cloud wave land W<n> -m "…"`, in the owner's own terminal, merges and pushes. A rejection names features for a revise round, and the wave stays open. |
| FR-94 | The next wave starts from the base once the previous wave has landed (Q27: A). |
| FR-95 | Intake takes a `design/` subfolder: themes (tokens in JSON, YAML or CSS, or a style guide), mockups, sample screens (pictures, or HTML and CSS) and mocks, which cover both screen mockups and the mock data the screens call (Q22: C). |
| FR-96 | The intake drafts a design reference: the theme as tokens, each sample screen with an ID, and the screens each screen-building feature builds. Once the start approval covers it, it is the accepted design reference of constitution P21. |
| FR-97 | A screen-building feature's plan, implement and converge stages load its theme and sample screens. |
| FR-98 | Before a screen-building feature's pr gate, an independent review agent compares the pictures of the started system with its sample screens, per screen, size and theme. Each difference is fixed or recorded; a blocking one stops the pr approval (FR-87). This is a review, not a pixel comparison. |

## 6. Non-functional requirements

| ID | Area | Requirement |
|---|---|---|
| NFR-01 | Security | Never use `--dangerously-skip-permissions` or any bypass mode. Jobs run Claude Code with the repository's permission flags (`agent.env`) and hooks. |
| NFR-02 | Security | Each service account has only the permissions its job needs. Agent jobs cannot start or change jobs, and can read only their own credential secret. |
| NFR-03 | Security | No secret in the image, the repository, Terraform state, a log, a bundle or an event. Secret values are added only by the owner. |
| NFR-04 | Security | The state bucket is private, with uniform access and public access prevention. Versioning keeps overwritten and deleted objects for the retention period. |
| NFR-05 | Residency | Every resource and every stored byte is in an Australian region: the bucket, registry, jobs, secrets' replicas, event message storage, logs, the build and its staging files. The repository's residency check knows only Azure regions, so the module checks Google Cloud regions itself (Terraform validation and a test). |
| NFR-06 | Residency | Claude processes prompts through the Anthropic API, outside Australia, as today (owner decision Q5). |
| NFR-07 | Reliability | Every upload is checked by SHA-256. A run and a pull can each be repeated safely: the second attempt finds the first one's result and does not duplicate it. |
| NFR-08 | Reliability | A job that dies without a result is found by the dispatcher within one scheduler interval and reported. |
| NFR-09 | Observability | Every execution writes structured log lines with the feature, run ID, execution, attempt, stage and step. Logs are kept for a set retention period in an Australian log bucket. |
| NFR-10 | Cost | Light stages run on a small job size and heavy stages on a large one. Slot limits cap parallel spend. A budget alert ($25) is the owner's to set on the billing account, when the owner chooses (Q3); it reports spend and does not stop jobs. |
| NFR-11 | Governance | No change to a human-owned file. `tools/sdd.py` changes are limited to the adapter in `plan.md` section 9. Merges into the base stay local and need the human code-owner review (G5). |
| NFR-12 | Readability | Code follows `governance/standards/code-readability-standard.md`: plain Python, glossary names, comments that say why, one task per commit. |
| NFR-13 | Portability | The cloud-specific layer stays thin (FR-54), so an Azure adapter is a new file, not a rewrite. |
| NFR-14 | Fidelity | A stage in the cloud follows the same tests-to-run rules as on the laptop (`prompts/implement-guardrails.md`, WVR-E2E-01 while it is in force, Q7) and the same screen rule (constitution P21: pictures of the started system compared with the design reference; Q13). Each run records the browser and fonts it ran with (FR-57), because they differ from the laptop's (Q14). |
| NFR-15 | Operability | Every command prints what it did and the next command. Every refusal says why and how to fix it. |
| NFR-16 | Speed | A gate suite finishes in 25 minutes or less from its start (the owner's brief: a code gate in 20 to 25 minutes). DEC-SDDC-GATE-01 sets 8 shards at the heavy size (8 vCPU, 16 GiB) in `australia-southeast1`, estimated at USD 1.34 to 1.65 a suite, re-checked after the first five suites. |

## 7. Out of scope

- Wave replanning and wave entry checks in the cloud. **Changed by phase 6 (18 Dec 2026):** the
  constitution (`C-0`) and replanning (`R-*`) run in the cloud (FR-68, FR-69); they still merge
  into the base only at the owner's `land` (FR-74).
- Merging a feature into the base, pushing to GitHub, opening pull requests, releases (G7).
  **Changed by phase 7 (19 Dec 2026), once the owner's rule changes are in the base:** the
  orchestrator merges features into a wave branch, pushes `sdd/*` branches and opens the wave's
  pull request (FR-83, FR-89, FR-93). Merging into the base stays the owner's, at the wave's end
  approval; releases stay out of scope.
- Deploying or testing the product in Azure, any live connector, any client tenant.
- Building the Azure Container Apps adapter (only the interface is designed).
- Changing `tools/sdd.py` beyond the adapter, or any human-owned file (`AGENTS.md`, `CLAUDE.md`,
  `.claude/**`, `.github/**`, `governance/**` registers and decisions, `features.yml`, `prompts/**`).
- A web dashboard, and push notifications (Q6). The command line, used by the owner or by the
  coordinator agent in the Claude Code chat, is the interface.
- More than one human owner, or approvals from outside the laptop under the owner's identity.

## 8. Assumptions

- ASSUMPTION A1: The owner creates the Google Cloud project, links billing and holds the admin role.
- ASSUMPTION A2: The laptop has `gcloud`, `docker`, `terraform` and `uv`. **Observed** on 8 Dec
  2026: Google Cloud SDK 577.0.0, Docker 29.6.1, Terraform 1.14.5, uv 0.9.18.
- ASSUMPTION A3: Cloud Run gives each task the execution name and the attempt number in
  environment variables (`CLOUD_RUN_EXECUTION`, `CLOUD_RUN_TASK_ATTEMPT`). Not verified in this
  session; task T006 checks it.
- ASSUMPTION A4: Spec Kit's run state holds no absolute paths. **Observed** for one run
  (`F-023`, run `b9d9293e`: `state.json` and `inputs.json` contain none). Only
  `.sdd/state/F-NNN.json` holds one (`worktree`).
- ASSUMPTION A5: The tests do not depend on macOS. Source (brief): no pixel screenshot assertions
  in `tests/e2e`; certificates use `openssl`. **Observed:** the browser suite runs with one worker
  (`tests/e2e/playwright.config.ts`), so more CPUs do not make it faster. **Observed:** the same
  file picks the browser in `browserChannel()`: `SRIH_BROWSER_CHANNEL` if set, else installed Google
  Chrome on macOS, else Playwright's bundled browser. The laptop's runs use installed Chrome; the
  image's use Playwright's Chromium (R17; owner decision Q14).
- ASSUMPTION A6: The main checkout stays on the base branch, as `merge_branch` requires.
- ASSUMPTION A7: Only `F-*` feature runs go to the cloud in the first version.
- ASSUMPTION A8: One owner and one laptop. The lease protects against the laptop and the cloud
  writing at once, not against two laptops.

## 9. Owner decisions

The owner answered every open question on 8 December 2026. Q14 was added afterwards (R17) and
answered the same day. The questions as first asked, with
their reasoning, are in commit `ef560cb`. Decisions D1 to D14 of `plan.md` section 18, and the
platform choice that `AGENTS.md` requires a record for, are written as ADRs in [`adr/`](adr/README.md)
for the owner to sign before phase 1 (Q9).

| Q | Question | Owner's answer (8 Dec 2026) | Effect |
|---|---|---|---|
| Q1 | How work travels: bucket bundles or GitHub branches | **Git bundles and a state archive in a private bucket in Australia** | As written (FR-13 to FR-22); ADR-SDDC-01 |
| Q2 | Claude credential | **Subscription token** (`auth_mode = oauth_token`, from `claude setup-token`). **Changed by the owner on 8 Dec 2026** from the Anthropic API key: "I have anthropic Ultra subscription. How to use that for my API key usage?" Caveat given to the owner: the jobs share the subscription's usage limits with the owner's own Claude use, the laptop product build included. | FR-04, US-11; ADR-SDDC-08 |
| Q3 | Project, billing account and budget alert | **Given, and ready.** The project and billing are set up (owner, 8 Dec 2026: "project is ready"). The project ID and billing account stay in the owner's own variables file and billing settings, not in this repository. Budget alert: $25, set and timed by the owner on the billing account ("do not worry about budget yet, I will manage"); it is not a builder task and does not block T001. Nothing is spent before T020, the owner's first `terraform apply` | NFR-10; T014 keeps variables files out of git; T020 |
| Q4 | Does UST policy allow Google Cloud for build tooling and this repository's content? | **Yes.** The bucket will hold the baseline, which names the real client | Build may start once the ADRs are signed; ADR-SDDC-15 |
| Q5 | Where Claude processes prompts | **Anthropic API, outside Australia, as today** | SC-08, NFR-06; ADR-SDDC-15 |
| Q6 | Notifications | **None.** The owner follows progress in the Claude Code chat, where the coordinator agent uses `status` and `watch` | No notification channel, alert policy or Pub/Sub topic (FR-07, FR-39, FR-44); ADR-SDDC-09 |
| Q7 | Keep WVR-E2E-01 and DEC-TEST-LOAD-01 for cloud runs? | **Keep both** until three features have run in the cloud, then decide | NFR-14 unchanged; the owner decides again after T047 |
| Q8 | May the coordinator job approve delegated gates in the cloud? | **Yes**, within DLG-001. The owner extends DLG-001 to the end of 11 Dec 2026 (`governance/decisions/agent-delegation.yaml` is human-owned: the owner makes that edit) | Delegated mode is in scope (US-09.3, FR-50, T051, T052). It falls back to a draft whenever DLG-001 has expired or does not cover the feature or gate |
| Q9 | Decision record for new services and dependencies | **ADRs that the owner signs before phase 1** | [`adr/`](adr/README.md): ADR-SDDC-01 to 15 accepted on 8 Dec 2026 (text at `1715b684`); ADR-SDDC-16 (Q14) accepted the same day (text at `127d935d`) |
| Q10 | Who runs what | **As recommended:** the owner runs `terraform apply`, image builds and secret values; the coordinator agent may run `run`, `pull`, `status`, `logs`, `watch` and `decide` within FR-47 | As written |
| Q11 | Slots and sizes | **As proposed:** 3 slots in total, 2 heavy; heavy jobs 8 vCPU, 16 GiB and 24 hours; light jobs 2 vCPU, 4 GiB and 6 hours | plan sections 3 and 10.2 |
| Q12 | Nightly time | **01:00 Australia/Sydney** | plan section 3 |
| Q13 | May P21 screen pictures come from a cloud job (Linux)? | **Answered, 8 Dec 2026: yes, with a laptop check at each pr gate.** Owner: "can we accept cloud pictures and may be run an end test on laptop only to make sure all aligned?", then, asked when the laptop check runs, "At each pr gate (Recommended)". The evidence was the phase 1 comparison (T020 part B): the fonts differ in every picture and change line wrapping on 9 screens, and no difference only the browser explains. So `laptop_only` is empty and cloud jobs may run the owner screenshot scripts. Before the owner decides the pr gate of a feature that changes a screen, the same scripts run once on the laptop on the same commit, and the two sets are compared side by side with each difference listed (T071, T072). **Before that decision:** the owner named the design reference's theme version 3 (`design/design-system.md` version 3 on the base branch, applied by F-052) as what pictures are compared with. Version 3 still uses the system font stack and loads no font file, so the Linux font difference (R15) remains. Until the owner confirms cloud pictures, the default is: the owner screenshot scripts (`test:e2e:shots-*`) run on the laptop only (FR-58, R18); the image still carries Roboto as its default sans-serif; and the phase 1 probe runs one screenshot script in a job and compares it with the laptop's run, so the owner decides with evidence. The phase 2 feature then repeats the comparison on a real screen. **Changed by phase 7's plan, D27 (the owner's G3, 19 Dec 2026: "Approve the plan"):** when wave approvals are on (FR-84), no person acts at a feature's pr gate. The laptop check runs instead in `wave land`, for each screen-building feature of the wave, before anything reaches the base. With wave approvals off, it stays at each pr gate | FR-01, FR-58, NFR-14, FR-93; T004, T020, T036, T061, T062, T170 |
| Q14 | Which browser do the end-to-end tests use in a cloud job? | **Playwright's bundled Chromium**, pinned with Playwright 1.65.1 ("accept Chromium for the browser", relayed from the owner by the review session). The image installs no Google Chrome and the job does not set `SRIH_BROWSER_CHANNEL`. Every pack from a cloud run states `browser: Playwright Chromium` next to the tests it lists. Rejected: Google Chrome stable in the image, because it is not pinned, so runs would not be reproducible (FR-09) | FR-01, FR-57, NFR-14; plan D16, ADR-SDDC-16; T004, T009, T010, T020 |
| Q15 | Phase 6: how does the cloud get the base after a merge? | **Answered with the plan's G3, 18 Dec 2026 ("Approve the plan"): B,** `sdd-cloud land` on the laptop (plan D18). A, reading GitHub, would need an ADR, a G3 change request and a residency decision | FR-74 |
| Q16 | Phase 6: how is "no real data" in an intent file checked? | **Answered by the owner, 18 Dec 2026 ("Q16 - A"): A,** an attestation line in the intent file. The intake refuses a file without it (T124). | FR-66 |
| Q17 | Phase 6: synthetic identifiers that gitleaks' generic rule flags | **Answered by the owner, 18 Dec 2026 ("Q17: A"): A,** `.gitleaks.toml` lets `generic-api-key` pass a value that is exactly one UUID. Applied by the owner on the base, 18 Dec 2026 (`83a62d700cd`; T129). | FR-77 |
| Q18 | Phase 6: does DLG-001 name features one by one or by wave? | **Answered by the owner, 18 Dec 2026 ("Q18: B"): B,** by wave. A feature is also named when its wave is in DLG-001's new `waves_named`. None for this repository yet ("None yet"); an intake's DLG-001 draft names its new waves. Applied by the owner on the base, 18 Dec 2026 (`b609f236f41`; T135). | FR-71, FR-76 |
| Q19 | Phase 6: how long does a usage-limit retry wait? | **Answered by the owner, 18 Dec 2026 ("Q19: B"): B,** the reset time the CLI reports. ASSUMPTION: when the CLI reports none, the run is not queued again and waits for a person. | FR-73 |
| Q20 | Phase 6: the driver changes the plan needs (`tools/sdd.py` is protected) | **DR1 answered by the owner, 18 Dec 2026 ("DR1 -OK").** Any other driver change still needs its own OK. | FR-68, FR-69 |
| Q21 | Phase 6: a cost cap beyond `max_running` | **Answered by the owner, 18 Dec 2026 ("Q21: no cap"):** no cap; `max_running` is the only limit. | FR-71 |
| Q22 | Phase 7: what are "mocks"? | **Answered by the owner, 19 Dec 2026 ("Approve with proposals"): C,** both screen mockups and the mock data or mock services the screens call. | FR-95 |
| Q23 | Phase 7: older Office formats (`.doc`, `.xls`, `.ppt`) | **Answered by the owner, 19 Dec 2026 ("Approve with proposals"): B,** refused with "save as `.docx`, `.xlsx` or `.pptx`". Converting them would need LibreOffice. | FR-79 |
| Q24 | Phase 7: size limits | **Answered by the owner, 19 Dec 2026 ("Approve with proposals"):** 25 MB a file and 200 MB an intake, checked at G3 against the bucket upload and the intake run's reading. | FR-81 |
| Q25 | Phase 7: the first wave's approvals | **Answered by the owner, 19 Dec 2026 ("Approve with proposals"): A,** one approval covers G0, the constitution and W1. | FR-86 |
| Q26 | Phase 7: interim pushes | **Answered by the owner, 19 Dec 2026 ("Approve with proposals"): A,** the cloud pushes `sdd/*` branches with its own credential, and the remote's branch rules refuse the base and `main`. This needs a new secret, an ADR and the branch rules. | FR-89 |
| Q27 | Phase 7: when the next wave starts | **Answered by the owner, 19 Dec 2026 ("Approve with proposals"): A,** only after the previous wave has landed. | FR-94 |
| Q29 | The Cloud Run CPU quota (T080) | **Answered by the owner, 22 Dec 2026 ("for step #5 part 1 - I could not update quota to 296 (current value is 200). update the setup to change max vCPU to 200"):** the quota in `australia-southeast1` stays 200 vCPU. `vcpu: {max: 200}` in `sdd-cloud.yaml` bounds every start: the dispatcher and the laptop start a stage, a coordinator job or a gate suite only if the vCPU in use plus what it needs stays within 200, keeping 9 free for a nightly run and the dispatcher; the rest waits in the queue. The slots (Q11) and the 8 shards (DEC-SDDC-GATE-01) are unchanged; `train.max_cars` drops from 3 to 2. | FR-36, FR-59, FR-63 |
| Q28 | Phase 7: phase 6's real run (T134) | **Answered by the owner, 19 Dec 2026 ("Approve with proposals"): B,** folded into phase 7's acceptance run (SC-15). | SC-15 |

## 10. Findings that refine the agreed design

These came from reading the code. Each is reflected in the requirements above.

| # | Finding | Effect on the design |
|---|---|---|
| R1 | The builder never commits (`prompts/implement-guardrails.md`: "Do not commit"); the workflow commits only at `finish`. Several files the driver needs are git-ignored (`.gitignore`: `.specify/feature.json`, `.specify/workflows/runs/`, `.sdd-verify/`). A branch bundle alone would lose a stage's work. | The job ends with a `wip` commit, as `snapshot-all.sh` does today, and the ignored files travel in the state archive (FR-14, FR-16, FR-18). |
| R2 | If the job released the lease when it ended, a local commit between the job's end and the pull would fork the branch. | Ownership stays with the cloud until `pull`; only the capacity slot is freed at the end (FR-24). |
| R3 | Cloud Run execution overrides cover arguments, environment variables, task count and timeout, not CPU or memory (Source: Cloud Run "Execute jobs" page). Spec, plan and tasks stages mostly wait on the model. | Two step jobs, heavy and light, from one image (FR-07, NFR-10). |
| R4 | Copies of the driver, workflows and prompts baked into the image would drift from the branch being built. | The job uses the restored commit's copies; the image keeps one pinned copy for its self-test (FR-02). |
| R5 | WVR-E2E-01 and DEC-TEST-LOAD-01 end when builds move to machines that run one feature's suites each. | Owner decision Q7. |
| R6 | `sdd advance` calls `reconcile()`, which closes constitution and replanning runs by merging them into the base; `sdd start` runs wave entry checks. | A driver adapter switch turns both off inside the job (FR-28; plan section 9). |
| R7 | `sdd start` checks the constitution, wave and dependency state of other features. | Read-only copies of those state files go to the job and never come back (FR-16). |
| R8 | Some Google Cloud defaults store data outside Australia unless set: Cloud Logging's default bucket location, and Cloud Build's default source-staging and log buckets. `check_residency.py` knows only Azure region names. | Terraform sets every location explicitly, and the module has its own region check (NFR-05). Exact defaults to be confirmed in phase 1 (T008). |
| R9 | Any process in a job, the agent included, can read the job's credential from its environment and get the service account's token from the metadata server. | Least privilege (NFR-02), redaction and a secret scan before upload (FR-34), and an optional egress allow list (plan section 7). |
| R10 | DLG-001 expires on 9 Dec 2026 (the owner is extending it to 11 Dec) and names fixed features. | The owner allowed cloud approvals (Q8). Delegated mode checks DLG-001 at every decision and writes a draft when it has expired or does not cover the case (FR-50). |
| R11 | Usage limits have already stopped builds (`resume-1601.sh`). Cloud Run's retry would hit the same limit. | A `usage-limit` result, no automatic retry (FR-29, FR-30). |
| R12 | In this governed repository, an approval needs the owner's GitHub login and full name (`sdd_governed.approver`), which only the laptop has. | Owner decisions are made locally (FR-46); the cloud uses only the `claude-coordinator` identity, and only if Q8 allows it. |
| R13 | When Spec Kit's process is killed mid-step, its run state may stay `running`. Whether `specify workflow resume` accepts that state was not checked. | Retry starts from the stage's inputs; resuming from a progress checkpoint waits for a test (T040). |
| R14 | The first draft's worktree sat under `.claude/worktrees/`, and the repository's path guard measures paths from the session's project folder, so it treated every file there as human-owned `.claude/**`. The documents could not be written on that branch. | **Resolved 8 Dec 2026.** The module is built in a worktree beside the main checkout (`../srih-sdd-cloud`, branch `chore/sdd-cloud`), where the guard measures paths from that folder. Every build session for this module uses that folder or one like it (plan section 17, risk K1). |
| R15 | Constitution 1.5.0 adds P21 (after draft 1): a screen counts as built only when pictures of the started system, at the plan's viewports, themes and states, were compared with the design reference. In a cloud job those pictures come from Linux Chromium, whose fonts differ from the Mac's. **Observed:** F-051 keeps its pictures under `specs/<feature>/evidence/`, which is tracked, so they travel in the `wip` commit. | The image carries the fonts (FR-01), the fidelity rule covers P21 (NFR-14), and the owner decides whether cloud pictures count (Q13). `snapshot_exclude` must never list the evidence folder. |
| R16 | Dependencies stay with the driver: `features.yml` holds `depends_on`, waves and foundation features, and `unmet_before_start` (`tools/sdd.py`) keeps a feature `blocked` until its dependencies are closed, that is merged into the base. Jobs never merge (FR-28), so a dependent feature becomes `ready` only after a local merge, and nothing then queues it: a merge at night leaves it idle. | `sdd-cloud run --ready` (FR-56, US-04.3), run by the coordinator after each local merge. The dispatcher stays unaware of dependencies (ADR-SDDC-04 unchanged). Plan risk K16. |
| R17 | `browserChannel()` in `tests/e2e/playwright.config.ts` uses `SRIH_BROWSER_CHANNEL`, else installed Google Chrome on macOS, else Playwright's bundled browser. On the laptop the tests run in installed Chrome; in the Linux image they run in Playwright's Chromium. The performance test configurations (`tests/performance/playwright.*.config.ts`) use the same fallback. **Observed:** the driver writes the review pack once, at the gate (`tools/sdd.py` `build_pack`), so a line it adds there stays with the pack. | Owner decision Q14: Playwright's Chromium (ADR-SDDC-16). Every pack from a cloud run states the browser (FR-57, adapter A6); the phase 1 probe records which browser actually ran (T020). |
| R18 | `package.json` has owner screenshot scripts (`test:e2e:shots-before`, `-after`, `-patterns`, `-families` and `-families-after` at `7203d19`; `-timeline` too on the base branch tip). They make screens for the owner, who judges what is visible against theme version 3. Linux fonts and anti-aliasing differ from macOS (Inferred, not tested). | Laptop only until the phase 1 comparison (FR-58, Q13, T020). Since 8 Dec 2026 cloud jobs may run them, with a laptop check at each pr gate (Q13). The comparison found the font difference to be real (T020 part B). |

## Sources used

Repository files, read at commit `16097cf` for draft 1 and re-checked at `7203d19` (this branch's
base) for draft 1.1. Every hash below is unchanged at `7203d19` except `DECISIONS.md`, which gained
DEC-F016-CR10 (Ask's source limit raised to 167, with conditions). That decision is about the
product's Ask feature and changes nothing in this module (Inferred). The constitution and the
design reference were added for P21.

| Path | Version | SHA-256 (first 12) |
|---|---|---|
| `AGENTS.md` | 16097cf | 3d9095501b41 |
| `tools/sdd.py` | 16097cf | 37d439f3c9ca |
| `tools/agent_stage.py` | 16097cf | 2f811316e5d4 |
| `tools/sdd_governed.py` | 16097cf | ab4b5d45fed8 |
| `workflows/sdd-feature-governed.yml` | 16097cf | de0779470bf1 |
| `workflows/sdd-revise.yml` | 16097cf | 5e8a4a0ca701 |
| `prompts/implement-guardrails.md` | 16097cf | bc27da9e9852 |
| `prompts/independent-review.md` | 16097cf | d22720e3d26d |
| `.claude/settings.json` | 16097cf | c431d4082479 |
| `.claude/hooks/guard_bash.py` | 16097cf | b7a2a4e603c0 |
| `.claude/hooks/guard_content.py` | 16097cf | bd84078372f9 |
| `.claude/hooks/protect_paths.py` | 16097cf | 31f8ddacd91f |
| `.claude/hooks/protected_paths.py` | 16097cf | f20ad0eac54c |
| `governance/decisions/WVR-E2E-01-full-test-runs.md` | 16097cf | 6a84320bc91a |
| `governance/decisions/DECISIONS.md` (DEC-TEST-LOAD-01, DEC-F016-CR10) | 7203d19 | 030d0d44b622 |
| `.specify/memory/constitution.md` (P21) | 1.5.0, 7203d19 | 78ee5719561f |
| `design/design-system.md` (interface font stack) | version 2, 7203d19 | 36081df7bf72 |
| `design/design-system.md` (theme version 3, Q13) | version 3, `chore/sdd-factory-setup` at 0f299759 | 55dee2c4789c |
| `governance/decisions/agent-delegation.yaml` (DLG-001) | 16097cf | 052be2fbc829 |
| `governance/scripts/check_residency.py` | 16097cf | fa376728b677 |
| `agent.env` | 16097cf | 985708bf98d9 |
| `features.yml` (defaults block) | 16097cf | 11669a7267aa |
| `.gitignore` | 16097cf | 6970837ae98a |
| `tests/e2e/playwright.config.ts` (`browserChannel()`, R17) | 16097cf | 64004bce9349 |
| `package.json` (screenshot scripts, R18) | 7203d19; `test:e2e:shots-timeline` read at `chore/sdd-factory-setup` 0f299759 | f004294ac10b |
| `tools/sdd.py` `unmet_before_start` (R16) | 7203d19 | 37d439f3c9ca |

Read only, outside this branch (coordinator runtime state, not changed): `.sdd/state/F-023.json`
keys, the `.specify/workflows/runs/b9d9293e/` file list of F-023, and
`.sdd/coordinator/resume-1601.sh`.

Web pages read on 8 Dec 2026 (no page showed a last-updated date except where noted):

| Fact used | Page |
|---|---|
| Task timeout: default 10 minutes, up to 168 hours; applies to each attempt | https://docs.cloud.google.com/run/docs/configuring/task-timeout |
| Up to 8 vCPU (1, 2, 4, 6, 8) and 32 GiB per task; 8 vCPU needs 4 to 32 GiB | https://docs.cloud.google.com/run/docs/configuring/jobs/cpu , https://docs.cloud.google.com/run/docs/configuring/jobs/memory-limits |
| Retries per task 0 to 10, default 3 | https://docs.cloud.google.com/run/docs/configuring/max-retries |
| Per-execution overrides: arguments, environment variables, task count, task timeout | https://docs.cloud.google.com/run/docs/execute/jobs |
| The container file system is in memory | https://docs.cloud.google.com/run/docs/container-contract |
| `australia-southeast1` supports Cloud Run (Tier 2 pricing) | https://docs.cloud.google.com/run/docs/locations |
| Cloud Scheduler starts a job through the Cloud Run Admin API `:run` endpoint | https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule |
| 1,000 running executions per project and region; 100 instances | https://docs.cloud.google.com/run/quotas |
| `ANTHROPIC_API_KEY` is used in `-p` mode when present; `claude setup-token` makes a one-year token for CI and scripts (`CLAUDE_CODE_OAUTH_TOKEN`) | https://code.claude.com/docs/en/authentication.md , https://code.claude.com/docs/en/env-vars.md |
| Headless runs use the project's `.claude/settings.json` hooks; `--permission-mode acceptEdits` | https://code.claude.com/docs/en/headless |
| Claude Code on Vertex AI settings (`CLAUDE_CODE_USE_VERTEX`, `CLOUD_ML_REGION`, `ANTHROPIC_VERTEX_PROJECT_ID`) | https://code.claude.com/docs/en/google-vertex-ai |
| Partner-model endpoints include `australia-southeast1`; endpoints do not guarantee data residency (page dated 7 Dec 2026; region list read from a summary, to be re-checked) | https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/locations |

Not verified: a separate GA limit for task timeouts; CPU, memory or retry overrides per execution;
the job environment variable names (A3); per-model Claude availability in Sydney.
