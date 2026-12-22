# sdd-cloud phase 4 evidence (T050)

**Closed: T050 waived by the owner.** Delegated mode is **deployed and on** since 10 Dec 2026,
17:54 (section E). The owner compared no drafts before turning it on, then closed T050 as waived
(section D).

Draft mode (T048, T049) and delegated mode (T051, T052) were built and tested in simulation. The
owner asked for delegated mode to be built before the T050 review and deployed only after it
("Yes, build now", 10 Dec 2026). T050 is the owner's: judge real drafts against the decisions the
owner would make, then say whether delegated mode should stay on.

To turn it off: `sdd-cloud hold F-NNN` stops one feature at once. Committing `mode: draft` on the
base branch stops it for every feature sent afterwards.

## A. Builder: what phase 4 adds (Observed, 10 Dec 2026)

| Tasks | What | Where |
|---|---|---|
| T048 | the coordinator's prompt: read the gate's review pack, the independent review and the gate pack; draft approve, reject with feedback, or a question for the owner; anything on DLG-001's `not_delegated` list goes to the owner | `prompts/coordinator-draft.md` |
| T049 | the dispatcher queues one draft per gate waiting in the cloud, for the features DLG-001 names; the `coordinate` job kind rebuilds the gate and runs Claude Code with Read, Grep and Glob only; `status`, `watch` and `sdd-cloud draft` give the exact `decide` command | `sdd_cloud/coordinate.py`, `sdd_cloud/dispatch.py`, `job/entrypoint.py`, `sdd_cloud/cli.py`, `sdd_cloud/monitoring.py` |
| T049 | the `sdd-coordinate` job and the dispatcher's right to start it | `terraform/jobs.tf`, `terraform/iam.tf` |
| T051 | failing tests: a draft instead of an approval after DLG-001 expires, for a feature it does not name, for a gate or change it does not delegate, and with blocking checks; otherwise an approval as `claude-coordinator`, logged, with the next stage queued | `tests/test_delegated.py` |
| T052 | delegated mode: after the draft, the same job approves through the driver, queues the next stage from the cloud state and logs the decision; `pull` adds the decision to `.sdd/coordinator/overnight-decisions.md`. No Terraform change | `sdd_cloud/delegated.py`, `job/entrypoint.py`, `sdd_cloud/cli.py`, `sdd_cloud/monitoring.py` |

Checks, run by the builder on the laptop on 10 Dec:
- `pytest tools/sdd-cloud/tests`: 392 passed, 9 skipped (draft mode); 414 passed, 9 skipped (with
  delegated mode);
- `pyflakes` on the files T052 changed: clean;
- `compileall`: clean;
- in a scratch copy of the tracked Terraform files, `terraform fmt -check`, `validate` and `test`
  (34 runs): pass;
- `gitleaks git` on the phase 4 commits and `gitleaks dir tools/sdd-cloud`: nothing found.

Choices and sources: `implementation-notes.md`, "Phase 4".

**Not run by the builder:** the image build, `terraform apply`, and Claude Code itself on a real
gate. The first real drafts are this review's input. Delegated mode has run only against the
folder bucket and the test driver.

## B. Owner: getting real drafts

1. Rebuild the image and apply (the first apply adds `sdd-coordinate` and one binding).
   - **Done 10 Dec 2026.**
     - The first build (12:25) failed: the image's ignore file did not send the prompt folder
       (fixed in `a7c5784d`).
     - The owner's second `prepare` built the image in 356 s and applied in 30 s, finishing at
       12:42. The owner reports that the plan matched (2 to add, 4 to change, 0 to destroy).
     - The residency check lists `google_cloud_run_v2_job.coordinate[0]` and
       `google_cloud_run_v2_job_iam_member.dispatch_launches_coordinate[0]` in
       australia-southeast1 (Observed in the helper's results file).
2. Send features that DLG-001 names to their next gate through the queue (`sdd-cloud run --ready`,
   or `sdd-cloud decide` after a gate). Features the T036 helper started get no drafts: the helper
   pulls them back at once, so their gate never waits in the cloud.
3. Within about 10 minutes of a gate, `sdd-cloud status` shows the draft's `decide` command, and
   `sdd-cloud draft F-NNN <gate>` prints the draft.

## C. Owner: drafts against your own decisions

Decide each gate yourself first, then read the draft.

**No drafts were compared.** The owner, in chat on 10 Dec 2026, after deploying: "No, none compared".

| Feature | Gate | Draft's decision | Your decision | Same? | What the draft missed or got wrong |
|---|---|---|---|---|---|
| none | | | | | |

## D. Owner's verdict

- Deploy delegated mode (T051, T052, built): **deployed by the owner** on 10 Dec 2026 at 17:54
  (section E), without the comparison in table C.
- Changes to the prompt or the rules first: none given.
- Decided by, and date: the product owner, 10 Dec 2026.

- T050: **closed as waived** by the product owner, in chat on 10 Dec 2026: "Close it as waived".

The drafts were never judged against the owner's own decisions. The first approvals the cloud job
records can serve as that comparison instead. They reach
`.sdd/coordinator/overnight-decisions.md` on `pull`, and DLG-001 already requires the owner to
review every delegated decision before any push and before G7.

## E. Delegated mode deployed (10 Dec 2026)

**Observed** in the helper's results file and its saved `terraform show`:
- The owner ran `prepare` twice.
  - 16:53 to 17:42: image built in 360 s, applied in 2562 s.
  - 17:43 to 17:54: image built in 360 s, applied in 297 s.
- After both, the residency check lists every location in Australia.
- All five jobs (`sdd-step`, `sdd-step-light`, `sdd-dispatch`, `sdd-nightly`, `sdd-coordinate`)
  run one image, `sdd-cloud@sha256:9b697883242878ccf1e37a159b68afae76d7996ba56d98d86b7f577a22617f39`.

**Observed** in git: the base branch commit `b4e4164063` (17:54, pushed) sets
`coordination: {mode: delegated, ...}` in `sdd-cloud.yaml`. DLG-001 has had `cloud_job_approvals`
since `9b0cd8284`.

**Inferred**, because the helper does not record the commit it built from: the image holds delegated
mode. `prepare` builds from the `chore/sdd-cloud` checkout. That checkout's image code
(`tools/sdd-cloud/sdd_cloud`, `image`, `job`, `tools/sdd.py`, `tools/sdd_governed.py`) has been the
same since `be97c9125`, which holds T052.

What this means:
- **Approved by the cloud job:** spec, plan and tasks gates of a feature DLG-001 names, sent from
  the laptop after `b4e4164063`, when the rules in `delegated.py` allow it.
- **Still only drafted:** a feature already in the cloud keeps the base branch it was sent with,
  so it drafts until it is next sent.
- **Stays with a person:** convergence gates with open tasks, pr gates and rejections.

## Sources used

| Path | Version |
|---|---|
| `tools/sdd-cloud/docs/spec.md` (FR-49, FR-50, Q8) | as on `chore/sdd-cloud` |
| `tools/sdd-cloud/docs/plan.md` (sections 12, 13) | as on `chore/sdd-cloud` |
| `governance/decisions/agent-delegation.yaml` (DLG-001) | as on the base branch, which the job reads from the run |
