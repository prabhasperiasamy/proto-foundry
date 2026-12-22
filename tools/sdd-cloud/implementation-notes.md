# sdd-cloud implementation notes

Anything the builder needs to record that is not a ticked box in `docs/tasks.md` goes here
(tasks.md, "Rules for every task"). Newest phase first.

## Phase 5: portability, hardening and part E (11 Dec 2026)

The owner's go-ahead on 11 Dec 2026, after T105, covered part E, T053, T054, T055 and T056. T057 (the runbook) and T058 (the owner's final checks) are still open.

### T102 to T105: fixes after the base's driver changed (11 Dec 2026)

- **Why:** bringing `chore/sdd-cloud` up to the base (`003dc1b424`) left 9 failures. They came from the owner's PR80, DLG-001 and seed-record patches.
- **The fixes:**
  - T102: PR80's 12 stages are heavy.
  - T103: DLG-001 is read where the driver reads it, and the tests commit it.
  - T104: the proposal tests check the base's real files.
  - T105: the gitleaks test's random keys no longer contain a word that gitleaks skips.
- **Where the detail is:** each commit message.
- **Image:** none of the four needs a rebuild. T103 changes `delegated.py`, but in the cloud the run's clone has no uncommitted DLG-001, so its behaviour there is the same.

### T106: part E, the slow-test report

- `docs/phase5-slow-tests.md` is proposals only. No test file changed, because the files belong to features.
- The numbers are from the per-file Vitest reports of the F-040 and F-020 gate suites. I made read-only copies of the coordinator's report folders under `.sdd/coordinator/gate-suite/`.
- F-037's suite had no per-file reports, so it is not counted.
- Which proposals to take, and through which feature, is a person's call. P1 spans 14 features' offline tests and `vitest.config.ts`.

### T053: what the sample repository showed

- **No code change was needed.** The round trip took every repository value from the sample's own `sdd-cloud.yaml` and passed at its first run.
- **Proof the test can fail:** two deliberate breaks, each undone straight after:
  - the job ignoring the repository's driver: 1 failed;
  - `run` ignoring the manifest setting: 2 failed.
- **One test held a repository value:** `test_stage_classes.py` read the driver at `tools/sdd.py`. It now reads `CONFIG.driver`.
- **Fixed values, not settings:**
  - Stop notes stay at `governance/stops/`, because the driver reads that folder itself (`cmd_expect`).
  - **Known limit, closed on 16 Dec 2026:** `delegated.py` kept its own copies of the approvals folder and the constitution draft path, which `sdd_governed.py` also defines (`APPROVALS`, `DRAFT`). It now reads them from the driver; see T107 below.

### T054: what is not yet known about Azure

- `docs/azure-adapter.md` marks these **Unverified**:
  - the upper limit of `replicaTimeout`, against 24 h heavy stages;
  - whether 8 vCPU and 16 GiB fit a consumption-plan replica;
  - Container Apps in Australia Southeast;
  - Claude through Azure in an Australian region.
- **Gaps an Azure build must design for:**
  - no documented replica index or attempt number;
  - a start template that replaces the job's whole template;
  - `config.py`'s `australia-` region rule, which is Google's naming.

### T055: the build trigger

- **Off by default.** `sdd-cloud image build` stays the way the owner builds.
- **Only a pushed tag starts a build**, never a pushed branch, so a person decides when to build.
- **The build only pushes an image.** The jobs run what `image_digest` says until the owner changes it and applies, so a build can never change a running setup by itself.
- **Not in the Terraform:** the GitHub connection. Cloud Build's 2nd-gen connection needs the GitHub app installed and a token. The owner sets that up in the console, where the token stays in Google's hands.

### T056: the egress allow list

- **Off by default.** While on, it costs money: Cloud NAT, a private DNS zone, and a Cloud NGFW Standard rule billed per GiB it evaluates. `network.tf` says so; no price is written anywhere, so check the current pricing pages first.
- **Residual risk (Inferred):** the allow list narrows where a leaked credential can go, but does not close it. The npm registry accepts uploads, and the Anthropic API accepts any account's key. It stops a token being sent to any other site.
- **Watch the first run:**
  - Cloud NGFW resolves each named host itself. Google's FQDN documentation warns that a host reached through a CNAME needs every alias named.
  - If a run fails to reach a host, its log names the host. Add it to `egress_allowed_domains` and apply.
  - Claude Code runs with `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, so it should need only `api.anthropic.com` (Inferred, not yet seen in a run).
- **Google APIs** go to the `private.googleapis.com` addresses through a private DNS zone. So the dispatcher's Cloud Run calls, the bucket, and Vertex AI in vertex mode keep working. The secret, the image pull and the logs are the platform's own, outside the job's network.

### T057: the runbook (16 Dec 2026)

- `docs/runbook.md` now has eight procedures: set up; add or rotate the credential's value; build and deploy the image; break a lease; recover a failed run; restore an object from an earlier version; tear down; and the earlier credential mode switch.
- Every command was checked against the code it drives:
  - the CLI's subcommands and refusals (`cli.py`, `lease_commands.py`);
  - the next commands `status` and `watch` print (`monitoring.py`);
  - the bucket's layout and lifecycle (`layout.py`, `terraform/storage.tf`);
  - the Dockerfile's `COPY` lines, and the jobs' secret version (`latest`).
- **Corrected while checking:** an outcome does not record the image digest, so the image check reads the job with `gcloud run jobs describe` instead.
- **One Terraform change:** `protect_jobs` (default true) now holds the six jobs' deletion protection, which was written as `true` five times. Tearing down then takes one setting, not five hand edits.
  - Tests first: two runs in `tests/phase5.tftest.hcl`. The new one failed, then passed.
  - With the default, nothing changes: every earlier test that asserts protection still passes.
- **A real secret in quarantine:** the runbook says to delete `quarantine/<run ID>/` with every version. Breaking the lease alone would leave the secret in the bucket for `run_retention_days` plus `noncurrent_days`.
- **T057 stays unticked.** Its check is the owner following the runbook once on the probe clone.
- **Found while testing (Observed, 16 Dec 2026):** `terraform test` in this worktree's Terraform folder stopped. The provider cached in its working folder "does not match any" checksum in `.terraform.lock.hcl`, and the lock file has not changed since 11 Dec. I did not read or change that folder: it may hold the owner's backend settings. The tests ran instead in a scratch copy of the `.tf` files and tests, with its own provider.
  - **Owner:** before the next `terraform plan` from that folder, run `terraform init` there. It reinstalls the provider from the lock file and keeps the saved backend.

### T107: delegated mode reads the driver's paths (16 Dec 2026; follows T053)

- **What changed:** before approving a gate in the cloud, `gate_refusal` in `sdd_cloud/delegated.py` checks two paths:
  - the approval records folder, which is not a human-owned change because the driver writes it;
  - the constitution draft, which the cloud never approves.
  It now takes both from the driver's `sdd_governed.py` (`APPROVALS`, `DRAFT`), loaded as T103 loads it for DLG-001. Before, it kept its own copies.
- **The same values for this repository:** the driver defines `governance/approvals` and `governance/packs/constitution/constitution.draft.md`, as the copies did, so nothing changes here.
  - Both values have been in the driver since 30 Nov 2026, so every driver a run can check out has them.
- **One detail:** the driver names the folder without a closing slash. `gate_refusal` adds one, so a folder such as `governance/approvals-archive/` does not count as approval records.
- **Tests first:** three new tests in `tests/test_delegated.py` use a driver with other values (`records/gates`, `records/constitution.draft.md`), plus the folder-name case. The eight earlier `gate_refusal` tests now pass this repository's driver. All failed before the change, with the old signature.
- **The wiring is tested:** a deliberate break (loading a driver that does not exist) failed the end-to-end approval test. It was undone straight after.
- **Image:** `delegated.py` is copied into the image, so the coordinator job uses this from the next image build. Until then the old copies apply, with the same values.

### T108: the fake bucket and the 600 s upload (18 Dec 2026)

- **Found by:** the owner's T019 run. The real-bucket tests all passed, and one fake-bucket test failed.
- **Cause:** commit `5743f84540` (15 Dec, on the base) passes `timeout=600` to `upload_from_filename`. The fake bucket in `tests/fake_gcs.py` did not take a timeout. So the full suite on the base has had this one failure since it reached `chore/sdd-cloud` on 17 Dec.
  - My status of 16 Dec said the merged suite would pass (Inferred), because only `gcp.py` had changed. That missed that `gcp.py` itself is under test.
- **Fix:** the fake takes `timeout`, as the real library does, and records it. A new test checks that `put_file` asks for 600 s, so the setting is not lost by accident.
- **T019 closed:** the owner's run passed all 9 real-bucket tests (`phase1-evidence.md`, part D).

### T109: the DLG-001 proposal test after the record moved on (18 Dec 2026)

- **Found by:** the full suite after T108: 1 failed, 650 passed.
- **Cause:** the test asked whether the proposal patch applies, or applies in reverse. The owner applied it on 10 Dec 2026 (`9b0cd8284c`), then extended DLG-001's expiry to 31 Dec on 16 Dec (`c5f5634533`), which changed a line in the patch's context. So the patch matches neither way, though its content is in the record. T104 fixed the same fault in two other proposal tests on 11 Dec; this one still passed then, because the record had not yet changed.
- **Fix:** the test first asks whether the record has the two fields the patch adds (`cloud_job_approvals`, `sdd_cloud`), as T104's tests do. The `records` fixture already reads the real record when the patch does not apply, so the other two tests check the real wording.

### Owner steps for phase 5 (none is needed to keep running as today)

To merge this work into the base (from the main checkout):

1. `git -C /Users/karansai/code/stakeholder-management-rih merge --no-edit chore/sdd-cloud`
2. `git -C /Users/karansai/code/stakeholder-management-rih push origin chore/sdd-factory-setup`

No image rebuild and no apply is needed. T055 and T056 are off by default, and with both off they add nothing: the Terraform tests show no new resource and no change to the jobs (Inferred for a real `terraform plan`, which I cannot run).

To turn on the build trigger (T055), only if wanted:

1. In the Google Cloud console, Cloud Build, Repositories (2nd gen): connect the GitHub repository in `australia-southeast1`.
2. In `owner.tfvars`, set `enable_build_trigger = true` and `build_trigger_repository` to that repository's name, `projects/<project>/locations/australia-southeast1/connections/<connection>/repositories/<repository>`.
3. Run `terraform plan`, read it, then `terraform apply`.
4. Push a tag such as `sdd-cloud-image-20261212`. When the build ends, put its digest in `image_digest` and apply.

To undo it: set `enable_build_trigger` back to false and apply. That removes the trigger and the builder identity.

To turn on the egress allow list (T056), only if wanted:

1. Check the current prices of Cloud NAT, Cloud DNS private zones and Cloud NGFW Standard.
2. In `owner.tfvars`, set `enable_egress_allow_list = true`.
3. Run `terraform plan`, read it, then `terraform apply`.
4. Run one light stage and one gate suite, and check that both finish.

To undo it: set `enable_egress_allow_list` back to false and apply. The jobs go back to Cloud Run's own egress, and the network is removed.

## Phase 4: coordination (started 10 Dec 2026)

- **The owner's words** (in the sdd-cloud session, 10 Dec): "ok start phase 4".
- **What is built:** T048 and T049, the coordinator in draft mode; then T051 and T052, delegated
  mode (see below).
- **T050 is a STOP for the owner:** the owner reviews real drafts before delegated mode is turned
  on. On 10 Dec the owner chose to have it built first and deployed only after that verdict.
- **Phase 3's T047 (the overnight run) had not run yet.** Phase 4 is built and tested in
  simulation only.

### Build rounds: a proposal for the human-owned workflow (10 Dec)

- **Asked by** the coordinator, with the owner's approval in chat on 10 Dec ("yes, ask sdd-cloud
  session to draft the workflow change"). Draft only: the workflows and `tools/sdd.py` are
  human-owned.
- **What is on this branch:**
  - the patch and its notes: `docs/proposals/build-rounds.patch` and `build-rounds.md`;
  - the simulation tests: `tests/test_build_rounds.py` and `tests/fixtures/stand-in-agent.py`;
  - one sdd-cloud fix: in `sdd_cloud/actions.py`, a step that fails in a loop's second or later
    round, named `<loop>:<step>:<round>` by the engine, retries the loop.
- **Why the fix matters now:** before it, `sdd-cloud run` refused such a step as unclassified.
  That already applied to `sdd-feature.yml`'s `build` loop. For every step name the live workflows
  report today the result is unchanged, because none has a colon.
- **Applied by the owner** on 10 Dec as base commit `3722cad55`. Its four files match the patched
  copies exactly (Observed). Features started from then on get the build rounds. Runs already
  under way keep their saved workflow. The next revise run uses the new `sdd-revise.yml`.
- **Not done:** raising the agent's 10-minute background limit (a note only, section 8 of
  `build-rounds.md`).

### T051, T052: delegated mode

- **The owner's words** (10 Dec), answering "Build T051 and T052 now, and deploy them only after
  your T050 verdict?": "Yes, build now".
- **The image is the switch.** `sdd-cloud.yaml` on the base branch already says
  `coordination: {mode: delegated}` (spec Q8). The job reads it from each run's base commit. So the
  next image the owner builds turns delegated mode on for every gate drafted after it.
  - Until the T050 verdict, the owner does not run `prepare`.
  - If an image is needed sooner for another fix: first commit `mode: draft` on the base branch.
    Runs already queued keep the base commit they were sent with.
- **Where it runs:** in the `sdd-coordinate` job, right after the draft, in the same rebuilt gate
  (`sdd_cloud/delegated.py`, called from `job/entrypoint.py`).
  - T052 names `sdd_cloud/dispatch.py` too. It needed no change: the job adds an ordinary queue
    entry, and the dispatcher starts it like any other.
  - No new job and no Terraform change: the job's account (`sdd-agent`) already uses objects in
    the whole bucket.
  - Claude Code still has only Read, Grep and Glob. Python decides from the draft's decision line
    and the checks below; the model writes nothing.
- **The checks, in order.** Any failure leaves the draft for the owner, with a
  `delegation-refused` event that says why.
  1. The owner has not put the feature on hold.
  2. DLG-001 names `claude-coordinator` and the feature, and has not expired. This reuses
     `agent_context.delegation_refusal`, the rule `decide` applies in an agent session, which uses
     the driver's own `sdd_governed.delegated_agent`.
  3. The draft says `approve`. The cloud never rejects: a reject draft waits for a person.
  4. The gate is spec, plan, tasks or convergence. PROPOSAL: never constitution (DLG-001 does
     not delegate amendments), never pr (the laptop's pictures check comes first, NFR-14, and G5
     is a person's code review), never replan (it does not run in the cloud).
  5. The driver's own heading at the end of the review pack is `## Blocking checks: none`. The
     driver adds the independent review's blocking findings, or a missing review, to that list, so
     this is DLG-001's "approve only with 0 blocking findings". Only the last such heading counts,
     because the pack quotes up to 80 lines of the review.
  6. The feature branch, since it left the base branch, changes no human-owned file and amends no
     constitution.
     - The list is the repository's own `.claude/hooks/protected_paths.py`, from the base commit.
     - The driver's approval records under `governance/approvals/` are excepted.
     - `governance/packs/constitution/constitution.draft.md` counts as an amendment, although packs
       are otherwise writable.
- **Dates:** the job sets its time zone to Australia/Sydney before checking, so DLG-001's
  `expires` is read by the owner's calendar, not UTC. PROPOSAL: a constant, not a setting.
- **The approval** is the driver's own: `sdd approve F-NNN <gate> --by claude-coordinator --name
  <DLG-001's delegate_name>`. The driver refuses again if a check it runs itself fails (blocking
  checks, a governed record it cannot write); that refusal also leaves the draft.
- **The next stage.** `run`'s input upload is now `cli.upload_run_inputs`, shared with the job.
  - The job commits the approval records with the run's own git identity, then uploads the next
    run's inputs.
  - The lease moves `held` to `queued` on the new run. `lease.py` already allowed that move, for
    phase 4b. The lease records `started_by: claude-coordinator` and `previous_run`.
  - The job then adds a queue entry.
  - The lease is read before the upload and moved by generation, so a `pull` or `lease break` in
    the meantime wins, and nothing is approved.
- **The log.**
  - Each approval writes `features/F-NNN/decisions/<run>-<gate>.md`, in the form of
    `.sdd/coordinator/overnight-decisions.md`, and `<run>-<gate>.audit.jsonl` with the driver's
    audit events, redacted. It also publishes a `delegated-approval` event.
  - `pull` adds each entry to `overnight-decisions.md` once (its first line names the object) and
    writes the audit events to `.sdd/audit.d/coordinator-<run>-<gate>.audit.jsonl`.
  - `watch` shows "<gate> approved by claude-coordinator; run R (stage) queued".
- **A retry decides nothing.** Cloud Run's one retry finds the draft and stops, so the owner
  decides.
- **Known gaps:**
  - A crash between moving the lease and writing the log leaves an approval with no log entry.
    The lease (`started_by`, `previous_run`) and the approval file in the next run's state still
    show it.
  - The `draft` event's line in `watch` gives the `decide` command a moment before the job
    decides. The next event says what happened.
- **Not run by the builder:** a real gate, Claude Code itself, the real bucket, the image build.

### T048, T049: the coordinator in draft mode

- **Which features get drafts (FR-49, FR-53):** those the delegation record names. That is
  `features_named` in the file that `coordination.features_from` in `sdd-cloud.yaml` points to
  (DLG-001).
  - `mode: off`, or no `features_from`, means none.
  - `run` writes the list into `settings/dispatch.json` (`coordinate`), because the dispatch job
    has no checkout to read it from.
- **When a draft is queued:** the plan says "for each new gate event". The dispatcher instead
  looks for a gate still waiting in the cloud: a `held` lease whose result is `awaiting`. That is
  what a gate event leaves, and reading it from the lease has two advantages:
  - it needs no record of which events were already seen;
  - after the first apply, it does not draft every gate of the last 30 days that the events
    still hold.
  - A request marker, `features/F-NNN/drafts/<run-id>-<gate>.requested.json`, is created once,
    so each gate is drafted once.
  - A gate the owner pulls before a draft starts gets none: its queue entry is removed.
- **Slots:** a draft needs a total slot, not a heavy one (PROPOSAL). Until the owner applies
  phase 4 there is no `sdd-coordinate` to list. The dispatcher then queues no draft, says so in
  its report, and starts step runs as before.
- **The job** rebuilds the gate as `pull` would leave it on the laptop:
  - the base branch from the run's input bundle;
  - the feature branch from the attempt's bundle, with the feature's worktree on it;
  - the driver state from the attempt's archive, including the gate's review pack
    (`.sdd/review/F-NNN/<gate>.md`, which holds the start of the independent review and the
    blocking checks).
- **How Claude Code is run:** `claude -p <prompt> --tools Read,Grep,Glob --strict-mcp-config
  --max-turns 40` (40 is a PROPOSAL).
  - No Bash, Edit or Write tool exists in the session, and no MCP server's tools.
  - So the repository's own permission rules cannot widen anything. The job skips the
    repository settings check the step job makes (T067).
  - Observed: Claude Code 2.1.334 on this laptop, the version the image pins, lists `--tools`
    and `--strict-mcp-config` in `claude --help`.
  - Not run against the real Claude Code here; T050's drafts are the first real run.
- **"Read-only" (T048):**
  - Claude Code has only read tools.
  - Nothing the job rebuilt is uploaded; only the draft and one `draft` event are written.
  - The lease and every other object stay as they were, which a test checks object by object.
  - The files are not made read-only on disk: whether Claude Code writes in its folder in print
    mode is unchecked, and the tools already prevent it.
- **The draft:**
  - The job's header says "Draft only: nothing was approved or rejected", followed by the answer
    from its `decision:` line on.
  - An answer with no decision line, or a failed Claude Code (a usage limit, say), becomes
    `decision: owner` with the answer's last 20 lines.
  - The credential's value is removed from the draft.
  - A second attempt keeps the first draft.
- **What the owner sees (FR-50):**
  - `status` puts the exact command on the gate's row, with `draft: <key>` in its note:
    - approve: `sdd-cloud decide F-NNN approve <gate>`;
    - reject: `sdd-cloud decide F-NNN reject <gate> -m "$(sdd-cloud draft F-NNN <gate> --feedback)"`;
    - owner: read it with `sdd-cloud draft F-NNN <gate>`, then decide.
  - `watch` prints the same for each `draft` event.
  - `sdd-cloud draft F-NNN <gate> [--feedback]` prints the newest draft, or only its feedback.
- **Not built:**
  - `status`'s slot line still counts only the step jobs' executions. The dispatcher counts the
    coordinator's too.
  - `sdd-cloud.yaml` says `mode: delegated`, but until T052 every mode except `off` drafts only.
- **The image** now copies `tools/sdd-cloud/prompts/` to `/opt/sdd-cloud/prompts`, beside
  `sdd_cloud/`, where `coordinate.PROMPT` looks.
- **The first phase 4 image build failed** (the owner's `prepare`, 10 Dec 12:25, build
  `3fcf9400`).
  - `Dockerfile.dockerignore` sends nothing unless a `!` line lists it, and it did not list
    `tools/sdd-cloud/prompts`. So the new `COPY` had nothing to copy.
  - Inferred from the files: the build log was not read here.
  - The T049 test had checked the `COPY` line but not the ignore file.
  - Now `test_image_build.py` checks that every path a `COPY` names is sent, and the ignore file
    lists the folder.
  - The same `!` lines tell `image build` which files must be committed, so the prompt is
    covered by that check too.
- **Terraform:**
  - `jobs.tf` gains `sdd-coordinate`: the light size, `coordinate_timeout` (1 hour, PROPOSAL),
    `sdd-agent`, the one credential, and `SDD_JOB_KIND=coordinate`.
  - `iam.tf` grants `sdd-dispatch` the launcher role on it.
  - Checks (Observed, 10 Dec): `fmt -check`, `validate` and `terraform test` passed, 34 runs,
    in a scratch copy.

## Phase 3: scheduling and monitoring (started 10 Dec 2026)

- **The owner's words** (via the coordinator, 10 Dec about 10:50): "are we ready to build the
  phase 3 sdd-cloud? if so can we start that build on a separate sub session we have for
  sdd-cloud?"
- **Phase 2's state then:** the builder's tasks were done. The items left were the owner's
  (`phase2-evidence.md`, part E). The coordinator asked to start phase 3 on that basis, and so it
  started.
- **Live runs:** four feature runs were live on the image of 10 Dec when phase 3 started, and none
  of this reaches them.
  - The T036 helper runs `run`, `pull` and `decide` from the main checkout, whose copy of sdd-cloud
    changes only when `chore/sdd-cloud` is merged into the base.
  - Jobs run the image they started with.

### T037, T038: the dispatcher

- **Slots in use** are the step jobs' running executions, as Cloud Run lists them, not the leases
  in `running`. A run started by hand with `gcloud run jobs execute`, as the T036 helper does,
  takes a slot too. Plan section 12, step 2.
- **The queue entry drives a start, not the lease.**
  - `run` writes `queue/<priority>-<queued at>-<run ID>.json` beside the lease.
  - A queued lease with no entry, such as one made by the phase 2 `run` still in the main
    checkout, is never started by the dispatcher.
  - An entry whose lease is gone, names another run, or is no longer `queued` is removed. That
    happens to the entry of a run the helper started by hand.
- **The dispatcher moves the lease to `running`** with the execution's short name, the job and
  attempt 1, as plan section 5.2 draws it.
  - The image of 10 Dec already accepts this: its step 2 carries on with a `running` lease.
  - If the job moves the lease first, the dispatcher's move is refused and it carries on.
- **Two starts of one run.** Say the dispatcher and the helper both start the same run. A job
  whose lease names another execution now prints so and runs nothing (exit 0).
  - This is in the new image only. The image of 10 Dec would run the stage twice.
  - So, until the owner rebuilds the image, start a run either through `sdd-cloud run` or with the
    helper, not both.
  - The scheduled dispatcher does not exist until T046 is applied, and that needs the new image
    anyway.
- **The lock** (`locks/dispatch.json`) is create-only. One left by a dispatcher that died is
  taken over by generation after `LOCK_SECONDS` (600 s, PROPOSAL).
- **Lease check (FR-38):**
  - A `running` lease whose execution ended (`succeeded`, `failed` or `cancelled`) with no
    `result.json` becomes `failed`. It gets a `failed_reason` and a `lease-failed` event.
  - One that ended after writing its result becomes `held`, ready for `pull`. That is the stuck
    lease of T036 finding 1, made safe.
  - An execution Cloud Run no longer lists is left alone: nothing can be said about it.
- **Priority (FR-36):** `run --priority N`, 0 to 999, 0 by default; higher starts first, then the
  earliest queued. **PROPOSAL:** the spec says "by priority" but not where the number comes from.
- **The slot limits** reach the `sdd-dispatch` job through `settings/dispatch.json`, which every
  `run` writes from `sdd-cloud.yaml`. That job has no checkout to read them from. Before any run
  it uses the plan's defaults (`DEFAULT_SLOTS`).
- **Inline dispatch:** `run` and `decide` (unless `--no-run`) make one pass after queueing, with
  the owner's own Cloud Run access. With a folder store there is no Cloud Run, so the run stays
  queued. The tests use an in-memory Cloud Run (`tests/fake_cloud_run.py`).
- **Not built:** step 5 of plan section 12 (queue a coordinate run on a gate event) is phase 4.
  `run --retry-failed` (plan 5.2, failed to queued) is in no phase 3 task: a failed lease is given
  back with `lease break`.

### T059, T060: `run --ready`

- **What it queues:** `sdd status`'s `ready` rows, in its order. `blocked` is not `ready`, so the
  driver alone judges dependencies (`unmet_before_start`), as spec FR-56 says.
- **A held feature** is skipped with the `release` command.
- **Each feature goes through `run` itself,** so every check of `run` applies. A refusal is
  printed as that feature's reason, and the loop goes on.
- **After the loop,** one dispatcher pass starts what fits.
- **A second call queues nothing new,** because a feature with a lease shows as `cloud` in
  `sdd status`, not `ready`.

### T042, T043: events, `status`, `logs` after the run, `watch`

- **Events (FR-39)** are create-only objects, `events/<date>/<time>-<execution>-<kind>-<nn>.json`.
  - The time is to the microsecond. A job's `started` and its result can fall in the same
    second, and keys to the second sorted them by kind name instead (seen in a test run).
  - The step job writes `started`, then one event for its result: `gate` for `awaiting`,
    otherwise the result's own name (`failed`, `done`, `usage-limit`, `stopped`,
    `merge-conflict`, `secret-found`).
  - On an infrastructure fault it writes `infrastructure-error`. That write's own failure is only
    printed, so it cannot hide the fault.
  - The dispatcher writes `lease-failed`, and the nightly job writes `nightly-passed` or
    `nightly-failed`.
  - No Pub/Sub, no alert policy (spec Q6).
- **`status` (FR-41, FR-44, US-03, SC-10)** lists every lease. The order:
  1. A lease marked failed.
  2. A secret found.
  3. A stage that ended badly, a cancelled run, or a running one with an `infrastructure-error`
     event.
  4. A gate reached or done.
  5. Running.
  6. Queued, by queue position.
- **Each `status` row has its next command.** It also shows the stage from the run's input
  manifest, and the step and tasks from the progress record. The last outcome comes from the
  attempt's manifest, and the age is from the lease's last change.
- **Slots in `status`** are Cloud Run's running executions. Without Cloud Run (a folder store)
  they are the running leases.
- **`status --json`** is the same data. The coordinator agent reads it.
- **`logs` after the stage (FR-42)** prints `log.txt` of the attempt that `result.json` names,
  from the bucket.
  - It refuses a quarantined run's log, because the secret scan held it back.
  - It refuses a run cancelled before its result, and gives the `--execution` command instead.
- **`--execution <name>`** reads Cloud Logging for that execution with no run time to start
  from: every line the log bucket still keeps.
- **`watch` (FR-43)** prints only events written after it starts. It reads the bucket every 30 s
  (PROPOSAL) until Ctrl-C.
  - It lists all of `events/` each time. That is fine at this size; listing by date is the step
    if the bucket grows.
- **Where the code is:** the task names `events.py`, `cli.py` and `backends/gcp.py`.
  - `status` and `watch` are in a new `monitoring.py`, which keeps `cli.py` to argument handling.
  - `logs` stays in `cloud_logs.py`, where T041's live log already reads Cloud Logging through
    `gcloud logging read`.
  - `backends/gcp.py` did not need to change.

### T044, T045: the nightly suite, `sync-base`, `pull --nightly`

- **`sync-base`** uploads `base/<commit>.bundle` once per base commit and points
  `base/latest.json` at it. Every `run` calls it too (plan section 12), which costs one extra
  upload of about 26 MiB when the base has moved (Inferred from phase 1's pack size).
- **The command** comes from the base commit's own `sdd-cloud.yaml` (`nightly.command`). The job
  needs no Terraform setting for it, and a change to the command takes effect at the next merge.
- **The suite gets no Claude credential.** Every credential variable is removed from its
  environment, and its log is cleaned of any credential value the job had.
- **A failed suite** is stored as `clean: false` and gives a `nightly-failed` event. The job still
  exits 0, so Cloud Run does not run it again at once. The next night runs that commit again,
  because only a clean result is skipped.
- **`report.tar.gz`** holds Playwright's `playwright-report/` when the suite writes one.
- **`pull --nightly`** copies `result.json`, `log.txt` and `report.tar.gz` of every night to
  `.sdd/coordinator/nightly/<commit>/`.
- **`status`** puts a failed newest nightly above the table, and a passed one below it.

### T040: does `specify workflow resume` continue a killed run? No.

- **How it was found (Observed, 10 Dec):** `test_resume_after_kill.py` runs a real Spec Kit
  workflow with the `specify` on this laptop, 0.12.11, the version the image pins.
  - The workflow has three shell steps. The second stands in for the agent step.
  - The test kills the process group while step two runs, as Cloud Run ends a task.
  - It then resumes the run.
- **What happened:**
  - The killed run's `state.json` still says `running`, on step `two`.
  - `specify workflow resume` refuses it: only a `paused` or `failed` run can resume
    (`WorkflowEngine.resume` in `specify_cli/workflows/engine.py`).
  - With the state set to `failed` by hand, resume keeps step one and runs step two again
    from its start, then step three.
- **What this means for sdd-cloud:**
  - Resume never continues inside a step. A killed agent step starts again from nothing.
  - Resuming would also need the job to rewrite Spec Kit's own state file, which is not
    sdd-cloud's to change.
  - So a retry starts from the stage's inputs, as FR-32 says and the job already does.
  - No retry-from-checkpoint setting is added.
- **The test stays:** it skips where `specify` is not installed, so not in the image's tests.
  If a later Spec Kit resumes a killed run, the test fails and says so, and this decision can
  be taken again.

### T046: the phase 3 Terraform

- **Where:** `jobs.tf` gains `sdd-dispatch` and `sdd-nightly`; `iam.tf` gains three identities,
  the launcher role and its bindings; `scheduler.tf` is new, with two entries. There are new
  variables in `variables.tf`. No existing resource changes.
- **The launcher role** (`sddJobLauncher`) has exactly the six permissions of
  `verification-notes.md` item 1.
  - It is granted on each job, never on the project: `sdd-dispatch` on the two step jobs, and
    `sdd-scheduler` on `sdd-dispatch` and `sdd-nightly`.
  - No `actAs` is granted. T008 found no page saying an execution needs it (Inferred).
  - **ASSUMPTION:** a role granted on a job covers listing and cancelling that job's executions.
    The owner's first scheduled dispatch shows it.
- **`sdd-dispatch`** has 1 vCPU, 512 MiB and 600 s (PROPOSAL: a pass takes seconds). It gets
  `SDD_CLOUD_REGION` to reach Cloud Run, and no secret.
- **`sdd-nightly`** has the heavy size and `nightly_timeout`, 6 hours (PROPOSAL). It gets no
  secret: the suite needs no Claude.
- **The schedules:**
  - `dispatch_interval` is `*/10 * * * *` (PROPOSAL; UTC).
  - `nightly_schedule` and `nightly_timezone` are `0 1 * * *` and `Australia/Sydney` (spec Q12).
  - Both entries POST to the Cloud Run Admin API's `:run` as `sdd-scheduler`.
- **`create_jobs = false`** makes none of these, as for the step jobs.
- **No push notification (spec Q6):** a pytest checks that no `.tf` file makes a Pub/Sub topic,
  alert policy or notification channel. It passed from the start, because it states a property
  the configuration already had.
- **Checks (Observed, 10 Dec):** `fmt -check`, `validate` and `terraform test` all passed, with
  30 runs over phases 1 to 3.
  - They ran in a scratch copy of the files git tracks, so the owner's `owner.tfvars` and
    `.terraform/` were neither read nor copied.
  - One test fix came with the build: Terraform's `==` treats a sorted list and a tuple literal
    as different, so both sides are sorted now.
- **Owner, after the apply:**
  - `check_locations.py` reports the Scheduler entries and job bindings with their region.
  - The new identities and the role are global by nature.

## Phase 3, pulled ahead: progress tracking (owner decision, 9 Dec 2026)

- **The owner's words** (coordinator session, 9 Dec about 18:00): "need to add this as a
  requirement to track progress in cloud delegated feature builds".
- **Why (Observed by the coordinator):** F-021's implement stage (run
  `F-021-20261209T012751-a8c0`, execution `sdd-step-drccp`) showed nothing while it ran: no Cloud
  Logging lines for the execution, only `input/` in the run folder, and a lease unchanged since
  `running` at 01:28 UTC.
- **Why the log was empty (Observed in the code):** the agent's output goes to
  `.sdd/logs/F-NNN.log` inside the container, which is uploaded only when the stage ends. The job
  captured the driver's own output and printed it only at the end. Python also holds back the
  job's own prints when its output is not a terminal, so even those arrive late.
- **Decision:** FR-35 and FR-45 are required before more cloud-delegated feature builds. T039,
  T041 and the part of T043 that reads Cloud Logging while a stage runs (FR-42) are built now,
  ahead of the rest of phase 3. **This note records that order.** `docs/tasks.md` is not
  reordered, because the builder only ticks its boxes, and plan section 16 is a person's to change.
  T040 (resume from a checkpoint), T042's events and `watch`, the `status` table (FR-41) and
  the rest of phase 3 stay where they were.
- **What the laptop shows. PROPOSAL, for the owner to confirm:**
  - `sdd-cloud peek F-NNN` (built now) prints:
    - the Spec Kit step;
    - the tasks ticked out of the total;
    - the minutes since the work last changed, and how old the record is;
    - the newest checkpoint, fetched into `refs/sdd-cloud/peek/F-NNN` to read with git.
  - `sdd-cloud logs F-NNN [--follow]` (built now) prints the execution's lines from the
    `sdd-cloud` log bucket while it runs.
  - In the job, every progress record is also one line in Cloud Logging, and the stage log is
    copied to Cloud Logging as it grows, with the credential removed (FR-34).
  - Not built:
    - The `sdd-cloud status` table (FR-41) stays in T043.
    - The laptop's `sdd status` cloud row (`cloud running <run>`) comes from the driver
      (`tools/sdd.py`), which the builder may not edit. Showing progress there needs a person's
      change to the driver's adapter.
- **The running F-021 job cannot gain this:** its image is fixed. Progress shows from the first
  execution after the owner rebuilds and applies the image.

### T039, T041: the progress record, checkpoints and `peek`

- **One thread beside the stage** (`progress.StageWatch`), started before step 7's merge and
  stopped after the stage and any retry. Stopping copies the rest of the log and writes a last
  record, so `progress.json` shows where the stage ended. Each of its steps catches its own
  failure and prints one line: progress must never stop a stage.
- **Intervals:**
  - the plan's PROPOSAL values: a record every 5 minutes and a checkpoint every 15;
  - the first record comes in the first tick, so `peek` has something within seconds;
  - the job's Terraform sets no interval; tests shorten them with `SDD_PROGRESS_SECONDS`,
    `SDD_CHECKPOINT_SECONDS` and `SDD_LOG_FOLLOW_SECONDS`.
- **The step** is the newest Spec Kit run's `current_step_id` and `status`. The newest is the run
  whose `state.json` changed last, because Spec Kit rewrites that file at every step.
- **Tasks** are counted with the driver's pattern for a task line (`tools/sdd.py`,
  `task_counts`), in the `tasks.md` of the folder `.specify/feature.json` names.
- **The last change** is the newest of the branch's last commit and the files git lists as
  modified or new. Ignored files such as `node_modules/` do not count.
- **No git lock is taken:**
  - the record uses `git log` and `git ls-files`, which never write the index;
  - the checkpoint uses `tree_hash`'s temporary index, `commit-tree`, and a ref of its own
    (`refs/sdd-cloud/checkpoint`).
  - So the agent's own `git add` and `git commit` never meet a lock held by the thread.
- **A checkpoint is scanned before it is uploaded** (FR-34): gitleaks and the credential check,
  on the commits the bundle carries. If the scan finds something, the checkpoint is not uploaded,
  and the record says "held back" with the finding (never the secret). The bundle holds only the
  commits after the head the laptop sent, which the laptop already has, so it stays small.
- **`peek`:**
  - fetches the bundle into `refs/sdd-cloud/peek/F-NNN`, which is not a branch;
  - changes no branch, worktree, index or `.sdd` file (the test compares all four before and
    after);
  - works for `running` and `held`; refuses when the laptop holds the feature; for `queued`, says
    there is nothing yet.

### Live log (part of T042 and T043, FR-42)

- **Why the log was empty:**
  - Python held back the job's own prints until the process ended. `main` now makes stdout and
    stderr line-buffered.
  - The agent's output only went to `.sdd/logs/F-NNN.log` in the container.
- **The fix in the job:**
  - The thread copies each new complete line of that log to the job's output every 10 seconds
    (PROPOSAL), with the credential's value removed. A line still being written waits for its
    end, so a value written in two pieces is still removed.
  - The driver's own lines, printed when it ends, are now cleaned the same way. Before, they were
    printed as they were.
  - As with the uploaded `log.txt`, the log lines get the credential check but no gitleaks scan.
  - The copy shows what the tools have written to the log so far. A tool that holds its output
    until a step ends (Claude Code's `-p` text output does) leaves the log quiet during that
    step. The progress record still comes every 5 minutes. **Inferred** from how output reaches
    the log; not yet seen in a real execution.
- **A quarantined stage leaves nothing outside quarantine:** if the final scan finds a secret,
  the job deletes the attempt's `progress.json` and `checkpoint.bundle`, so the attempt folder
  stays empty, as FR-34's test requires. A checkpoint is only uploaded after its own scan, but
  the stage as a whole is held back.
- **Where the copy lives:** the stage log now also stays in the `sdd-cloud` log bucket, in
  Australia, for `log_retention_days`. It is the same text the bucket's `log.txt` holds after the
  run.
- **`sdd-cloud logs F-NNN [--follow]`:**
  - reads the execution's entries with `gcloud logging read` on that bucket's `_AllLogs` view,
    oldest first, from the time in the run ID;
  - `--follow` reads again every 15 seconds (PROPOSAL) from the last line's time;
  - it stops after one more read once the lease is no longer `running`.
  - No Google logging library was added: gcloud is already the owner's tool, and a new library
    would need an ADR.
- **The execution filter (ASSUMPTION, not yet checked against a real execution):** Cloud Run's
  logging page lists the label as `execution_name`, and job entries may carry it as
  `run.googleapis.com/execution_name`, so the filter asks for either.
- **Not built (stays in T042 and T043):** the log from the bucket after the run, `--execution`,
  events, `status` and `watch`.

## Phase 2

### T036 finding 4: a revise round had no packages (9 Dec 2026)

- **What happened (Observed by the coordinator):**
  - F-021's pr-gate revise round ran as execution `sdd-step-c8v82` (run
    `F-021-20261209T112210-fa1b`, heavy, about 238 s) and made commit `af113fe56e`.
  - Its log says `node_modules` was missing and `npm install` needed approval. `npm test` stopped
    at "vitest: not found". The agent changed one test line and stopped.
- **Cause (Inferred from the workflows):**
  - `node_modules/` never travels (plan section 5.3). The plan relied on the test command to
    install it: `features.yml`'s `test_cmd` starts with `npm ci`.
  - In a build round, the verify step runs that command before the fix and converge agents.
    `workflows/sdd-revise.yml` has no such step, so its agent starts with no packages.
  - The agent may run `npm ci` (`agent.env` allows it) but tried `npm install`, which asks.
  - A retry that starts after verify (`retry:fix`, say) has the same gap, because a new job starts
    from a clean worktree.
- **Fix, in the job (step 7; the workflows and `agent.env` are human-owned):**
  - Before every heavy stage and every revise round, the job runs `npm ci --no-audit --no-fund`
    in the feature's worktree, if it has a `package-lock.json` (`needs_packages`,
    `install_packages`).
  - It runs after any `--merge` refs are merged, so it installs from the lock file the stage sees.
  - The image's npm cache (FR-03) means it fetches little. Package scripts run, as they do in the
    test command.
- **If npm fails:**
  - No stage runs, and the feature is put back as it arrived (as for a merge conflict in stop
    mode).
  - The result is `failed at package set-up (npm ci exited N)`. npm's own message, with the
    credential removed, is in the job log.
  - The job exits 0, so Cloud Run does not retry it.
  - **ASSUMPTION:** a failed install is a classified failure, not an infrastructure fault. A lock
    file out of step with `package.json` fails the same way on a retry. After a network fault the
    owner runs the stage again.
- **Builder-mode limit:** if `--on-conflict builder` leaves conflict markers in `package.json` or
  `package-lock.json`, `npm ci` fails. The result is then `failed at package set-up`, and that
  merge is resolved on the laptop.
- **Cost (Inferred):**
  - A heavy build round now installs twice: here, then in the test command's `npm ci`. Both come
    from the warm cache, so this is tens of seconds in a stage of hours.
  - Light stages other than revise rounds install nothing.
- **Tests:** `test_packages.py`.
  - In a revise round, the stand-in agent runs `npx vitest --version` in the job's worktree.
  - npm runs offline, with a local stand-in package named vitest.
- **Not changed (for a person):**
  - `prompts/apply-feedback.md` tells the agent to run `npx vitest run --changed <base branch>`.
  - Neither `agent.env`'s `--allowedTools` nor `.claude/settings.json` allows `npx`, so in a
    headless run that command is refused, in the cloud and on the laptop. `npm test -- ...` is
    allowed.
  - Inferred from the two files; not tried.

### T036 finding 5: the pictures check in a folder that is no longer a worktree (10 Dec 2026)

- **What happened (Observed by the coordinator):** after F-021 was merged, `pictures check` failed
  in its clean-up with "git checkout -- . :(exclude)test-results/ ... pathspec '.' did not match".
- **Cause (Inferred, reproduced in the test):**
  - The feature's folder under `.sdd/worktrees/` was left without its own git worktree.
  - Git then works on the repository around the folder, which is the main checkout. There,
    `.sdd/` is ignored, so `.` matches no tracked file.
  - The check could also have read the main checkout's pictures or run scripts in the wrong
    folder.
- **Fix:** `check_pictures` now refuses a folder that is not the top of its own git worktree
  (`own_worktree`), before it reads a picture or runs a script. The message says to run the
  check before the merge.
- **Test:** `test_t036_a_folder_that_is_no_longer_a_worktree_is_refused_and_nothing_runs`. It
  checks that no script ran and that the main checkout is unchanged.

### T036 finding 9: a subagent in a cloud stage was refused Bash (10 Dec 2026)

- **Reported by the coordinator** from F-026's convergence round 2: the `implementer` subagent
  was refused Bash and wrote nothing.
- **The full record is in `docs/phase2-evidence.md`, finding 9.**
- **Cause: not established.** Either the subagent does not receive `agent.env`'s `--allowedTools`
  rules (the Claude Code docs do not say whether rules from command-line flags reach a subagent),
  or the subagent's own `guard_bash.py` hook blocked the commands.
- **The job adds no permission rule while `laptop_only` is empty,** so this is Inferred not to be
  sdd-cloud's.
- **Nothing was changed.** The rules are human-owned, and live runs use them.

### T036 finding 10: cloud build stages refused shell commands (10 Dec 2026)

- **Reported by the coordinator:** F-033's implement stage built nothing (0 of 107). Its
  prerequisites script, gate check and checks were refused with "This command requires approval".
  F-020's fix stage was also refused commands.
- **Cause (Observed in the files):** the 17:54 image changed nothing for step jobs. The stage
  instructions lead to commands that neither `agent.env` nor `.claude/settings.json` allows:
  - `bash .specify/...`, after the direct run fails because the script is not executable;
  - `uv run governance/scripts/check_gate.py`;
  - `npx vitest run --changed`.
  The settings also lack `agent.env`'s patterns, which matters for a subagent (finding 9).
- **Proposal for the owner:** `docs/proposals/agent-rules-cloud-builds.md` and `.patch`, which add
  12 allow rules to `.claude/settings.json`. The tests are in `test_agent_rules_proposal.py`.
  Nothing human-owned was changed.

### T096 to T101: gate suite fixes after the first real suite (11 Dec 2026)

- **Why:** the coordinator ran the first real gate suite on F-037 (suite `F-037-20261211T000031-e2e9`, `sdd/F-037` at `af204253d8`, merge base `66ecad248e`), and asked for three fixes, tests first, in separate commits. "Run nothing against features." I ran nothing against F-037 or the bucket. I read its tested commit in this repository with `git show`.
- **T096, logs next to the report:** `--report` copies each task's `log.txt`, and each shard's vitest `report.json`, into `task-<n>/` next to `report.md`. That includes the failure messages a person needs: the report itself names failed tests only.
- **T097, shards that hang, die or are stopped:**
  - The three quiet shards were still running when the report was first joined. The coordinator joined it again at 00:34 UTC: all 8 shards had reported (1,363 files, 35 failed, wall time 28.4 min), the slowest after 1,694 s of the task's 1,800 s. Still, a task stored its log and result only at its end, so a task that hung past the timeout, or was killed for memory, would have left only `started.json`; with `max_retries = 1`, Cloud Run would then have run it again.
  - `sdd_cloud/vitest_progress.mjs` is a vitest reporter the job adds to the unit command. Checked with vitest 4.0.15 (Observed): `onTestRunStart` receives every file, not the shard's. So the reporter asks vitest's own sequencer for the shard's share, and its plan then equals the files in vitest's report, shard by shard.
  - While a command runs, the task:
    - uploads its progress and log while they change, at most every 15 s, and prints each progress line for Cloud Logging;
    - stops the command's process group at `gate_suite.deadline_minutes` (29, a minute under the 30-minute timeout; F-037's slowest shard took 1,694 s) or on SIGTERM;
    - stores what it has. As PID 1 in the container, Python would otherwise ignore SIGTERM.
  - The report lists the files with no result, marking which were running. Each shard gets a note: why it ended, what was running, and the memory (cgroup v2).
  - A shard that ended early is `incomplete`, unless a file it ran failed.
- **T098, failures from the job's environment:** a read of the 21 files that had failed when the report was first joined (35 once all 8 shards reported), at `af204253d8` (Inferred from the code, not from failure messages, which the stored vitest reports hold):
  - **Environment, 1 file:** `tests/system/accountability-offline.test.ts:59` runs `git merge-base HEAD main`, and the job's clone had only the feature's branch. The fix: `gate_suite.extra_branches: [main]`. The bundle carries `main`, and the job makes it a local branch at the laptop's head; `main` is an ancestor of the base, so the bundle barely grows. Every other git read in the tests names a fixed commit in the feature's own history, which the bundle already has.
  - **Real at that commit, 2 files** (checked by reading both commits, Observed):
    - `tests/security/foundation-scan.test.ts`: F-037's `tests/unit/public-sources-shared-interface.test.ts` adds a `token:` literal that its secret pattern matches; there is no hit at the merge base.
    - `tests/unit/design-words.test.ts` expects a sentence in `HomeBoard.tsx` that is in `HomeRowCards.tsx` at both commits, a known base failure (`governance/packs/constitution/amendment-notes.md`).
  - **Load, about 17 files:** tests on vitest's default 5 s timeout (`vitest.config.ts` sets none) that build the pack, start the system or make many calls: identity-seed-review, supplied-list-build and -leak, generate-directory, observability, proxy-log, mock-boundary, the system tests, the timing tests (reports-fault-slow 9.3 s, local-smoke-start), and the offline files whose nested vitest runs reached their 600 s limits. web-direct-call-boundary and start-command are unclear (a scan result; fixed ports).
  - The laptop's own full-suite evidence runs with `--maxWorkers=3`. A cloud shard runs vitest's default workers, and the offline files start more.
  - **Not done, for the coordinator and the owner:** fewer workers per shard, more shards, or more memory each trade wall time (NFR-16) or CPU quota (DEC-SDDC-GATE-01). Decide from the failure messages, which `--report` now brings back. The 14 further failures in the three shards that reported late are not classified here. The coordinator's later asks are T099 to T101: still running is not failed; shards balanced by time; a named list of cloud-environment failures, shown apart from other failures and never as passed.
- **T099, still running is not failed** (the coordinator's ask, 11 Dec 2026): a task with no result is `running` while within its time. Its time is its deadline and a minute, or the job's 30-minute timeout for a request without a deadline. A task not yet started is `waiting`. The verdict is then `running`, never `failed`, with the time to try again. Past its time, the note says when the task should have reported.
- **T100, shards balanced by time** (the coordinator's ask; NFR-16):
  - Observed in F-037's report: vitest's own split gave each shard about 170 files, and shard 3 got 7,112 s of them (risk-offline 1,330 s, document-offline 1,211 s, commitment-offline 1,081 s, and two more over 700 s) against 911 s in shard 6. Longest first to the shard with the fewest seconds gives about 3,190 s to each of the 8 shards.
  - With `balance: time`, the laptop sends each file's newest time from its earlier reports. The job runs each shard with `--config node_modules/.sdd-gate/vitest.config.mjs`: a copy of `vitest_balanced.config.mjs` that imports the repository's own configuration and only adds a sequencer.
  - The sequencer splits by seconds and starts the longest files first. A cloud checkout has no vitest cache, so vitest's own order would otherwise go by file size.
  - Checked with vitest 4.0.15 (Observed):
    - in a test with real vitest, the split equals the expected one;
    - with the wrapper, the product's own configuration lists the same 1,179 files as without it;
    - a product test file runs and passes through it, with its `globalSetup`;
    - the checkout stays clean (node_modules is ignored).
  - Still true: the longest file (1,330 s) bounds a shard's time. Shortening that file is part E's.
- **T101, known cloud failures:** `gate_suite.known_cloud_failures: [{file, why}]`.
  - The report shows a listed file that failed in its own section, with why. It still fails the suite.
  - When only listed files failed, the next step is the laptop run of those files.
  - A listed file that passed gets a note to take it off.
  - The list is empty: add a file only from its failure message, and only if it passes on the laptop.
- **Disk (11 Dec 2026):** the Mac's disk filled (198 MB free) during these runs. I removed this session's 7.1 GB of throwaway replay clones from its scratchpad. 7 to 8 GB stay free on a 228 GB disk, which a long e2e or suite run on the laptop can use up.
- **Owner steps:** rebuild the image: the job's side of T097, T098 and T100. `--report`, the bundle's extra branch, the times and T099's and T101's report work from the laptop at once.

### T090 to T095: parallel code gates, part D, the merge train (11 Dec 2026)

- **Decisions:** the owner in this session's chat:
  - "Start part D";
  - asked how a train's throwaway branches get their seed records, "Driver patch (Recommended)": `sdd seed-record F-NNN --worktree <train folder>`, which the owner applies (`docs/proposals/seed-record-worktree.patch`). WVR-SEED-01 says the records are written "through the driver".
- **`sdd-cloud train F-A F-B [F-C]`**, on the laptop:
  - It refuses before building anything:
    - fewer than two features, or more than `train.max_cars` (3);
    - a feature named twice, a missing branch, or a feature the cloud holds;
    - no regenerating merge step, or a `train.link` folder the checkout lacks.
  - It builds one car per feature, in order: `sdd-train/<train>/<n>-F-NNN` from the feature's head, in its own folder under `.sdd/trains/`. The folder borrows the main checkout's `node_modules` through a link.
    - The merge step (`merge_into`, T091) merges the base, or the car before it. It renumbers, regenerates, and has the driver write the seed records with `--worktree`.
    - The folder goes afterwards; the branch stays.
  - It stops building at the first car the merge step cannot prepare; the cars before it still run. If the driver does not know `--worktree` yet, the stop names the patch.
  - It starts one gate suite per built car on the car's branch (`send_suite`). The request and the suite report carry the train. It keeps `.sdd/coordinator/trains/<train>/train.json`.
  - The features' own branches and worktrees never change. The job and its image do not change: the job already checks out the branch its request names.
- **`sdd-cloud train --report [TRAIN]`:** each car's suite verdict, and whether it counts for its feature's pr gate. A car counts only when:
  - its suite passed;
  - the feature's head is still the one tested;
  - every earlier car's feature is merged into the base or unchanged, and none is rejected (the driver's `sdd status`).
  - A void reason shows whatever the suite's state, so a rejected F-A tells F-B at once to run on its own.
  - `report.md` adds each car's merge-step account: renumbering, artifacts to re-approve, and lines a person checks.
- **Tests (Observed):**
  - `test_train.py`, 27 tests: synthetic repositories, the merge step's stand-in generator and driver, and the job's entrypoint with the stand-in vitest.
  - `test_seed_record_worktree_proposal.py`, 6 tests: the real driver, patched in a copy as the base has it, run end to end.
- **A train on real code** (Observed, a throwaway `--shared` clone at today's base `80931e4a98`, pack 2.19.0). The setup:
  - the real generator ran, and the real driver was patched with `--worktree` in the clone's own working tree only;
  - suites went to a fake runner and a local folder;
  - three synthetic features: F-902 changes a document; F-901 takes 2.20.0 with F-024's ten-line pattern and regenerates (seeds not yet recorded); F-903 does the same as F-901 with its own prose.
  - The train ran F-902, then F-901, then F-903, in 27 s to build and send.
  - **Car 1, F-902:** it already had the base, so nothing was merged.
  - **Car 2, F-901 on top of F-902:**
    - It merged and regenerated: 64 generated files differ from the base's.
    - The driver wrote and committed two seed records in the car's folder, `directory-review-GEN-026` and `change-records-review-GEN-009-R16`.
    - Its generated files match F-901's own except the generation log. There the two reviews go from `pending` to `approved`, with the records' hashes.
  - **Car 3, F-903 on top of car 2:**
    - It renumbered 2.20.0 to 2.21.0 in 6 files.
    - It would have resolved `pack.json` and the three answer-key schemas.
    - It stopped on `tests/helpers/pack-version.ts` and `tests/unit/capture-pack.test.ts`, whose prose names features. A person resolves those.
  - The features' branches were unchanged, the cars' folders were gone, and each suite request named its car's branch and head.
- **Limits a person should know:**
  - Two features that both take a pack version still meet in the prose lines that name features: the comment above `BASE_PACK_VERSION` and the capture-pack test's comment. So in a train, the second version-taker stops for a person, as at a hand merge. Part B's proposal still stands: if those comments named no feature, the step would merge them.
  - A train holds at most 3 cars: each car's suite takes `gate_suite.shards + 1` tasks of the heavy size at once. The owner's CPU quota check covers `max_cars` times that.
  - A car's result is for the combination it tested. When an earlier feature merges, the later feature's own merge step should give the same tree, unless the base moved in other ways, for example a replanning merge. The report does not compare trees; it checks heads, merges and rejections, as FR-63 says.
  - Before the owner applies the driver patch, any car whose merge needs seed records stops before its suite.
  - The cars' branches stay after a train (`sdd-train/<train>/…`). They are refs only and cost little; a person can delete them with `git branch -D` once the train's gates are decided.
- **Found, not changed:** `sdd seed-record` without `--worktree`, for a feature with no worktree in the driver's state, reads `Path("")` as the folder it runs in (noted in the proposal).

### T086 to T089: parallel code gates, part C, regeneration inside the merge step (11 Dec 2026)

- **Decision:** the owner in this session's chat, "Start part C". `tools/sdd.py` does not change: the
  step calls the driver's own `sdd seed-record F-NNN` (item 8, already on the base).
- **With `merge_step.regenerate` set** (`npm run generate`), `sdd-cloud merge-step F-NNN`:
  - merges the base with `--no-commit`, and commits the merge itself;
  - gives every generated path the base's copy. A conflict there is no longer a person's: the
    feature's generated files are dropped and rebuilt;
  - runs the regenerate command on the merged code, so the generator takes the next free generation
    ids after the base's log. The regenerated files go into the merge commit, and the report names
    those that differ from the base's;
  - takes the merge back if the command fails, or if it changes a file outside
    `merge_step.generated`. It removes the untracked files the regeneration wrote, and only those;
  - after the merge commit, runs the driver's `seed_record` command. The driver writes and commits
    the review records of version-only seeds (WVR-SEED-01). If it refuses a seed, the step stops
    with the merge committed, and the next step is the product owner's review. The step itself
    writes nothing under `governance/approvals/`.
  - Without `regenerate`, a generated conflict stops the step, as in part B.
- **Settings:** `merge_step.generated` now lists every path the generator writes. `data/synthetic/inputs/`,
  `config/invented-names.json` and `tests/scenarios/f009/` were missing; the inventory had called the
  inputs and a scenario comment hand-kept, and is corrected.
- **A third conflict rule, found in the replay** (FR-62; FR-61 unchanged): where the feature changed
  nothing in a conflict but the `BASE_PACK_VERSION` line, and the base changed more (the comment
  above it names features), the base's lines win, with that line set to the base's highest version.
  That is what DEC-F028-01 says a merge changes. Where the feature rewrote the comment too, the
  conflict is still a person's. **The owner may want to look at this rule**: it widens part B's two.
- **Tests:** a stand-in generator and a stand-in driver (`tests/fixtures/stand-in-merge/`), with marker
  files that make them fail, write outside the generated paths, or refuse a seed.
- **Replay on real history** (Observed, each in a throwaway `--shared` clone in the scratchpad, the real
  generator, this worktree's `node_modules` linked in):
  - **F-026** (`5a49de6d17`): the step merged and regenerated in 5 s, and its merge has the same tree
    as the coordinator's, hash for hash. Both sides had the same `data/synthetic`, so there was
    nothing to regenerate.
  - **The regeneration at nine past coordinator merges.** The coordinator's own code resolution was kept,
    the generated paths took the base's copy, and the real `npm run generate` ran (2 to 3 s each).
    - **Same as committed (5):** `9ba060ea24`, `5a49de6d17`, `132973d125`, `b18c61b9f7`, `9b92d77ddc`.
    - **The coordinator's generated files were stale (2):** `cf536c3a1e` (F-026, 15 files; 2693 pack
      items against the step's 2741) and `5e7e179b59` (F-025, 10 files; 2071 against 2693). Running
      the generator on the coordinator's own merge gives exactly the step's files.
    - **One field differs (2):** `b56277fb83` and `c16c238b7b`. The `configHash` of one history entry
      in `directory/generation-log.json` differs (GEN-009-R11, GEN-009-R9). The step's entry records
      the hash of the merged config; the coordinator's records an earlier one. The generator keeps an
      entry whose records have not changed, so each version regenerates to itself. Inferred: the
      step's is the more accurate, and neither fails the generator's checks.
    - No regeneration wrote outside the generated paths. A second run of the generator changed nothing
      (checked on three merges).
  - **A constructed collision on real code:** a synthetic F-900 from `08ad4f58ab` (pack 2.18.0) took
    2.19.0, against today's base `80931e4a98`, which holds 2.19.0.
    - With only `pack.json` and `BASE_PACK_VERSION` changed, the step renumbered to 2.20.0 and
      stopped on `tests/helpers/pack-version.ts`, which led to the third rule. After it, the merge
      reached the real generator, which refused: `directory-changes-answer-key-invalid`. The
      answer-key contracts still said 2.19.0. The step took the merge back, kept the renumbering
      commit, and left the worktree clean: the failure path, with the real generator.
    - With F-024's own version change (ten lines in six files), the step renumbered six files and
      stopped on five hand-kept files. In this construction both sides made the same prose change,
      because it copies F-024, which the base already holds. The newer-number rule also asks the
      merge base's lines to match, so it does not apply. A real parallel feature writes its own
      prose there, so a person resolves those lines anyway.
  - **Not replayed:** the real `sdd seed-record`. A throwaway clone has no driver state for the
    feature, and bases from before 11 Dec have no WVR-SEED-01. It is covered by the stand-in driver
    only.
- **Limits a person should know:**
  - The feature's worktree needs `node_modules` (`npm ci` once). The regenerate command runs in a
    shell in the worktree; it comes from `sdd-cloud.yaml`, the repository's own settings.
  - Part C does not remove code conflicts. In the survey (part B alone, 12 merges), 7 stopped on code;
    none stopped on generated files alone.
- **Proposals, not built:**
  - The newer-number rule could compare only the two sides, not the merge base, so a prose change both
    sides made alike would not stop it. Seen only in a constructed case.
  - For the coordinator: two past hand merges committed generated files that their code does not
    generate. With part C, a person no longer regenerates by hand.

### T081 to T085: parallel code gates, part B, the merge step (11 Dec 2026)

- **Decision:** the owner in this session's chat, "Approve both", on the inventory's two points
  (`docs/phase5-numbers-inventory.md`):
  - numbers are renumbered after the fact, with no provisional numbers, so `prompts/**` is unchanged;
  - a G3 made stale by renumbering is re-approved at the code gate.
- **Command:** `sdd-cloud merge-step F-NNN`, on the laptop, in the feature's worktree. It uses no
  bucket and no job. It refuses a worktree with uncommitted changes, a merge in progress, a feature
  the cloud holds (the local lease copy), and a base that is not a local branch.
- **The renumbering rule** (`renumber_plan`):
  - It reads each series' numbers from its `set_in` files at three points: the merge base, the base
    and the feature's head.
  - It acts when the base added numbers, and the feature's added numbers do not all come after the
    base's highest.
  - The feature's added numbers then move **as a block**, in order, after the base's highest. FR-61's
    first wording said only the shared numbers move. Moving just RS-24 would have landed it on the
    feature's own RS-25. The F-024 hand merge moved all three rules (RS-24..26 to RS-25..27), and
    FR-61 now says this.
  - A minor series takes the next minor version (DEC-F028-01). `last_taken_as` sets the line that
    names the base's last version (`BASE_PACK_VERSION`) to it.
- **What is rewritten:**
  - only lines the feature added (`git diff -U0` merge base..HEAD);
  - only forms that surely name the series (`written_as`: `RS-{n}`, `pack {n}`, `architecture §{n}`).
    The form that sets a number (`set_as`, such as `## {n}.`) is rewritten only in the series' own
    `set_in` files, because elsewhere it may be any heading. Bare forms (`maybe_as`: `§{n}`, a bare
    version) are never rewritten; the report lists those lines for a person;
  - never a path under `never_rewrite` (the human-owned paths of AGENTS.md, `governance/` with its
    packs, the driver's files, and `package.json` and `package-lock.json`). Dependency versions can
    look like a pack version. A never-rewrite file whose added lines name a moved number is listed
    for a person;
  - never a `generated` folder: part C regenerates them.
  - The rewrite is one commit, `chore(F-NNN): renumber after the base (sdd-cloud merge-step)`, whose
    message lists the moves.
- **Approvals:** the feature's records `governance/approvals/<NNN>-*/G*.yaml`.
  - A changed artifact approved at a `stop_for` gate (G2) stops the step before anything is written.
  - Others are listed for re-approval at the code gate.
- **The merge** uses diff3 markers, so each conflict also shows the merge base's lines. Two rules
  only:
  - **the feature's newer number:** the three sides differ only in one series' numbers, and the
    feature's are higher;
  - **appends to a numbered list** (a `set_in` file): the base's entries, then the feature's. A JSON
    list's old last entry gains a comma on both sides; that change stays, and the base's last new
    entry gets the comma too. A JSON file must still parse.
  - A conflict in a never-rewrite or generated path is always a person's, even when only a number
    differs.
  - Any other conflict takes the whole merge back. The report lists what a person resolves and what
    the step would have resolved.
- **Replay on real history** (Observed, each in a throwaway `--shared` clone in the scratchpad):
  - **F-008** before its base merge (`196554c1b0^1`) and the base, which brought F-005: both took
    pack 2.2.0 and seed rule R10.
    - The step found the same moves the coordinator made by hand: 2.2.0 to 2.3.0 and R10 to R11.
    - It stopped before any write, because F-008's G2-approved `spec.md` says "one for CON-12 in
      pack 2.2.0". That is the stop rule working.
    - **What the first run showed:** with the first settings (a bare `§{n}`, a bare version), the
      same spec's citations "SIM §8" and "Synthetic Data Specification §8" would also have been
      rewritten if section 8 had collided. Specs on the base cite "SIM §1x", "SDS §1x" and
      "data model §1x" over 100 times. So the settings now rewrite only forms that surely name
      the series, and list the bare forms (`maybe_as`).
  - **F-024** before its base merge (`e0fd59d0a5^1`) and the base it merged (`e0fd59d0a5^2`).
  - The step moved pack 2.17.0 to 2.19.0, section 20 to 22, and RS-24..26 to RS-25..27, as the
    coordinator did by hand (`e0fd59d0a5`, `0a4af41ea8`). With the final settings it changed 42 files,
    listed 5 G3/G4 artifacts to re-approve, and listed 27 lines in bare forms for a person (for
    example "read §20.4 S1" and "The pack is version 2.17.0").
  - It would have resolved 6 conflicts: `pack.json`, two input files, two schemas and
    `architecture.md`.
  - It stopped on 23 others: code both sides changed, and prose lines both sides rewrote. Examples
    of prose: the doc comment above `BASE_PACK_VERSION`, a schema `description` that lists pack
    history, a test comment that names features. 56 generated files are left to part C.
  - A second run renumbered nothing and left the head as it was.
  - **One difference from the hand merge:** the coordinator left the G3-approved `plan.md` with the
    old numbers. The step rewrites it and lists it for re-approval, as the owner's second decision
    says.
- **Limits a person should know:**
  - Prose that discusses the old numbers is rewritten like any other mention ("they were RS-24 to
    RS-26 on this branch" would read RS-25 to RS-27). The renumbering commit is one commit to read.
  - A bare form left as it was can leave a line half old ("architecture §22 and new §20.7"). The
    report lists each such line with its text.
  - Paths that git quotes in a diff (tabs or quotes in the name) are not renumbered. This repository
    has none (Inferred).
- **Proposals, not built:**
  - The doc comment above `BASE_PACK_VERSION` (`tests/helpers/pack-version.ts`) names features and
    versions, so it conflicts at every base merge. If it named none, the step would merge that file
    on its own. That is a product file for a feature or the coordinator to change.
  - **For part C:** regeneration has to run while the merge is in progress. So part C should keep the
    merge open with the step's resolutions applied, rather than take it back, and regenerate before
    the merge commit.

### T075 to T079: parallel code gates, part A, the gate suite (11 Dec 2026)

- **Decision:** DEC-SDDC-GATE-01, the owner in this session's chat: 8 shards at the heavy size.
- **What runs where:**
  - **The laptop** sends the head of `sdd/F-NNN`. The suite tests only committed work, and the
    report names the commit.
  - **The job** has 9 tasks: tasks 0 to 7 run shards 1 to 8 of `npx vitest run`, and task 8 runs
    gitleaks, then the browser specs.
  - **The report** is written to `.sdd/coordinator/gate-suite/F-NNN/<suite>/`.
- **vitest's JSON report** (Observed, vitest 4.0.15):
  - shape: `testResults[]` with `name` (an absolute path), `status`, `startTime` and `endTime` in
    ms, and `assertionResults[]` with `fullName` and `status`;
  - the stand-in in the tests writes the same shape;
  - `--shard=1/2 --reporter=default --reporter=json --outputFile.json=<path>` worked on two files.
- **gitleaks** reuses `redact.scan_config` and `scan_commits`:
  - the rules come from the merge base's `.gitleaks.toml`, so a feature cannot change the rules it
    is checked by;
  - a bare clone is scanned, and allow comments are ignored;
  - the test uses its own rule and a synthetic marker, so it is not exposed to the random-key flake
    of `test_redact`.
- **The browser specs** are WVR-E2E-01's smoke set plus the feature's new or changed `*.spec.ts`
  under `tests/e2e/` (merge base..head, deleted specs left out).
  - **Not covered:** the full browser suite that WVR-E2E-01 asks of a feature that changes shared
    screens. That still runs in the feature's own pack round, or nightly.
- **Verdict:**
  - `passed` only when all 9 tasks reported and nothing failed;
  - `failed` when anything that reported failed;
  - `incomplete` when a task has no result, or a shard wrote no vitest report.
  - A task that hangs ends at the 30-minute task timeout and leaves no result, so the suite is
    `incomplete`, never `passed`.
- **The shard count is in two places:** `gate_suite.shards` in `sdd-cloud.yaml`, and
  `gate_suite_shards` in the Terraform.
  - If the job runs fewer tasks than the request needs, the report says so and gives the number
    to set.
- **No new launcher binding:** the laptop starts `sdd-gate-suite` with the owner's identity, as
  it starts step jobs. The dispatcher cannot start it.
- **Retention:** `gate-suite/` objects are deleted after `run_retention_days`.
  - The full-history bundle is the largest object (Inferred).
  - A later change could send only the commits after the base's bundle.
- **Not done (T080, the owner):**
  - apply the Terraform and rebuild the image (the new job kind is in the image);
  - check the CPU quota: 9 × 8 vCPU = 72 vCPU for one suite, on top of the 10 stage slots;
  - run the first suite. The 20 to 25 minute goal (NFR-16) is not yet measured.

### Item 6: no pr gate below 80% of tasks ticked, as a patch (11 Dec 2026)

- **Decision:** the product owner's own OK, in this session's chat: "OK, count all tasks"
  (DEC-SDDC-PR80-01).
- **What the patch adds:**
  - in `tools/sdd.py`: `open-tasks --at-least 80`, the workflow step `pr-ready`, and
    `pr-ready --below-80 -m` for a recorded reason;
  - in the governed workflow: a third rounds block before `review-pr`.
- **The proposal** is `docs/proposals/pr-gate-task-ratio.md`.
- **Observed with Spec Kit 0.12.11** (a shell-only copy of the block):
  - the run fails at `pr-ready`;
  - a resume re-runs the block, so it builds again, unless a reason was recorded, in which case
    it skips the rounds.
- **The patch** has two lines of context, so it applies both to the base (which has
  `seed-record`) and to this branch.
- **Tests:** `test_pr_gate_ratio_proposal.py`, 14 tests, written after the patch's first draft. The
  engine test runs only where the Spec Kit CLI is installed.

### Item 8: `sdd seed-record F-NNN` under WVR-SEED-01, as a patch (11 Dec 2026)

- **Asked by** the coordinator, relaying the owner (11 Dec, 04:38), once the owner committed the
  waiver.
  - WVR-SEED-01 is on the base branch (08ad4f58ab). It says the coordinator writes a version-only
    seed's record "through the driver".
- **Why a patch:** the waiver asks for a driver command, and this session cannot write
  `tools/sdd.py`. The patch adds `tools/sdd_seed_record.py` and wires `seed-record` into the
  driver. The proposal is `docs/proposals/seed-record-command.md`.
- **How it decides:**
  - It follows `regenerationOf` back to the newest approved generation, and checks that
    generation's record as the seed-review check (T-30) does.
  - It finds that seed's bytes by hash, on the base branch or in the repository's history.
  - It compares the bytes with only `packVersion` and the generation or review id masked. Each
    must appear exactly once.
  - Every seed is checked before anything is written. Then it writes the records, sets the log
    entry's review as `readReviewAt` would, and commits only those files.
- **Observed on the base's real seed (scratch copy):**
  - GEN-024 regenerated with only the version and id changed got its record.
  - With one more byte changed, it was refused.
- **Tests:** `test_seed_record_proposal.py`, 9 tests, on a patched copy of the driver.
  - **Written after the module's first draft, not before it.** The refusal paths were also checked
    on the real seed, where a one-byte change was refused.

### Item 7: checkpoints after each build round and at a crash (11 Dec 2026)

- **Asked by** the coordinator, relaying the owner (11 Dec, 04:38): "periodic repository
  checkpoints during a stage: upload a bundle every N minutes or after each build round".
- **Already there (T043, Observed in `progress.py`):** a checkpoint every 15 minutes
  (`SDD_CHECKPOINT_SECONDS`), scanned for secrets before upload. Until now only `peek` used it.
- **Added:**
  - **After each build round:** the progress watch brings the next checkpoint forward at once when
    the driver logs a new round in `.sdd-verify/build-rounds.log`. Rounds logged before the watch
    began bring none.
  - **At a crash:** `hand_back_after_crash` writes one last checkpoint first, scanned like the
    others; one holding a secret is never uploaded. F-034 crashed after its whole stage had run,
    so this copy would have held all of it.
  - **`pull` after a crash:** it fetches the checkpoint into the peek ref, as `peek` does, and names
    the one command that keeps it: `git -C .sdd/worktrees/F-NNN merge --ff-only refs/sdd-cloud/peek/F-NNN`.
    It keeps nothing by itself: the checkpoint is the worktree mid-way, and a person, or the
    coordinator, decides. The driver state stays as it was sent, so the next run repeats the
    stage, starting from the kept work.
- **Deploy:** the job half needs the image rebuild, and the `pull` half arrives with the base merge.
- **Tests:** `test_checkpoint_rounds_and_crash.py`, 4 tests. 3 failed before the change; the
  secret test held because nothing was uploaded yet.

### Item 5(b): the driver reads DLG-001 from the base branch, as a patch (11 Dec 2026)

- **Asked by** the coordinator, relaying the owner's OK (about 05:00).
  - On 10 Dec, F-040's `sdd approve --by claude-coordinator` was refused as "a bot or agent
    account": its worktree had no copy of DLG-001.
- **Why a patch:** the repository's guard hook does not let this session write
  `tools/sdd_governed.py`, and an OK relayed by another session does not lift a hook.
  - The proposal is `docs/proposals/delegation-from-base-branch.md`, with its patch beside it.
- **The change:** `delegated_agent` reads DLG-001 as committed at HEAD of the main checkout that the
  folder belongs to (`git rev-parse --git-common-dir`, then `git show HEAD:<path>`). Outside git, it
  reads the file as it is. The rest of the bot check is unchanged.
- **Observed:** a scratch copy of the unpatched module gives `False` for a worktree older than
  DLG-001. The patched module gives `True`.
- **Not changed (human-owned, outside the OK):** `governance/scripts/check_gate.py`
  `is_delegated_agent` reads the same way, from the folder it checks (Inferred risk, not seen).
- **Tests:** `test_delegation_from_base.py`, 6 tests. They apply the patch to a copy of the module.
  Once the owner has applied it, they run on the module as it is.

### Item 5(a): `sdd-cloud decide --accept-blocking` (11 Dec 2026)

- **Asked by** the coordinator, relaying the owner's OK (about 05:00).
  - `sdd approve` refuses a reviewed gate with blocking checks unless given `--accept-blocking`,
    and `decide` had no way to pass it on.
- **The change:** `decide` passes `--accept-blocking` to `sdd approve` unchanged. It refuses the
  flag on a rejection.
- **In a Claude Code session,** the flag also needs `-m`. DLG-001 lets the coordinator approve past
  blocking findings only "after recording a written decision for each" (lines 23 and 24), and `-m`
  is that decision's text on the approval.
  - **ASSUMPTION:** the coordinator still keeps the fuller entry in its decision log; `-m` is the
    minimum the command can check.
- **Tests:** `test_decide_accept_blocking.py`, 4 tests, which record the arguments handed to the
  driver.

### Phase 2 finding 2, built: `sdd-cloud release-quarantine` (11 Dec 2026)

- **Asked by** the coordinator, relaying the owner (11 Dec, 04:38): item 4 of the overnight
  retrospective.
  - The night before, fetching a quarantined bundle by hand failed with "couldn't find remote ref
    HEAD", because the bundle holds only the feature branch.
- **The command:** `sdd-cloud release-quarantine F-NNN --reason "..."` (`cli.release_quarantine`).
  - It refuses with no reason, with a lease that is not `held`, and with a result that is not
    `secret-found` (it says to use `pull` instead).
  - It shows each finding (rule, file, commit) and asks `[y/N]`.
  - It is a person-only command, like `lease break`: `ask` answers no when there is no terminal,
    so an agent or a script cannot release.
  - On a yes, it brings the quarantined outputs back the way `pull` does (`bring_back`, now shared
    by both). It fetches `refs/heads/sdd/F-NNN` from the bundle by name, not HEAD.
  - It writes `quarantine_released` to the laptop's audit trail, with `by`, `reason`, `run_id` and
    the findings.
- **`pull`'s refusal** for a `secret-found` result now names `release-quarantine` as well as
  `lease break`.
- **ASSUMPTION:** releasing is a person's decision that FR-34 did not name. The owner asked for it
  through the coordinator (finding 2's PROPOSAL). It is not in DLG-001's command list for the
  delegate, and the code refuses without a terminal anyway.
- **Tests:** `test_release_quarantine.py`, 4 tests. The quarantine comes from the job's own
  credential check, which is reliable; the gitleaks rule is not, because its key is random.
- **A laptop command:** it reaches the main checkout when this branch is merged into the base. No
  image rebuild is needed.

#### After a lease break: `--run RUN_ID` (11 Dec 2026)

- **Asked by** the coordinator, for F-040 (run `F-040-20261210T112900-bbac`) and F-035 (run
  `F-035-20261210T105944-a1e9`).
  - At about 04:20 the owner broke both leases and fetched the quarantined bundles by hand. They
    fast-forwarded both branches, but the driver state was still as sent.
- **Before this change:** `release-quarantine` refused, because a lease break deletes the lease.
- **Now:** `--run` names the run when there is no lease.
  - It still checks that run's result is `secret-found`, and it still asks first.
  - The question says the laptop's driver state will be replaced by the run's.
  - It brings the outputs back as `pull` does: the branch moves only by fast-forward, which is a
    no-op when it is already there.
  - It refuses before any state changes if the worktree is dirty or the branch has laptop-only
    commits.
- **With a lease,** `--run` must match the lease's run.
- **The audit event** records `after_lease_break`.
- **Tests:** 4 more in `test_release_quarantine.py`, which failed before the change.

### T036 finding 13: a crashed job gives the feature back (11 Dec 2026)

- **Asked by** the coordinator, relaying the owner (11 Dec, 04:38): item 3 of the overnight
  retrospective.
  - After F-034's crash (finding 11), the lease was marked `failed`. Only a person's
    `sdd-cloud lease break` could give the feature back.
- **What the job does now** (`entrypoint.hand_back_after_crash`), on an unexpected exception after
  it holds the lease:
  - It keeps nothing from the stage, because a crash can stop it half way through a commit or a
    merge.
  - It uploads the stage log, with the error and traceback added, as the attempt's outputs.
  - It writes a result with `result: infrastructure-error` and `as_sent: true`, and moves the lease
    `running` → `held`, a move the lease rules already allow ("the job wrote its result").
  - It exits 0, because a retry would meet the same fault. If the hand-back itself fails, it exits
    1 as before.
- **A crash before the job holds the lease** changes nothing: exit 1, as before.
- **`pull`** (`cli.give_back_after_crash`): for an `as_sent` result, it keeps the log and gives the
  feature back with its branch and driver state as they were sent. The coordinator can run it
  under DLG-001, with no lease break.
- **Deploy both halves together (Inferred).** `pull` runs from the base branch's copy of sdd-cloud
  on the laptop, while the job runs the image. An older `pull` expects a `repo.bundle` that a crash
  result does not have, and stops with an error. So merge this change into the base when the image
  is rebuilt.
- **Tests:** `test_crash_hand_back.py`, 3 tests. The job runs in the test's own process, with the
  commit step made to fail as F-034's did.

### T036 finding 12: a build stage ends at once when its agent stops for a person (11 Dec 2026)

- **Asked by** the coordinator, relaying the owner (11 Dec, 04:38): item 2 of the overnight
  retrospective. F-033 ran build rounds 8 and 9 after its agent had stopped on a refused command,
  and neither round changed anything.
- **What the job does now** (`sdd_cloud/stop_watch.py`, `entrypoint.run_stage`):
  - It applies to heavy stages only, the ones that build or test.
  - The job checks the stage every 60 s (`WATCH_SECONDS`). A person is needed when either is true
    since the stage began:
    - the agent wrote a new stop note;
    - an agent's status block says `STATUS: stopped`, and the worktree has not changed since the
      status block before it.
  - The job then presses Ctrl-C (SIGINT) on the driver's process group, as a person would on the
    laptop. Spec Kit records the run as `paused` at its step, which the driver shows as
    `failed <step>`.
  - The result is `stopped` at that step, with the stop note if there is one. The job log says
    why. The work so far goes back as usual, and after the person acts, `sdd retry` or a cloud run
    resumes from that step.
  - After 120 s (`INTERRUPT_GRACE_SECONDS`) with the driver still running, the job sends SIGKILL.
- **Choices (PROPOSAL):**
  - Any new stop note counts, whatever its reason. A1 makes a stop note a request for a person, so
    a refused command, a missing approval and a missing seed record are all covered. Telling an
    environment stop from a code stop would mean reading the note's text.
  - A stop after a change lets the stage go on, because the next round may build on that change.
  - Light stages (specify, plan, tasks) are not watched: their stretch ends at a gate anyway.
- **Checked on the real engine (Observed, laptop, Spec Kit 0.12.11, 11 Dec 2026):**
  - A throwaway two-step workflow got Ctrl-C to its process group during step 1. It was saved as
    `paused` at that step, and `specify workflow resume` re-ran step 1 and step 2, ending
    `completed`.
  - In the code, `run` and `resume` both catch `KeyboardInterrupt` and save `PAUSED`.
  - The committed tests use a stand-in driver and child. They check that Ctrl-C reaches the whole
    group; they do not run Spec Kit itself.
- **Tests:** `test_stop_watch.py`, 10 tests.

### T036 finding 11: a builder-mode merge crashed with "Argument list too long" (11 Dec 2026)

- **Reported by the coordinator:** F-034's run `F-034-20261210T111148-1f0e` (builder mode, a
  606-commit merge of the base) crashed after the revise round succeeded:
  `OSError: [Errno 7] Argument list too long: git`, from `finish_builder_merge` in `commit_wip`.
- **Cause (Observed in the code):** `commit_wip` gave git the commit message as one argument
  (`-m <message>`), and the message named every changed file. About 1,960 names went over Linux's
  limit of 128 KiB on a single argument. macOS has no such limit, so the laptop tests passed.
- **Fix:**
  - The message goes to git on stdin (`commit -F -`), so its length has no limit.
  - It names at most 200 files (`MESSAGE_FILE_LIMIT`), then "and N more". Git itself still
    records every file.
  - No code reads the list back.
- **Test (failing first, with F-034's own error):**
  `test_fr14_a_wip_commit_of_thousands_of_files_names_200_and_keeps_them_all`.
  - It commits 3,000 files, about 240 KB of names.
  - A fixture makes `subprocess.run` refuse an argument over the Linux limit, as the job's Linux
    does.
- **Not recovered:** F-034's revise work existed only in that job's container. The progress thread
  uploads logs, not the repository.
- **Needs an image rebuild** (owner). Until then, the coordinator merges big bases on the laptop and
  sends no cloud run with `--merge`.

### T036 finding 6: an exported SDD_HOME (10 Dec 2026)

- **What happened (Observed by the coordinator):** `SDD_HOME=/private/tmp/sdd-cloud-probe`,
  left exported from the phase 1 probe, sent `sdd.py reject` to the probe copy without a warning.
- **sdd-cloud itself is not affected (Observed in the code):** every driver call it makes sets
  `SDD_HOME` to the repository it runs in (`cli.py`, `driver_status` and `driver_command`).
- **The T036 helper** (`.local/`, git-ignored) now stops before any step when `SDD_HOME` names a
  folder other than `$SDD_MAIN`, and says `unset SDD_HOME`. Checked with scratch folders: empty,
  the same folder and a link to it carry on; another folder, or one that does not exist, stops.
- **Not changed (for a person):** `tools/sdd.py` is human-owned, so a direct
  `uv run tools/sdd.py ...` still follows `SDD_HOME` without a warning.

### T036 finding: the job's status check after a stage (9 Dec 2026)

- **What happened (Observed by the coordinator in the cloud logs):** F-021's spec stage reached its
  gate, then `sdd status --json` exited 1 in the job. The job crashed before it wrote its outcome,
  Cloud Run's one retry ran the whole stage again, which crashed the same way, and the lease stayed
  `running` with nothing in the bucket to pull.
- **Cause (Observed in a reproduction on the laptop; Inferred for F-021, whose error output was
  not logged):** the job receives other features' state without their worktree (it names a laptop
  folder), and the driver's `run_state` reads `s["worktree"]` for every started feature, so
  `sdd status` stopped with `KeyError: 'worktree'`. F-018 was started on the laptop. The phase 1
  probe and the tests had no other started feature.
- **Fix, in the module only (the driver is human-owned):** on arrival in the job, each other
  feature's state names the worktree folder that feature would have there, which does not exist,
  so the driver reads it as having no run state (`state_archive.context_state_for_job`). The
  archive itself still names no laptop folder.
- **If the status still cannot be read**, the job prints the status call's own error output to
  its log, and the outcome is `failed` at the step `status check (<the error's last line>)`. That
  is a classified result: the work is committed and uploaded, the lease is left `held`, the job
  exits 0, and the stage is not retried (FR-31's retry skips it), because the stage may have
  finished. `pull` then reads the feature's status on the laptop. **ASSUMPTION:** a `failed`
  result with this step is the right one of FR-29's kinds; FR-29 has no kind for "the stage ran
  but its status is unknown".
- **Still open:** any other fault after a stage has run (an upload or bundle failure, say) is an
  infrastructure fault, so Cloud Run's retry still runs the whole stage again.

### T021, T022: how a result is classified

- **Limit messages:** only the ones seen or found, never guessed. "Credit balance is too low" was
  seen in the phase 1 probe; "usage limit reached", "usage credit limit reached", "spend limit
  reached", "you have reached your weekly usage limit" and the API's `rate_limit_error` are in the
  pinned Claude Code 2.1.334 binary (`strings /usr/local/bin/claude` in the image, 8 Dec 2026).
- **A limit message counts only when the stage did not reach a gate.** A spec, plan or pack can
  talk about limits; the stage still finished.
- **A stop note comes before a usage limit**, because it asks a person to decide, while a limit
  alone could simply be run again later.
- **A driver that ends at neither a gate nor a failed step** (for example still `approved spec`)
  is an infrastructure error: the stage did not run, so nothing is uploaded and Cloud Run's one
  retry starts again from the same inputs (FR-30).
- **The stub Spec Kit now passes the manual gates** to `sdd gate`, as the real workflow does (the
  probe's log shows them). Without them its plan pack approved itself.

### T023, T024: when the stage is retried

- **[NEEDS CLARIFICATION, answered by a PROPOSAL]** Plan section 6, step 9 retries "if at least the
  class's minimum time remains", but no minimum is defined anywhere (spec FR-31 says "enough of its
  time"). PROPOSAL, adding no new number: retry only when the time left in the task is at least the
  time the first try took, since `sdd retry` repeats at most that work. The owner may set a fixed
  minimum instead; it would be one setting per class in `sdd-cloud.yaml`.
- **Only `failed at <step>` is retried.** `stopped` waits for a person, and a usage limit would hit
  the same limit.
- **Cloud Run does not tell a task its timeout**, so Terraform passes the job's own timeout as
  `SDD_TASK_TIMEOUT` (Cloud Run's form, for example `86400s`). Without it the job never retries.
- **FR-32, second attempt:** if attempt 1 already wrote the run's result and died before moving the
  lease, attempt 2 does not run the stage again; it moves the lease to `held`, naming attempt 1.
  The test that attempt 2 writes under its own number after a crash passed before T024: phase 1
  already did that (T017), and the test now guards it.

### T025, T026: merging refs before the stage

- **A ref is a local branch** of the laptop repository. `run` puts it in the bundle, so the job
  merges `origin/<ref>` with `--no-ff`. A remote-only name or a commit ID is refused, because the
  bundle carries branches.
- **The feature must have started**: before `sdd start` there is no feature branch to merge into.
- **`stop` (the default):** on a conflict the merge is aborted, no stage runs, the feature goes
  back as it arrived, and the result is `merge-conflict` with the conflicting files listed.
- **`builder`** needs a rejected gate (the revise round is what resolves the conflict) and one ref
  (one merge can be in progress at a time). The job adds the conflicting files to the rejection's
  comment in `.sdd/approvals/<feature>/<gate>.json`, which the driver already writes into the
  feedback file the revise step reads, so `tools/sdd.py` is not changed. After the stage, the merge
  is committed only if no file still has a conflict marker; otherwise the feature goes back as it
  arrived and the result is `merge-conflict`.
- **Conflict markers** are lines starting with seven `<` or seven `>` and a space. A bare `=======`
  is not counted: it is also a Markdown heading underline, and a real conflict always has the
  other two.

### T027, T028: keeping secrets out of the outputs

- **What is removed:** the value of `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` (the modes
  that read a secret; Vertex has none) is replaced by `[redacted: <name>]` in `log.txt`,
  `audit.jsonl` and every text field of the outcome (`manifest.json`). The plan's "outcome file"
  is the attempt's `manifest.json`: phase 1 put the outcome's fields there.
- **What is scanned:** the commits since the input head (the base commit when the feature had not
  started), taken from the bundle about to be uploaded, and the files inside the state archive
  (`gitleaks dir --max-archive-depth 1`; Observed with gitleaks 8.30.1 that it reads a `.tar.gz`'s
  members, and that without the flag it does not).
- **PROPOSAL (beyond the plan's wording):** the commits and the archive are also searched for the
  credential's own value, recorded as rule `claude-credential`. They cannot be redacted, and
  gitleaks has no rule for every credential's shape, so without this an OAuth token committed by
  the agent could reach the bucket. Spec FR-34 asks that the value be in no uploaded file.
- **The stage cannot turn the scan off:** the config comes from the base commit's `.gitleaks.toml`
  (gitleaks' default rules if there is none), the commits are scanned in a bare clone of the bundle
  (no work tree, so no `.gitleaks.toml` or `.gitleaksignore` the stage wrote is read),
  `--ignore-gitleaks-allow` drops inline allow comments, and `--gitleaks-ignore-path` points at the
  job's own empty folder.
- **A finding:** all five outputs go to `quarantine/<run-id>/attempt-<n>/` instead of the attempt
  folder, the result is `secret-found`, its detail says where the stage itself got to and names each
  finding (rule, file, commit; never the secret), `result.json` names the result and the folder, and
  the lease is `held`. `pull` then refuses and changes nothing on the laptop. Giving the feature
  back without its outputs is T033/T034's lease commands; `status` listing it first is T042/T043.
- **A scan that cannot run** (no gitleaks, an unreadable bundle) is an infrastructure error:
  nothing unscanned is uploaded, and Cloud Run's one retry starts again.
- **`result.json` now also records** `result` and `outputs` (the folder). `pull` still reads only
  `attempt` for any other result, so results written by the phase 1 image still pull.

### T029, T030: the commit guard

- **The hooks path is absolute**, to the `hooks` folder of the module that ran `run`. The plan's
  relative `tools/sdd-cloud/hooks` is read from inside the feature worktree, which has that folder
  only if the feature branched after the module was merged into the base branch. Without it git
  runs no hook and says nothing, so the guard would silently be off.
- **The hook asks the lease copy** (`.sdd/cloud/leases/<feature>.json` in the main checkout), not
  just the hooks path, so a hooks path left behind never blocks a feature the laptop owns again.
  It uses the driver's own refusal text ("held by the cloud. Bring it back first: sdd-cloud pull").
- **Per-worktree settings must be on.** Observed on git 2.50.1: `git config --worktree` is refused
  without `extensions.worktreeConfig`, and works with it on a format-0 repository. The product
  repository has it on (plan D14). `run` refuses, before committing or uploading, when it is off,
  and names the one command that turns it on; it does not change the repository's settings
  itself. **Note for the owner:** a fresh `git clone` does not copy this setting, so a probe clone
  like phase 1's needs that command once before `run` on a feature that has started.
- **Before `start`** the laptop has no worktree, so `run` sets no guard; `pull` creates the
  worktree without one. `pull` removes the guard only after the branch and state are back; a
  `secret-found` refusal leaves it on, since the cloud still holds the feature.
- `git commit --no-verify` skips any hook. The guard is for people and laptop scripts
  (`snapshot-all.sh`, K8); agents cannot commit at all (`git commit` is denied in `agent.env`).

### T061, T062: laptop-only scripts

**Does a deny rule in the job user's settings apply alongside the repository's settings?** Read on
8 Dec 2026 (through a page-reading helper; quotes as it returned them):

- **Source** (https://code.claude.com/docs/en/settings): the user scope's file is
  `~/.claude/settings.json`, used "in every project on this machine"; for list keys such as
  `permissions.deny`, "Claude Code combines the lists instead of picking one". So the job user's
  deny list is added to the repository's `.claude/settings.json` lists, not replaced by them.
- **Source** (https://code.claude.com/docs/en/permissions): "Rules are evaluated in order: deny,
  then ask, then allow." and "An allow rule can't carve an exception out of a deny rule." So the
  repository's allow rules, and `agent.env`'s `--allowedTools 'Bash(npm run *)'`, do not undo it.
  **Inferred** for the command-line case: the page's verbatim text read does not name
  `--allowedTools` against a user-level deny; the helper's summary of a later section says a tool
  denied at any level cannot be allowed by another.
- **Source** (same page): "A `*` can go anywhere in the rule", so `Bash(npm run test:e2e:shots-*)`
  covers every script whose name starts `test:e2e:shots-`.

Choices:

- **An empty list leaves the user settings alone:** no file is written. Since 8 Dec 2026 the
  product's list is empty (Q13), so this is the case that runs.
- **Pending steps are the package.json scripts that match a pattern**, read from the feature
  worktree after the stage, so each is a command the owner can run (`npm run <script>`). A pattern
  that matches no script adds nothing: there is nothing to run.
- **Every outcome lists them**, whatever the stage: spec FR-58 does not narrow it to stages that
  change screens.
- **Not run: T062's check in the built image** that an agent's call to a listed script is refused.
  Only Claude Code itself applies the deny rule, and it needs a credential to start a session, which
  the builder does not have. The tests show the rule is written where the pages above say it
  applies. With the list empty since 8 Dec 2026 (Q13) the rule is not used; whoever lists a script
  again should check it once in a job.

### T031, T032: `decide`, `records` and the agent session

- **Source** (https://code.claude.com/docs/en/env-vars, read 8 Dec 2026 through a page-reading
  helper): `CLAUDECODE` is "Set to `1` in subprocesses Claude Code spawns", listing the Bash and
  PowerShell tools, tmux sessions, hook commands, status line commands and stdio MCP server
  subprocesses. `agent_context.py` treats `CLAUDECODE=1` as an agent session.
- **What `decide` checks in an agent session** (FR-47): `--by claude-coordinator`; DLG-001 names
  that login and has not expired (`sdd_governed.delegated_agent`, loaded from beside the driver);
  DLG-001's `features_named` holds the feature; the gate is not the constitution's (DLG-001:
  "Constitution amendments" are not delegated). All are checked before anything is pulled.
  **Not checked by the command:** the other kinds of change DLG-001 does not delegate (security
  controls, data handling, residency, cost). A command cannot tell them from a gate name; the
  coordinator must leave those decisions to the owner (phase 4's prompt says so, T048).
- **`decide` passes `--by` and `-m` to the driver unchanged** and leaves the identity rules to
  `sdd approve` (for example a governed repository asks a person for their login). The next stage
  is queued with `run`, recorded as started by the `--by` login.
- **`records`** uses the laptop's git identity (the worktree's), commits only the record files
  (other uncommitted edits in the worktree are left as they are), and refuses before copying if
  any file matches no destination or a destination leaves the worktree. Each file goes by the
  first `records` rule whose `match` fits its name. The product's `records` list is still empty:
  the owner names the folders (plan section 3).

### T033, T034: `audit` and the lease commands

- **`audit`** reads `.sdd/audit.jsonl` and every `.sdd/audit.d/*.jsonl` and prints one JSON line per
  event, by time, for every feature or one. The driver, the job and the lease commands all write
  `at` in UTC in the same form, so the text sorts as time. A line that is not JSON is named (file
  and line) rather than skipped, so the trail never silently loses an event.
- **The owner's lease commands log to `.sdd/audit.d/laptop.jsonl`** (who, from the laptop's git
  identity; the run; the state), so the driver's own `audit.jsonl` is never written by sdd-cloud.
- **`lease break`** (PROPOSAL for which states, since plan section 5.2 shows only `failed`):
  `held` and `failed` leases can be broken; `running` only once Cloud Run says the execution has
  ended (the lease moves to `failed`, then is deleted); `queued` is refused with "cancel it
  first", since a job may still start it. Without a terminal to ask (an agent, a script) the
  answer is no: there is no `--yes`. A held run that found a secret (T028) is given back this way.
- **The job records its Cloud Run job's name** (`CLOUD_RUN_JOB`, which Cloud Run sets in every
  task; verification-notes.md T018/T019) in the lease beside the execution name, so the laptop
  knows which job to ask. Without it, `lease break` and `cancel` refuse rather than guess.
- **`cancel`**: a queued run moves to `held` with nothing sent to Cloud Run; a running run's
  execution is cancelled by its full name, then the lease moves to `held`. `pull` of a held run
  with no result gives the feature back with "nothing came back". If a job starts after its run
  was cancelled, it finds the lease `held`, not `queued`, and stops with an infrastructure error.
- **`hold`** is the object `features/<feature>/hold.json` in the bucket, so the dispatcher (phase
  3, `run --ready`) and the coordinator job (phase 4b) can read it too. In phase 2 only `decide`
  queues a next stage by itself, so it is the one command that honours the hold: it records the
  decision and queues nothing. A plain `run` by the owner still runs.

### T035: the light job and regional logs

- **One job definition for both classes.** `google_cloud_run_v2_job.step` now has one instance per
  class (`heavy`, `light`), so the two jobs cannot drift apart (ADR-SDDC-06's drawback). A `moved`
  block keeps phase 1's job (`step[0]`) as `step["heavy"]`. **For the owner's next plan:** it should
  show `sdd-step` as moved, `sdd-step-light` and the three logging resources to add, and nothing
  to destroy (Inferred: the mock provider cannot test a move against real state). The output
  `step_job` became `step_jobs` (by class); nothing read the old one.
- **New required variable `log_retention_days`**, like the other retention numbers: the plan sets
  none. The owner adds it to `owner.tfvars` before the next plan (the example file has it).
- **Sources** for logging.tf (read 9 Dec 2026 through a page-reading helper):
  - a project exclusion applies to the `_Default` sink only: "Manages a logging exclusion in a
    project's _Default log sink"
    (https://github.com/hashicorp/terraform-provider-google/blob/main/website/docs/r/logging_project_exclusion.html.markdown);
  - a sink to a log bucket in the same project needs no grant: "When the destination is a log
    bucket in the same project as the sink, the sink is automatically authorized."
    (https://docs.cloud.google.com/logging/docs/export/configure_export_v2);
  - the resource types are `cloud_run_job` and `build`
    (https://docs.cloud.google.com/logging/docs/api/v2/resource-list).
- **The filter takes every Cloud Run job and every build in the project**, not only names starting
  `sdd-`: the project is sdd-cloud's own, and more logs kept in Australia is the safe side. The
  exclusion waits for the sink (`depends_on`), so no log is dropped in between.
- **No `build.tf` in T035.** The Cloud Build settings from T008 that keep staging and logs in
  Australia are a regional build and a staging folder in the state bucket (the owner's
  `sdd-cloud image build`, T064) and logs to Cloud Logging only (`image/cloudbuild.yaml`, T004);
  phase 1 has them. What was missing is that build logs still landed in the global `_Default`
  bucket; the sink and exclusion above now take them. `build.tf` comes with T055's optional trigger.
- **Not done, open for the owner:** the build's source archives under `build/source/` in the
  state bucket have no lifecycle rule of their own; they are kept until deleted by hand.

### T071, T072: the laptop picture check at the pr gate

- **No new library (the builder's choice, 9 Dec 2026).** T072 offered Pillow with an ADR (spec Q9)
  or a comparison with no new library. The owner asked, through the coordinator, that phase 2's
  builder tasks go on without stopping to ask ("do not ask me for permission like allow once, I
  give permissions to continue through what is needed for phase 2 completion", 8 Dec), and an ADR
  needs the owner's signature, so the builder chose the option that needs none. `png.py` reads and
  writes PNG with Python's own `zlib`: 8 bits per channel, grey, RGB or with alpha, no interlace.
  Playwright's screenshots are that form (Observed: two phase 1 pictures are 8-bit RGB, not
  interlaced, and use all five row filters). A larger picture takes about 3 s to read on this
  laptop (Observed, 1280x3157 under load), so a check of a few dozen pictures takes minutes.
- **Which pictures:** the PNG files the feature's commits added or changed since it left the base
  branch. Those are the cloud's pictures; they are compared with what the laptop's run writes to
  the same paths. The same rule decides "a feature that changes a screen" for the `pull` reminder.
- **Which scripts:** every package.json script named `test:e2e:shots-*` (the owner screenshot
  scripts, spec R18), or only those given with `--script`.
- **The comparison** follows T020 part B: a pixel differs beyond noise when a colour channel
  differs by more than 32; an area only one picture has counts as changed; the box is the area
  holding the differences beyond noise. A sheet (laptop | cloud | differences in red) is written
  only for a pair that differs beyond noise or in size.
- **Where:** the table `.sdd/review/<feature>/pictures-check.md` and the sheets under
  `.sdd/review/<feature>/pictures-check/`, beside the pr gate's pack. `.sdd/` is not in git, so
  the worktree is unchanged. The driver's pack does not link the table (the driver is not this
  module's to change); the person reads both.
- **The worktree must be clean first** (paths in `snapshot_exclude` aside), so it can be put back
  exactly: afterwards changed files are checked out again and new untracked files removed. Files
  git ignores (for example `node_modules/`, `test-results/`) are left alone.
- **Checked against phase 1's numbers (Observed, 9 Dec 2026):** on the phase 1 pair
  `register-duplicate-warning.dark.png` this module gives 78.54% changed, 3.29% beyond noise and box
  (27, 34, 1236, 1049), the same as the Pillow comparison. Where the sizes differ it counts the rows
  only one picture has as beyond noise, so `register-stakeholder-list.light.png` (1280x3201 against
  1280x3157) gives 7.85% beyond noise and a box down to row 3201, where phase 1 gave 6.55%: a size
  difference is a real difference. One pair took 2.5 to 6 seconds to read and compare.

## Phase 1

### How the checks run on this laptop

| Check | Command | Why it differs from tasks.md |
|---|---|---|
| build | `uv run --python 3.11 python -m compileall -q tools/sdd-cloud` | The laptop's `python3` is 3.9; the module needs 3.10 or later, like `tools/sdd.py`. |
| test | `uv run --python 3.11 --with pytest --with pyyaml --with google-cloud-storage==3.17.3 --with google-cloud-run==0.16.3 pytest tools/sdd-cloud/tests -q` | The settings file is YAML, read with PyYAML, which the driver already uses. The Google libraries are the launcher's pins (T019). |
| lint, type check | `terraform fmt -check -recursive`, `terraform validate` in `tools/sdd-cloud/terraform` | From T013; nothing to check before it. |
| security scan | `gitleaks dir tools/sdd-cloud` and `gitleaks git --log-opts="<task commit>^!"` | As tasks.md. |

### T019: the Google Cloud libraries (ADR-SDDC-05)

| Package | Version | Licence | Used for |
|---|---|---|---|
| `google-cloud-storage` | 3.17.3 | Apache-2.0 | the object store, with generation preconditions |
| `google-cloud-run` | 0.16.3 | Apache-2.0 | executing jobs with overrides, listing and cancelling executions |

Versions and licences read from PyPI on 8 Dec 2026 (Observed). They are pinned in
`sdd-cloud.py`'s inline metadata and imported only in `sdd_cloud/backends/gcp.py`. The project and
bucket come from `SDD_CLOUD_PROJECT` and `SDD_CLOUD_BUCKET`. The contract suite runs against a fake
bucket with Cloud Storage's precondition rules every time, and against the owner's bucket only when
`SDD_CLOUD_TEST_BUCKET` is set (T020).

### T018: what the phase 1 round trip does and leaves for later

- **Settings travel in the input manifest.** `run` reads `sdd-cloud.yaml` on the laptop and writes
  the values the job needs (base branch, driver path, manifest, exclusions, kept files,
  `laptop_only`) into the input manifest, so the job never reads a settings file from the
  restored commit.
- **Commit author.** The job's commits use the laptop's `git config user.name` and `user.email`,
  carried in the input manifest. No new identity is invented.
- **Driver interpreter.** The job runs the driver with its own Python (`sys.executable`). In the
  image that Python must have PyYAML; T020's in-image run settles how (uv cache or package).
- **Not in phase 1, by design:** finding a local `sdd` process on the feature (`run` relies on the
  driver's status for now; plan step 1), the commit guard (T029, T030), the queue and dispatcher
  (phase 2, so the lease's `priority` is empty), outcome classification (step 10), the secret scan
  of outputs (step 12), progress and checkpoints (step 6) and merge refs (step 7).
- **Driver copy.** A repository without `tools/sdd.py` uses the image's pinned copy
  (`SDD_PACKAGE_DIR`, default `/opt/sdd-cloud/sdd-package`); the outcome records the path and its
  SHA-256.

### T004: how the image installs its tools

- **Claude Code install method:** the release binary for the image's platform, downloaded from
  `https://downloads.claude.ai/claude-code-releases/<version>/<platform>/claude` and checked against
  the SHA-256 in that release's `manifest.json` (Observed for 2.1.334, `linux-x64` and
  `linux-arm64`, 8 Dec 2026). The checksums are written in the Dockerfile, so a changed download
  fails the build. No piped install script. Source: https://code.claude.com/docs/en/setup
  (sections on installing a specific version and on binary integrity).
- **Turning off updates and non-essential traffic:** `DISABLE_UPDATES=1` (blocks every update,
  manual ones included; the page describes it for pinned builds) and
  `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` (also turns off telemetry and error reports).
  `DISABLE_AUTOUPDATER=1` stops only background updates, so the image uses `DISABLE_UPDATES`.
  Source: https://code.claude.com/docs/en/env-vars (read 8 Dec 2026 by the delegated research
  agent; see `docs/verification-notes.md`).
- **Other pins:** base `node:24.18.0-bookworm` and `ghcr.io/astral-sh/uv:0.9.18` by digest (Observed
  with `docker buildx imagetools inspect`); gitleaks 8.30.1 checked against the release's
  `gitleaks_8.30.1_checksums.txt`; Spec Kit from tag `v0.12.11` (Observed with `git ls-remote`).
- **bicep** (`image_extra_tools`) is not in the phase 1 image: the plan names no version to pin.
  `npm run test:infra` cannot run in a job until it is added.
- **Platform:** Cloud Build builds amd64, the platform Cloud Run runs. A laptop build on Apple
  silicon is arm64; the Dockerfile picks the checksum for the platform it builds.
- **One hook test may fail (owner decision, 8 Dec 2026).** `governance/scripts/test_hooks.py`
  `GuardBashTests.test_an_agent_cannot_record_a_gate_decision` fails on the laptop and in the image
  (Observed). It expects the hook to block `sdd approve`, `reject` and `merge`. The owner relaxed
  `.claude/hooks/guard_bash.py` for the overnight catch-up (218a15d6) and DLG-001 (12f6da40), and
  the test was not changed. Both files are human-owned. The owner chose "allow that one test": the
  self-test runs `image/run_hook_tests.py`, where every other hook test must pass and this one may
  fail with a warning. The runner also refuses an allowed name that matches no test. When the
  owner restores the hook rule, the runner prints that the allowance can go; remove it from
  `self-test.sh` then. This changes T004's "passes `test_hooks.py`" check for the phase 1 image
  only. A person re-approves it at the code gate.
- **Image secret scan allows named vendor files (owner decision, 8 Dec 2026).** With gitleaks'
  default rules, `gitleaks dir` over the arm64 laptop image found 13 `generic-api-key` matches,
  all in vendor files (Observed). Nine are in six C headers under `/usr/include` and
  `/usr/local/include/node`. The others are in Perl's `CORE/cop.h`, Mercurial's `crecord.py`, and
  (twice) the `key` in Chromium's `reading_mode_gdocs_helper_manifest.json`. That key is an RSA private
  key (PKCS#8), and Chromium ships the same one in every build. None of the 13 is in sdd-cloud's
  folders, `/home`, `/work` or `/etc`. The owner chose "allow those vendor paths":
  `image/gitleaks-image.toml` keeps every default rule and turns off only `generic-api-key`, only
  for those paths. `tests/test_image_gitleaks_config.py` shows that a key in an ordinary file, or
  in another Chromium file, is still found. This changes T004's "`gitleaks dir /` finds nothing"
  check to "finds nothing outside the allowed vendor files"; a person re-approves it at the code
  gate. The amd64 image Cloud Build makes may match other vendor files; its self-test would then
  fail and name them. While diagnosing this, a command printed the Chromium key's bytes into the
  builder's session; the key is public vendor content and was not written anywhere.

### T063, T064: the owner's image build command

- **Asked by the owner, 8 Dec 2026:** "can you add these commands all into one executable CI
  pipeline file so I can repeat the build when there are changes to image in future?", then "One
  command I run (Recommended)" and "Pipeline plans, I apply (Recommended)". So there is no GitHub
  Actions workflow and no build trigger (T055 stays in phase 5), and the command never applies.
- **Project and bucket** come only from `SDD_CLOUD_PROJECT` and `SDD_CLOUD_BUCKET`, as for `run`
  and `pull`. `sdd-cloud.yaml` holds no project or bucket (spec Q3), only the region.
- **How the digest is read:** `gcloud builds submit --async` prints only the build ID; `gcloud
  builds log --stream` shows the build; `gcloud builds describe` gives the result as JSON. Parsing
  the synchronous submit instead would mix the build log with the result. If the log cannot be
  followed, the command reads the build every 15 seconds until it finishes (at most 2 hours 10
  minutes, the build's own timeout plus 10 minutes).
- **Printed commands are shell-quoted** (`'--format=value(id)'`), so the owner can paste them from
  `--dry-run`.
- **`.gcloudignore`:** gcloud reads the root `.gitignore` it includes but never the `.gitignore`
  files in subfolders, so the Terraform entries are repeated. `gcloud meta list-files-for-upload .`
  (local, read-only) listed 4,637 files on 8 Dec 2026 with `.terraform/` present, none of them
  under `.terraform/` or ending in `.tfvars` or `.tfstate` (Observed).
- **Also changed:** `sdd-cloud.yaml` errors (for example a region outside Australia) now print as a
  refusal for every command instead of a Python traceback.

### T067, T068: the repository's Claude Code settings in the job

- **Found by the phase 1 probe** (part C, 8 Dec 2026): both stages logged "Ignoring 17
  permissions.allow entries from .claude/settings.json: this workspace has not been trusted", and
  the specify agent then did by hand what `create-new-feature.sh` would have done.
- **Observed in the image** (Claude Code 2.1.334, no credential): the warning prints before
  "Not logged in", so the check costs nothing. Started in a git worktree, Claude Code names the
  main repository's path. Trusting that exact path in `~/.claude.json` removes the warning;
  trusting only the worktree, or the parent folder `/work`, does not.
- **Observed on the laptop:** `~/.claude.json` has `hasTrustDialogAccepted: true` for the main
  checkout. So the job doing the same for the repository it restored is FR-05 as written ("apply
  inside it exactly as on the laptop"). It changes no requirement and no ADR.
- **What the job does** (entrypoint step 5, `sdd_cloud/claude_settings.py`): it trusts exactly
  the restored repository in the job user's own `~/.claude.json`, keeping what the file already
  holds. Then it starts Claude Code once with every credential removed, and stops with an
  infrastructure error if the warning appears. It adds no allow entry and uses no bypass mode.
- **The image's self-test** runs the same check with the pinned Claude Code, in a throwaway home:
  untrusted must warn (so a new Claude Code that words the warning differently fails the build
  rather than passing the check silently), and trusted must not. Observed passing on 8 Dec 2026
  with the new code mounted into the T004 image. The cloud image needs a rebuild: the owner runs
  `sdd-cloud image build` and applies.

### T073, T074: what the agent's python3 can import

- **Found by the phase 1 rerun** (part C, 8 Dec 2026): the plan stage logged "PyYAML isn't
  installed here" and could not run the residency and Graph-scope checks.
- **Observed:** the agent's `python3` in the image is Debian's `/usr/bin/python3` 3.11.2, with no
  PyYAML; only sdd-cloud's own environment has it, and that stays off the agent's `PATH`
  (ADR-SDDC-05). The laptop's `python3` (`/usr/bin/python3`, 3.9.6, also what a login shell finds)
  has PyYAML 6.0.3 and no `jsonschema`; Homebrew's `python3` has neither.
- **Which imports matter:** outside the standard library, the governance scripts import `yaml`
  (five scripts; `check_gate.py` inside a `try`, with its own reader as a fallback) and `jsonschema`
  (`check_registers.py` only). The Claude Code hooks import nothing outside it. So the image gets
  `python3-yaml` and not `python3-jsonschema`: the job then runs these checks as the laptop does,
  and `check_registers.py` fails in both places. That laptop gap belongs to the product
  repository, not to sdd-cloud.
- **Why a general check, not only `import yaml`:** the defect is "a check that runs on the laptop
  fails in a job because a module is missing". `image/check_agent_python.py` reads every import in
  the image's copy of `governance/scripts/` and `.claude/hooks/` and asks the agent's `python3`
  to find each one, so a module a later script adds fails the image build instead of a stage. An
  import inside a `try` still counts, because the laptop has the module.
- **Red, then green:** the check, mounted into the image built at `f39c88d2`, reported
  `missing: yaml` and exited 1 (Observed). The rebuilt image's self-test result is in
  phase1-evidence.md.
- **Decision record:** `python3-yaml` is a new image dependency (spec Q9), so ADR-SDDC-07 records
  the change and is marked for signing again; plan section 11 lists the package.

### T014: choices in the phase 1 Terraform

- **Provider pin:** `hashicorp/google` `8.12.0`, the newest release on the Terraform registry on
  8 Dec 2026 (Observed). **PROPOSAL** for the owner to confirm at the phase 1 review; the plan asks
  for a pin but names no version. The lock file holds the laptop's checksum and the registry's
  checksums for every platform.
- **Image name:** `<region>-docker.pkg.dev/<project>/sdd/sdd-cloud@<digest>`. The plan names the
  repository `sdd` but not the image; T004's build pushes the same name.
- **Retention:** the plan gives no numbers for `noncurrent_days`, `run_retention_days`,
  `event_retention_days` or `image_keep`, so they are required variables. The example file's zeros
  are refused by the checks until the owner chooses. **Owner decision, 8 Dec 2026:** "7 / 30 / 30 /
  5 (Recommended)", that is `noncurrent_days = 7`, `run_retention_days = 30`,
  `event_retention_days = 30` and `image_keep = 5`. The owner set them in `owner.tfvars`. They are
  policy values, not project values, so they may be written in the repository.
- **Run retention rule:** Cloud Storage lifecycle rules take no wildcards, so "delete
  `features/*/runs/` after `run_retention_days`" (plan section 10.1) is a rule on the prefix
  `features/` and the file names a run writes (plan section 5.1). A new file name in a run folder
  must be added to `run_file_names` in `storage.tf`.
- **Phase 1 only:** one job (`sdd-step`) and one identity (`sdd-agent`), as T014 lists. The light,
  coordinate, dispatch and nightly jobs, the launcher role, Scheduler and the log routing come in
  later tasks.
- **Deletion protection:** Cloud Run jobs keep the provider's default (protected), so
  `terraform destroy` needs `deletion_protection = false` set first.
- **Mock identity in the tests:** the mock provider invents a random `member` for the service
  account, which the provider's IAM resources refuse, so the test file sets a synthetic one.

### T016: which stage an action runs

`stage_classes` in `sdd-cloud.yaml` names stages, but `sdd status` gives a status and a gate or
step. `actions.py` joins them:

- `ready` runs `specify`. An approved gate runs the stage after it, in the order of the steps in
  the workflows (Observed in `workflows/sdd-feature-governed.yml`, `sdd-constitution.yml` and
  `sdd-replan.yml`): spec → `plan`, plan → `tasks`, tasks → `implement`, pr, constitution and
  replan → `finish`. After the convergence gate comes the second build round
  (`round2`), which the file names `convergence`. **ASSUMPTION:** that is what `convergence`
  in the heavy class means.
- A rejected gate runs `revise:<gate>`. A failed step runs `retry:<step>`.
- A stage in neither class is refused with a message that says to add it to the file. Nothing is
  guessed. With today's file that refuses `revise:convergence`, `revise:constitution`,
  `revise:replan`, and a retry of any step other than implement, verify, fix and converge (for
  example `reverify` or the round-two steps `implement-2` to `converge-2`).
  **PROPOSAL for the owner:** add `revise:convergence` and the round-two retries to `heavy`, and
  `retry:reverify` to `heavy`, if those should run in the cloud. The file is the plan's (section
  3), so the builder has not changed it.

### T001: the "region-free file" in the task

The plan's `sdd-cloud.yaml` (plan section 3) has no region key, but T001 asks that "a
region-free file" be refused. Read as: the settings file names the region, and the module refuses
a file with no region or with a region outside Australia (spec NFR-05: the module checks Google
regions itself). `region` is therefore a required key in `sdd-cloud.yaml`. The project ID and the
bucket name are not in it: they are the owner's values (spec Q3) and reach the command line from
the environment (T019).
