# Phase 5 part E: the slowest test files, with proposed cuts

**Ready for review.** This is a report, not a change. No test file was changed. Each test file belongs to the feature that wrote it, so a person decides which proposals to take, and through which feature.

Rules kept: no test is weakened, skipped, or given a longer limit (the owner's brief for part E).

## Where the numbers come from

- **Observed:** the Vitest JSON reports of two real gate suites, both on 11 Dec 2026:
  - `F-040-20261211T011455-3596`: 1,391 files in 8 shards;
  - `F-020-20261211T022105-1b19`: 1,448 files in 8 shards.

  A file's seconds are its end time minus its start time in the report. The tables use the median of the two suites.
- F-037's earlier suite has no per-file reports: it ran before `--report` brought the task logs back (T096).
- Each shard runs its files in parallel workers on one 8 vCPU machine, so a file's time includes waiting for the CPU. The ranking and each pattern's share are what count, not the exact seconds.
- **Totals (Observed):** 1,441 files; 26,696 s of file time. The 73 files over 60 s hold 21,757 s, which is 81% of it.

## Four patterns hold most of the time

| Pattern | Files | Seconds | Share | Proposal |
|---|---:|---:|---:|---|
| A file starts a second Vitest run over suites the gate suite already runs | 15 | 7,947 | 30% | P1, P4 |
| A fault suite starts one system per case, and its slow cases wait out the store one after another | 6 large (32 in all) | 3,874 (5,183) | 15% (19%) | P2 |
| A report test walks every view, drill page or export for each viewer, one call at a time | 7 large (84 reports files) | about 2,000 (3,710) | 7% (14%) | P5 |
| An access probe waits out the backend's per-client limit | 8 | 1,779 | 7% | P3 |

Fixing the time per shard is the other gain. A shard cannot finish before its longest file does. Today that file is `document-offline` at up to 1,339 s, even though shards are balanced by time (T100).

## The 20 slowest files

| # | File | Owner | F-040 s | F-020 s | Tests | Where the time goes (Observed) | Proposal |
|---|---|---|---:|---:|---:|---|---|
| 1 | `tests/integration/document-offline.test.ts` | F-024 | 1,080 | 1,339 | 9 | re-runs the area's suites in a second Vitest run, network blocked | P1 |
| 2 | `tests/integration/risk-offline.test.ts` | F-023 | 1,168 | no result | 7 | re-runs the area's suites in a second Vitest run, network blocked | P1 |
| 3 | `tests/integration/commitment-offline.test.ts` | F-021 | 964 | 1,223 | 7 | re-runs the area's suites in a second Vitest run, network blocked | P1 |
| 4 | `tests/system/risk-faults.test.ts` | F-023 | 967 | 984 | 96 | one system per case; slow cases wait out the store one at a time | P2 |
| 5 | `tests/integration/access-offline.test.ts` | F-006 | 901 | 901 | 2 | re-runs the area's suites in a second Vitest run, network blocked | P1 |
| 6 | `tests/integration/relationship-offline.test.ts` | F-025 | 776 | 699 | 8 | re-runs the area's suites in a second Vitest run, network blocked | P1 |
| 7 | `tests/system/access-probe-records.test.ts` | F-013 | 734 | 740 | 4 | waits out the backend's per-client limit, one call at a time | P3 |
| 8 | `tests/system/document-faults.test.ts` | F-024 | 717 | 739 | 75 | one system per case; slow cases wait out the store one at a time | P2 |
| 9 | `tests/system/earlier-features-on-pack-2-8.test.ts` | F-016 | 660 | 759 | 4 | re-runs earlier features' pack suites in a second Vitest run | P4 |
| 10 | `tests/system/commitment-faults.test.ts` | F-021 | 684 | 703 | 73 | one system per case; slow cases wait out the store one at a time | P2 |
| 11 | `tests/system/interaction-faults.test.ts` | F-016 | 685 | 685 | 67 | one system per case; slow cases wait out the store one at a time | P2 |
| 12 | `tests/integration/register-offline.test.ts` | F-014 | 600 | 600 | 1 | re-runs the area's suites in a second Vitest run, network blocked | P1 |
| 13 | `tests/system/register-write-faults.test.ts` | F-014 | 518 | 597 | 55 | one system per case; slow cases wait out the store one at a time | P2 |
| 14 | `tests/integration/records-offline.test.ts` | F-005 | 469 | 564 | 3 | re-runs the area's suites in a second Vitest run, network blocked | P1 |
| 15 | `tests/integration/capture-faults.test.ts` | F-018 | 509 | 510 | 25 | one system per fault mode; 25 cases spread over 5 modes | P2 (in part) |
| 16 | `tests/system/accountability-offline.test.ts` | F-026 | 388 | no result | 7 | re-runs the area's suites in a second Vitest run, network blocked | P1 |
| 17 | `tests/system/register-read-faults.test.ts` | F-014 | 326 | 354 | 20 | one system per case; slow cases wait out the store one at a time | P2 |
| 18 | `tests/security/reports-ring-fence.test.ts` | F-027 | 338 | 331 | 8 | walks every view and drill page per viewer, one call at a time | P5 |
| 19 | `tests/security/reports-export-canary-sweep.test.ts` | F-027 | 296 | 352 | 8 | walks every view and drill page per viewer, one call at a time | P5 |
| 20 | `tests/system/reports-removed.test.ts` | F-027 | 259 | 385 | 7 | walks every view and drill page per viewer, one call at a time | P5 |

"No result" means the file was still running in a shard that had not finished when the report was read.

## Proposals

### P1. Block outbound network in the main run; each offline test keeps only its own checks

**Saves about 7,200 s (Inferred):** the 14 offline tests take 7,237 s. It also takes the three longest files out of the suite.

**What happens now (Observed, from the files).**
- Each of the 14 `*-offline` tests starts a second Vitest run, with `vitest.<area>-offline.config.ts`. That config adds `tests/support/offline-setup.ts` (F-005's blocker), which refuses every connection to a host other than this computer.
- The second run covers the same suites that the gate suite has already run, with the network open. That includes the fault suites: `risk-faults` (976 s) runs once directly and again inside `risk-offline`.
- Five of them (commitment, document, relationship, risk and accountability) are split into four to seven runs, only so that each run stays under its 600 s limit (their own comments say so).

**Proposal.**
- Add `tests/support/offline-setup.ts` to `setupFiles` in the main `vitest.config.ts`. Every unit, contract, integration, system and security file then runs once, with only loopback allowed.
- Each offline test keeps the checks that are its own:
  - that every suite of its area is collected. A test can compare the area's files with the main config's `include`; that takes no time;
  - one planted call that shows the blocker can fail a run. `document-offline` already has one (`DOCUMENT_OFFLINE_FIXTURE=1`). One planted check is enough for the whole project.
- It drops its re-runs, and the `vitest.<area>-offline.config.ts` files are no longer needed.

**Why no test is weakened.** Every suite still runs with outbound network blocked (NFR-003, NFR-INT-10, NFR-INT-11). It is stronger than today: every suite runs under the blocker, not only the areas that wrote an offline test.

**Risk and first step.**
- A suite that reaches a host other than this computer would now fail in the main run. That is the point of the rule, but it may show up first in a gate suite.
- First step: run one gate suite, or a full `npm test`, with the setup file in the main config, and list what fails.
- The browser specs (Playwright) are not Vitest, so this does not affect them.

**Owners.** The change touches `vitest.config.ts` (F-004) and the offline tests of 14 features: F-005, F-006, F-007, F-014, F-017, F-019, F-021, F-023, F-024, F-025, F-026, F-028, F-041 and F-050. So it is one change across features, not one feature's task.

**Since this report's commit:** F-020 merged `tests/integration/ai-capture-offline.test.ts` into the base. It works the same way (`vitest.ai-capture-offline.config.ts`) and took 181 s in F-020's suite, so P1 covers it too: 15 offline tests and about 7,400 s.

### P2. Fault suites: run the cases that each start their own system concurrently

**Saves about 2,000 to 3,000 s (Inferred).**

**What happens now (Observed).** In F-040's suite, the six large fault suites took 3,874 s. Of that, the slow, down and throttled cases took 3,775 s, and the slow cases alone about 2,600 s:

| Suite | Slow cases | Each | Down and throttled |
|---|---:|---:|---:|
| `risk-faults` | 19, 655 s | 34 s | 38, 298 s |
| `document-faults` | 15, 501 s | 33 s | 30, 206 s |
| `commitment-faults` | 14, 473 s | 34 s | 28, 200 s |
| `interaction-faults` | 11, 378 s | 34 s | 20, 138 s |
| `register-write-faults` | 11, 348 s | 32 s | 22, 158 s |
| `register-read-faults` | 6, 233 s | 39 s | 14 others, 93 s |

- Each of these cases starts its own system (`withOwnSystem` in `risk-faults`, `oneDoorWithFault` in `register-read-faults`, and the same in the others), because the connector's circuit breaker opens after five failures.
- A slow case then waits while the store answers too slowly, and asserts that the reply took more than 8 s.
- Most of a slow case's 34 s is waiting, not work. The cases run one after another.

**Proposal.**
- Mark these `it.each` blocks as concurrent (`it.concurrent.each`), with Vitest's `maxConcurrency` (default 5) as the limit.
- Each case already has its own system on ports the computer picks (`ports: "free"`), so the cases share nothing.
- Every assertion stays as it is, including the wait of more than 8 s.

**Why no test is weakened.** The same cases make the same calls and the same checks; only the order in time changes.

**Not proposed:** a shorter store time limit in tests. That would stop the slow case proving the real time limit, so it would weaken the test.

**Risk.**
- Starting five systems at once uses more CPU while it happens, and a shard is already loaded.
- Concurrent tests must take `expect` from the test's context when they use snapshots or `expect.assertions`. Plain assertions are fine as they are.
- Measure one suite's time before and after the change.
- `capture-faults` (F-018) keeps one system per fault mode, and its time is spread over 25 cases. Only its slow mode's waits would gain, so it is "in part".

### P3. Access probes: start the probe's system with a per-client limit the probe does not reach

**Saves up to about 1,500 s (Inferred; measure first).**

**What happens now (Observed, from `mocks/ring-fence-probe/probe.ts`).**
- The probe asks every record door, as every seeded user, for every target, one call at a time, all from one address.
- The backend limits calls per client address (FR-005, threat T-09; `backend.rateLimit` in the environment profile).
- So the probe waits out each 429 for its `Retry-After`. The code's own comment says so: "the backend's per-client limit counts every probe call from this computer" (F-019 T027).
- In `access-probe-records`, one test takes 730 s, and the other three take 1 s each.

**Proposal.**
- The probe tests start their system (`startSystem`'s `profilePath`) with a profile whose `backend.rateLimit` is above the number of calls the probe makes.
- The rate limit keeps its own tests: the throttled fault cases, and the rate-limit tests.

**Why no test is weakened.**
- The probe still checks the same thing: every attempt is refused, and no reply carries a record the user may not open.
- It also stops depending on waits: today an attempt whose `Retry-After` is over 60 s counts as throttled, which means not tested.

**First step.** Count the 429s in one probe run (for example, with a counter in `httpsSender`), to confirm that the waits are where the time goes.

**Files.** The eight `access-probe-*` system tests: 1,779 s in all. `access-probe-records` (F-013) alone is 737 s.

### P4. `earlier-features-on-pack-2-8`: take out its second Vitest run

**Saves about 700 s (Inferred).**

**What happens now (Observed).** The test `passes` takes 657 s. It starts a second Vitest run over the pack suites of F-005, F-006, F-009, F-013, F-014 and F-017. Its own comment says: "The whole project run is the project's own test command; this one run proves the pack change alone broke none of them."

**Proposal.**
- Move that run to a command the builder runs when it changes the pack (for example, `npm run check:pack`), and take it out of the Vitest suite.
- The file's other three tests (about 3 s) stay.

**Why no test is weakened.** Every gate suite and every full `npm test` already runs those suites on the same commit.

**Owner.** F-016.

### P5. Report tests: make a viewer's calls concurrently

**Saves about 1,000 s (Inferred; measure first).**

**What happens now (Observed).**
- Seven F-027 files each start a reports system (`startReportsSystem`). Then, for each of six viewers, one call at a time, each file does one or both of these:
  - walks every view and every drill page (`everythingShown` and `drillRows` in `tests/helpers/reports-system.ts`): `reports-ring-fence`, `reports-restricted`, `reports-removed` and `reports-export-canary-sweep`;
  - asks for every export and board pack, for every view, filter case and format (`exportsOf` in `tests/helpers/reports-export-sweep.ts`): `reports-export-canary-sweep`, `reports-export-hidden-fields`, `reports-export-restricted` and `reports-export-ring-fence`.
- Each viewer takes 25 to 111 s.
- The seven files take about 2,000 s together.

**Proposal.**
- In `everythingShown`, fetch the drill pages of one view concurrently; in `exportsOf`, ask for one view's files concurrently. Use a small limit, for example 4.
- The rows, texts and files are joined in the same order as before, so every check reads the same data.

**Why no test is weakened.** The same pages and files are read, and the same checks run.

**First step.**
- `everythingShown` throws on any reply other than 200, so these walks do not wait on 429s. The time is in the calls themselves. Concurrency helps only if the reporting mock is not the bottleneck.
- Measure one file before and after.

## What this would do to a gate suite (Inferred)

| | File time | Longest file |
|---|---:|---:|
| Today | 26,696 s | up to 1,339 s (`document-offline`) |
| After P1 and P4 | about 18,800 s | about 980 s (`risk-faults`) |
| After P1 to P5 | about 13,000 to 14,500 s | about 510 s (`capture-faults`) |

With half the file time, either:
- 8 shards finish in about half the time; or
- 4 shards finish in about today's time, at about half the vCPU cost (DEC-SDDC-GATE-01, NFR-16).

The load-related failures seen so far (about 17 in F-037's suite) should also fall, because each shard would carry less.

## Suggested order

1. P1, measured once first. It is the largest cut, and it makes the offline rule cover every suite.
2. P4. It is small and has no risk.
3. P2, one fault suite first, measured.
4. P3 and P5, after their first-step measurements.

## Not proposed (each would weaken a test)

- A shorter store time limit, fewer cases, or a smaller pack in the fault and probe suites.
- A longer per-run limit, or skipping a file in the gate suite.
- Listing a slow file in `known_cloud_failures`, which is for failures seen only in the cloud, not for slow files.

## Sources used

| Path | Version | Hash (first 12) |
|---|---|---|
| Gate suite `F-040-20261211T011455-3596`, task reports (read-only copy) | 11 Dec 2026 | `c565f24dda95` (the task `report.json` files, concatenated) |
| Gate suite `F-020-20261211T022105-1b19`, task reports (read-only copy) | 11 Dec 2026 | `324826c34b79` (the same) |
| The test files, configs and helpers named above | `chore/sdd-factory-setup` | commit `73bad1aece27` |
| `docs/phase5-parallel-code-gates.md` (part E's brief) | this branch | the same commit |
