# ENG-01: the coordinator pass — tasks

**Ready for review.** Built 24 December 2026 on `engine/eng-01-coordinator-pass` (ENG1-T001 to T018); the owner acts T019 to T021 remain. Build order for `plan.md`. Tests first for every behaviour; a task's test must fail before its
code makes it pass. One task per commit, message `ENG1-T### [ENG1-FR-xx] short summary`, on an engine branch
`engine/eng-01-coordinator-pass` from master. Owner acts are marked.

## Phase 0: owner decisions (no code)

- [x] ENG1-T000 **Owner.** Answer the spec's four open questions, or accept the defaults (accepted, 24 December 2026: "Build with defaults") (15 minutes; 30 minutes; the
  owner's gates included; suites queued outside wave approvals). Recorded in `spec.md` section 8.

## Phase 1: the report as a pure function

- [x] ENG1-T001 [ENG1-FR-03, ENG1-FR-04, ENG1-FR-07] Write the failing tests for `pass_report.pending_rows`: a held
  lease at a gate gives one row with `since` from its history; `decision-waiting`, `delegation-refused` and `draft`
  events give rows that say who waits; a failed lease and a retry limit give rows; a secret found gives a row; rows
  from the snapshot carry `source: snapshot`; a feature at its pr gate lists the laptop steps; a held feature
  (`feature-held`) is marked as the owner's hold. — `tests/test_pass_report.py`
- [x] ENG1-T002 [ENG1-FR-03, ENG1-FR-04, ENG1-FR-07] Build `sdd_cloud/pass_report.py`: `Row`, `pending_rows`,
  `render_markdown`, reusing `monitoring.feature_row`'s command texts. — verified by: ENG1-T001 passes
- [x] ENG1-T003 [ENG1-FR-05] Write the failing tests for `overdue`: a gate waiting longer than the threshold is
  overdue; one waiting less is not; threshold 0 gives none; the owner's own gate is included and labelled; a held
  feature is excluded. — `tests/test_pass_report.py`
- [x] ENG1-T004 [ENG1-FR-05] Build `overdue`. — verified by: ENG1-T003 passes
- [x] ENG1-T005 [ENG1-FR-06] Write the failing tests for `suite_wanted`: a feature held at pr with suite settings and
  no result for its head is wanted; one with a result, a queued or a running suite is not; under wave approvals
  nothing is wanted. — `tests/test_pass_report.py`
- [x] ENG1-T006 [ENG1-FR-06] Build `suite_wanted`. — verified by: ENG1-T005 passes

## Phase 2: the pass and the job kind

- [x] ENG1-T007 [ENG1-FR-01, ENG1-FR-02, ENG1-FR-09, ENG1-SC-03] Write the failing tests for `run_pass` on a folder
  store with a fake runner: it writes `reports/pending.json` and `.md`; it publishes one `gate-overdue` per overdue
  row; it queues the wanted suites once (a second pass queues none); a live lock makes it do nothing; a stale
  snapshot gives a warning and a report; an unreadable feature gives a warning, not a failure; the only keys it
  writes are under `reports/`, `events/`, `queue/` and `locks/`. — `tests/test_coordinator_pass.py`
- [x] ENG1-T008 [ENG1-FR-01, ENG1-FR-02, ENG1-FR-09] Build `sdd_cloud/coordinator_pass.py` with `run_pass`, the lock
  (the dispatcher's helper), the suite queueing (the gate suite module's helper). — verified by: ENG1-T007 passes
- [x] ENG1-T009 [ENG1-NFR-03] Write the failing tests for the pass over a shared bucket: two registered prefixes each
  get their own report and events; the bucket's own keys are passed when a lease exists there. — `tests/test_coordinator_pass.py`
- [x] ENG1-T010 [ENG1-NFR-03, ENG1-FR-01] Build the repository loop and `pass_job` in `job/entrypoint.py`
  (`SDD_JOB_KIND=pass`), with the docstring updated. — verified by: ENG1-T009 passes; `test_outcome.py`'s job-kind
  tests pass
- [x] ENG1-T011 [ENG1-FR-05] Add `coordination.overdue_minutes` to `config.py` with its tests (type, default, 0
  allowed, negative refused) in `tests/test_config.py`; document it in `docs/sdd-cloud-yaml.md`.

## Phase 3: status shows the report

- [x] ENG1-T012 [ENG1-FR-08] Write the failing tests: `status_data` carries `pending` and `pass_age_seconds`;
  `status_text` prints the pending rows first with `OVERDUE`; an old report makes the first line say the pass is
  not running and name `sdd-pass`; `watch` prints `gate-overdue` with its command. — `tests/test_cloud_status.py`
  or `tests/test_monitoring.py`
- [x] ENG1-T013 [ENG1-FR-08] Build it in `monitoring.py`. — verified by: ENG1-T012 passes

## Phase 4: Terraform

- [x] ENG1-T014 [ENG1-FR-10, ENG1-NFR-01] Write the failing Terraform checks: `sdd-pass` job and Scheduler job exist
  behind `create_jobs`, light size, the dispatcher's identity, no secret, `pass_interval` validated as a cron,
  the residency check lists them. — `tests/test_terraform_checks.py`
- [x] ENG1-T015 [ENG1-FR-10] Add the job, the scheduler, the IAM member and the two variables; `terraform validate`
  in a copy, never in the owner's folder. — verified by: ENG1-T014 passes

## Phase 5: the library rule and the docs

- [x] ENG1-T016 [ENG1-FR-11] Rewrite the gate watch rule in `tools/sdd_init_templates/library-A2-neutral.md` for the
  pass; add the owner's `cp` into the library's `A2-AGENTS.md` to `docs/owner-steps.md`. A test in
  `tests/test_sdd_init.py` asserts the template names the pass and no hand-kept list.
- [x] ENG1-T017 [ENG1-FR-12, ENG1-SC-02] Runbook section 11, "The pass", with the duties table (each gate watch duty
  and its owner: the pass, a cloud job, or an owner command); `README.md` rows; `docs/onboarding.md` line.
- [x] ENG1-T018 [all] CHANGELOG entry; the full cloud suite and the root tests; `pyflakes`; gitleaks. Version
  PROPOSAL 0.3.0 (a new job and a new setting).

## Phase 6: in the foundry (owner)

- [ ] ENG1-T019 **Owner.** Release 0.3.0; rebuild the image from the engine (runbook section 3) and apply, which
  creates `sdd-pass` and its schedule; the residency check.
- [ ] ENG1-T020 **Owner.** Observe one pass: a feature held at a gate appears in `sdd-cloud status` within one
  interval; after `overdue_minutes` a `gate-overdue` event; the pass job's log shows a pass under a minute.
  Record the observation in the engine's `docs/lessons.md` (lesson 2 closes).
- [ ] ENG1-T021 **Owner.** `cp` the rewritten AGENTS rule into the library and into the first product; one day of
  its remaining features with no laptop session (ENG1-SC-02).
