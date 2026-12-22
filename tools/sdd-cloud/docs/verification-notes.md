# sdd-cloud verification notes (T008)

**Ready for review.** Current Google Cloud documentation checked for the six points of T008, before
any role, Terraform or job is written. Pages were read on 8 Dec 2026 by a research agent this
builder delegated to (G09); each fact below names the page it came from. The builder did not
re-fetch the pages. Statements are paraphrased, not quoted.

Labels: **Source** (the page states it), **Inferred** (reasoned from the pages, not stated),
**Not found** (the pages read do not say). Old `cloud.google.com/...` documentation addresses now
redirect to `docs.cloud.google.com/...`; the new host is used below.

## 1. Running a job with overrides, and `actAs`

- **Source:** the permission to run a job is `run.jobs.run`, and to run it with overrides
  (arguments, environment variables, task count, timeout) `run.jobs.runWithOverrides`. Getting a job
  is `run.jobs.get`; executions are `run.executions.get`, `run.executions.list` and
  `run.executions.cancel`. — https://docs.cloud.google.com/run/docs/reference/iam/permissions
- **Source:** the smallest predefined role with overrides, `roles/run.jobsExecutorWithOverrides`,
  holds run, run with overrides and cancel, but no get or list.
  — https://docs.cloud.google.com/iam/docs/roles-permissions/run
- **Source:** cancelling an execution now needs its own permission, `run.executions.cancel`.
  — https://docs.cloud.google.com/run/docs/execute/jobs
- **Source:** `iam.serviceAccounts.actAs` on the runtime service account is needed to **deploy** a job
  with that account. — https://docs.cloud.google.com/run/docs/configuring/jobs/service-identity
- **Not found:** no page says `actAs` is needed to **execute** a job. **Inferred:** it is not.
  To be tested in sandbox mode (a person runs it).
- **Note:** the managing-access page says the Invoker role can cancel executions, but the role list
  shows Invoker without `run.executions.cancel`. The permission list is the one to trust.
  — https://docs.cloud.google.com/run/docs/securing/managing-access

**For the plan (section 7.1):** the custom "job launcher" role is therefore `run.jobs.run`,
`run.jobs.runWithOverrides`, `run.jobs.get`, `run.executions.get`, `run.executions.list` and
`run.executions.cancel`, as the plan already lists. No `actAs` grant is planned for the launcher
until the sandbox test says otherwise.

## 2. A job that references a secret with no version (plan risk K9)

- **Not found:** whether creating a job fails when its secret has no version. The jobs secrets page
  says creation checks every secret the job uses, and describes that check as a permission check on
  the runtime service account. It does not say what happens without a version.
  — https://docs.cloud.google.com/run/docs/configuring/jobs/secrets
- **Source (same page):** a secret given as an environment variable is read when each instance
  starts, and the instance does not start if the read fails. **Inferred:** with `latest`, each
  execution reads the version that is current when it starts.

**Consequence:** keep plan risk K9's fallback. T014 adds `create_jobs`, so the owner can apply with
`create_jobs = false`, add the secret value, then apply again. The sandbox run settles which is
needed.

## 3. Cloud Logging: where `_Default` is, and routing to a regional bucket

- **Source:** the `_Default` and `_Required` log buckets are created in the `global` location.
  — https://docs.cloud.google.com/logging/docs/default-settings
- **Source (same page):** a default storage location can be set only for an organisation or a folder
  (`gcloud logging settings update --organization=… --storage-location=…`, or `--folder=…`). It
  applies only to resources created afterwards. No project-level default is documented. **This
  corrects plan section 8, which says the location is "set per project or organisation".**
- **Source:** an existing bucket cannot be moved. For one project: create a log bucket in
  `australia-southeast1`, then point the `_Default` sink at it, or add a sink to the regional bucket
  and an exclusion on `_Default`. — https://docs.cloud.google.com/logging/docs/regionalized-logs ;
  https://docs.cloud.google.com/sdk/gcloud/reference/logging/sinks/update ;
  https://docs.cloud.google.com/logging/docs/export/configure_export_v2
- **Source:** the `_Required` sink cannot be changed or deleted.
  — https://docs.cloud.google.com/logging/docs/routing/overview
- **Inferred:** the audit logs that `_Required` holds (admin activity, system events) stay in the
  `global` location for this project, unless an organisation or folder default existed before the
  project was created.

**For the owner:** the plan's sink and exclusion (section 8) keep the jobs' own logs in Australia.
The `_Required` audit logs cannot be moved from inside the project. Whether that is acceptable
under NFR-05 is the owner's decision (open question in the phase 1 pack).

## 4. Cloud Build: default staging and log buckets, and keeping them in Australia

- **Source:** without settings, `gcloud builds submit` stages source in `gs://[PROJECT_ID]_cloudbuild/source`,
  writes logs to a Google-owned bucket, and builds in the `global` region when `builds/region` is unset.
  — https://docs.cloud.google.com/sdk/gcloud/reference/builds/submit
- **Not found:** the location of the default `[PROJECT_ID]_cloudbuild` staging bucket. **Source:**
  Google-owned log buckets are in a region Google chooses.
  — https://docs.cloud.google.com/build/docs/securing-builds/build-log-storage
- **Source:** `australia-southeast1` is a Cloud Build region.
  — https://docs.cloud.google.com/build/docs/locations
- **Source:** to keep both in Australia, build with `--region=australia-southeast1` and either
  `--default-buckets-behavior=regional-user-owned-bucket` (staging and log buckets in the build's
  region) or explicit `--gcs-source-staging-dir` and `--gcs-log-dir` on buckets you create. With
  `options.logging: CLOUD_LOGGING_ONLY` in the build file, logs go only to Cloud Logging.
  — submit page above; https://docs.cloud.google.com/build/docs/build-config-file-schema
- **Inferred:** a staging folder whose bucket does not exist is created by Cloud Build in a location
  the pages do not give, so the bucket must exist first. Build logs sent to Cloud Logging land in
  `_Default` unless the sink and exclusion of item 3 also match Cloud Build's logs.

**For the plan (section 8):** the plan's settings hold: regional build, staging in the state
bucket's `build/` prefix (a bucket that exists, in Australia), and logs to Cloud Logging only. The
log sink's filter must include Cloud Build's logs as well as the jobs' logs.

## 5. Cloud Scheduler in `australia-southeast1`

- **Source:** Cloud Scheduler is offered in `australia-southeast1` (Sydney). `australia-southeast2`
  is not listed. — https://docs.cloud.google.com/scheduler/docs/locations

## 6. The Cloud Storage volume mounts page (ADR-SDDC-01)

- **Source:** https://docs.cloud.google.com/run/docs/configuring/jobs/cloud-storage-volume-mounts .
  It states that the mount gives no file locking for concurrent writes to one file, so the last
  write wins, and that it is not fully POSIX. This is the fact ADR-SDDC-01 option C relies on; its
  "address not recorded" note can now cite this page.

## Also checked, for later tasks

| For | Fact | Page |
|---|---|---|
| T018, T019 | Jobs receive `CLOUD_RUN_JOB`, `CLOUD_RUN_EXECUTION` (the execution name), `CLOUD_RUN_TASK_INDEX`, `CLOUD_RUN_TASK_ATTEMPT` (retries so far, from 0) and `CLOUD_RUN_TASK_COUNT`. | https://docs.cloud.google.com/run/docs/container-contract |
| T011, T019 | `ifGenerationMatch=0` makes a write create-only; `ifGenerationMatch=<n>` succeeds only if the generation is still n, else 412. | https://docs.cloud.google.com/storage/docs/request-preconditions |
| T004 | `DISABLE_AUTOUPDATER=1` stops background updates; `DISABLE_UPDATES=1` blocks all updates, manual ones included; `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` (any non-empty value) also turns off updates, telemetry and error reports. | https://code.claude.com/docs/en/env-vars |
| T004 | Claude Code can be installed at a pinned version with npm (Node.js 22 or later) or the native installer; each release publishes a manifest with SHA-256 checksums and a signature. | https://code.claude.com/docs/en/setup |

## For a person to test in sandbox mode

1. Run a job as an identity with the job launcher role and no `actAs` on the runtime account (item 1).
2. Apply Terraform with a job that references a secret with no version (item 2).

## Sources used

| Source | Version | Read |
|---|---|---|
| The documentation pages named above | live pages, no version shown | 8 Dec 2026, by the delegated research agent |
| `tools/sdd-cloud/docs/plan.md` sections 7.1 and 8; risk K9 | branch `chore/sdd-cloud` at `4fc50f4e` | 8 Dec 2026 |
| `tools/sdd-cloud/docs/spec.md` R8, NFR-05 | branch `chore/sdd-cloud` at `4fc50f4e` | 8 Dec 2026 |
