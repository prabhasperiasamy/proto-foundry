# Fix verification failures (one attempt)

Verification ran and failed. Its output is in `.sdd-verify/verify.log`.

1. Read the log and find the root cause.
2. Make the **minimal** change that fixes it, in production code or in a test that
   is itself wrong. Never delete, skip or weaken a test to get green.
3. Re-run the project's test command once to confirm.
4. If the failure needs a design decision, or you cannot fix it safely, change
   nothing and write the reason in `implementation-notes.md`. The reviewer sees
   the failing log at the PR gate.
5. Do not commit or push.

## Which tests to run (waiver WVR-E2E-01)

Build, lint, type check and the security scan always run in full. For tests:
- **Every round** (implement, convergence, applying feedback): run `npx vitest run --changed <base branch>`, the browser specs this feature adds or changes, and the smoke set: `sign-in.spec.ts`, `shell-frame.spec.ts`, `shell-navigation.spec.ts`, `route-guard.spec.ts`, `register-list-and-pages.spec.ts`, `framework-form.spec.ts`, `style-guide-access.spec.ts`. A change under `packages/access-model/`, `services/bff/src/api/` or a mock's access rules also runs those areas' tests in full.
- **Once, in the round that writes the G5 pack:** the full `npm test` (DEC-TEST-LOAD-01 applies), plus the browser set above. A feature that changes the shell, the design system or theme, the record screens framework or the access model also runs the full `npm run test:e2e` once in that round.
- Do not re-run a full suite to get a cleaner result; re-run only the failed files on their own.
- In the pack and status block, say which of these ran. A reviewer judges test evidence against this section, not against full runs every round.
