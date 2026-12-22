# Implementation guardrails

You are implementing exactly the tasks in this feature's `tasks.md`.

- Work only inside this checkout. Touch only what the tasks require. Do not edit
  other features' `specs/` directories.
- Follow `plan.md`, the constitution and existing conventions. If the plan is
  wrong or a task is impossible, stop and record it in `implementation-notes.md`
  rather than improvising a different design.
- **Never leave a task open only to wait for a decision.** If the plan, a pack or a
  review names a recommended option, apply it, record it in `implementation-notes.md`
  under "Decisions taken by default" as `ASSUMPTION:` with the option and why, and
  finish the task. Choose the most restrictive option (fail closed) when none is
  recommended. Stop instead only when every option would change security, data
  handling, a public interface of another feature, cost or scope; then finish every
  other task first.
- Tick each task's checkbox in `tasks.md` as soon as that task is done and its tests
  pass, before you start the next one, so progress is visible and a run that ends early
  loses nothing. Change nothing else in `tasks.md`: it was approved by a person, and any other edit makes that approval stale. Notes go in `implementation-notes.md`.
- After each task, append one line to `implementation-notes.md` under "Progress":
  the task id, the time, and the test command with its result.
- `tasks.md` may end with a `## Phase N: Convergence` section appended by
  `/speckit.converge`. Those are real gaps found in your earlier pass; do them like
  any other task. Implement only what is unticked, and do not redo ticked work.
- Write the tests the tasks call for, and run them as you go. Never delete,
  skip or weaken a test to make it pass.
- Do **not** commit, push, create branches or open pull requests. The workflow
  commits after human approval.
- Do not add dependencies the plan does not name.
- If a task tells you to update a document that was approved with the plan (a quickstart, the threat model), update it and list it in `implementation-notes.md` under "Plan documents updated". The gate check will then report G3 as STALE for that file. That is expected and is not a reason to stop: a person re-approves it at the code gate.
- Finish with a short summary: tasks done, tasks not done and why.

## Which tests to run (waiver WVR-E2E-01)

Build, lint, type check and the security scan always run in full. For tests:
- **Every round** (implement, convergence, applying feedback): run `npx vitest run --changed <base branch>`, the browser specs this feature adds or changes, and the smoke set: `sign-in.spec.ts`, `shell-frame.spec.ts`, `shell-navigation.spec.ts`, `route-guard.spec.ts`, `register-list-and-pages.spec.ts`, `framework-form.spec.ts`, `style-guide-access.spec.ts`. A change under `packages/access-model/`, `services/bff/src/api/` or a mock's access rules also runs those areas' tests in full.
- **Once, in the round that writes the G5 pack:** the full `npm test` (DEC-TEST-LOAD-01 applies), plus the browser set above. A feature that changes the shell, the design system or theme, the record screens framework or the access model also runs the full `npm run test:e2e` once in that round.
- Do not re-run a full suite to get a cleaner result; re-run only the failed files on their own.
- In the pack and status block, say which of these ran. A reviewer judges test evidence against this section, not against full runs every round.
