# ENG-01: the coordinator pass — specification

**Ready for review.** Built 24 December 2026 on the defaults of section 8 (owner: "Build with defaults"). The owner accepted ADR-ENGINE-02 on 24 December 2026 ("approve ADR-ENGINE-02, plan it as an
engine feature"). This is the feature's specification; `plan.md` says how and `tasks.md` in what order. Nothing is
built yet. IDs here (`ENG1-FR-`, `ENG1-NFR-`, `ENG1-US-`, `ENG1-SC-`) are the engine feature's own.

| | |
|---|---|
| Feature | The coordinator's scheduled duties run in the cloud: a `pass` job on a schedule keeps the gate watch, prepares pr gates and reports what waits |
| Area | `tools/sdd-cloud/` (the cloud module), its Terraform, the library's gate watch rule |
| Decision | `docs/adr/ADR-ENGINE-02-coordinator-in-the-cloud.md` (accepted); `docs/proposals/coordinator-in-the-cloud.md` |
| Owner | The product owner. Drafted by a coding agent |
| Labels | **Source** (a named file), ASSUMPTION, PROPOSAL, `[NEEDS CLARIFICATION]`, as in the cloud module's spec |

## 1. Problem

**Source (`docs/lessons.md`, lesson 2; the first product's coordinator notes of 9 to 10 and 21 December 2026):**
the gate watch, the duty of noticing that a feature waits at a gate and acting or telling a person, was held by a
Claude Code session on the owner's laptop. A gate waited 5 hours when that session's one-shot alarm was not
re-armed, and 13 hours when a question it asked blocked its heartbeat. The rule it followed (**Source:** the
first product's `AGENTS.md`, "Coordinating features under a delegation (gate watch)") is right; its host is not:
a scheduled duty inside a conversational session, on a machine that sleeps, has no guarantee of running.

## 2. What the cloud already does

**Source (module docstrings in `tools/sdd-cloud/sdd_cloud/`):**

| Duty | Where it runs today | Module |
|---|---|---|
| Start queued runs within the budget, on a schedule | cloud, `sdd-dispatch` every `dispatch_interval` | `dispatch.py` |
| Start ready features while `auto_start` is on | cloud, the coordinator job's `start` kind | `starter.py`, `cloud_status.py` |
| Draft and, under the delegation, approve spec, plan, tasks, convergence and (under wave approvals) pr | cloud, `sdd-coordinate` | `coordinate.py`, `delegated.py` |
| Retry a failed run, within limits | cloud, the `requeue` kind | `retries.py` |
| Merge an approved feature into its wave, with the merge step; keep running features caught up | cloud, under wave approvals | `wave_merge.py`, `wave_catch_up.py` |
| Run the gate suite at the pr gate | cloud, `sdd-gate-suite`; queued by the coordinator under wave approvals, by the laptop otherwise | `gate_suite.py`, `waves.py` |
| Push `sdd/*` branches and open the wave's pull request as the GitHub App | cloud, the coordinator job's `push` kind | `github_push.py` |
| Show what needs a person | laptop, `sdd-cloud status` and `watch`, read by a person or a session | `monitoring.py`, `events.py` |

What is still a laptop session's, and why it matters:

1. **The watch itself.** Nothing in the cloud notices that a gate has waited too long. `status` lists waiting
   gates when someone runs it. Under wave approvals the two owner gates wait for the owner by design; a gate
   that the delegation should have decided but did not (a `delegation-refused` event, a draft the owner must
   read) waits unseen until a person runs `status`.
2. **Preparing the pr gate outside wave approvals.** The first product runs `coordination: {mode: delegated}`
   without wave approvals (**Source:** its `sdd-cloud.yaml`, line 98). There the laptop session queued the gate
   suite for a feature at its pr gate, pulled the results and ran the pictures check before the owner decided.
3. **Telling the owner.** The session drafted the notes and records a person reads. There is no push
   notification (**Source:** the cloud module's spec, owner decision Q6).

## 3. Scope

**In:** a scheduled `pass` of the cloud that holds the watch in code, prepares the pr gate outside wave approvals,
and writes one report of what waits for a person, which `sdd-cloud status` shows first. The gate watch rule in
the library then describes the pass, and a laptop session becomes optional.

**Out:** no decision moves to the cloud. The start gate, the pr gate, the constitution and `land` stay a
person's (ADR-ENGINE-01). The pictures check stays on the laptop (**Source:** the cloud module's spec, owner
decision Q13: the owner accepted cloud pictures with a laptop check at each pr gate); the pass reports that it
is due. No push notification (Q6). No second image (section 7).

## 4. User stories

- **ENG1-US-01, the owner:** when a feature waits for a decision that is mine, `sdd-cloud status` tells me so
  within fifteen minutes of it starting to wait, with how long it has waited and the one command that records
  my decision, whether or not any session runs on my laptop.
- **ENG1-US-02, the owner:** when a gate the delegation should have decided has waited more than thirty minutes,
  I see an incident the next time I look, and the record of it stays in the bucket's events.
- **ENG1-US-03, the owner:** when a feature reaches its pr gate, its gate suite has already run by the time I
  look, and the report says whether it passed and that the pictures check is due on the laptop.
- **ENG1-US-04, the coordinator agent (a session, when one runs):** `status --json` gives me the same pending
  report, so I report it and never keep a list of my own.

## 5. Requirements

| ID | Requirement |
|---|---|
| ENG1-FR-01 | A new job kind, `pass`, runs on the job image under `SDD_JOB_KIND=pass`, at the light size, started by Cloud Scheduler every `pass_interval` (PROPOSAL: 15 minutes) and never by a person's command alone. One pass takes a lock (`locks/pass.json`, as the dispatcher's) so two passes never overlap. |
| ENG1-FR-02 | A pass reads the bucket (leases with their history, the queue, events, the newest driver snapshot) and Cloud Run's running executions. It writes the report of ENG1-FR-04, publishes the events of ENG1-FR-05, and queues the gate suite of ENG1-FR-06. It never moves a lease to a decided state, records no gate decision, pushes nothing and reads no secret. |
| ENG1-FR-03 | What waits for a person is worked out from facts the bucket already holds: a `held` lease whose stage stopped at a gate, with the time it became held (`history`, the entry `to: held`); a `decision-waiting`, `delegation-refused` or `draft` event the coordinator left for a person; a lease `failed` or at `retry-limit`; a secret found. A feature pulled to the laptop and waiting there is known only from the newest snapshot (`state/latest.json`): the report says the snapshot's commit and age, and marks those rows "as of the snapshot". |
| ENG1-FR-04 | The pass writes `reports/pending.json` and `reports/pending.md`, replaced each pass: one row per thing that waits, needs-action first, with the feature, the gate or state, who it waits for (the owner, the delegation, a person for a failure), since when, for how long, and the one command that acts. The report carries the pass's time, the snapshot's commit and age, and the vCPU and slots in use as `status` shows them. |
| ENG1-FR-05 | A gate waiting for a decision longer than `coordination.overdue_minutes` (PROPOSAL: 30; 0 turns it off) is an incident: the pass publishes a `gate-overdue` event for it, once per pass while it is overdue, with the gate, who it waits for, the minutes waited and the command. The owner's own two gates are included: the incident says the wait is the owner's, so a wait the owner chose is still visible and never alarming. |
| ENG1-FR-06 | Outside wave approvals, for a feature held at its pr gate whose repository has `gate_suite` settings and whose head has no suite result and no suite queued or running, the pass queues one gate suite as the laptop's `gate-suite` command does, once per head. Under wave approvals the coordinator already does this (FR-87 of the cloud module); the pass queues nothing then. |
| ENG1-FR-07 | The report names the laptop steps that remain for a feature at its pr gate: the pictures check (Q13) and the owner's `decide`; under wave approvals, the wave's end approval. It never says a step is done that the bucket does not show as done. |
| ENG1-FR-08 | `sdd-cloud status` shows the newest pending report first, with overdue gates at the top and the time since the last pass; `status --json` carries it as `pending`. If the newest pass is older than two intervals, `status` says the pass is not running and names the Scheduler job. `watch` prints each `gate-overdue` event with its command. |
| ENG1-FR-09 | A pass that cannot read the bucket, or finds a stale snapshot, still writes the report with what it could read and a `warnings` list, and exits 0; a pass never retries itself. An exception in one feature's row is one warning, not a failed pass. |
| ENG1-FR-10 | Terraform adds the `sdd-pass` job (light size, timeout PROPOSAL 10 minutes, the dispatcher's identity, since the pass starts the suite job as the dispatcher does and reads and writes the bucket's state objects) and a Cloud Scheduler job `sdd-pass` on `pass_interval`, both behind `create_jobs`, in the same region as the rest. The residency check covers them. |
| ENG1-FR-11 | The library's gate watch rule (the AGENTS template, "Coordinating features under a delegation") says the cloud's pass holds the watch and writes the report; a session reads `status` and acts on it, keeps no list of its own, and treats a `gate-overdue` event as an incident to report to the owner at their next message. The first product's copy is the owner's to update (the file name is protected). |
| ENG1-FR-12 | `docs/runbook.md` gains a section for the pass: what it does, how to read the report, what to do when `status` says the pass is not running, and how to turn the incident off (`overdue_minutes: 0`). `docs/sdd-cloud-yaml.md` documents `coordination.overdue_minutes`. |

| ID | Non-functional requirement |
|---|---|
| ENG1-NFR-01 | No new permission beyond the dispatcher's: read and write the bucket's state and report objects, list executions, start the gate-suite job. No secret is mounted in the pass job. |
| ENG1-NFR-02 | A pass with nothing waiting ends in under a minute of light-size time; the report is under 100 KB. About 96 starts a day at the proposed interval, within the vCPU the dispatcher's own passes already reserve. |
| ENG1-NFR-03 | Every object the pass writes is under the repository's prefix when `bucket_prefix` is set (phase 6, SC-11), so passes of two products in one foundry never read each other's leases. One Scheduler job per foundry starts one pass job that iterates the registered repositories (`repositories/`), each under its own prefix, in turn. |
| ENG1-NFR-04 | Standard library plus what the module already uses. The report's rows are computed by pure functions over the bucket's records, tested without a cloud (folder store, fake runner), as every other module is. |

## 6. Success criteria

| ID | Criterion | How it is shown |
|---|---|---|
| ENG1-SC-01 | A gate cannot wait unseen: within one interval of a gate starting to wait, the report names it; within one interval of `overdue_minutes`, an event records it. | Tests with a folder store and a clock; one observed run in the foundry with a feature held at a gate. |
| ENG1-SC-02 | The laptop session is optional: every duty in the first product's gate watch rule has a cloud owner or an owner command, listed in the runbook section. | The runbook table; a day of the first product's remaining features run with no laptop session, reviewed by the owner. |
| ENG1-SC-03 | Nothing a person owns moves: no `approve`, `reject`, `merge`, `land`, push or secret read in the pass's code path. | A test that the pass's store writes are only `reports/`, `events/`, `queue/` (suite entries), `gate-suite/` (the suite's own upload) and `locks/`; the hook tests unchanged. |

## 7. Decisions carried in

- **Source (ADR-ENGINE-01):** the start and pr gates and the constitution are a person's; the pass changes none of that.
- **Source (cloud module spec, Q6):** no push notifications; the report is pulled by `status`.
- **Source (cloud module spec, Q13):** the pictures check runs on the laptop; the pass reports it as due.
- **Source (this repository's Terraform, `jobs.tf`):** one image for every job; the pass is a job kind on it, not a second image.
- **Source (phase 6, SC-11):** a repository's objects live under its prefix; the pass respects it.

## 8. Open questions for the owner

Each has a recommended default; the plan assumes it.

1. **Interval** (ENG1-FR-01): every 15 minutes. `[NEEDS CLARIFICATION: 15, 10 or 30 minutes?]` Default 15, matching the gate watch rule's 30-minute incident with one pass of margin.
2. **Overdue threshold** (ENG1-FR-05): 30 minutes, from the first product's rule. `[NEEDS CLARIFICATION: keep 30?]` Default 30.
3. **The owner's own gates in the incident** (ENG1-FR-05): include them, labelled as the owner's. `[NEEDS CLARIFICATION: or only gates the delegation should have decided?]` Default include, because the lesson's 13-hour wait was a pr gate.
4. **Queueing suites outside wave approvals** (ENG1-FR-06): yes. `[NEEDS CLARIFICATION: or leave the suite to the owner's command?]` Default yes; the first product's remaining six features are outside wave approvals.

## Sources used

| Path | Version | Hash (first 12) |
|---|---|---|
| `docs/adr/ADR-ENGINE-02-coordinator-in-the-cloud.md` | this branch | see git |
| `docs/proposals/coordinator-in-the-cloud.md` | this branch | see git |
| `docs/lessons.md` | this branch | see git |
| `tools/sdd-cloud/sdd_cloud/{dispatch,starter,coordinate,delegated,monitoring,events,lease,waves,wave_merge,wave_catch_up,github_push,pictures}.py` | v0.2.2 | see git |
| `tools/sdd-cloud/terraform/{jobs,scheduler,iam,variables}.tf` | v0.2.2 | see git |
| `tools/sdd-cloud/docs/spec.md` (FR-36 to FR-44, FR-49, FR-50, FR-58, FR-59, FR-71, FR-73, FR-87, Q6, Q13, SC-11) | v0.2.2 | see git |
| The first product's `AGENTS.md`, "Coordinating features under a delegation (gate watch)" and `sdd-cloud.yaml` line 98 | base `b7a17ee10f6` | read-only |
