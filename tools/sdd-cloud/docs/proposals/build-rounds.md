# Proposal: build rounds until the tasks are done

**Applied.** The product owner applied this patch and committed it on the base branch on 10 Dec 2026 as `3722cad55`. Observed: that commit's four files match the patched copies exactly.

It was drafted for the product owner, asked for by the coordinator on 10 Dec 2026 with the owner's approval ("yes, ask sdd-cloud session to draft the workflow change").

The workflow files and the driver are human-owned, so the change is a patch for a person to apply: [build-rounds.patch](build-rounds.patch). This branch commits only the patch, these notes, the tests, and one small sdd-cloud fix (section 5). Nothing that live runs use has changed.

## 1. In short

- **Build rounds.** After the tasks gate, implement, verify and repair repeat as a *build round*, at most **5** times. A new driver command, `sdd another-round`, ends the loop early in two cases:
  - every task is ticked;
  - a round ticked no task. A stuck feature then goes to a person instead of looping.
- **Converge after the rounds.** Converge runs once after the rounds, then the convergence gate, as today. If that gate is approved, round 2 builds the open tasks in up to 5 more rounds, then converge runs again and the pr gate follows.
- **Gates stay at the top level.** No gate is inside a loop or a branch, and a test checks this.
- **A rejected pr gate builds.** If tasks are still open when the pr gate is rejected, the revise run builds them in up to 5 rounds after applying the feedback. The pr gate then re-opens with a new review.
- **Verify timeout.** Verify gets a 60-minute timeout. Without one, the engine stops a shell step after 300 seconds.
- **Who benefits when:**
  - Features started after the patch get the new rounds.
  - Runs already started keep the workflow they started with (section 2, fact 4).
  - The revise change helps F-024 and F-026 at their next pr rejection, because each revise is a new run.

## 2. What was found (Observed, unless marked)

Engine facts come from the Spec Kit source pinned in the image (0.12.11, `specify_cli/workflows/`).

1. The engine has `while` and `do-while` loops, each with `max_iterations` (default 10). Before this patch, the governed workflow did not use them; `sdd-feature.yml` already does (its `build` loop).
2. Nested steps do not move the resume point. A run that stops inside a loop or an `if` resumes by re-running the top-level parent from its start, which is why gates must be top-level.
3. In a loop's second and later rounds, the engine names each step `<loop>:<step>:<round>` (for example `build-rounds:implement:1`), then copies the result back to the plain name so conditions see the latest value.
   - `sdd status` finds a waiting gate only when the run's current step starts with `gate-`, so a gate in a loop would show as `failed`.
   - sdd-cloud did not classify the `<loop>:<step>:<round>` names. Today that affects `sdd-feature.yml`'s `build` loop; section 5 fixes it.
4. `specify workflow run` saves a copy of the workflow in the run's folder, and `resume` uses that copy. A changed workflow file reaches only new runs.
5. A shell step without `timeout:` is stopped after 300 seconds, and none of the verify steps sets one.
   - The test command in `features.yml` is `npm ci --silent && npm run lint && npm run type-check && npm test`.
   - **Inferred:** that takes longer than 300 seconds, so verify records exit `-1`, repair runs on a false failure, and the shell is killed before it writes `.sdd-verify/verify.exit`. The pr gate may then read an older exit code.
6. The convergence gate (`cmd_gate`) passes by itself only when *every* task is ticked.
   - After a round that left approved tasks open, the gate always stopped.
   - Its pack still said "converge appended tasks", even when the open tasks were approved ones not yet built.
7. Tasks appended by `converge-2` were never built: they went straight to the pr gate.
8. A rejected gate runs `sdd-revise.yml`, which only applies feedback (`prompts/apply-feedback.md`). At the pr gate it built no open task.

**Source** (the coordinator's message): F-024 reached 27 of 109 tasks and F-026 9 of 63 after both rounds. Rounds were also lost to the pack 2.17.0 seed records, the subagent shell refusal (finding 9), and the full suite overrunning the 10-minute background limit.

## 3. Design

```
[tasks gate] -> build-rounds (do-while, max 5):
                    implement -> verify -> repair (fix, reverify) -> another-round
             -> converge -> [convergence gate]
             -> round2-needed -> round2 (if tasks open):
                    build-rounds-2 (do-while, max 5): implement-2 -> verify-2 -> repair-2 -> another-round-2
                    converge-2
             -> review-pr -> [pr gate] -> finish
```

### `sdd another-round <id>`

This is a standard-library command that runs inside the workflow, like `open-tasks`:
- It exits 0 when another round should run: tasks are open, and this round ticked at least one.
- Otherwise it exits 1.
- Each call adds one line to `.sdd-verify/build-rounds.log`, for example `round 3: ticked 4, tasks 19/40 done -> another round`.

The log is also the command's memory: each round compares its count with the last line. The log lives in the worktree, and sdd-cloud already keeps `.sdd-verify/` between stages (`worktree_ignored_keep`).

### Why converge runs after the rounds, not in each

- G4 binds the approved task list, so tasks that converge adds must wait for a person. A converge in every round would need a gate in every round.
- That means a gate inside the loop, which fact 2 and fact 3 rule out.
- On a half-built feature, converge would also mostly re-list tasks that are already open.

### Rejected alternatives

- **One loop with the gate inside.** The resume problem and the gate detection problem (fact 2 and fact 3).
- **Five unrolled copies with a convergence gate each.** About 200 more lines of YAML. Every copy's gate stops whenever a task is open (fact 6), so the person would be asked up to five times. It would also need new gate names in `sdd.py` and sdd-cloud.

### Recommended cap: 5 rounds per loop

- Since 4 Dec, the tasks gate refuses more than 40 tasks (`MAX_TASKS`).
- F-024 managed about 13 tasks per round, with rounds lost. A 40-task feature therefore needs 3 or 4 rounds, and 5 leaves one spare for a round lost to a tool failure.
- A stuck build ends after one empty round, so the cap only limits a build that is slow but still moving.
- Worst case for a feature: 5 rounds, then 5 more after the convergence gate, then 5 more per pr rejection.
- **Assumption:** an implement session plus verify takes under about 4 hours, so 5 rounds fit the heavy class's 24-hour timeout. No round has been timed yet.

Change `max_iterations` to change the cap. The test `test_build_rounds_every_loop_stops_at_five_rounds_on_its_own_round_check` pins it at 5.

## 4. How the gates behave with more rounds

**Convergence gate**
- The rule is unchanged: it passes by itself when every task is ticked.
- It stops in three cases:
  - converge added tasks;
  - a round ticked nothing (stuck);
  - 5 rounds ran out.
- The pack now says how many open tasks were approved at the tasks gate and left unbuilt, and how many converge added. It also shows the round log, and says so when the last build stopped at its round limit.
- Approving runs round 2, which builds both kinds of open task.
- In delegated mode the cloud job still refuses this gate, as before this patch, because its pack always lists a blocking check. The coordinator decides it on the laptop.

**pr gate**
- The rule is unchanged: it is blocking while a task is open or verification failed.
- The pack adds the round log.
- With rounds, it is reached with open tasks only when round 2 also stopped early, or `converge-2` added tasks.
- Rejecting it now builds the open tasks after applying the feedback. The independent review then runs again, and the driver re-opens the gate.

**Spec, plan and tasks gates** are unchanged. A rejected spec, plan, tasks or convergence gate builds nothing, as before.

## 5. What changes where

| Where | Change | How it ships |
|---|---|---|
| `workflows/sdd-feature-governed.yml` | Round 1 and round 2 become build-round loops. Converge runs once after each loop. Verify gets `timeout: 3600`. Version 2.1.0. | Patch, applied by a person |
| `workflows/sdd-revise.yml` | New `test_cmd` input. A rejected pr gate with open tasks runs build rounds before `review-again`. Version 1.1.0. | Patch |
| `tools/sdd.py` | New `another-round` command. The convergence and pr packs show the round log; the convergence pack says which tasks are open. `revise()` passes `test_cmd`. | Patch |
| `sdd-cloud.yaml` (base) | Adds `retry:build-rounds`, `retry:another-round`, `retry:build-rounds-2` and `retry:another-round-2` to heavy. | Patch |
| `tools/sdd-cloud/sdd_cloud/actions.py` | A failed step named `<loop>:<step>:<round>` retries the loop (`retry:<loop>`). Every step name the live workflows report today has no colon, so its result is unchanged. | Committed on this branch. The laptop CLI uses it at once; the image gets it at its next build. |

The image does not need a rebuild for the patch. The job takes `workflows/`, `tools/` and `sdd-cloud.yaml` from the base snapshot that each `sdd-cloud run` or `decide` sends.

## 6. Tests (`tools/sdd-cloud/tests/test_build_rounds.py`)

The tests apply the patch to copies of this branch's files, which match the base branch's.

**Engine tests.** These run the real engine (`specify`, 0.12.11) on the patched steps after the tasks gate:
- The agent steps are swapped for `fixtures/stand-in-agent.py`, which ticks or appends tasks to a plan.
- The gates and loop checks are the patched driver's own commands.
- Each scenario's result:

| Scenario | What the test sees |
|---|---|
| Rounds repeat until every task is ticked | Implement runs 3 times, converge once, then the run stops at the pr gate. |
| A round that ticks nothing | The build stops and the run waits at the convergence gate. The pack shows 8 tasks approved at the tasks gate but not finished, and 1 that converge added. |
| The cap | 5 rounds run, and the pack says the build stopped at its round limit. |
| Round 2 after the convergence gate is approved | Round 2 builds in rounds, then `converge-2` runs, then the pr gate. |
| A step fails in the second round | The run stops at `build-rounds:implement:1`. sdd-cloud chooses `retry:build-rounds` (heavy), and the resume finishes the build. |
| Revise for a rejected pr gate | It builds the open tasks. A rejected spec gate builds nothing. |

**Static tests:**
- the patch applies to this branch, or is already applied;
- no gate sits inside a loop or a branch;
- every loop has a cap of 5 and its own round check;
- every stage the patched workflow can reach, including the loop names, has a class.

**Driver tests:** `another-round` exits 0, or exits 1 with its reason, and the convergence pack text is right. These run without the engine.

`test_actions.py` has a new test: a step that fails in a later round of `sdd-feature.yml`'s `build` loop retries the loop. It failed before the `actions.py` change.

The whole patched workflows also pass the engine's own checks (`WorkflowEngine.validate`; Observed, run by hand with the specify-cli tool's Python).

## 7. To apply (a person, from the main checkout on the base branch)

Check that it applies:

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply --check /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/build-rounds.patch
```

Apply it:

```bash
git -C /Users/karansai/code/stakeholder-management-rih apply /Users/karansai/code/srih-sdd-cloud/tools/sdd-cloud/docs/proposals/build-rounds.patch
```

Review it:

```bash
git -C /Users/karansai/code/stakeholder-management-rih diff --stat
```

Commit the four files:

```bash
git -C /Users/karansai/code/stakeholder-management-rih commit -m "chore(sdd): build rounds until tasks are done; a rejected pr gate builds open tasks" -- workflows/sdd-feature-governed.yml workflows/sdd-revise.yml tools/sdd.py sdd-cloud.yaml
```

There is nothing to deploy:
- `sdd-cloud run` and `decide` send the new files with the next stage;
- runs already under way keep their saved workflow;
- the next revise run uses the new `sdd-revise.yml`.

To undo, reverse-apply the same patch with `git apply -R` before committing, or revert the commit afterwards.

## 8. Separate note, not fixed: the 10-minute background limit

These facts come from the Claude Code docs, checked on 10 Dec 2026:
- [env-vars](https://code.claude.com/docs/en/env-vars.md)
- [tools reference](https://code.claude.com/docs/en/tools-reference.md), sections "Timeout and output limits" and "Background commands"
- [headless](https://code.claude.com/docs/en/headless.md)

**What the docs say:**
- In an unattended run (`claude -p`), a background command is limited to 30 minutes by default. In a `-p` run with a text prompt, that limit is 10 minutes.
- The job's agent runs that way: Spec Kit starts it as `claude -p <prompt>` (Observed in `specify_cli/integrations/base.py`, 0.12.11).
- `BASH_DEFAULT_TIMEOUT_MS` raises it (above 600000), and `BASH_MAX_TIMEOUT_MS` raises the ceiling (above 7200000).
- `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` limits how long `-p` waits for background tasks (0 means no limit).
- The docs give no separate limit for subagents.

**Could the cloud job raise it?** Yes:
- **Recommended:** set the variables only in the job, through `ENV` in `tools/sdd-cloud/image/Dockerfile` or an env entry in `terraform/jobs.tf`. This needs an image rebuild or an apply by the owner.
- The `env` block of `.claude/settings.json` would also work, but that file is human-owned and would change laptop runs too.
- **Proposal, not measured:** 1800000 ms for both variables.

**Running the suite in parts:**
- The installed vitest (4.0.15) supports `--shard=<index>/<count>` (Observed in its CLI source). The agent could run `npx vitest run --shard=1/3`, then 2/3, then 3/3, each well under 10 minutes.
- This needs a line in `prompts/implement-guardrails.md` or `prompts/fix-failures.md`, which are human-owned.
- The verify step itself is not under this limit: only the engine's step timeout applies to it (fact 5).

## Sources used

| Path | Version | SHA-256 (first 12) |
|---|---|---|
| `workflows/sdd-feature-governed.yml` | base `056e0b4cc` | `de0779470bf1` |
| `workflows/sdd-revise.yml` | base `056e0b4cc` | `5e8a4a0ca701` |
| `workflows/sdd-feature.yml` | base `056e0b4cc` | `4ecab50fae14` |
| `tools/sdd.py` | base `056e0b4cc` | `cce0bfe899eb` |
| `sdd-cloud.yaml` | base `056e0b4cc` | `56bd21fb8202` |
| `specify_cli/workflows/engine.py` | Spec Kit 0.12.11 | `31575fc3f756` |
| `specify_cli/workflows/steps/do_while/__init__.py` | Spec Kit 0.12.11 | `c0480bf1a7b0` |
| `specify_cli/workflows/steps/shell/__init__.py` | Spec Kit 0.12.11 | `d253d8185cee` |
| `build-rounds.patch` | this branch | `3610a1bc68bb` |
