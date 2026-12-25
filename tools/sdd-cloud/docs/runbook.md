# sdd-cloud runbook

How to set up, run, repair and remove sdd-cloud (tasks T057; spec NFR-15). Each procedure says when to use it, the steps, how to check the result, and how to undo it, in words.

**Status (18 Dec 2026):**
- **Followed and Observed:**
  - set up steps 1 to 7 here, which were phase 1's steps 1 to 6 (the owner's run of 8 Dec 2026; `docs/phase1-evidence.md`, part D);
  - the credential mode switch (section 8, 8 Dec 2026);
  - building and deploying the image (section 3, 18 Dec 2026);
  - restoring an earlier version (section 6, 18 Dec 2026), on a scratch object: the restore gave back `version one`, and the scratch object was then removed with its versions.
- **Section 5:** its release step was tried on 18 Dec 2026, and correctly refused because the run was still going.
- **Read, not followed:** sections 2, 4 and 7. Following them would change the live setup. The owner read them on 18 Dec 2026, which closed T057 as the owner changed it that day. Section 4 is followed in T134, under the sample repository's own prefix.
- **Section 9 (phase 6, written 19 Dec 2026, T132):** not followed yet. The owner follows it in T134, on the sample repository. Its steps are the ones `tests/test_phase6_end_to_end.py` (T133) takes with the folder bucket and the stand-in Claude.
- **Section 10 (phase 7, written 19 Dec 2026, T148 and T172):** not followed yet. The owner follows it in T174, on the sample repository. Sections 10.3 to 10.7 are the steps `tests/test_phase7_end_to_end.py` (T173, T171) takes with the folder bucket and the stand-in Claude.

## Before any procedure

- Values in `<angle brackets>` are yours. They stay out of git and out of this file.
- There are two buckets:
  - `<terraform state bucket>`: made once by hand; it holds Terraform's state (ADR-SDDC-11);
  - `<state bucket>`: the module's own (`bucket_name` in `owner.tfvars`); it holds runs, leases, the queue and events.
- `sdd-cloud` below means `uv run tools/sdd-cloud/sdd-cloud.py`, run from the repository root, with these set:
  ```
  export SDD_CLOUD_PROJECT=<project> SDD_CLOUD_BUCKET=<state bucket>
  ```
- The laptop signs in to Google twice: once for `gcloud`, once for the Python libraries.
  ```
  gcloud auth login
  ```
  ```
  gcloud auth application-default login
  ```
- Terraform commands run from `tools/sdd-cloud/terraform`.

## 1. Set up from nothing

**When:** a new project, or after a tear down.

1. **Terraform's state bucket**, once, by hand:
   ```
   gcloud storage buckets create gs://<terraform state bucket> --project=<project> --location=australia-southeast1 --uniform-bucket-level-access --public-access-prevention
   ```
   ```
   gcloud storage buckets update gs://<terraform state bucket> --versioning
   ```
2. **Your settings:** copy `examples/owner.tfvars.example` to `owner.tfvars` and fill it in.
   - `image_digest` can stay a placeholder of the right form for now.
   - The retention values are your choice (yours since 8 Dec 2026: 7, 30, 30 and 5; `log_retention_days` 30).
   - `owner.tfvars` is ignored by git.
3. **First apply, without the jobs**, because the image and the secret's value do not exist yet (plan risk K9):
   ```
   terraform init -backend-config="bucket=<terraform state bucket>"
   ```
   ```
   terraform apply -var-file=owner.tfvars -var=create_jobs=false
   ```
4. **The credential's value:** section 2, "Add a value".
5. **The image:** section 3, steps 1 and 2. They write the digest into `owner.tfvars`.
6. **Second apply, with the jobs:**
   ```
   terraform apply -var-file=owner.tfvars
   ```
7. **Residency check**, which must say "Every location is in Australia":
   ```
   terraform show -json > /tmp/sdd-cloud-show.json
   ```
   ```
   python3 tests/check_locations.py /tmp/sdd-cloud-show.json
   ```
8. **The object store contract against the real bucket (T019)**, from the repository root:
   ```
   SDD_CLOUD_TEST_BUCKET=<state bucket> SDD_CLOUD_TEST_PROJECT=<project> uv run --python 3.11 --with pytest --with pyyaml --with google-cloud-storage==3.17.3 --with google-cloud-run==0.16.3 pytest tools/sdd-cloud/tests/test_gcp_contract.py -q
   ```
9. **The CPU quota (T080):** in the console's Quotas page, filter for Cloud Run CPU in `australia-southeast1` and read its value. Set `vcpu.max` in `sdd-cloud.yaml` to it (200 for this repository, spec Q29):
   - the dispatcher and the laptop then start a stage, a coordinator job or a gate suite only if the vCPU in use plus what it needs stays within `max`; the rest waits in the queue, and `sdd-cloud status` shows `vCPU: N of 200 in use`;
   - 9 vCPU stay free for a nightly run (8) and the dispatcher (1);
   - a gate suite needs `gate_suite.shards + 1` tasks at the heavy size: 72 vCPU with 8 shards;
   - the settings refuse a `train.max_cars` whose suites could never run together: 2 under 200.
   `vcpu.heavy` and `vcpu.light` must equal Terraform's `heavy_cpu` and `light_cpu` (8 and 2 unless `owner.tfvars` changes them).
10. **The nightly's base:** upload the base branch. Do it again whenever the base moves: the nightly tests the newest base in the bucket.
    ```
    sdd-cloud sync-base
    ```
11. **One stage:** run one feature's stage and bring it back. The dispatcher starts queued runs on its schedule.
    ```
    sdd-cloud run F-NNN
    ```
    ```
    sdd-cloud status
    ```
    ```
    sdd-cloud pull F-NNN
    ```

**Check:**
- `terraform plan -var-file=owner.tfvars -detailed-exitcode` exits 0 (nothing left to change).
- The residency check passes.
- The stage comes back with `pull`.

**Undo:** tear down (section 7).

## 2. Add or rotate the credential's value

**When:** at set up; when a token or key expires; and at once if the value may have leaked, for example after a `secret-found` result that turned out to be a real secret.

The secret is `sdd-claude-oauth-token` in `oauth_token` mode (yours since 8 Dec 2026), or `sdd-claude-api-key` in `api_key` mode. Vertex mode has no secret. The jobs read the newest version (`latest`) each time an execution starts. So a new value reaches every run that starts after you add it; a run already going keeps the value it started with.

**Add a value:**
1. Make the value.
   - For `oauth_token`: run `claude setup-token` on the laptop; it prints a token for your Claude subscription.
   - For `api_key`: make a key in the Anthropic Console.
2. Add it, typed or pasted on standard input, then Ctrl-D. It never goes into shell history or a file.
   ```
   gcloud secrets versions add sdd-claude-oauth-token --project=<project> --data-file=-
   ```

**Rotate a value:**
1. Find the version in use now: the highest enabled version number.
   ```
   gcloud secrets versions list sdd-claude-oauth-token --project=<project>
   ```
2. Add the new value, as in "Add a value".
3. Run one light stage and check that it signs in: it reaches its gate, and `sdd-cloud logs F-NNN` shows no sign-in error.
4. Disable the old version:
   ```
   gcloud secrets versions disable <old version number> --secret=sdd-claude-oauth-token --project=<project>
   ```
5. If the old value may have leaked, revoke it where it was issued as well (for an API key, the Anthropic Console). Disabling the version only stops the jobs reading it.

**Check:** `versions list` shows the new version enabled and the old one disabled.

**Undo:** if the new value fails, enable the old version again (`gcloud secrets versions enable`, with the same arguments as step 4) and disable the new one.

## 3. Build the image and deploy it

**When:**
- a file the image copies changes. The `COPY` lines in `tools/sdd-cloud/image/Dockerfile` list them: sdd-cloud's own code (`sdd_cloud/`, `job/`, `prompts/`), the image's scripts, `package.json` and `package-lock.json` (the warm npm cache), and the pinned driver package;
- or a note says "the image needs a rebuild".

Settings in `sdd-cloud.yaml` need no rebuild: the jobs read them from the run's checkout.

**Where to build from (0.2.2):** every file the image copies is engine code, and the `package.json` and lock
file it warms the npm cache and installs Playwright's Chromium from are the engine root's sample files, so the
one image a foundry runs is built from the engine checkout at a tagged version, not from a product. Run the
commands below in the engine checkout with `--tfvars` naming the foundry's values file (it lives in a product
checkout or anywhere outside git); a build from a product checkout still works and uses its own
`owner.tfvars`. Products follow the Playwright version the engine's package file pins.

1. **Preview:** prints every command, and runs and writes nothing.
   ```
   sdd-cloud image build --dry-run
   ```
2. **Build:**
   ```
   sdd-cloud image build
   ```
   - It refuses if a file the image copies is not committed, and prints the commit it builds.
   - It builds in Cloud Build in the Australian region.
   - It writes the new digest into the `image_digest` line of `owner.tfvars` (or the `--tfvars` file), printing the old and new values.
   - It runs `terraform plan`. It never applies.
3. **Deploy:** read the plan; it should change only each job's image. Then apply:
   ```
   terraform apply -var-file=owner.tfvars
   ```

**By hand, if the command cannot be used:** submit the build, read its digest, put it in `image_digest`, and apply.
```
gcloud builds submit --project=<project> --region=australia-southeast1 --gcs-source-staging-dir=gs://<state bucket>/build/source --config=tools/sdd-cloud/image/cloudbuild.yaml .
```
```
gcloud artifacts docker images describe australia-southeast1-docker.pkg.dev/<project>/sdd/sdd-cloud:build-<build ID> --format='value(image_summary.digest)'
```

With the optional build trigger on (`enable_build_trigger`, T055), pushing a tag that matches `build_trigger_tag` does step 2's build. Then set the digest by hand, and apply.

**Check:**
- `terraform plan -var-file=owner.tfvars -detailed-exitcode` exits 0.
- The job shows the new digest in its image:
  ```
  gcloud run jobs describe sdd-step --region=australia-southeast1 --project=<project>
  ```

**Undo:** put the old digest back in `image_digest` and apply. Step 2 printed it.
- The repository keeps only the newest `image_keep` images. Older digests are deleted, so an undo works only while the old image is among them.

## 4. Break a lease

**When:** `sdd-cloud status` lists a feature as `lease failed`, or a run is stuck and you want the feature back on the laptop. Breaking a lease gives the feature back with its branch as it was sent. Nothing from that run comes back; its outputs stay in the bucket.

1. Look first:
   ```
   sdd-cloud status
   ```
   ```
   sdd-cloud logs F-NNN
   ```
2. If the run is queued, or its execution is still running, cancel it first:
   ```
   sdd-cloud cancel F-NNN
   ```
   - The lease is then `held`. `sdd-cloud pull F-NNN` gives the feature back, and no break is needed.
   - `lease break` refuses a queued or running lease and says this.
3. Break the lease. It asks first, and only a person at a terminal can answer yes.
   ```
   sdd-cloud lease break F-NNN
   ```

**Check:**
- `sdd-cloud status` no longer lists the feature.
- `uv run tools/sdd.py status` shows it on the laptop, at the stage it was sent from.

**Undo:** none. To try the stage again, send it again: `sdd-cloud run F-NNN`.

## 5. Recover a failed run

**When:** `sdd-cloud status` lists the feature as needing action, or `sdd-cloud watch` printed a problem. `status` lists what needs action first, and each row ends with its next command. This table says what each one means.

| `status` shows | What happened | What to do |
|---|---|---|
| `lease failed` | The execution ended with no result, after Cloud Run's one retry. The dispatcher marks it, and the row's note says how the execution ended. | `sdd-cloud logs F-NNN` to see why, then break the lease (section 4). Send the stage again once the cause is fixed. |
| a problem, while `running` | An infrastructure error; Cloud Run is retrying. | Wait, with `sdd-cloud status`. If the lease is then `lease failed`, as above. |
| `failed at <step>` | A step of the stage failed. | `sdd-cloud pull F-NNN`, read the log, fix the cause, then `sdd-cloud run F-NNN`: it sends `retry:<step>`. |
| `stopped` | The agent stopped and wrote a stop note under `governance/stops/`. | `sdd-cloud pull F-NNN`, then read the note. A person decides; a restart needs a written decision (G10). |
| `usage-limit` | The Claude usage limit was reached. | `sdd-cloud pull F-NNN`, then `sdd-cloud run F-NNN` again once the limit resets. |
| `merge-conflict` | A branch named with `--merge` conflicted. | `sdd-cloud pull F-NNN`, resolve on the laptop, or send again with `--on-conflict builder` at a rejected gate. |
| `cancelled` | Someone cancelled the run. | `sdd-cloud pull F-NNN`. |
| `secret-found` | gitleaks found something in the run's outputs; they are held in `quarantine/<run ID>/`. | Read `quarantine/<run ID>/attempt-<n>/manifest.json`, which names each finding. Then see below. |
| `queued` for a long time | No slot is free, or the dispatcher is not running. | Check the dispatcher's executions (below). |

**A `secret-found` result:**
- **If every finding is a false positive:** release it. This asks first, and records who released it and why.
  ```
  sdd-cloud release-quarantine F-NNN --reason "<why none of the findings is a secret>"
  ```
- **If any finding is a real secret:**
  1. Break the lease (section 4).
  2. Rotate that secret (section 2).
  3. Delete the quarantined outputs for good, every version, because they hold the secret. This cannot be undone.
     ```
     gcloud storage rm --recursive --all-versions "gs://<state bucket>/quarantine/<run ID>/**"
     ```

**A run queued for a long time:** check that the dispatcher runs on its schedule (`dispatch_interval`):
```
gcloud run jobs executions list --job=sdd-dispatch --region=australia-southeast1 --project=<project> --limit=5
```

**Check:** `sdd-cloud status` no longer lists the feature as needing action.

**Undo:** not needed. Each step above leaves the feature on the laptop or sends it again.

## 6. Restore an object from an earlier version

**When:** an object in `<state bucket>` was overwritten or deleted by mistake, or by a lifecycle rule, and you need it back.

**How long they are kept:** the bucket is versioned. An overwritten or deleted object stays as an earlier version for `noncurrent_days` (yours: 7), then it is gone. A run's files, a gate suite's files and the laptop's driver state snapshots (`state/…`, phase 6) are deleted `run_retention_days` after they were written; events after `event_retention_days`. Each `sync-base`, `run` and `land` writes the newest snapshot again, so it goes only after that long without a sync. Then the starter starts nothing until the next `sync-base`, and its report says so.

**What may be restored:**
- **Safe:** a run's input or attempt folder (`features/F-NNN/runs/<run ID>/…`), an event (`events/…`), a draft or decision (`features/F-NNN/drafts/…`, `features/F-NNN/decisions/…`), a gate suite's files (`gate-suite/…`), and a base bundle (`base/…`).
- **Never restore:**
  - a lease (`features/F-NNN/lease.json`): use section 4 instead. An old lease could hand one feature to two places;
  - a queue entry (`queue/…`): send the run again instead;
  - the dispatcher's settings: `run`, `intake`, `sync-base` and `land` write them each time;
  - a driver state snapshot (`state/…`): run `sdd-cloud sync-base` instead, which sends the laptop's state as it is now.
- **Restore a whole folder, never one file of it.** Each folder's `manifest.json` holds the SHA-256 of its files, and `pull` checks them.

1. List the object's versions. Each version's URL ends in `#<generation>`.
   ```
   gcloud storage ls --all-versions gs://<state bucket>/<key>
   ```
2. Copy the version you want back over the key; it becomes the live object again. Quote the URL, because of the `#`.
   ```
   gcloud storage cp "gs://<state bucket>/<key>#<generation>" gs://<state bucket>/<key>
   ```

**Check:** `gcloud storage ls --all-versions` lists the restored object as the live one, and the command that needed it (`pull`, `status`, `gate-suite --report`) works.

**Undo:** the copy made a new version; the one it replaced is kept as an earlier version for `noncurrent_days`. Restore that one the same way.

## 7. Tear everything down

**When:** sdd-cloud is no longer wanted in this project. This deletes the jobs, the module's bucket and everything in it, the image repository, the credential secret, the logs bucket and the schedules. **It cannot be undone**, except by setting up again (section 1).

1. **Bring every feature back to the laptop.**
   - `sdd-cloud status` must list nothing queued, running or held.
   - For each feature: cancel it (`sdd-cloud cancel F-NNN`), pull it (`sdd-cloud pull F-NNN`), or break its lease (section 4).
2. **Keep what you want:** copy it from the bucket first, for example the gate suites' reports.
   ```
   gcloud storage cp --recursive gs://<state bucket>/gate-suite <a local folder>
   ```
3. **Let Terraform delete the jobs:** set `protect_jobs = false` in `owner.tfvars`, then apply. This changes nothing in Google Cloud; it only lifts Terraform's own deletion protection on the six jobs.
   ```
   terraform apply -var-file=owner.tfvars
   ```
4. **Empty the module's bucket**, every version. Terraform will not delete a bucket that holds objects. This cannot be undone.
   ```
   gcloud storage rm --recursive --all-versions "gs://<state bucket>/**"
   ```
5. **Delete everything the module made.** Read the list it shows, then answer yes.
   ```
   terraform destroy -var-file=owner.tfvars
   ```

**What stays (Inferred from the module):**
- **The APIs:** the module never turns them off (`disable_on_destroy = false`).
- **The deleted logs bucket:** Cloud Logging keeps it for 7 days, and its name cannot be used again until then.
- **What you made by hand:**
  - Terraform's state bucket. Delete it last, only after the destroy succeeded, because it holds the state;
  - the budget alert on the billing account;
  - a Cloud Build GitHub connection, if you made one for the build trigger (T055).
- **On the laptop:** each feature's `.sdd/cloud/` lease copies are gone once it is pulled or broken. Nothing in git changes.

**Check:** `terraform show` lists nothing, and the console's Cloud Run page lists none of the `sdd-` jobs.

**Undo:** none. Set up again (section 1).

## 8. Switch the credential mode (`auth_mode`)

**Why it takes steps** (tasks T070): the job reads its credential from the current mode's
secret, and switching mode replaces that secret (`terraform/secrets.tf`). The job keeps Terraform's
deletion protection (`terraform/jobs.tf`), so `create_jobs = false` cannot take it out while the
secret changes; provider 8.12.0 refuses with "cannot destroy job without setting
deletion_protection=false" (owner's apply, 8 Dec 2026). One full apply would point the job at a
secret that has no value yet. So the new secret and its value come first, then the job.

**Start no run during the switch:** between steps 2 and 4 the job still points at the old secret,
which step 2 removes.

From `tools/sdd-cloud/terraform`, to switch to `oauth_token` (the owner's switch of 8 Dec 2026;
ADR-SDDC-08) or to `api_key`:

1. Set `auth_mode` in `owner.tfvars`.
2. Create the new mode's secret and the agent's access to it, and nothing else. This also removes
   the old mode's secret and its value. Terraform warns that `-target` is for exceptional cases;
   this is one.
   ```
   terraform apply -var-file=owner.tfvars -target='google_secret_manager_secret_iam_member.agent_reads_credential[0]'
   ```
3. Add the new secret's value, typed or pasted on standard input, then Ctrl-D (never in shell
   history). For `oauth_token`, first run `claude setup-token` on the laptop: it prints a token for
   your Claude subscription.
   ```
   gcloud secrets versions add sdd-claude-oauth-token --project=<project> --data-file=-
   ```
   For `api_key`, the secret is `sdd-claude-api-key`.
4. Update the job in place, so it reads the new secret:
   ```
   terraform apply -var-file=owner.tfvars
   ```
5. Check that nothing is left to change (exit code 0):
   ```
   terraform plan -var-file=owner.tfvars -detailed-exitcode
   ```

To switch to `vertex`, no secret value is needed: set `auth_mode` and run step 4. Claude must be
enabled for the project on Vertex AI first (ADR-SDDC-08, option C). This has not been tried.

To go back to the earlier mode, switch again the same way.

**Status:** the steps above are the sequence given to the owner on 8 Dec 2026. Mark them Observed
here once a switch has run through them.

## 9. From an intent file to pull requests (phase 6)

**When:** you start a product, or a new body of work, from one intent file, and want the cloud to run its features to their pr gates by itself.

**What stays yours:** five acts (spec FR-64). The cloud does none of them; `tests/test_human_acts.py` checks each one (SC-12).
1. G0, the baseline approval (9.2).
2. The constitution gate (9.3).
3. Naming the features and waves the cloud may run, in DLG-001 (9.2).
4. The pr review, G5, after the pictures check (9.5).
5. Merge and push (9.6).

**Before you start:**
- The image carries `prompts/intake.md`: build and deploy it after T125 (section 3).
- Terraform is applied after T131, which adds the `state/` lifecycle rule (section 3, its Terraform step).
- The driver has driver change DR1 (`sdd replan`). Check with:
  ```
  uv run tools/sdd.py replan --help
  ```
- In `sdd-cloud.yaml`, `stage_classes.light` lists `intake` and `replan`. Set `auto_start` and `retry` as you want them (`docs/sdd-cloud-yaml.md`). Every `intake`, `run`, `sync-base` and `land` sends them to the dispatcher. The starter also reads `auto_start` from `sdd-cloud.yaml` as committed at the base, so commit any change there too.

### 9.1 Send the intent file

1. Write the intent as one Markdown file, with synthetic data only. It must hold this line on its own:
   ```
   Synthetic data only: this file names no real person, organisation, address, domain, record or secret.
   ```
2. Send it:
   ```
   sdd-cloud intake <intent file>
   ```
   It refuses, saying why, when:
   - a driver input (such as `features.yml`) has uncommitted changes;
   - the line is missing;
   - gitleaks finds anything. It names the rule and the line, never the value.

   Otherwise it prints `I-<id>: queued as run <run ID>`.

**Check:** `sdd-cloud status` lists `I-<id>`, and `sdd-cloud watch` prints its result. It ends in one of two ways:
- `awaiting g0`;
- `failed at <check>`: `drafts-only`, `drafts-missing`, `validate` or `waves-named`.

**Undo:** none needed. An intake changes nothing on the base; its drafts stay on `sdd/I-<id>`.

### 9.2 Bring the drafts back and approve G0 (acts 1 and 3)

1. Bring the drafts back:
   ```
   sdd-cloud pull I-<id>
   ```
   It checks out `sdd/I-<id>` in `.sdd/worktrees/I-<id>`, and prints your five steps with this repository's places.
2. Follow those steps:
   1. Read the drafts, `G0-pack.md` first.
   2. Move them into place on the base.
   3. In DLG-001, name the features or waves the cloud may run. This is act 3; only you edit that file.
   4. Approve G0 with the hash it prints, and check the approval.
   5. Commit on the base.
3. Push the base, then send it to the cloud:
   ```
   sdd-cloud sync-base
   ```

**If the run failed:** the report says why and where its log is. A `drafts-only` failure kept nothing. Otherwise fix the drafts yourself, or change the intent and send it again (9.1).

**Check:**
- The G0 approval passes the gate check:
  ```
  python3 governance/scripts/check_gate.py --gate G0 --baseline
  ```
- `sdd-cloud status` shows the starter's newest pass, which starts the constitution (9.3).

### 9.3 Automatic starts and the constitution (act 2)

While `auto_start.enabled` is on, each dispatcher pass with a free slot queues one starter pass. The starter works from the newest base and driver state in the bucket, and starts in this order:
1. the constitution run (C-0), once G0 is approved, if it has never run;
2. each replanning run (R-F-NNN) that a `land` left ready;
3. the ready features of `auto_start.waves` that DLG-001 names, up to `max_running`.

`sdd-cloud status` shows its newest report, with why each ready feature was not started.

**The constitution:**
1. C-0 stops at the constitution gate, which only you decide. Read its pack, then:
   ```
   sdd-cloud decide C-0 approve constitution
   ```
   The cloud then finishes the run, with no merge.
2. Bring it back and land it (9.6):
   ```
   sdd-cloud pull C-0
   ```
   ```
   sdd-cloud land C-0
   ```

No feature starts before C-0 is landed: the driver shows features as blocked until the constitution is closed.

**A stale snapshot:** the starter starts nothing, and its report names `sdd-cloud sync-base`, when either is true:
- the driver state in the bucket is not for the newest base;
- it was deleted after `run_retention_days` without a sync (section 6).

### 9.4 Retries

- **`retry.failed: 1`:** a run that ended `failed at <step>` is sent again, once.
- **`retry.usage_limit: true`:** a run stopped by the usage limit is sent again once its reset time has passed.
- **The limit:** never more than three failed attempts at one step, counting the job's own stage retry (G04).
- **Never retried:**
  - `secret-found`, `stopped`, `merge-conflict` and a failed status check;
  - an intake;
  - a feature on hold.

When the coordinator does not send a run again, `sdd-cloud status` lists it as needing action, with the reason and the next command. Then follow section 5.

### 9.5 At the pr gates (act 4)

1. Bring back every feature waiting at its pr gate:
   ```
   sdd-cloud pull --at-pr-gate
   ```
   - Each feature gets `pull`'s own report.
   - A feature that cannot be pulled (for example, uncommitted files in its worktree) does not stop the others. The command lists it last and exits with 1.
   - A feature held at any other gate stays in the cloud.
2. For each report that says `pictures: F-NNN changes screens`, run the laptop check (NFR-14):
   ```
   sdd-cloud pictures check F-NNN
   ```
3. Review the pr pack (G5), then decide on the laptop. Add `-m` and `--by` as for any gate.
   - **To approve:** `--no-run` keeps the feature on the laptop for `land`.
     ```
     sdd-cloud decide F-NNN approve pr --no-run
     ```
   - **To reject:** this sends the revise round to the cloud.
     ```
     sdd-cloud decide F-NNN reject pr -m "<what to change>"
     ```

### 9.6 Land (act 5)

Run it in your own terminal:
```
sdd-cloud land F-NNN
```

**It refuses, changing nothing, unless all of these hold:**
- you run it yourself, not from an agent session;
- the cloud no longer holds the run;
- the base is checked out and has an upstream remote;
- the pr gate is approved.

**Then it:**
1. merges the feature into the base with `sdd merge`, with replanning deferred (DR1). R-F-NNN is recorded as ready, for the cloud's next starter pass. A feature approved at pr with `--no-run` is first finished with `sdd advance`, the workflow's last step.
2. lists the commits that `git push <remote> <base>` would send, and asks y/N;
3. pushes the base;
4. sends the base, the driver state and the dispatcher settings to the cloud, as `sync-base` does.

Without a yes, or when the push fails, nothing is uploaded, and it prints the two commands that finish by hand: `git push`, then `sdd-cloud sync-base`.

**A run the laptop has already merged:** `land` skips the merge and goes on from step 2. This happens after an earlier `land` stopped at its question. It also happens after another driver command (`sdd merge`, `sdd advance` and others) merged a finished C-0 or R-F-NNN on the way.

**The constitution and replanning runs** land the same way, each after its own gate:
```
sdd-cloud land C-0
```
```
sdd-cloud land R-F-NNN
```

**A wave's replanning (R-W<n>):** landing the last replanning run of a wave closes the wave's last feature. With driver change DR2 applied ([proposal](proposals/defer-wave-replan.md); the owner's OK, 19 Dec 2026), `land` records the wave's replanning as ready, and the next starter pass sends it to the cloud. Its gate is always yours: the wave workflow marks it manual, and DLG-001 never delegates it. When it waits:
```
sdd-cloud decide R-W<n> approve replan
```
Then, when it has finished, `sdd-cloud pull R-W<n>` and `sdd-cloud land R-W<n>`. Landing it closes the wave.

**Until DR2 is applied,** landing a wave's last replanning run starts R-W<n> on the laptop, which runs Claude there.

**Check:**
- The newest commit on `<remote>/<base>` is the merge.
- The next starter pass takes R-F-NNN (`sdd-cloud status`).

**Undo, in words:** a pushed merge stays in the base's history. To take it back:
1. revert the merge commit on the base;
2. push it;
3. run `sdd-cloud sync-base`.

The feature stays merged in the driver's state; the driver's own `reset` does not undo a merge.

## 10. Two approvals per wave (phase 7)

**When:** you start a product, or a new body of work, from an intake folder, and want the cloud to run each wave from its start to its pull request with no act of yours in between.

**What stays yours:** two acts per wave (spec FR-85, FR-93; SC-15), each in your own terminal and each refused in an agent session.
1. **The start approval** (10.4): `sdd-cloud wave approve-start W<n> -m "your words"`. For the first wave it is also G0 and the constitution.
2. **The end approval** (10.6): `sdd-cloud wave land W<n> -m "your words"`, the wave's G5. Its other answer is `sdd-cloud wave reject W<n> F-NNN -m "what to change"` (10.7): the wave stays open, and you answer its end again once the cloud has built the change.

**What the cloud does between them** (10.5): the spec, plan, tasks, pr and replan gates under DLG-001; merges into the wave branch; seed records; pushes to `sdd/*` branches; the design check; retries; and the wave's pull request. It never pushes to the base or `main`.


### 10.1 Before you start: the GitHub App and the branch rules

**When:** once per repository, before you turn `coordination.wave_approvals` on. The cloud pushes `sdd/*` branches and opens each wave's pull request as a GitHub App, never as you (spec FR-89, Q26: A; plan D23; ADR-SDDC-19). Branch rules stop the app on the base and `main`.

**Make the app (in GitHub, as the repository's owner):**
1. Open your account's **Settings → Developer settings → GitHub Apps → New GitHub App**. For a repository in an organisation, use the organisation's settings instead.
2. Fill in:
   - **GitHub App name:** any free name; it is shown as the author of the cloud's pushes;
   - **Homepage URL:** the repository's own page;
   - **Webhook:** untick **Active**. The app receives nothing.
3. Under **Repository permissions**, set only these two:
   - **Contents:** Read and write;
   - **Pull requests:** Read and write.

   Leave everything else as **No access**. Metadata stays read-only, as GitHub requires.
4. Under **Where can this GitHub App be installed?**, choose **Only on this account**, then **Create GitHub App**.
5. On the app's page:
   - note the **App ID**;
   - under **Private keys**, choose **Generate a private key**. Your browser downloads a `.pem` file.
6. Choose **Install App**, then your account, then **Only select repositories**, and pick this repository.
7. The page you land on ends in `/installations/` and a number. Note that number: it is the installation ID.

**Store the key and the two numbers:**
1. Store the key as a new version of the app's secret. The command reads the newest key in your Downloads folder, and the secret's name from Terraform (T165 adds it):
   ```
   gcloud secrets versions add "$(terraform -chdir=/Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/terraform output -raw github_app_key_secret)" --data-file="$(ls -t ~/Downloads/*.private-key.pem | head -1)"
   ```
2. Move the downloaded `.pem` file to the Trash. The secret is now the only copy, and GitHub can make a new key at any time.
3. In `sdd-cloud.yaml`, under `github`, set `app_id` and `installation_id` to the two numbers, and `repository` to the repository's owner and name as in its address (`owner/name`). None of the three is a secret. Commit the change.
4. Only if you turned the egress allow list on (`enable_egress_allow_list`): add `github.com` and `api.github.com` to `egress_allowed_domains` in your tfvars, so the coordinator can push. Secret Manager is a Google API, which the list already allows.

**Add the branch rules (in GitHub, in the repository):**
1. Open **Settings → Rules → Rulesets → New ruleset → New branch ruleset**.
2. **Ruleset name:** `base and main: people only`. **Enforcement status:** Active.
3. **Bypass list:** add the **Repository admin** role, so your own `wave land` can still push. Do not add the app.
4. **Target branches:**
   - add **Include default branch**;
   - add the base branch by name, with **Include by pattern**.
5. **Branch rules:** tick **Restrict updates**, **Restrict deletions** and **Block force pushes**. Then choose **Create**.

**Check:**
- The ruleset lists both branches, and its bypass list holds only Repository admin.
- The app's page shows the two permissions, and it is installed on this repository only.
- `gcloud secrets versions list` on the app's secret shows one enabled version.

**Undo, in words:** uninstall the app from the repository and delete it in Developer settings. Disable the secret's versions. Delete the ruleset. The cloud then cannot push: each push it tries is refused, with the reason in `sdd-cloud status` (T164).

### 10.2 Before you start: the rule changes, the driver and the cloud

**When:** once, after 10.1, before the first wave. Each step is yours; the cloud never makes these changes.

1. **The rule changes** (task T146). Read [`proposals/phase7-rule-changes.md`](proposals/phase7-rule-changes.md): constitution Article 2.1 as an amendment, AGENTS.md's G5 rule, A1 rule 8 and the authority matrix. If you agree, apply its patch from the repository root and commit it:
   ```
   git apply tools/sdd-cloud/docs/proposals/phase7-rule-changes.patch
   ```
2. **DLG-001's new version** (task T147). Read [`proposals/dlg-001-wave-approvals.md`](proposals/dlg-001-wave-approvals.md): `wave_approvals: true`, the gates it delegates, and its `expires` date. If you agree, apply it and commit it:
   ```
   git apply tools/sdd-cloud/docs/proposals/dlg-001-wave-approvals.patch
   ```
3. **The driver** has DR1 and DR2 (section 9, "Before you start"; [`proposals/defer-wave-replan.md`](proposals/defer-wave-replan.md)). No other driver change is needed.
4. **The switch.** In `sdd-cloud.yaml`, set `coordination.mode` to `delegated` and `coordination.wave_approvals` to `true`, and commit it. Both the switch and DLG-001's `wave_approvals: true` must hold, on the base, or each of the cloud's wave acts refuses with its reason (T155). Leave `auto_start.enabled` on: the starter sends each wave's features.
5. **Terraform** after T165 (section 3, its Terraform step): the GitHub App's secret and the coordinator's own identity.
6. **The image** after T167 (section 3): it carries `prompts/intake.md`, `prompts/resolve-merge.md` and `prompts/design-check.md`.
7. Push the base and run `sdd-cloud sync-base`, so the cloud reads the new rules and settings.

**Check:**
- Both files on the base say `wave_approvals: true`:
  ```
  git grep -n "wave_approvals" HEAD -- sdd-cloud.yaml governance/decisions/agent-delegation.yaml
  ```
- The driver check of section 9, "Before you start", passes.

**Undo, in words:** set `coordination.wave_approvals` back to `false` and sync the base. The cloud then decides only the gates of phase 6 and leaves the rest to you. To go further, revert the commits of steps 1 and 2.

### 10.3 Send the intake folder

**What goes in the folder:**
- **`intent.md` at its top:** the intent, with this line, as is:

  > Synthetic data only: this file names no real person, organisation, address, domain, record or secret.

- **Any other files, in subfolders if you like.** Accepted kinds: text (`.md`, `.txt`, `.yaml`, `.yml`, `.json`, `.csv`, `.html`, `.css`), pictures (`.png`, `.jpg`, `.webp`, `.svg`), `.pdf`, `.docx`, `.pptx` and `.xlsx`. Each file is typed by its first bytes as well as its name.
- **`design/`, for screens** (FR-95): themes (design tokens in JSON, YAML or CSS, or a style guide in PDF or PowerPoint), mockups (pictures or PDF) and sample screens (pictures, or HTML and CSS).

**Refused, each with its reason, before anything is sent:** an `intent.md` without that line; macro-enabled and password-protected files, archives, programs and older Office formats (`.doc`, `.xls`, `.ppt`: save them as `.docx`, `.xlsx` or `.pptx`); and any text the secret scan flags. Hidden sheets, rows, columns and slides, speaker notes, comments and tracked changes are kept and marked as hidden, not dropped.

Run, in your own terminal, `sdd-cloud intake` followed by the folder's path. The laptop converts each document to Markdown (ADR-SDDC-18), scans every text, writes the index and sends it all. An intake run then drafts, on `sdd/I-<id>`:
- the baseline, `features.yml` with each feature's wave, and DLG-001's draft, which names no wave yet: each start approval names its own (10.4);
- the G0 pack, and the start pack of the first wave (`start-pack.md`);
- the constitution and `docs/roadmap.md`, only when the repository has none;
- `design/` with `design/screens.yaml`, which names each sample screen's file and the screens each feature builds.

The drafts cite the file, and its page, slide or sheet, for what they take from it, and list conflicts between files.

**Check:** `sdd-cloud status` lists `I-<id>`. As in 9.1, it ends `awaiting g0` or `failed at <check>`; phase 7 adds the checks `design-screens` (each screen's file, each feature named) and `start-pack` (each screen-building feature and its screens named).

### 10.4 Approve the wave's start (act 1 of 2)

**Read first:** the G0 pack and the start pack. For the first wave they are on `sdd/I-<id>`: `sdd-cloud pull I-<id>` brings them to the laptop to read. For a later wave, the start pack is `governance/packs/waves/W<n>/start-pack.md`, which the previous wave's land wrote (10.6).

**Run,** in your own terminal, with the base checked out and clean: `sdd-cloud wave approve-start W1 -m` followed by your own words in quotes. They are kept in the commit, the approval records and the audit trail.

**For the first wave, it:**
1. brings back `sdd/I-<id>` and moves the drafts into place. A draft that would replace a different file already on the base is refused, before anything moves: merge that file by hand, then run it again;
2. sets the hashes in the baseline manifest;
3. records G0 and G1 with your words, and checks them with the repository's `check_gate.py`;
4. adopts the constitution (`sdd constitution --skip`);
5. names the wave in DLG-001;
6. commits once, as you, with your words, and shows the push and asks y/N;
7. pushes the base, sends it to the cloud (`sync-base`) and makes `sdd/W1` from it, with your approval recorded.

When more than one intake waits, or the intake is already on the laptop, it says so: add `--intake I-<id>`.

**For a later wave,** it refuses until the wave before it has landed (FR-94). Then it only names the wave in DLG-001, commits the start pack, and does steps 6 and 7.

**Without a yes,** the commit stays on the laptop, and nothing is pushed. Running the same command again goes on from the push.

**Check:** `sdd-cloud status` shows the wave with its start approval. After the starter's next pass, it also shows the wave's first features in the cloud.

**Undo, in words:** before the push, reset the base to the commit before the start. After it, revert that commit, push and run `sdd-cloud sync-base`; then ask the cloud to stop the wave's features with `sdd-cloud hold`, feature by feature.

### 10.5 While the wave runs: what the cloud does

Nothing in this section needs you. It is here so you can follow `sdd-cloud status` and the audit trail.

- **Gates.** The coordinator decides spec, plan, tasks, pr and replan under DLG-001, with its rule cited in each decision. A pr approval also needs the gate suite passing on the feature's head and, for a feature that builds screens, the design check passing.
- **The design check** (FR-98). Before a screen-building feature's pr draft, a read-only review sets the feature's pictures beside its sample screens and writes `.sdd/review/F-NNN/design-check.md`. A blocking difference (a missing element or state, a wrong token, order or layout) or a check that could not run stops the pr approval.
- **Rejects and holds.** A reject queues a revise round. The third failed attempt at one gate (G04) holds the feature with its reason and next command; the rest of the wave goes on.
- **Merges.** After a pr approval, the cloud merges the feature into `sdd/W<n>`, writes its seed records and pushes the wave branch. Each stage first merges the wave's newest base into the feature's branch; a conflict gets a `resolve-merge` run.
- **The end.** Once every feature is closed or held, R-W<n> replans, and the end pack is written: each feature's gate packs, evidence and "How to read this change" note, every decision with its rule, every assumption, the pictures, the held features and R-W<n>'s proposal. The cloud then opens one pull request from `sdd/W<n>` into the base, with the end pack as its text. It never opens one into `main`: with `main` as the base, `wave land` shows you the end pack instead.

**When something waits for you anyway:** a held feature, a refused push (a "push-refused" event, with its reason), or an expired DLG-001. `sdd-cloud status` and `sdd-cloud watch` show each with its reason.

### 10.6 Approve the wave's end (act 2 of 2)

**Read first:** the wave's pull request, which holds its end pack. `wave land` also shows the end pack before it asks.

**Run,** in your own terminal, with the base checked out and clean: `sdd-cloud wave land W1 -m` followed by your own words in quotes. They are kept in the merge commit, the end approval and the audit trail.

**It refuses, changing nothing,** in an agent session, while the wave switch is off, before the wave's start approval, after its land, while the cloud has not closed the wave (R-W<n> not merged into it), or while a revise feature from your rejection (10.7) is not merged into the wave yet.

**Then it:**
1. brings back `sdd/W<n>` and its driver state, by fast-forward only;
2. runs the laptop pictures check over every picture the wave changed, when a feature of the wave builds screens (D27). It runs the repository's screenshot scripts in a worktree of the wave branch, removed afterwards, and writes `.sdd/review/W<n>/pictures-check.md`. A refused check stops the land;
3. shows the end pack and the check's result, and asks y/N;
4. merges the wave into the base as one commit, as you, with your words, and takes the wave's driver state;
5. pushes the base, sends it to the cloud (`sync-base`) and records the end approval;
6. writes the next wave's start pack, `governance/packs/waves/W<n+1>/start-pack.md`, for 10.4.

**Without a yes,** nothing is merged; the wave branch stays on the laptop for you to look at. **After a failed push,** the merge stays on the laptop; bring the base up to date and run the same command again, which goes on from the push.

**Check:**
- The newest commit on the base's remote is "Land W<n> (wave land)".
- `sdd-cloud status` shows the wave's end approval.
- The wave's pull request shows as merged on GitHub, which marks it so once the base holds its head commit.

**Undo, in words:** revert the land's merge commit on the base, push it and run `sdd-cloud sync-base`. The wave stays landed in the driver's state.

### 10.7 When the end pack is not right

**When:** the end pack shows a feature that needs a change. By then the feature is merged into `sdd/W<n>` and closed, so it cannot go back to a gate: the change becomes a revise feature in the same wave (your decision of 20 Dec 2026, "Option 2: new feature"; `governance/stops/2026-12-19-sdd-cloud-T171-wave-reject.md`).

**Run,** in your own terminal, with the base checked out and clean: `sdd-cloud wave reject W1 F-NNN -m` followed by what to change, in your own words in quotes. Name more than one feature to revise each; your words go to each.

**It refuses, changing nothing,** for the same reasons as `wave land` (10.6), and for a named feature that is not in the wave, not merged into it (a held one is released instead: `sdd-cloud release F-NNN`), or already being revised.

**Then it:**
1. appends a revise feature for each named one to `features.yml`: the next free number, titled "Revise F-NNN: <its title>", in the same wave, depending on it, with your words as its description. It is appended, so no feature's number or spec folder moves;
2. gives it the screens of the feature it revises in `design/screens.yaml`, so its stages load them and its design check compares them (the file is written again from its data, so comments in it are not kept);
3. commits once, as you, with your words, and merges the base into `sdd/W<n>`, which keeps the wave's own driver state. A merge that does not go cleanly is undone, with the commit;
4. asks y/N, then pushes the base, sends it to the cloud (`sync-base`, so the dispatcher asks for the revise feature's drafts), saves the new wave base and records the rejection.

The cloud then builds the revise feature as any other (10.5): the starter starts it from `sdd/W<n>`, the coordinator decides its gates, and it is merged into the wave. The wave's replanning does not run again. When it is merged, answer the wave's end again: `wave land` (10.6), whose question lists what changed after each rejection, or `wave reject` once more.

**Without a yes,** the commit stays on the laptop and nothing is pushed. Running the same command again goes on from the push.

**Check:**
- `sdd-cloud status` shows the wave's line ending "rejected at the end, so: F-NNN revises F-NNN", and, after the starter's next pass, the revise feature in the cloud.
- `features.yml` on the base's remote holds the revise feature last.

**Undo, in words:** before the push, reset the base to the commit before the rejection. After the push, no command withdraws a rejection yet: `wave land` waits for the revise feature while the rejection is recorded. To stop the work meanwhile, hold the revise feature (`sdd-cloud hold F-NNN`).

### 10.8 The next wave

The previous land wrote the next wave's start pack (10.6, step 6). Read it, then approve it with `wave approve-start W<n+1>` (10.4). There is no new intake: the features are already in `features.yml`. Send a new intake folder (10.3) only for a new body of work.

## 11. The coordinator pass (engine feature ENG-01)

**What it is.** The gate watch in code. Cloud Scheduler starts the `sdd-pass` job every `pass_interval` (Terraform;
15 minutes by default). One pass, under its own lock, reads the bucket and leaves three things behind:

1. `reports/pending.json` and `reports/pending.md`: one row per thing that waits for a person, needs-action first,
   with the feature, the gate or state, who it waits for (`owner`, `delegation`, `person`), since when, for how
   long, and the one command that acts: the same command `status` prints. A pr gate's row lists the laptop steps
   that remain (the pictures check, the decision; under wave approvals the wave's end approval). Rows the laptop's
   snapshot gave are marked `(snapshot)`, with the snapshot's age.
2. A `gate-overdue` event for every gate that has waited longer than `coordination.overdue_minutes` (30 by
   default), once per pass while it is overdue. Your own gates are included and say `waits for the owner`, so a
   wait you chose is visible, never alarming. A feature on hold (`sdd-cloud hold`) raises none.
3. Outside wave approvals, one gate suite queued for a feature held at its pr gate whose head has none, as your
   `gate-suite` command would. Under wave approvals the coordinator does this already (FR-87).

It decides nothing: no lease moves, no decision is recorded, nothing is pushed, no secret is read. A pass that
cannot read something (no base yet, a stale snapshot, one feature's bundle) writes what it could with a
`warning` line, and exits 0; it never retries itself.

**Reading the report.** `sdd-cloud status` shows it first:

```
pending (pass at 2026-12-24T04:00:00+00:00): 3 waiting, 1 overdue
  F-103 gate plan OVERDUE: waits for the owner since 2026-12-24T03:03:30+00:00 (56m): sdd-cloud pull F-103
  F-101 failed: waits for the person since ... : sdd-cloud lease break F-101
```

`status --json` carries the same report as `pending`, with `pass_age_seconds`. `watch` prints each
`gate-overdue` event with its command. The markdown copy in the bucket reads the same without the tool.

**When status says a pass started and wrote no report.** The pass marks its start in `reports/pass-started.json`
before it clones the base; a mark newer than the report and older than the pass's lock (9 minutes) means that
execution was stopped before its end: out of memory, or past `pass_timeout`. Read the execution's log in Cloud
Run (`gcloud run jobs executions describe <execution> --region=australia-southeast1 --project=<project>` and the
Logs Explorer link it prints). Out of memory on 25 December 2026 was the clone of a 407 MB base pack on 512 MiB;
since 0.3.1 the clone runs with one git thread and the job has a gibibyte (`local.pass_size` in `jobs.tf`). If it
happens again, the base has grown: raise `pass_size.memory` by Terraform (the owner's apply), and look at what
the base carries (`git count-objects -vH` in the product; large files in its history are the usual cause).
A retry of the same execution takes over the lock its dead attempt left, so one kill costs one pass, not two.

**When status says the pass is NOT running.** The newest report is older than two intervals. Check, in order:
the Cloud Scheduler job `sdd-pass` is enabled and its last run succeeded; the Cloud Run job `sdd-pass` has
recent executions (`gcloud run jobs executions list --job=sdd-pass --region=australia-southeast1
--project=<project> --limit=5`); the newest execution's log. A pass that keeps failing is a fault to repair,
never a reason to decide gates by hand faster: the rows still show.

**Turning the incident off.** `coordination: {..., overdue_minutes: 0}` in `sdd-cloud.yaml` at the base, then
`sdd-cloud sync-base`. The report still lists every waiting gate; only the events stop.

**Who holds each gate watch duty now.** The first product's rule listed the duties a laptop session kept. After
ENG-01:

| Duty | Held by |
|---|---|
| Notice a gate waiting, within one interval | the pass (report) |
| Raise an incident for a gate unseen past 30 minutes | the pass (`gate-overdue`) |
| Start queued runs, the starter, retries | the dispatcher (as before) |
| Draft and, under the delegation, approve spec, plan, tasks, convergence | the coordinator job (as before) |
| Queue the pr gate's suite | the pass outside wave approvals; the coordinator under them |
| The pictures check (Q13), the pr decision, the start, the constitution | the owner, on the laptop |
| Pull a finished stage back, `land` | the owner's commands (`pull`, `land`), as before |
| Tell the owner | `sdd-cloud status`, read by the owner or any session; no push notification (Q6) |

A laptop session that coordinates is optional: when it runs, it reads `status` and keeps no list of its own.

**Settings and sizes.** `pass_interval` and `pass_interval_minutes` (say the same thing), `pass_timeout`
(10 minutes) in Terraform; `coordination.overdue_minutes` in `sdd-cloud.yaml`. The job runs at its own small
size (1 vCPU, 1 GiB since 0.3.1) and the dispatcher's identity, and reads no secret (ENG1-NFR-01).

## 12. The nightly suite: deadline, stored stops, pausing (0.3.1)

**What went wrong in December 2026.** Every night from 10 to 24 December the first product's suite ran into the
6-hour task timeout, Cloud Run retried it into the timeout again, and the job stored nothing: no `result.json`,
no log, no event, so `status` showed no failed nightly. Twelve hours a night at the heavy size for nothing.

**What the job does now.** It writes `nightly/started.json` (commit, execution, start, the timeout's end) before
it restores the base. It runs the command in its own process group and stops it at the deadline: `nightly.
deadline_minutes` from `sdd-cloud.yaml` at the base, or the task timeout less ten minutes. The stop is stored as
a failed result (`stopped: deadline`, `exit_code: null`, the log so far, the browser report if one was written)
with a `nightly-failed` event, and the job exits 0. The job no longer retries: a stopped or failed suite is a
result and the next night runs it again on the newest base.

**Reading it.** `sdd-cloud status` opens with `nightly STOPPED at its deadline (N minutes) on <commit>` or, for a
job killed before it stored anything, `the nightly started at … and stored no result`. Then `sdd-cloud pull
--nightly` and the log under `.sdd/coordinator/nightly/<commit>/`. A suite that is stopped night after night
cannot finish in the time it has: shorten what `nightly.command` runs, or shard it as the gate suite does (a
follow-up in the engine), rather than raising the timeout.

**Pausing every schedule.** `gcloud scheduler jobs pause sdd-pass --location=australia-southeast1` (and
`sdd-dispatch`, `sdd-nightly`) pauses by hand; `resume` turns one back on. Since 0.3.2 the Terraform ignores each
schedule's `paused` state (`lifecycle { ignore_changes = [paused] }`), so an apply leaves a pause as it is. Before
that it did not: on 25 December 2026 an apply planned `paused = true -> false` on all three schedules and resumed
them, because the provider reads an unset `paused` as false. Read every plan for a `paused` line before you
answer yes; with 0.3.2 there is none. A paused schedule stops nothing that is already running, and stops no one
starting a job by hand (`gcloud run jobs execute`).
