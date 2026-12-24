# ENG-01: the coordinator pass — plan

**Ready for review.** How the feature in `spec.md` is built. Every number is a PROPOSAL unless marked Source.
The plan assumes the defaults of the spec's open questions; a different answer changes a setting, not the design.

| | |
|---|---|
| Area | `tools/sdd-cloud/sdd_cloud/`, `tools/sdd-cloud/job/entrypoint.py`, `tools/sdd-cloud/terraform/`, `tools/sdd-cloud/docs/`, `tools/sdd_init_templates/library-A2-neutral.md` |
| Language | Python 3.11, standard library plus the module's existing dependencies; Terraform as the module has it |
| Tests | `tools/sdd-cloud/tests/`, folder store and fake runner, as every module; each test named for the requirement it holds |
| Size | PROPOSAL: about the phase 6 intake package: one new module, one job kind, two Terraform resources, three docs, one template |

## 1. Summary

A pass is a reader that leaves three things behind: a report, events and, outside wave approvals, a queued gate
suite. It decides nothing. Its facts come from objects other code already writes (leases with history, events,
the queue, the snapshot), so the design is mostly a pure function from those records to a report, plus a thin
job kind and a schedule. `status` becomes a viewer of the report rather than a recomputation, and the gate
watch rule in the library points at the pass.

## 2. Design

### 2.1 `sdd_cloud/pass_report.py` (new): the report as a pure function

```
pending_rows(leases, events, queue, snapshot_status, now, settings) -> list[Row]
overdue(rows, now, overdue_minutes) -> list[Row]
suite_wanted(rows, suite_results, queue, running, settings) -> list[Row]   # ENG1-FR-06
render_markdown(report) -> str
```

- `Row`: `feature, kind` (`gate`, `failed`, `secret`, `retry-limit`, `delegation-refused`, `draft`),
  `gate, waits_for` (`owner`, `delegation`, `person`), `since` (ISO), `minutes`, `command`, `source`
  (`cloud` or `snapshot`), `laptop_steps` (ENG1-FR-07).
- `since` for a cloud-held gate is the lease's `history` entry `to: held` (**Source:** `lease.py`,
  `move_lease` appends `{from, to, at}`); for a snapshot row it is the snapshot's time, and `source` says so.
- `command` is the same text `monitoring.feature_row` prints today, reused, not re-worded.
- The functions take plain dicts and lists, so the tests build records by hand as `test_cloud_status.py` does.

### 2.2 The pass itself: `sdd_cloud/coordinator_pass.py` (new) and the job kind

```
run_pass(store, runner, config, now) -> PassReport
```

1. Take `locks/pass.json` as `dispatch.py` takes its lock (same helper); a live lock means exit 0 with a log line.
2. Read: `monitoring.all_leases`, `events.read_events`, the queue entries, the suite results, the running
   executions of the step, coordinate and suite jobs; `cloud_status` for the snapshot only if it is fresh (its
   own check), else a warning and no snapshot rows (ENG1-FR-09).
3. Compute rows, overdue rows, suites wanted.
4. Write `reports/pending.json` and `reports/pending.md` (replace); publish one `gate-overdue` event per
   overdue row (`events.publish`, kind added to the known kinds); queue each suite wanted with the laptop's
   `gate_suite.queue_suite` helper (whatever name it has; reuse, never a copy).
5. Release the lock. Exit 0 always; warnings are in the report and the log.

`job/entrypoint.py`: `if kind == "pass": return pass_job()`, next to `dispatch_job`; the docstring lists it.

With `bucket_prefix` (ENG1-NFR-03): the pass job runs with no `SDD_CLOUD_PREFIX`; it lists `repositories/` and
runs `run_pass` once per registered prefix, each with `repository_store`, plus once for the bucket's own keys
if a lease exists there (the first product's case). One Scheduler job, one pass job, every repository.

### 2.3 `monitoring.py`: status shows the report

- `status_data` gains `pending`: the newest `reports/pending.json`, or `None`; and `pass_age_seconds`.
- `status_text` prints the pending rows first, overdue ones marked `OVERDUE <minutes> min`, then the table it
  prints today. If `pass_age_seconds` is over `2 * interval` (the interval is written into the report by the
  pass, from `pass_interval` passed as `SDD_PASS_INTERVAL_MINUTES`), the first line says the pass is not
  running and names `sdd-pass`.
- `watch`: `gate-overdue` is printed with its command, like `decision-waiting`.

### 2.4 Settings

`coordination.overdue_minutes` (int, default 30, 0 off) joins `read_coordination` in `config.py`, with the
usual unknown-key and type checks. Nothing else in `sdd-cloud.yaml` changes; the interval is Terraform's,
since Scheduler owns it (as `dispatch_interval` is).

### 2.5 Terraform

- `jobs.tf`: `google_cloud_run_v2_job.pass`, name `sdd-pass`, light size, `SDD_JOB_KIND=pass`,
  `SDD_PASS_INTERVAL_MINUTES` from the interval variable, the dispatcher's service account, timeout
  `var.pass_timeout` (PROPOSAL 600s), behind `create_jobs`, no secret.
- `scheduler.tf`: `google_cloud_scheduler_job.pass` on `var.pass_interval` (PROPOSAL `*/15 * * * *`, UTC),
  the same shape as `dispatch`.
- `iam.tf`: `scheduler_launches_pass`; the dispatcher's account already may start the suite job and use the
  state objects (**Source:** `iam.tf`, the dispatcher's grants).
- `variables.tf`: `pass_interval` (cron, validated like `dispatch_interval`), `pass_timeout`.
- `tests/check_locations.py` picks the new resources up by type; `test_terraform_checks.py` gains the two names.

### 2.6 The library and the docs

- `tools/sdd_init_templates/library-A2-neutral.md`: the "Coordinating features under a delegation" rule
  rewritten for the pass (ENG1-FR-11). The library's own `A2-AGENTS.md` is the owner's `cp`, as in
  `docs/owner-steps.md` step 4.
- `tools/sdd-cloud/docs/runbook.md`: section 11, "The pass": what it does, the report, the pass is not
  running, turning the incident off, the duties table (ENG1-SC-02).
- `tools/sdd-cloud/docs/sdd-cloud-yaml.md`: `coordination.overdue_minutes`.
- `tools/sdd-cloud/README.md`: the status row mentions the report; a row for `sdd-pass` in the jobs list.
- `docs/onboarding.md`: the pass is part of a foundry; nothing per product.

## 3. What is not changed

`dispatch.py`, `coordinate.py`, `delegated.py`, `starter.py`, the wave modules, `tools/sdd.py`: the pass only
reads what they write. No new event kinds but `gate-overdue`. No change to the image's files other than the
module's own code (the image is rebuilt from the engine for the release, runbook section 3).

## 4. Risks

| Risk | Handling |
|---|---|
| The pass and the dispatcher both queue a suite for the same head | The suite entry is create-only (`AlreadyExists`), as every queue write is; the pass treats it as already queued. |
| 96 `gate-overdue` events a day for a gate the owner is sitting on deliberately | The event says `waits_for: owner`; `status` shows one row with the count, not 96 lines; `overdue_minutes: 0` turns it off; the owner's own hold (`feature-held`) suppresses the incident for that feature. |
| A stale snapshot hides laptop-side gates | The report says the snapshot's age in its first line and warns when it is older than the base. |
| Two products in one bucket | Rows are computed per prefix; the report of each lives under its prefix; the pass job iterates the register. |

## 5. Evidence at the gates

- Tests first for every requirement, named `test_eng1_fr_NN_...`, observed failing before the code.
- Observed in the foundry, once, by the owner: a feature held at a gate appears in the report within one
  interval; a `gate-overdue` event after `overdue_minutes`; `status` shows both; the pass job's log shows one
  pass under a minute.
- The hook tests unchanged (ENG1-SC-03); the engine's root tests and the full cloud suite pass.
