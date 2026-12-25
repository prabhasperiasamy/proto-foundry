# `sdd-cloud.yaml` reference

Every setting that belongs to one repository is in one file, `sdd-cloud.yaml`, at the repository's root (spec FR-53). sdd-cloud's code holds no repository's values. `tests/test_portability.py` (T053) shows this: it runs the round trip on a synthetic sample repository whose file differs in every value below, with no code change.

`sdd_cloud/config.py` reads the file and refuses it, with a message that says what to fix, when:
- a required key is missing;
- a key is unknown (a misspelt key would otherwise be ignored);
- a value breaks a rule.

The examples are this repository's own values.

## Required keys

| Key | What it is | Example | Checked |
|---|---|---|---|
| `base_branch` | The branch features start from and merge into. `run` records its commit; the gate suite, the merge step and the train merge from it. | `chore/sdd-factory-setup` | |
| `driver` | The SDD driver, as a path from the repository root. The job runs the copy in the restored commit, and falls back to the image's pinned copy only when the repository has none (spec FR-02). | `tools/sdd.py` | |
| `manifest` | The feature manifest. Every driver call gets it as `SDD_MANIFEST`. | `features.yml` | |
| `region` | Where the cloud resources are. | `australia-southeast1` | must start `australia-` (NFR-05) |
| `driver_inputs` | The paths that decide what the driver does. `run` refuses while any of them has an unsaved change in the main checkout (FR-15). | `[features.yml, workflows/, prompts/, tools/, ...]` | |
| `worktree_ignored_keep` | Ignored files in a feature worktree that a stage needs, so the snapshot carries them. | `[.specify/feature.json, .specify/workflows/runs/, .sdd-verify/]` | |
| `stage_classes` | `heavy:` and `light:` lists. Each stage `run` can choose, including each `retry:<step>` and `revise:<gate>`, is in exactly one. The class picks the job and its size (ADR-SDDC-06). | see the file | a stage in both lists is refused; `run` refuses a stage in neither |

A stage is heavy when the stretch it runs, up to the next gate, builds or tests the product. `tests/test_stage_classes.py` lists every stage the repository's workflows can stop at, and fails for one that is not in a class.

## Optional keys

| Key | What it is | Default | Example |
|---|---|---|---|
| `snapshot_exclude` | Paths left out of the snapshot and of the tree compared after a run. | `[]` | `[test-results/]` |
| `timeouts` | The longest a job may run, per class: a number with `h` or `m`. | `{heavy: 24h, light: 6h}` | `{heavy: 24h, light: 6h}` |
| `slots` | How many stages run at once, in all and heavy (FR-36). | `{total: 3, heavy: 2}` | `{total: 10, heavy: 10}` |
| `records` | Where `sdd-cloud records` puts each owner record file: a list of `{match: <file pattern>, to: <folder>}` (FR-48). | `[]` | `[]` |
| `nightly` | The nightly browser run (FR-40). The job runs `command`. `schedule` and `timezone` are for people: the Terraform variables `nightly_schedule` and `nightly_timezone` set the real schedule, so keep them the same. `deadline_minutes` (0.3.1) stops the command there and stores the stop as a failed result with the log so far; left out, the deadline is the task timeout (Terraform `nightly_timeout`, 6 hours) less ten minutes. Set it when the suite cannot finish in that time: a shorter night that stores its result beats a long one that stores nothing. | none | `{command: "npm ci --silent && npm run test:e2e", schedule: "0 1 * * *", timezone: Australia/Sydney}` |
| `coordination` | How the coordinator job decides gates: `mode` is `draft`, `delegated` or `off`. `features_from` names the decision record that lists the features. `wave_approvals` (phase 7, FR-84) turns on two approvals per wave: the cloud then decides every gate between a wave's start and end approvals. It needs `mode: delegated`, and DLG-001 on the base must allow it too (runbook 10.2). `overdue_minutes` (engine feature ENG-01, ENG1-FR-05) is how long a gate may wait before the coordinator pass raises a `gate-overdue` event; 0 turns the incident off (runbook 11). | `{mode: draft, features_from: null, wave_approvals: false, overdue_minutes: 30}` | `{mode: delegated, features_from: governance/decisions/agent-delegation.yaml}` |
| `laptop_only` | `npm run` script patterns the cloud does not run. `pull` lists them as steps for the laptop (FR-58). | `[]` | `[]` |
| `gate_suite` | The gate suite (FR-59, FR-60). See below. | none | see the file |
| `merge_step` | The merge step (FR-61, FR-62). See below. | none | see the file |
| `train` | The merge train (FR-63): `max_cars` (2 or more), and `link`, the main checkout's folders that each car borrows. With `vcpu`, `max_cars` gate suites must fit within `vcpu.max` at once. | none | `{max_cars: 2, link: [node_modules]}` |
| `bucket_prefix` | The repository's folder in a bucket that other repositories share (phase 6, SC-11). Every object goes under `repos/<name>/`; the laptop registers the name under `repositories/`, so the scheduled dispatcher serves its queue; each execution is started with the prefix. Up to 40 lower-case letters, digits and hyphens. Empty: the bucket's own keys, as before phase 6. The bucket's retention rules match only the bucket's own keys, not a repository's folder. | `""` | `sample-repo` |
| `auto_start` | Automatic starts (phase 6, FR-71): `enabled`, `waves` and `max_running`. While it is on and a slot is free, each dispatcher pass queues one starter run (T117). The starter reads the setting from `sdd-cloud.yaml` as committed at the base. It starts the constitution once G0 is approved, then each replanning run that `land` left ready (R-F-NNN, T123; DLG-001 is not asked, since replanning follows the owner's own land), then the ready features of `waves` that DLG-001 names, by feature or by wave. The cloud never holds more than `max_running` features at once, whoever sent them, and never has more runs queued or running than `slots.total` (T118). `max_running` is required when it is on. `run`, `intake`, `sync-base` and `land` record the setting for the scheduled dispatcher, as they do `slots` (T138). `sdd-cloud status` shows the newest starter pass, and why each ready feature was not started. | `{enabled: false, waves: [], max_running: null}` | `{enabled: true, waves: [W2], max_running: 2}` |
| `retry` | Bounded retries (phase 6, FR-73): `failed` (0 or 1) and `usage_limit` (true or false). While either is on, each dispatcher pass queues one retry check for each run the cloud holds that ended `failed` at a step (when `failed` is 1), or `usage-limit` once the reset time the job recorded from the CLI has passed (when `usage_limit` is on; Q19). A run with no reset time recorded waits for a person. Each run is queued once (T119). A run that ended `failed at status check`, `secret-found`, `stopped`, `merge-conflict` or `infrastructure-error` is never queued again. The coordinator job then decides (T120): a step is sent again once, and never after three failed attempts at it, counting the job's own stage retry (G04). A run it does not send again stays held, and `status` says why. A feature on hold is never retried. Each retry needs its stage (`retry:<step>`) in `stage_classes`. `run`, `intake`, `sync-base` and `land` record the setting for the scheduled dispatcher, as they do `slots` (T138). | `{failed: 0, usage_limit: false}` | `{failed: 1, usage_limit: true}` |
| `github` | Phase 7 (FR-89): the GitHub App the coordinator pushes `sdd/*` branches and opens each wave's pull request as. `app_id` and `installation_id` are the two numbers GitHub shows when you make and install the app; `repository` is `owner/name`, as in the repository's address. None of the three is a secret: the app's key is in Secret Manager (runbook 10.1). Without it, the cloud pushes nothing. | none | `{app_id: 123456, installation_id: 7654321, repository: example-owner/example-repo}` |
| `vcpu` | The Cloud Run vCPU budget (T080, spec Q29): `max`, the project's Cloud Run CPU quota in the region; `heavy` and `light`, the job sizes, equal to Terraform's `heavy_cpu` and `light_cpu`. Nothing starts unless the vCPU in use plus what it needs stays within `max`, with 9 kept free for a nightly run and the dispatcher; the rest waits in the queue. | none: nothing is counted | `{max: 200, heavy: 8, light: 2}` |
| `browser_channel_env` | The engine (22 Dec 2026): the environment variable the product's browser tests read to pick a browser channel. The job removes it from the stage's environment so the tests run in Playwright's bundled Chromium (spec Q14, FR-57), and the laptop pictures check names it in its review. An environment variable name: upper-case letters, digits and underscores. | none: nothing is removed, and the review says so | `SRIH_BROWSER_CHANNEL` |

### `gate_suite`

| Key | Required | What it is |
|---|---|---|
| `shards` | yes | How many shards; the job runs `shards + 1` tasks. The Terraform's `gate_suite_shards` must say the same. |
| `setup` | yes | The command each task runs first, such as `npm ci --silent`. |
| `unit` | yes | The shard's test command. It must contain `{shard}`, `{shards}` and `{report}`, which the job fills in. |
| `browser` | yes | The browser spec command. It must contain `{specs}`. |
| `browser_folder` | yes | Where the browser specs are; the feature's new or changed specs there are run. |
| `browser_always` | yes | Specs run in every suite, such as the smoke set. |
| `deadline_minutes` | no | A task stops its command this long after it starts and keeps what it has (T097). Keep it under the job's timeout. |
| `extra_branches` | no | Branches the tests read by name, which the job's checkout would otherwise lack (T098). |
| `balance` | no | `time` splits the shards by earlier per-file times (T100). Without it, Vitest splits by count. |
| `known_cloud_failures` | no | `{file, why}` for each test file that fails only in the cloud job. The report shows them apart; they still fail the suite (T101). |

### `merge_step`

| Key | Required | What it is |
|---|---|---|
| `never_rewrite` | yes | Paths the step never changes: human-owned files, packs, the driver. |
| `generated` | yes | Paths the regeneration rebuilds. During a merge they take the base's copy. |
| `approvals` | yes | The approval records folder. |
| `stop_for` | yes | Gates whose approval a renumbering would make stale; the step stops for them. |
| `numbers` | yes | The numbered series. Each has `series`, `rule` (`integer` or `minor`), `set_in`, `set_as` and `written_as`, and may have `last_taken_as` and `maybe_as`. `{n}` marks the number, once in each pattern. |
| `regenerate` | no | The command that rebuilds `generated`. |
| `seed_record` | no | The driver command that records version-only seeds after the merge commit. Needs `regenerate`. |

## What is not in `sdd-cloud.yaml`

These are fixed. Each is a convention of the driver, or of sdd-cloud itself, not a value of this repository:

- **The file's name and place:** `sdd-cloud.yaml` at the repository root. The cloud reads it from the run's checkout at its base commit.
- **The driver's commands:** sdd-cloud drives a repository through `sdd status --json`, `start`, `approve`, `reject`, `advance`, `retry` and the others, and it runs whatever driver `driver` names. The driver keeps its state in `.sdd/` and Spec Kit's in `.specify/`.
- **DLG-001's path:** read from the driver's governance library (`sdd_governed.DELEGATION`, and `delegation_on_base` where the driver has it; T103).
- **Stop notes:** `governance/stops/`. The driver reads the same folder itself (`tools/sdd.py`, `cmd_expect`). A driver that keeps them elsewhere needs the same change in `sdd_cloud/outcome.py` (`STOPS_FOLDER`).
- **The approval records and the constitution draft, for the delegated coordinator:** read from the driver's governance library (`sdd_governed.APPROVALS` and `DRAFT`), as DLG-001's path is. Since 16 Dec 2026, a repository whose driver keeps them elsewhere needs no change to sdd-cloud.
- **sdd-cloud's own folders:** the image and the Terraform are under `tools/sdd-cloud/`.

## Using sdd-cloud in another repository

1. Copy `tools/sdd-cloud/` and the driver into the repository.
2. Write its `sdd-cloud.yaml`. `tests/fixtures/sample-repo/sdd-cloud.yaml` is the smallest file that works. To share a bucket that another repository uses, set `bucket_prefix`.
3. Make every stage its workflows can stop at part of a class. Run `tests/test_stage_classes.py` against its workflows.
4. Run the sdd-cloud tests, then one stage in the cloud.

## Retired keys

The settings refuse these with the reason, so a misspelling is never mistaken for one of them.

| Key | Retired | Why |
|---|---|---|
| `image_extra_tools` | 0.2.2 | Read, never acted on. The image's Dockerfile decides what is installed, and the one image a foundry runs is built from the engine at a tagged version. A tool a product's checks need is an engine change. |
