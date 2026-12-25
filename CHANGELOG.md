# Changelog

## 0.3.2 (25 December 2026)

- **A pause made by hand now survives every apply.** 0.3.1 set each Cloud Scheduler job's `paused` from a variable
  that defaulted to null, meant to leave the state alone; the provider read it as false, and the owner's apply on
  25 December 2026 planned `paused = true -> false` on all three schedules and resumed them against their
  standing instruction that no job runs until they say so (they paused again by hand within minutes; nothing had
  started). Terraform now ignores `paused` on every schedule (`lifecycle { ignore_changes = [paused] }`) and the
  variable `schedules_paused` is gone: pausing and resuming are the owner's, by `gcloud` or their script. The
  plan for this change on an account whose schedules are paused reads no changes. (`terraform/scheduler.tf`,
  `variables.tf`; runbook 12.)

## 0.3.1 (25 December 2026)

Two faults of the scheduled jobs, found by the first product's coordinator session on 25 December 2026 and
passed on by the owner ("Yes, pass them on"). Fixed in code with tests; nothing in the cloud was started or
changed by the engine (the owner's rule of 25 December: no Cloud Run job runs until they say so).

- **The coordinator pass was killed out of memory on every run and left no report.** It clones the base to read
  the settings and run the driver's status; git's index-pack on the first product's 407 MB base pack peaked near
  950 MB with one thread per core, past the job's 512 MiB (measured in a local clone of the same bundle). Now
  the clone runs with one thread (near 400 MB) and the `sdd-pass` job has its own size with a gibibyte
  (`local.pass_size`). The retry, which runs under the same execution name, takes over the lock its dead attempt
  left instead of logging "another pass holds the lock" and exiting 0 (`take_lock(..., holder=)`). The pass
  writes `reports/pass-started.json` before anything heavy, and `status` reads it: a mark newer than the report
  and past the pass's lock prints "the coordinator pass started at … and wrote no report: it was stopped before
  its end"; before that, with no report ever, "a coordinator pass started … and has written no report yet".
  (`sdd_cloud/nightly.py` restore_base, `dispatch.py`, `coordinator_pass.py`, `monitoring.py`, `layout.py`,
  `job/entrypoint.py`, `terraform/jobs.tf`.)
- **The nightly suite never finished.** Every night from 10 to 24 December ran into the 6-hour task timeout, was
  retried into it again (12 hours at the heavy size), and stored nothing, so `status` showed no failed nightly.
  Now the job stops the command at a deadline: `nightly.deadline_minutes` in `sdd-cloud.yaml`, or the task
  timeout less ten minutes (Terraform passes `SDD_NIGHTLY_TIMEOUT_SECONDS`). The stop is stored as a failed
  result (`stopped: deadline`, the log so far, a `nightly-failed` event) and `status` lists it first as
  "nightly STOPPED at its deadline (N minutes)". The job marks its start in `nightly/started.json`, and `status`
  says when a nightly started and stored no result by its timeout. The nightly job no longer retries
  (`max_retries = 0`): a stopped or failed suite is a result. (`sdd_cloud/nightly.py`, `config.py`,
  `monitoring.py`, `terraform/jobs.tf`.)
- **Pausing the schedules.** A new Terraform variable `schedules_paused` (null by default) set `paused` on the
  three Cloud Scheduler jobs, meant to leave a pause made by hand alone. It did the opposite: see 0.3.2.
- Cost: the pass's memory doubles for the minute or two it runs each quarter hour; the nightly's worst night
  halves (one run of up to six hours, not two). Both need the owner's `terraform apply`.

## 0.3.0 (24 December 2026)

Engine feature ENG-01, the coordinator pass (ADR-ENGINE-02 accepted by the owner, 24 December 2026: "approve
ADR-ENGINE-02, plan it as an engine feature"; built on the spec's defaults: "Build with defaults").
`docs/features/ENG-01-coordinator-pass/{spec,plan,tasks}.md`.

- A new job kind, `pass`, on the one image: Cloud Scheduler starts `sdd-pass` every `pass_interval` (15 minutes).
  Under its own lock it reads the bucket and leaves behind `reports/pending.json` and `.md` (what waits for a
  person: feature, gate, who waits, since when, the command `status` prints), a `gate-overdue` event for each
  gate waiting longer than `coordination.overdue_minutes` (30; 0 off; the owner's gates included and labelled; a
  held feature excluded), and, outside wave approvals, one gate suite queued for a feature held at its pr gate.
  It decides nothing and reads no secret; a pass that cannot read something warns and exits 0.
  (`sdd_cloud/pass_report.py`, `sdd_cloud/coordinator_pass.py`, `job/entrypoint.py`.)
- `sdd-cloud status` shows the report first, overdue gates marked, and says when the pass is not running (a
  report older than two intervals); `--json` carries it as `pending`. `watch` prints `gate-overdue` with its
  command. (`sdd_cloud/monitoring.py`; the report and lock keys in `layout.py`.)
- Settings: `coordination.overdue_minutes`. Terraform: the `sdd-pass` job at the dispatcher's size and identity,
  its Cloud Scheduler job, the scheduler's grant, `pass_interval`, `pass_interval_minutes`, `pass_timeout`.
  The dispatcher's lock helpers take a key.
- The library's gate watch rule (`tools/sdd_init_templates/library-A2-neutral.md`) hands the watch to the pass:
  a session reads `status`, keeps no list of its own, treats `gate-overdue` as an incident. The library's own
  `A2-AGENTS.md` and the first product's `AGENTS.md` are the owner's to update (`docs/owner-steps.md` step 5).
- Docs: runbook section 11 (the pass, reading the report, when it is not running, turning the incident off, who
  holds each duty), `sdd-cloud-yaml.md`, the module README, `docs/onboarding.md`.
- Tests: 47 new (`test_pass_report.py`, `test_coordinator_pass.py`, `test_status_pending.py`,
  `test_pass_terraform.py`, one in `test_sdd_init.py`); two coordination assertions in `test_config.py` carry the
  new default. `terraform validate` passed in a scratch copy.

Owner acts that remain (tasks ENG1-T019 to ENG1-T021): release 0.3.0; `image build` from the engine and apply,
which creates `sdd-pass` and its schedule; observe one pass; copy the rule into the library and the first product.

## 0.2.2 (24 December 2026)

The job image is the engine's, built from the engine (owner, 24 December 2026: "apply fixes 1 & 2").

- The engine root carries the sample product's `package.json` and `package-lock.json` (Node 24.18.0,
  `@playwright/test` 1.65.1, the first product's pins). The Dockerfile warms the npm cache and installs
  Playwright's Chromium from them, so the one image a foundry runs is built from the engine checkout at a
  tagged version and no product's lock file decides which Chromium is baked in. Products follow the
  Playwright version pinned here; a second product with another major is the owner's decision
  (`docs/independence.md`, the image).
- `sdd-cloud image build --tfvars FILE` names a Terraform values file outside the checkout, so a build from
  the engine root uses the foundry's file; a build from a product checkout still uses its own `owner.tfvars`.
  Three tests in `tests/test_image_build.py`.
- `image_extra_tools` is retired: it was read and never acted on, so the first product's `[bicep]` promised a
  tool the image never had (its `npm run test:infra` needs it; the laptop runs that). The settings refuse the
  key with what to do instead (`RETIRED_KEYS` in `config.py`, `docs/sdd-cloud-yaml.md`). **Upgrading a
  product that sets it:** delete the line from its `sdd-cloud.yaml` in the same commit as the upgrade.
- Observed: 103 cloud tests around the changed modules and 56 root tests pass; the image itself is not
  rebuilt by this change (nothing it copies changed in a way a product needs; the next rebuild, from the
  engine, picks it up).

## 0.2.1 (24 December 2026)

- Two cloud tests the engine installs into every product read the repository's own `sdd-cloud.yaml` and
  asserted the sample product's values (the browser variable; the four merge-step series). In a product they
  would assert against its own settings and fail: observed in a product written by `init` carrying the first
  product's settings, where the 0.2.0 tests fail and these pass. They now assert the sample's values only at
  the engine root (no `.sdd-engine.lock`) and the settings' form in a product. Found by a read-only upgrade
  preview of the first product before its adoption of the two-gate mode; no product had upgraded to 0.2.0.

## 0.2.0 (24 December 2026)

The engine knows no product (`docs/independence.md`; owner, 24 December 2026: "apply these changes carefully").

- The sample product Fieldnotes replaces the first product's settings at the root: `sdd-cloud.yaml` (base
  branch `main`, `SAMPLE_BROWSER_CHANNEL`, neutral merge-step series), `features.yml` born two-gate
  (`gate_policy` start and pr in every tier, `governed_gates: policy`). The cloud tests read the sample.
- `sdd-engine init`: a new product in one command. Writes the cloud settings from the sample, the two-gate
  backlog, the code owners file, installs the engine with its lock, places the library's installed documents,
  Spec Kit's generated files and state (now manifest `product` files, 46), the hooks' shared protected-paths
  module, the starter folders and seeds, then `AGENTS.md` with the product's name, the constitution draft
  with Article 2.1 as the two-gate mode needs it and the delegation record the gate policy approves under.
  Never overwrites; refuses a product that has the engine. Neutral templates under `tools/sdd_init_templates/`;
  the library's own copies of the four protected names are the owner's `cp` (`docs/owner-steps.md`, step 4).
  `tests/test_sdd_init.py` (20) proves lock check, driver, hook tests and the absence of first-product text
  against a product written from this checkout.
- `sdd-cloud onboard`: the owner's cloud onboarding steps from the product's settings, for a foundry that
  exists (the product joins it under its `bucket_prefix`) or for none; `docs/onboarding.md`.
- `tools/sdd_amend_constitution.py`: after a constitution change outside the constitution gate, the G1
  record the driver would write, and the one commit that carries both (lesson 1).
- `docs/lessons.md`: twelve lessons from the first product and the controls they became.
- `pipeline/proposed/engine-ci.yml`: the engine's own checks, for a person to install.
- `docs/proposals/coordinator-in-the-cloud.md` and ADR-ENGINE-02 (proposed): the coordinator's scheduled
  duties as a scheduled cloud job; the owner decides.
- Still the first product's: the library's domain packs (skills, agents, instructions, standards, semantics,
  regulatory, presets), the cloud module's history under `tools/sdd-cloud/docs/`, the Australian-region
  check in `sdd_cloud/config.py`. Each is a named decision in `docs/independence.md`.

## 0.1.2

- The two-gate mode, ADR-ENGINE-01 (owner, 23 December 2026: a person decides "when a feature starts through the SDD stages and one after the merge happens for the PR stage"; "Build it"). A `start` gate joins the driver's gates: a tier that lists it in `gate_policy` makes the feature `awaiting start` before its first run, until `sdd approve <id> start`; `sdd review` shows the brief from `features.yml`; it is decided on the laptop, never a workflow step, so no agent or cloud job runs for a feature nobody approved. `defaults.governed_gates` is `all` (the default: every gate a person's in a governed repository, as before) or `policy` (the tier's list decides; a clean gate is approved in the name of the delegation record's delegate, which also writes the library record, and waits for a person when no valid delegation exists). Constitution and pr stay always a person's; `spec` is now the policy's like plan and tasks (the sample backlog keeps it in every tier). The cloud never decides the start gate. Held by `tests/test_driver_gates.py` (13 tests, failing first). The first product keeps `governed_gates: all` until its constitution is amended.

## 0.1.1

- The 40 adapted files are decided (owner, 23 December 2026: "port any relevant pointed and specific changes from the product into the proto-foundry ... so we keep this proto-foundry as source of truth going forward"). 35 become verbatim: the 26 Spec Kit command files (13 skills, 3 govgates extension copies, 10 composed presets) are the library's commands composed with Spec Kit's templates, so this root's copies are the engine's and the library's `C-speckit-preset-governed-sdd/commands/` stay their source (the manifest had matched the 16 skills to the wrong library file); the product's delegation texts (A1, guardrails, agent-authority matrix, context manifest, `check_gate.py` with `is_delegated_agent`) are ported into `library/`; where the library was newer than the product (FROZEN-INVENTORY, PROMPT-REGISTRY, D01 template) this root takes the library's text; `guard_bash.py` is verbatim with the switch above. 3 become seeded (`.claude/settings.json`, whose product allow rules are ported into the library's copy, `.github/CODEOWNERS`, `.gitleaks.toml`). 2 are the product's registers (`integration-catalogue.yaml`, `graph-permission-register.yaml`): listed under `library_installed` as templates the product fills in. `tools/sdd_engine.py` reads `library_files.seeded` (test first, 19 installer tests pass). Observed on a copy of the product: `upgrade` replaces the 35 and keeps the 3 seeded files, then `check` says ok. Three copies the hook denies the agent wait for the owner: `PROMPT-REGISTRY.yaml` and the D01 template into this root, `settings.json` into the library.
- Gate decisions by an agent become one switch per product (owner decision, 23 December 2026): `guard_bash.py` allows `sdd approve`, `reject`, `merge` and `mark-merged` only where the product's `agent.env` sets `SDD_GATE_DECISIONS_BY_AGENT` to the delegation record that permits them; `wave-check`, `reset`, `rebind` and `constitution --skip` stay a person's. The hook and its tests are staged in `docs/proposals/gate-decisions-switch/` (observed: 14 cases pass on a scratch copy) because their places are human-owned; the owner copies them in and adds the commented example line to the root `agent.env`.

## 0.1.0 (22 December 2026): assembled

- The driver, the cloud module and the governed SDD library brought together from three repositories (`docs/sources.md`), as a flat copy of each source commit.
- The root keeps a product's paths (README, "Why the root looks like a product").
- `engine-manifest.yaml`: the first split of installed files into verbatim, adapted and product, from a hash comparison of the SRIH repository against the library; the 30 library files SRIH holds verbatim that this root does not keep (standards, semantics, regulatory, policy, lint configs) are listed as `library_installed` with their source in `library/`, for the library's own installer.
- `tools/sdd_engine.py`: the lock-file installer of the proposal (step 3): `install`, `check`, `diff`, `upgrade`, with `.sdd-engine.lock` in the product and `local_patches` for a product's deliberate changes. 18 tests in `tests/test_sdd_engine.py`, each named for the rule it holds, observed failing before the module existed. A dry run installed this checkout into an empty folder: 753 files, 3 seeded, 40 adapted skipped, `check` ok.
- The cloud module's two engine changes (proposal step 4): `browser_channel_env` in `sdd-cloud.yaml` names the product's browser channel variable, which the job removes and the pictures check reports, so the module no longer carries a product's name (a test keeps it so); the product's `.sdd-engine.lock` is read by `sdd_cloud/engine_lock.py`: `run` and the intake refuse a main checkout whose engine files drifted from it (local patches excepted), every outcome record carries `engine: {version, commit}` or null, and `pull` prints it. 12 tests in `tools/sdd-cloud/tests/test_engine_in_cloud.py`, failing first. The root `sdd-cloud.yaml` sets the key to SRIH's variable so the first product keeps today's behaviour at its cutover.
- `engine-manifest.yaml`: `.claude/hooks/protected_paths.py` moved from the library verbatim list to `product`, because the root copy became the engine's own configuration (commit 514ac69); the installer never copies it into a product. Observed on a copy of the SRIH checkout: `install` refuses while the seven step 4 files differ, succeeds once they are removed, and `check` says ok.
- Not yet: the history; the sample product at the root in place of SRIH's example settings; the 40 adapted-file decisions.

- The cloud module's suite, run here on 22 Dec 2026: 1,041 passed, 12 skipped, 8 failed and 13 errors in 1,074 tests (10 min 28 s). Every failure is one of three kinds, none a fault in the module: (a) 16 tests in `test_dlg001_proposal.py`, `test_dlg001_wave_approvals_proposal.py`, `test_dlg001_waves_proposal.py` and `test_phase7_rule_changes_proposal.py` read the product's DLG-001, constitution and `AGENTS.md` to check the owner's patches are applied: product-side checks, which the proposal moves to the product (section 5, "driver patches"); (b) 2 tests in `test_driver_adapter.py` run `git show 7203d19:tools/sdd.py`, the driver before the cloud adapter, which this repository's history does not hold until step 5; (c) 3 tests in `test_image_build.py` read the root's `.gcloudignore` and the tracked file list: `.gcloudignore` was then copied in (2 pass), and the third passes once the files are committed. The remaining 1,041 (the round trip, dispatcher, gate suite, train, merge step, coordinator, waves, intake, pushes, the two end-to-end flows on the sample repository) pass unchanged.
- `tests/e2e.sh` and `tests/e2e-wave.sh` remove `governance/` from their sandbox copy, because the engine's root carries the library's gate checker and the driver treats any repository that has it as governed.

Open items carried from the assembly (the owner's, in `docs/owner-steps.md`):

- `AGENTS.md` is drafted at `docs/AGENTS.proposed.md`; `CLAUDE.md` imports it, so it has to move into place.
- `gitleaks` reports four false positives in `library/MANIFEST.json` (file hashes) until the allowlist block in `docs/owner-steps.md` is added to `.gitleaks.toml`.
- `.claude/hooks/protected_paths.py` still protects the product's list (driver, workflows, prompts), which here are the files agents change; align it with `AGENTS.md` before agents build in this repository.
- The 40 `adapted_decision_pending` files in `engine-manifest.yaml`: port each change into `library/`, or mark the file seeded.
- The driver's end-to-end tests came from the orchestrator and were written for its older driver (1,297 lines against 1,763 here). Observed 22 Dec 2026: on the orchestrator's own driver `tests/e2e.sh` passes all 57 checks; on the driver here it passes the first 12 (manifest, constitution gate, roadmap, wave ordering, the spec gate stop) and fails from the constitution amendment and the spec revise round on, then aborts; `tests/e2e-wave.sh` passes 9 and fails 6 (the guided wave no longer completes with the fake agent); `tests/e2e-governed.sh` (with `SDD_LIBRARY` set to `library/`) passes its first 7 checks and stops where the driver's independent review, which the fake agent does not play, blocks the constitution approval. The driver evolved in the product repository without these tests. Bringing them up to the current driver is its own task; until then they are not evidence for a driver change.
