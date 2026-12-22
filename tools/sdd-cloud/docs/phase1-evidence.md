# sdd-cloud phase 1 evidence (T020)

**Accepted by the owner, 8 Dec 2026:** "Phase 1 accepted; I sign ADR-SDDC-07 and 08", covering
this file as it stood at `df2abafe`. The peak memory of each execution was not recorded before
acceptance; it can be added when the owner reads it.

Part A passed on the laptop's arm64 build, and part B, the screenshot comparison,
ran on 8 Dec 2026 (owner: "run part B now"). The owner decided Q13 from part B on 8 Dec 2026: cloud
pictures are accepted, with a laptop check at each pr gate. The owner's first cloud probe (part C)
found two defects, both fixed. The rerun on 8 Dec 2026 completed the round trip: the spec stage in
the cloud, a local G2 decision, then the plan stage in the cloud. It found one new defect (defect 3:
the agent's `python3` in the image had no PyYAML). The owner chose to fix it now; it is fixed
(T073, T074), and the owner rebuilt the cloud image and applied it.

Labels: **Observed** (run and seen), **Inferred** (reasoned, not run), **not run yet**.

## A. Builder: inside the built image

| Check | Command (from the repository root) | Result |
|---|---|---|
| Image builds; self-test passes (T004) | `docker build -f tools/sdd-cloud/image/Dockerfile -t sdd-cloud:local .` | **Observed**, 8 Dec 2026 at `fc7ffe6e`: `SELF-TEST PASSED`; image `sha256:281e312a6b1b…`, arm64, 4.2 GB unpacked. Pins: node v24.18.0, npm 11.16.0, uv 0.9.18, Spec Kit v0.12.11, Claude Code 2.1.334, gitleaks 8.30.1, Playwright 1.65.1, Python 3.11.2. Chromium: Google Chrome for Testing 159.0.8154.6 (Playwright's); no Google Chrome; `fc-match sans-serif` gives Roboto; user `sdd` (uid 10001); no credential variable; updates off. Hook tests: 30 pass, and the one the owner allowed fails with its warning (implementation-notes.md, T004). Image scan: nothing found outside the vendor files the owner allowed (`image/gitleaks-image.toml`). |
| Round trip inside the image (T017) | `docker run --rm -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD":/src:ro -w /src sdd-cloud:local uv run --quiet --with pytest --with pyyaml --with google-cloud-storage==3.17.3 --with google-cloud-run==0.16.3 pytest -p no:cacheprovider tools/sdd-cloud/tests/test_round_trip.py -q` | **Observed**, 8 Dec 2026 at `fc7ffe6e`: 2 passed (`test_sc01_a_stage_run_in_the_cloud_comes_back_as_if_run_locally`, `test_fr15_run_refuses_a_dirty_main_checkout_under_driver_inputs`), as user `sdd`, Python 3.11.2, git 2.39.5. |
| Peak memory of the in-image round trip | `cat /sys/fs/cgroup/memory.peak` in the container after the run (more exact than sampling `docker stats`) | **Observed**: 229,789,696 bytes (about 219 MiB), including uv installing the test libraries. The stub agent does no real work, so a real stage needs more; part C records that. |
| Rebuilt after the probe's fixes | the same `docker build` | **Observed**, 8 Dec 2026: `SELF-TEST PASSED` at `f39c88d2` (adds the check that the repository's Claude Code settings apply in a job, T068), and the round trip and settings tests passed in that image (9 passed); `SELF-TEST PASSED` again for the files of `dd91005f` (adds the agent-Python check, T074; see part D, defect 3). |

## B. Builder: owner screenshot script, laptop and image (spec Q13, Q14, R17, R18)

`npm run test:e2e:shots-after` on the same commit, once on the laptop (installed Google Chrome) and
once in the image (Playwright's Chromium, Roboto). Pictures side by side, each difference listed,
each run's browser recorded.

**Observed, 8 Dec 2026, at commit `663ab9f7`.** The owner said to run it while two features were
testing ("run part B now"); the laptop's load was about 20 (F-041 and F-052 running vitest). The
screen list now has 53 screens in 3 sets, so each run made 159 pictures. The 36 committed F-050
pictures are older and were put back from git afterwards.

| Run | Browser | Pictures | Result |
|---|---|---|---|
| Laptop (macOS, arm64) | Google Chrome 158.0.8127.108, the installed browser (`playwright.config.ts` picks the `chrome` channel when Google Chrome is installed) | 159 | 160 tests passed in 4.3 min |
| Image (`sdd-cloud:local`, Linux arm64) | Playwright's headless shell, Chrome for Testing 159.0.8154.6 (no channel set; no Google Chrome in the image) | 159 | 160 tests passed in 2.7 min; peak memory 2,605,797,376 bytes (about 2.4 GiB, `npm ci` included) |

Every pair is listed, with its numbers, in [`phase1-partb-comparison.md`](phase1-partb-comparison.md).
The pictures and the side-by-side sheets (laptop | image | differences in red) are outside git in
`.local/sdd-cloud-phase1-partb/` (`compare/` has one sheet per pair; `preview/` has four small
ones).

Differences, by kind:

1. **Fonts, in every picture.** The product's text stack starts with `system-ui`: on the laptop that
   is macOS's San Francisco, and in the image Roboto (`fc-match system-ui`). The display titles use
   `ui-serif, "New York", Georgia, Cambria, "Times New Roman", serif`: on the laptop that is New York;
   the image has none of these, and fontconfig offers DejaVu Serif for Georgia and Liberation Serif
   for Times New Roman (which one Chromium drew was not checked). All 159 pairs differ: pixels beyond
   noise are 0.44% at least, 3.3% at the median, 4.8% at the 90th percentile. In the pairs looked at
   by eye (`shell-user-menu.light`, `register-stakeholder-list.light`), layout, colours and data are
   the same; only the letter shapes and widths differ.
2. **Line wrapping, from the wider or narrower letters.** 27 pictures (9 screens, 3 sets each) differ
   in height: 1 pixel for `framework-record`, `register-archive-dialog`, `register-confirm-dialog`,
   `register-person-details`, `register-person-roles-seen` and `style-guide`; 22 for
   `register-organisation-cards`; 44 for `register-stakeholder-list` (names such as a long
   organisation title wrap differently); 83 for `shell-more-panel` (the 375-pixel mobile width).
3. **Timing on the busy laptop, not the browser.** On the laptop, `framework-list` in dark and
   contrast was taken while the list was still loading (placeholder rows; 900 pixels tall, against
   1,689 in the image, which shows the loaded list), and `shell-more-panel` in contrast (the set
   looked at) lacks the "35 Stakeholders" card the image shows, so its height difference is part
   wrapping, part timing. The screenshot spec does not wait for those to load; under
   load the laptop lost the race. These pairs are no evidence about the browser.

No difference was found that only the browser version could explain: with the fonts and the
timing set aside, the screens match.

**Owner decision, 8 Dec 2026 (spec Q13):** "can we accept cloud pictures and may be run an end test
on laptop only to make sure all aligned?", then, asked when the laptop check runs, "At each pr gate
(Recommended)". So `laptop_only` in `sdd-cloud.yaml` is now empty: cloud jobs may run the owner
screenshot scripts. Before the pr gate of a feature that changes a screen, the same scripts run
once on the laptop and the two sets are compared side by side (tasks T071 and T072, phase 2).

## C. Owner: the cloud round trip

Run from `/Users/karansai/code/srih-sdd-cloud` unless stated. Values in `<angle brackets>` are
yours and stay out of git. Nothing here touches a real feature, branch or `.sdd/` folder.

1. **Terraform state bucket** (once, by hand; ADR-SDDC-11):
   ```
   gcloud storage buckets create gs://<terraform state bucket> --project=<project> --location=australia-southeast1 --uniform-bucket-level-access --public-access-prevention
   gcloud storage buckets update gs://<terraform state bucket> --versioning
   ```
2. **First apply, without the job** (the image does not exist yet; plan risk K9):
   ```
   cd tools/sdd-cloud/terraform
   cp examples/owner.tfvars.example owner.tfvars      # fill in; image_digest can stay a placeholder of the right form for now
   terraform init -backend-config="bucket=<terraform state bucket>"
   terraform apply -var-file=owner.tfvars -var=create_jobs=false
   ```
   Retention values, owner decision of 8 Dec 2026 ("7 / 30 / 30 / 5 (Recommended)"):
   `noncurrent_days = 7`, `run_retention_days = 30`, `event_retention_days = 30`, `image_keep = 5`
   (implementation-notes.md, T014).
3. **Build the image and plan the job** with one command (T064), from the repository root. Run
   it again whenever the image changes, then apply as in step 5.
   ```
   export SDD_CLOUD_PROJECT=<project> SDD_CLOUD_BUCKET=<state bucket>
   uv run tools/sdd-cloud/sdd-cloud.py image build --dry-run
   uv run tools/sdd-cloud/sdd-cloud.py image build
   ```
   `--dry-run` prints every command and changes nothing. The real run refuses if a file the image
   copies is not committed, and prints the commit it builds. It builds in Cloud Build in the region
   from `sdd-cloud.yaml` (Australia only; verification-notes.md item 4), with the source staged in
   `gs://<state bucket>/build/source`; the root `.gcloudignore` keeps `owner.tfvars` and
   Terraform's working files off the upload. It checks the new digest's form, writes it into the
   `image_digest` line of `owner.tfvars` (printing the old and new values), and runs
   `terraform plan -var-file=owner.tfvars`. It never applies.

   **By hand, if the command cannot be used:** submit the build, read its digest, and set
   `image_digest` in `owner.tfvars` yourself:
   ```
   gcloud builds submit --project=<project> --region=australia-southeast1 --gcs-source-staging-dir=gs://<state bucket>/build/source --config=tools/sdd-cloud/image/cloudbuild.yaml .
   gcloud artifacts docker images describe australia-southeast1-docker.pkg.dev/<project>/sdd/sdd-cloud:build-<build ID> --format='value(image_summary.digest)'
   ```
4. **Add the credential** (typed or pasted on standard input, then Ctrl-D; never in shell history).
   The owner's mode since 8 Dec 2026 is `oauth_token` (ADR-SDDC-08, changed): run `claude setup-token`
   on the laptop for the subscription token, then
   `gcloud secrets versions add sdd-claude-oauth-token --project=<project> --data-file=-`.
   In `api_key` mode the secret is `sdd-claude-api-key`. Switching mode once the job exists takes
   the steps in `docs/runbook.md`, not a single apply.
5. **Second apply, with the job:** after step 4, the apply command step 3 printed. `owner.tfvars`
   already holds the new digest (set it by hand if you used the fallback). Terraform shows the plan
   again and asks before it changes anything.
   ```
   cd tools/sdd-cloud/terraform
   terraform apply -var-file=owner.tfvars
   ```
6. **Residency check after the apply:**
   ```
   terraform show -json > /tmp/sdd-cloud-show.json
   python3 tests/check_locations.py /tmp/sdd-cloud-show.json
   ```
7. **Object store contract against the real bucket (T019):**
   ```
   gcloud auth application-default login
   SDD_CLOUD_TEST_BUCKET=<state bucket> SDD_CLOUD_TEST_PROJECT=<project> uv run --python 3.11 --with pytest --with pyyaml --with google-cloud-storage==3.17.3 --with google-cloud-run==0.16.3 pytest tools/sdd-cloud/tests/test_gcp_contract.py -q
   ```
8. **Probe clone** with a one-feature manifest, on its own branch:
   ```
   git clone --branch chore/sdd-cloud /Users/karansai/code/srih-sdd-cloud /tmp/sdd-cloud-probe
   cd /tmp/sdd-cloud-probe
   git checkout -b probe/sdd-cloud
   ```
   For a fresh rerun, move the earlier probe folder aside or delete it before cloning.
   Replace `features.yml` with the F-900 probe manifest (`tools/sdd-cloud/tests/driver.py`,
   `PROBE_MANIFEST`) and set `base_branch: probe/sdd-cloud` in `sdd-cloud.yaml`. Then take the
   real features' spec folders out of the probe branch: the driver numbers a feature by its place in
   `features.yml`, so F-900 is number 1 and its `specs/001-probe-feature` would sit beside the real
   `specs/001-…` (the first probe found this). The driver and `check_gate.py` find a feature's
   folder by its number, so two `001-` folders are ambiguous.
   ```
   git rm -r -q specs
   git add features.yml sdd-cloud.yaml
   git commit -m "probe: one-feature manifest, probe base branch, no real specs"
   ```
   Then:
   ```
   export SDD_HOME=/tmp/sdd-cloud-probe SDD_MANIFEST=/tmp/sdd-cloud-probe/features.yml
   export SDD_CLOUD_PROJECT=<project> SDD_CLOUD_BUCKET=<state bucket>
   uv run tools/sdd.py constitution --skip
   ```
9. **Spec stage in the cloud.** Phase 1 has no dispatcher, so you start the execution:
   ```
   uv run tools/sdd-cloud/sdd-cloud.py run F-900          # prints the run ID
   gcloud run jobs execute sdd-step --project=<project> --region=australia-southeast1 --update-env-vars=SDD_RUN_ID=<run ID>,SDD_FEATURE=F-900,SDD_JOB_KIND=step --wait
   uv run tools/sdd-cloud/sdd-cloud.py pull F-900
   ```
10. **Approve locally, then the plan stage:** `uv run tools/sdd.py approve F-900 spec`, then step 9
    again, and `pull`.

Record for each stage: the tree hash (`git -C .sdd/worktrees/F-900 rev-parse HEAD^{tree}`),
`sdd status`, the review pack and approval files, the execution's peak memory (Cloud Run console,
execution metrics) and how long each step took.

## D. Results

- Part A: passed (Observed, 8 Dec 2026). Two owner decisions changed T004's checks for this image;
  both are in implementation-notes.md, T004: one hook test allowed to fail while DLG-001 relaxes
  `guard_bash.py`, and named vendor files allowed in the image's secret scan.
- Part B: ran (Observed, 8 Dec 2026). The laptop and image pictures differ in fonts everywhere
  (San Francisco and New York on macOS; Roboto and a substitute serif in the image), which changes
  line wrapping on 9 screens; at least 3 laptop pictures were taken before their data loaded. No difference
  that only the browser could explain. The owner then accepted cloud pictures, with a laptop
  check at each pr gate (Q13).
- Part C, first probe (owner, 8 Dec 2026; reported by the coordinator, not seen by the builder):
  - Steps 1 to 6 passed. The residency check found every resource in Australia. `terraform init`
    succeeded against the state bucket; the first plan stopped only because the retention values
    were empty, and the owner then chose them (step 2).
  - Step 9: `sdd-cloud run F-900` queued the spec stage; execution `sdd-step-tccx7` completed
    (1 of 1 task); `pull` brought branch `sdd/F-900` back at wip commit `7a807c25` (tree
    `fc42c079…`), cleared the lease and brought back `.sdd/audit.d/sdd-step-tccx7.jsonl`. The
    specify step ran on Opus 5.5 and wrote the spec and the G2 pack. `review-spec` (Sonnet 5.5)
    then stopped with "Credit balance is too low", so the status was `failed review-spec`. The
    credit is the owner's to top up.
  - It found two defects, both fixed:
    1. `run` then chose `retry:review-spec`, a stage in neither class, and refused. Fixed in
       T065/T066 (`ac21f485`, `725a7bfe`): every stage the driver can hand out is classified, and
       a test derives them from the workflows. This takes effect on the laptop: no image rebuild.
    2. Claude Code ignored the repository's 17 allow entries because the job's fresh home trusted
       no workspace, so the specify agent did by hand what a script would have done. This is not
       "as if run locally". Fixed in T067/T068 (`2701f444`, `36df9729`): the job trusts exactly
       the restored repository, as the laptop trusts its checkout, and checks before the stage.
       Needs an image rebuild: `sdd-cloud image build` (step 3), then apply (step 5).
  - It also found a probe-only issue: F-900's number 1 made `specs/001-probe-feature` beside the
    real `specs/001-…`. Step 8 now takes the real spec folders out of the probe branch.
  - Not yet recorded for this run: the peak memory and step times (Cloud Run console).
- Part C, rerun (owner, 8 Dec 2026). The owner ran steps 3, 5 and 8 to 10 with a git-ignored script
  on the laptop that logs each step's time; the builder read its results files and the probe clone
  `/tmp/sdd-cloud-probe-2` (Observed, unless marked).
  - Image build in Cloud Build at `f39c88d2`: 334 s. Apply with the new digest: 110 s.
  - Spec stage: run `F-900-20261208T095621-380d`, execution `sdd-step-775sh`, 250 s; the stage
    itself ran 09:57:08 to 10:00:36 UTC (its audit file). `pull`: 5 s. Branch `sdd/F-900` at
    `f1a6013e`, tree `6b005a37d677…`; `sdd status`: F-900 awaiting spec. Specify ran on Opus 5.5
    and the spec review on Sonnet 5.5. The review, which stopped on credit in the first probe,
    completed (the owner uses the subscription token since 8 Dec 2026).
  - Local decision: the owner approved G2 at 10:02:40 UTC with `sdd approve F-900 spec`. `run`
    committed the approval record as `ad60cf22` ("local changes before cloud run") and sent it
    to the job.
  - Plan stage: run `F-900-20261208T100242-3e07`, execution `sdd-step-79fg2`, 300 s; the stage
    ran 10:03:13 to 10:07:49 UTC. `pull`: 5 s. Branch at `c8d40746`, tree `81af7b05d0f0…`;
    `sdd status`: F-900 awaiting plan. Plan on Opus 5.5, plan review on Sonnet 5.5.
  - How this shows SC-01 with a real agent: a real agent writes different text on each run, so a
    cloud stage's tree hash cannot equal a laptop run's. The exact match (same tree hash, same
    `sdd status` row as a laptop twin) is shown with the stub agent, in the image (part A, T017's
    test). With the real agent, both stages came back with the same kind of result a laptop stage
    leaves: the feature branch with its `wip` commit, `sdd status` awaiting the next gate, the
    spec or plan files, the review and the gate pack, the approval files, the log and audit, and
    no lease. Where the job behaved differently from the laptop, it was a defect, and each is
    fixed (defects 2 and 3).
  - Each execution's log ends "Status: failed" at its `gate-*` step. That is how the driver stops
    at a gate (`tools/sdd.py`, `status_of`), as on the laptop; `sdd status` reads it as awaiting.
  - Each pull cleared the lease (`.sdd/cloud/leases` is empty) and brought back the execution's
    audit file (`.sdd/audit.d/sdd-step-775sh.jsonl`, `sdd-step-79fg2.jsonl`).
  - Defect 2's fix holds: both stages ran `check_gate.py` through the repository's allow list (the
    stage log). The plan stage's setup script (`.specify/scripts/bash/setup-plan.sh`) was refused,
    so the agent filled the plan template by hand. That script is not on the allow list, so a
    laptop run is refused the same way (Inferred: `tools/agent_stage.py` passes no permission
    flags).
  - **Defect 3, new; fixed in T073/T074 (`a968597d`, `dd91005f`); cloud image rebuilt and
    applied.** The plan stage could not run the residency and Graph-scope checks ("PyYAML isn't
    installed here"). The agent's `python3` in the image was Debian's `/usr/bin/python3` 3.11.2,
    with no PyYAML (Observed in `sdd-cloud:local`); only the driver's venv has it (Dockerfile, the
    venv step). The laptop's `python3` has PyYAML 6.0.3 (Observed). So `check_residency.py`,
    `check_graph_scopes.py` and `check_skills.py` could run on the laptop but failed in a job, and
    `check_gate.py` fell back to its reader without PyYAML. `check_registers.py` also needs
    `jsonschema`, which the laptop's `python3` lacks too, so it fails in both places (a product
    repository gap, not sdd-cloud's). This broke SC-01 ("match what the same stage would have
    left on the laptop") for every stage that runs those checks; for this documents-only probe it
    changed only the plan's checks line. The hooks import nothing outside the standard library, so
    the guards were not affected.
    - The owner chose to fix it before the phase 1 stop ("Fix it now", 8 Dec 2026). The image
      installs Debian's `python3-yaml`, and the self-test runs `image/check_agent_python.py` with
      the agent's `python3`: every module the image's copy of the governance scripts and hooks
      imports must be found, with `jsonschema` allowed (a warning). ADR-SDDC-07 records the new
      dependency (spec Q9) and is to be signed again.
    - Red: the check, run in the image built at `f39c88d2`, reported `missing: yaml` (Observed).
      Green: the image rebuilt from the files committed in `dd91005f` passed its self-test, with "pyyaml 6.0 (the agent's
      python3)" and the `jsonschema` warning (Observed, 8 Dec 2026). In that image,
      `check_residency.py` and `check_graph_scopes.py` print the same result as on the laptop
      ("RESIDENCY CHECK PASSED: 0 region problem(s), 12 unrecorded location(s)"; "GRAPH SCOPE
      CHECK PASSED: 0 problem(s)"), and so does `check_skills.py` ("SKILL CHECK PASSED: 19
      skill(s), 0 problem(s)").
    - Cloud image (owner, 8 Dec 2026, owner's words: "this is complete"): `sdd-cloud image build`
      at `40d2bc0d` (the image files as in `dd91005f`) took 353 s, and the apply 24 s (the owner's
      results file, read by the builder). The self-test is the image's last build step, and the
      script stops at the first failing command, so the self-test also passed in Cloud Build on
      amd64 (Inferred: the apply step ran after the build).
    - Not run yet: a stage in the cloud that runs these checks; the first such stage in phase 2
      shows it.
  - Not yet recorded: each execution's peak memory (Cloud Run console, execution metrics).
  - Not run yet: the refusal case. `sdd-cloud run F-900` while the plan gate waits should refuse,
    saying F-900 is waiting for a person to decide the plan gate (`actions.py`; unit-tested in
    `tests/test_actions.py`, case F-911).
- Builder's review of the probe's spec and G2 pack (8 Dec 2026, asked for after the owner had
  approved G2; Observed against the files in the probe clone):
  - Sound for a synthetic probe; the approval stands. The pack's four hashes match the files,
    `spec.md` is unchanged since approval, every file the probe changed is in F-900's spec or pack
    folder apart from finding 1, and the three assumed defaults (no product behaviour, no
    baseline ID, specify and plan only) match the phase 1 row of `plan.md`.
  - Findings, none of which depends on where the stage ran:
    1. The probe spec's FR-005 and SC-003 allow changes in three places, but `sdd approve` writes
       `governance/approvals/001-probe-feature/G2.yaml`, so SC-003 fails as written. That record
       holds the approver's name and GitHub login, so the probe branch is never pushed.
    2. The spec's "Sources used" gives `0b7a6401bcca` for `tools/sdd-cloud/docs/plan.md`; the file
       is `0b7a6401bccc`. The spec review reported that hash as checked and matching.
    3. The G2 pack says no independent spec review ran, but `reviews/spec-review.md` is in the
       same commit: the pack was written before the review and not updated.
    4. The probe spec's SC-002 refusal case was not shown (see "Not run yet" above).
  - The plan stage's own review found findings 1 and 2 independently (its PD-01 and the hash).
- Secret scans by the builder, 8 Dec 2026: `gitleaks git --no-banner --log-opts="main..HEAD" .` at
  `f39c88d2`, 179 commits, no leaks; then each later commit up to this file's latest, and
  `gitleaks dir --no-banner tools/sdd-cloud`, no leaks (Observed).
- Part C, step 7 (T019), owner, 18 Dec 2026. The owner pasted the output into the builder's session:
  - **All 9 contract tests against the real bucket passed.** The run reported 26 passed and none
    skipped; without the bucket, the same file skips 9.
  - **One fake-bucket test failed, from a test fault:** commit `5743f84540` gave file uploads
    `timeout=600`, and the fake bucket (`tests/fake_gcs.py`) did not accept a timeout. Fixed in
    T108; the real library accepted it, since the same test passed against the real bucket.
- Secret scans run by the owner, 8 Dec 2026 (owner's words: "gitleaks clean on both"):
  `gitleaks git --no-banner --log-opts="98b284cc..HEAD" .` and
  `gitleaks dir --no-banner tools/sdd-cloud`, covering commits `60bd2abf`, `fc7ffe6e` and
  `bd7e162d`.

## Sources used

| Source | Version |
|---|---|
| `tools/sdd-cloud/docs/tasks.md` T004, T017, T020, T063 to T074; plan sections 4, 6, 10, 11 | branch `chore/sdd-cloud` at `ead2e610` |
| `tools/sdd-cloud/docs/verification-notes.md` | `b3026c19` |
| Rerun: probe clone `/tmp/sdd-cloud-probe-2` (branch `probe/sdd-cloud` at `c66bcb4c`, `sdd/F-900` at `c8d40746`), its `.sdd/logs/F-900.log` and audit files; the owner's results files | 8 Dec 2026 |
| `tools/sdd.py` `status_of`; `tools/sdd-cloud/sdd_cloud/actions.py`; `tools/sdd-cloud/image/Dockerfile`; `.claude/settings.json` allow list | branch `chore/sdd-cloud` at `f39c88d2` |
