# sdd-cloud decision records

**Accepted.** Every record is signed by Prabha Periasamy, product owner, on 8 December 2026, in
the sdd-cloud review session: ADR-SDDC-01 to 15 ("I sign ADR-SDDC-01 to 15"), covering their text
at commit `1715b684`, and ADR-SDDC-16 ("I sign ADR-SDDC-16"), covering its text at `127d935d`.
Two changed after their signature, both on 8 Dec 2026: ADR-SDDC-08 (the owner moved to the
subscription token) and ADR-SDDC-07 (the image adds `python3-yaml`). The owner signed both again the
same day ("Phase 1 accepted; I sign ADR-SDDC-07 and 08"), covering their text at `df2abafe`.

Sixteen ADRs in all, signed before phase 1 (spec Q9, answered 8 December 2026). They turn decisions D1 to D14 of [`plan.md`](../plan.md) section 18 into
records. ADR-SDDC-15 adds the platform choice, because `AGENTS.md` asks for an ADR for every new
external service and dependency, and D1 to D14 do not cover Google Cloud itself. ADR-SDDC-16
records the browser decision (spec Q14), made after the first fifteen were written.

These records live in the module folder, not in the product's `docs/adr/`. They are about the build
tooling, not the product, and the module folder is copied whole to other repositories (D12).

## How to sign

Read each record. Then either:

- tell the agent in the chat which ADRs you accept (for example "ADR-SDDC-01 to 16 accepted"). The
  agent writes your words, your name and the date into each **Status** line and commits that; or
- edit the **Status** lines yourself and commit them.

For an ADR you do not accept, name the option you want instead. The spec, plan and tasks then
change to match before phase 1 starts.

A signature covers the text at the commit it names. If an accepted ADR's text changes later, its
Status line says "changed since signing" and the owner signs it again; the old signature is never
carried over to new text.

## Index

| ADR | Decision | Plan | Owner question | Status |
|---|---|---|---|---|
| [ADR-SDDC-01](ADR-SDDC-01-git-bundles-in-an-australian-bucket.md) | Work travels as git bundles and a state archive in a private bucket in Australia | D1 | Q1 | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-02](ADR-SDDC-02-wip-commit-carries-a-stage.md) | A stage's uncommitted work travels as a `wip` commit on the feature branch | D2 | | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-03](ADR-SDDC-03-lease-object-with-generation-checks.md) | The lease is a bucket object changed only with generation checks | D3 | | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-04](ADR-SDDC-04-cli-and-scheduler-start-queued-runs.md) | Queued runs start from the CLI and a Cloud Scheduler interval | D4 | | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-05](ADR-SDDC-05-google-client-libraries-in-one-file.md) | Google's pinned Python client libraries, imported in one file | D5 | | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-06](ADR-SDDC-06-heavy-and-light-step-jobs.md) | Two step jobs, heavy and light, from one image | D6 | Q11 | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-07](ADR-SDDC-07-driver-from-the-restored-commit.md) | The image carries the tools; the driver and prompts come from the restored commit | D7 | | Accepted 8 Dec 2026 (`1715b684`); changed and signed again 8 Dec 2026 (`df2abafe`; the image adds `python3-yaml`) |
| [ADR-SDDC-08](ADR-SDDC-08-anthropic-api-key-from-secret-manager.md) | The Claude credential comes from Secret Manager (first an Anthropic API key, now a subscription token) | D8 | Q2 | Accepted 8 Dec 2026 (`1715b684`); changed by the owner to option B and signed again 8 Dec 2026 (`df2abafe`) |
| [ADR-SDDC-09](ADR-SDDC-09-no-push-notifications.md) | No push notifications: `status` and `watch` in the Claude Code chat | D9 | Q6 | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-10](ADR-SDDC-10-python-for-the-module.md) | The module is written in Python | D10 | | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-11](ADR-SDDC-11-terraform-state-in-an-australian-bucket.md) | Terraform state in a Cloud Storage backend in Australia | D11 | | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-12](ADR-SDDC-12-settings-in-sdd-cloud-yaml.md) | Repository settings live in `sdd-cloud.yaml` at the repository root | D12 | | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-13](ADR-SDDC-13-one-audit-file-per-execution.md) | One audit file per execution, merged when read | D13 | | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-14](ADR-SDDC-14-per-worktree-commit-guard.md) | A per-worktree hooks path refuses commits on a feature the cloud holds | D14 | | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-15](ADR-SDDC-15-google-cloud-run-in-australia.md) | Stage jobs run on Google Cloud Run in Australia; Claude through the Anthropic API | D15 | Q4, Q5 | Accepted 8 Dec 2026 (`1715b684`) |
| [ADR-SDDC-16](ADR-SDDC-16-playwright-chromium-in-the-image.md) | The browser tests in the image run in Playwright's bundled Chromium | D16 | Q14 | Accepted 8 Dec 2026 (`127d935d`) |
| [ADR-SDDC-17](ADR-SDDC-17-state-of-record-in-the-bucket.md) | The bucket keeps the driver's state of record for phase 6: the laptop's snapshot at each land, and the cloud's own features over it | D17 | Q15 (related) | Accepted 18 Dec 2026, with the phase 6 plan (G3) |
| [ADR-SDDC-18](ADR-SDDC-18-document-converter.md) | Office files and PDFs become text on the laptop, with MarkItDown 0.1.10, pinned and run as its own uv tool | D20, D21 | Q23, Q24 | Accepted 19 Dec 2026, with the phase 7 plan (G3) |
| [ADR-SDDC-19](ADR-SDDC-19-github-app-pushes.md) | The cloud pushes `sdd/*` branches and opens each wave's pull request as a GitHub App on one repository, behind a push guard and branch rules | D23, D24 | Q26 | Accepted 20 Dec 2026, by the product owner (T163) |

## Sources used

| Path | Version | SHA-256 (first 12) |
|---|---|---|
| `tools/sdd-cloud/docs/spec.md`, `plan.md` | draft 2, this commit | see git |
| `AGENTS.md` | 7203d19 | 3d9095501b41 |

Each record lists its own sources.
