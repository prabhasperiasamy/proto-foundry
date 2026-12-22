# Proposal: no pr gate below 80% of tasks ticked (item 6)

**Ready for review.** This is item 6 of the coordinator's overnight retrospective (11 Dec 2026).

**Decision:** the product owner said OK directly, in this session's chat on 11 Dec 2026: "OK, count all tasks". It is recorded as DEC-SDDC-PR80-01, in the rows the owner commits to `governance/decisions/DECISIONS.md`.

The change is to `workflows/sdd-feature-governed.yml` and `tools/sdd.py`, which the owner changes. So it is a patch for the owner to apply: [pr-gate-task-ratio.patch](pr-gate-task-ratio.patch).

## The problem

- F-033 reached the pr gate with most of its 107 tasks open.
- In the workflow, after the convergence gate, round 2 builds open tasks for at most 5 rounds. It stops early when a round ticks no task. Then `review-pr` and `gate-pr` run, whatever is left (Observed in the workflow).
- The engine cannot go back from a top-level gate, and a loop cannot hold a gate (the workflow's own comment on build rounds).

### F-033's build rounds (the coordinator, 11 Dec, from the laptop copy after `pull`)

```
2026-12-10T15:10:11+00:00 round 1: ticked 33, tasks 33/107 done -> another round
2026-12-10T15:45:31+00:00 round 2: ticked 0, tasks 33/107 done -> stop: this round ticked no task
```

- **Why round 2 ticked nothing (the coordinator):** every remaining task needed a started system, and the seed review records for GEN-024 and GEN-009-R14 were missing. The agent left a stop note.
- **With the fixes already built (Inferred):**
  - item 2 (fail fast) would have ended that stage at the stop note;
  - item 8 (`sdd seed-record`) removes the wait for version-only seed records.
- **So this rule is a backstop:** it stops a feature reaching the pr gate when the build ends early for any other reason.
- **Two counts:** the log ends at 33 of 107, where the first report said 16 of 107. They are not reconciled.

## The change

1. **`sdd open-tasks F-NNN --at-least 80`:** exit 0 once at least 80% of the tasks are ticked.
   - It counts every task in `tasks.md`, converge-added ones included, as `sdd status` counts them.
   - Without the option, it behaves as before: every task ticked.
2. **`sdd pr-ready F-NNN`**, a workflow step:
   - It exits 0 at 80% or more, or when a person has recorded why the gate may open below it for this task list.
   - Otherwise it exits 1 and prints, logs and audits (`pr_not_ready`) "NO PR GATE: F-NNN has N of M tasks ticked", with the two ways on.
3. **`sdd pr-ready F-NNN --below-80 -m "why" [--by login]`:** a person, or the coordinator, records why the gate may open below 80%.
   - It writes `.sdd/approvals/F-NNN/pr-ready.json`, which travels with cloud runs like the other approvals, and audits `pr_ready_accepted`.
   - A record made for a different number of tasks does not count: if converge adds tasks, it must be recorded again.
   - `--accepted` exits 0 only if such a record holds.
4. **The workflow:** after round 2 and before `review-pr`:
   - `round3-needed` (`open-tasks --at-least 80`);
   - `round3`, an `if` that runs only below 80%. In order, it runs:
     - `below-80-accepted`;
     - `round3-build`: round 2's build-round steps, renamed `-3`, with the same agent instructions, at most 5 rounds, skipped when a reason is recorded;
     - `pr-ready`, without `continue_on_error`.
5. **Below 80% after the third rounds,** the run fails at `pr-ready`.
   - `sdd status` shows `failed pr-ready`, the gate watch sees it, and no pr gate is raised.
   - `sdd retry` re-runs the `round3` block: it builds again, or, with a recorded reason, goes straight on to `review-pr`.
   - A stuck build, where a round ticks nothing, stops after one round.
   - **In the cloud,** a failed stage gets one automatic retry if time allows (FR-31). That is one more set of rounds before it stops for a person (Inferred).
6. **No image rebuild:** the cloud job runs the base branch's driver and workflow.

## Evidence

- **The engine (Observed, Spec Kit 0.12.11):** run on a shell-only copy of the block, as in the item 2 probe. At 50%:
  - the first run fails at `pr-ready` after 2 rounds, and `review-pr` does not run;
  - after a recorded acceptance, the resume runs no more rounds and completes through `review-pr`;
  - when the count rises to 85%, the resume runs one more round, then completes.
  - The test `test_the_engine_fails_at_pr_ready_and_a_retry_builds_again_unless_accepted` keeps this checked wherever the Spec Kit CLI is installed.
- **Tests:** `tools/sdd-cloud/tests/test_pr_gate_ratio_proposal.py`, 14 tests, on a patched copy of the driver and the workflow. They check:
  - the patch applies;
  - `open-tasks --at-least 80` at 7, 8 and 10 of 10 tasks, and with no tasks; without the option it is unchanged;
  - `pr-ready` fails below 80% and says what to do, and passes at 80%;
  - a recorded reason opens it, a reason is required, and a record for another task list does not count;
  - the workflow's order, ids and agent instructions;
  - the engine probe.
- **The patch applies** to the base (with `seed-record`) and to `chore/sdd-cloud`. It is made with two lines of context, so it sits next to `open-tasks`, which both copies share.

## To apply (a person, from the main checkout on the base branch)

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/pr-gate-task-ratio.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/pr-gate-task-ratio.patch
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih diff --stat -- tools/sdd.py workflows/sdd-feature-governed.yml
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(sdd): no pr gate below 80% of tasks ticked, DEC-SDDC-PR80-01 (product owner)" -- tools/sdd.py workflows/sdd-feature-governed.yml
```

```bash
git -C /Users/karansai/code/stakeholder-management-rih push origin chore/sdd-factory-setup
```

- **Features already running** keep the workflow they started with until they are restarted (Inferred: Spec Kit keeps the run's own copy).
- **To undo:** before committing, reverse-apply the patch with `git apply -R`; after it, revert the commit.

## Sources used

| Path | Version |
|---|---|
| `workflows/sdd-feature-governed.yml` | base `4e7b786bf4` (same as `chore/sdd-cloud`) |
| `tools/sdd.py` (`cmd_open_tasks`, `task_counts`, `cmd_another_round`) | base `4e7b786bf4` |
| DEC-SDDC-PR80-01 | the owner's answer in chat, 11 Dec 2026 |
