# Phase 5: parallel code gates — plan and cost note

**Ready for review.** This document holds the plan and the cost note. Coordinator's brief: 11 Dec 2026, about 04:55, relaying the owner.

**Decided (the owner, in this session's chat, 11 Dec 2026):** part A with 8 shards at the heavy size (DEC-SDDC-GATE-01). Part A is tasks T075 to T080 in `tasks.md`; parts B to E come back for review first.

**Part B started (the owner, 11 Dec 2026: "Start part B").** Its inventory ([`phase5-numbers-inventory.md`](phase5-numbers-inventory.md), T081) proposes one change to row B below. Instead of building with provisional numbers, the merge step finds a collision after the fact and renumbers the feature's number, so agents' instructions do not change.

**Decided (the owner, in this session's chat, 11 Dec 2026: "Approve both"):** numbers are renumbered after the fact, with no provisional numbers, and a G3 made stale by renumbering is re-approved at the code gate. Part B is tasks T082 to T085.

**Part C started (the owner, 11 Dec 2026: "Start part C").** It is tasks T086 to T089. Item 8's `sdd seed-record` is on the base, so part C calls it after the merge commit; `tools/sdd.py` does not change.

**Part D started (the owner, 11 Dec 2026: "Start part D").** It is tasks T090 to T095. Asked in this session's chat how a train's throwaway branches get their seed records, the owner chose "Driver patch (Recommended)": `sdd seed-record F-NNN --worktree <train folder>`, which the owner applies. Until then, a car that needs the driver's seed records stops before its suite. The plan said D comes after A to C have run on real features; A's first real gate suite (T080) is still the owner's, so the train is tested with stand-ins and built on real history without starting real suites.

**Name:** `tasks.md` already has a "Phase 5: portability and hardening" (T053 to T058). In `tasks.md` this work is "Parallel code gates, part A (T075 to T080)", after Phase 5.

## The problem (Source: the brief)

- A code gate runs on the laptop, one at a time, in about 1.5 h:
  - a 40-minute full suite;
  - a base merge that renumbers the pack and ids;
  - hand regeneration of the data.
- Four ready features take about 6 h.
- **Goal:** a code gate in 20 to 25 minutes, with several in parallel.

## Plan

| Part | What it does | Where the code goes | New requirement (PROPOSAL) |
|---|---|---|---|
| **A. Gate suite in the cloud** | `sdd-cloud gate-suite F-NNN` sends the feature's head as it is. One Cloud Run execution runs N tasks: task *i* runs `vitest run --shard=i/N` with the JSON reporter. One more task runs gitleaks over merge base..HEAD and the e2e specs the feature names. The laptop joins the results into one report, with pass, fail and time per file and the commit tested. Each task's log stays in the log bucket, so the evidence is Observed. A missing shard makes the result `incomplete`, never `passed`. | `sdd_cloud/gate_suite.py` (new); `job/entrypoint.py` (a new job kind, `gate-suite`); `terraform/jobs.tf` (a new job, `sdd-gate-suite`, with `task_count` N) | **FR-59** the sharded suite and its joined report; **FR-60** the evidence (commit, per-file results, logs, gitleaks range, e2e specs); **NFR-16** a gate suite finishes in 25 min or less |
| **B. Numbers at merge** | Features build with provisional numbers: pack version, GEN and R ids, architecture section, record-store rule ids (RS-nn). A merge step merges the base, gives each provisional number the next free final number, and updates every reference. **First task:** an inventory of each numbered thing, where it is set and where it is referenced. Seen so far: `data/synthetic/config/pack.json` and the answer keys for the pack version; the generation log, seeds and record file names for GEN and R ids; `docs/architecture/architecture.md`; RS-nn in specs and the constitution. | `sdd_cloud/merge_step.py` (new), run as a cloud stage kind `merge-step` or on the laptop. The driver's own merge is unchanged. | **FR-61** |
| **C. Regenerate in the merge step** | Generated folders (`data/synthetic/answer-key`, `generated`, `seeds`, `directory/generation-log.json`) are never merged by hand. The merge step takes the base's copy, runs `npm run generate`, then `sdd seed-record F-NNN` for the seeds (item 8, once the owner applies it). A seed that is not version-only stops the step for the owner. | the same `merge_step.py` | **FR-62** |
| **D. Merge train** | After A to C are proven: `sdd-cloud train F-A F-B F-C` prepares A, A+B and A+B+C with the merge step and runs a gate suite on each, in parallel. Each feature still gets its own gate decision (owner preference). If A is rejected, B's A+B result no longer counts, and B is run again on its own. | `sdd_cloud/train.py` (new) | **FR-63** |
| **E. Slow tests** | From A's per-file times: the 20 slowest files, with proposed cuts. For example, the access probe allows 900 s, and started-system suites restart the system each time. Proposals only, for files owned by features; no test weakened. | `docs/phase5-slow-tests.md` (a report, no code) | none |
| F. Per-feature pack fragments | Out of scope (the brief). | | |

**Not changed:** `tools/sdd.py`, `tools/sdd_governed.py` and `workflows/**`. If B or C turns out to need them, I stop and ask for the owner's own OK first.

### Tests (written first, one commit per task)

- **A:**
  - the shard commands for N tasks;
  - joining shard results per file;
  - a missing, failed or timed-out shard gives `incomplete` or `failed`, never `passed`;
  - the gitleaks range is merge base..HEAD;
  - the e2e specs come from the feature's own list;
  - a job-kind test with a stand-in vitest, as the stage tests use a stand-in Spec Kit;
  - a Terraform check that the new job has N tasks and its own size.
- **B:** on synthetic repositories:
  - two features that both took GEN-025 and pack 2.19.0: the second gets GEN-026 and 2.20.0, with every reference updated;
  - a number the inventory does not know stops the step;
  - running it twice changes nothing.
- **C:** a stand-in `npm run generate`; generated folders taken from the base; a seed that is not version-only stops the step.
- **D:** the train's order; each feature's own result; A rejected makes B's result void.

### Commands the owner runs (no push, no image rebuild or apply by me)

- `terraform apply` for the new `sdd-gate-suite` job, after A.
- The image rebuild for the new job kind, after A.
- **A quota check:** N tasks × the task's vCPU must fit the project's Cloud Run CPU quota in australia-southeast1, together with the 10 stage slots (Inferred; the quota is in the console).

### Order

The owner reviews this plan and decides the cost note. Then:
- A (about 6 tasks), with E alongside it, since E uses A's per-file times;
- then B (inventory first), then C, then D after A to C have run on real features.
- I report after each task.

## Cost note — decision needed before A

**Prices (Observed, 11 Dec 2026):** Google's Cloud Run pricing page, Jobs table, region selector set to Sydney (australia-southeast1), default prices in USD:
- $0.0000216 per vCPU-second;
- $0.0000024 per GiB-second.

The page also lists a free tier of 240,000 vCPU-seconds and 450,000 GiB-seconds a month. I leave it out, because the stage jobs already use it (Inferred).

**Cost of one task-minute:**
- 8 vCPU / 16 GiB, the heavy size today: **$0.0127**;
- 4 vCPU / 8 GiB: $0.0063.

**Formula:** cost per gate = (N shards × the shard's minutes + the e2e and gitleaks task's minutes) × the task-minute price.

**ASSUMPTIONS, not measured; A's first runs measure them:**
- each shard spends 6 minutes on set-up (repository, `npm ci`);
- the laptop's 40-minute suite divides evenly over N, plus 20% for uneven files;
- the e2e and gitleaks task takes 10 minutes;
- an 8-vCPU task runs the tests at the laptop's speed. The second row of each pair below assumes 1.5 times slower.

| Shards (8 vCPU each) | Wall time | Per gate | Per day, 6 gates | Per 22 working days |
|---|---|---|---|---|
| 4 | 18 min (24 if slower) | $1.04 ($1.34) | $6.23 ($8.06) | $137 ($177) |
| **6** | **14 min (18)** | **$1.19 ($1.50)** | **$7.15 ($8.97)** | **$157 ($197)** |
| 8 | 12 min (15) | $1.34 ($1.65) | $8.06 ($9.88) | $177 ($217) |

- **A merge train of 3 features** runs 3 gate suites, so about three times one gate.
- **Storage and logging** add little: a few MB of results and logs a gate (Inferred).
- **PROPOSAL:** 6 shards at today's heavy size. That is about $1.20 to $1.50 a gate and $7 to $9 a day at 6 gates, well inside the 20 to 25 minute goal. After the first five gates, the measured minutes replace these assumptions.

**The owner decides:**
1. Is about $1 to $1.65 a gate, and $6 to $10 a day at 6 gates, acceptable?
2. How many shards, and which size?
3. A monthly cap or budget alert? I cannot set one; the owner does it in the billing console.

## Sources used

| Source | Version |
|---|---|
| The coordinator's Phase 5 brief, relaying the owner | 11 Dec 2026, about 04:55 |
| https://cloud.google.com/run/pricing (Jobs, region Sydney) | read 11 Dec 2026 |
| https://docs.cloud.google.com/run/docs/locations: australia-southeast1 is Tier 2 | read 11 Dec 2026 |
| `tools/sdd-cloud/terraform/variables.tf`: heavy 8 vCPU, 16 GiB, australia-southeast1 | `chore/sdd-cloud` HEAD |
| `tools/sdd-cloud/docs/spec.md` (FR-01 to FR-58, NFR-01 to NFR-15), `tasks.md` (Phase 5 = T053 to T058; last task T074) | `chore/sdd-cloud` HEAD |
