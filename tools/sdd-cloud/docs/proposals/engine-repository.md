# Proposal: the SDD engine in its own repository, installed into each product at a pinned version (option A)

**Ready for review.** A PROPOSAL for the owner, drafted 22 Dec 2026 at their ask: "can we extract this sdd cloud orchestration and build code and also the actual sdd repo code all in one packaged into one dedicated repo? currently they are shared in this stakeholder management product repo", then "Draft option A". Nothing in this document is built. It asks for one decision (section 9) and lists the owner's acts (section 7).

## 1. The problem

The SDD engine and the SRIH product share one repository. The engine is three things that today live beside `apps/`, `services/` and `specs/`:

| Part | Where it is today | Size (Observed, 22 Dec 2026) |
|---|---|---|
| The driver | `tools/sdd.py`, `tools/sdd_governed.py`, `tools/agent_stage.py`, `tools/sdd_seed_record.py`; `workflows/` (6 files); `prompts/` (12 stage prompts) | about 2,500 lines of Python |
| The cloud module | `tools/sdd-cloud/` (code, job, image, Terraform, its prompts, tests, docs, ADRs, proposals) | about 30,900 lines of Python, 17,600 of them tests |
| The governance library | `speckit-governed-sdd-library/` (folders 00 to K, `tools/`, inventory and manifest; README says v2.7, the inventory says 2.8.12) | the source that `governance/`, `.claude/`, `.github/` and `.specify/presets/` were installed from |

Two consequences:

- A second product cannot take the engine without copying it by hand and then losing track of which copy it has. Spec SC-09 ("another repository ... can use the module by editing only its `sdd-cloud.yaml` and the Terraform variables") is proven only on the test fixture (T053).
- Every engine change rides in a product branch, policed by the product's `AGENTS.md`, and the product's history carries both.

## 2. What is already true (Observed)

- **The engine has no product in it.** The driver files contain no product word. The cloud module names the product in two lines only: the environment variable `SRIH_BROWSER_CHANNEL`, in `sdd_cloud/pictures.py:217` and `job/entrypoint.py:455`. Everything else that is SRIH's is in `sdd-cloud.yaml`.
- **It already runs on another repository.** `tests/test_portability.py` runs the round trip on a synthetic sample repository with its own base branch (`trunk`), its own driver path (`ops/sdd/`) and its own `sdd-cloud.yaml`; the phase 6 and 7 end-to-end tests run the whole flow on it (T133, T173). Phase 6 added `bucket_prefix`, so several repositories share one bucket.
- **The library already has an installer.** `speckit-governed-sdd-library/tools/install_into_repo.py` copies the library into a product repository "run by a person, not an agent", never overwriting without `--force`, and `review_library.py` compares a product's folders with the library and reports gaps.
- **The paths are fixed in several places at once.** `sdd-cloud.yaml` names `driver: tools/sdd.py` and `driver_inputs: [features.yml, workflows/, prompts/, tools/, agent.env, .specify/, .claude/, governance/]`; the hooks' `PROTECTED` list (`.claude/hooks/protected_paths.py`) names the same files; the Dockerfile copies `tools/sdd.py`, `workflows`, `prompts`, `.specify`, `.claude`, `.github/hooks` and `governance/scripts` into `/opt/sdd-cloud/sdd-package/` as the pinned copy for the self-test; `job/entrypoint.py` runs the product's own `tools/sdd.py` when the restored commit has one and the pinned copy otherwise (FR-02).
- **The sdd-cloud ADRs expect to move.** `docs/adr/README.md`: "the module folder is copied whole to other repositories (D12)".

## 3. The shape: one engine repository, installed in place

**The rule of option A:** a product repository keeps exactly the paths it has today. The engine repository is where those files are written and released; a product gets them by an install that copies them in at a pinned version and records what it copied. Nothing that reads the paths (the hooks, the Dockerfile, FR-02, `driver_inputs`, the merge step's `never_rewrite`) changes.

### 3.1 The engine repository

PROPOSAL for its layout, keeping each part's folder as it is so history and documents stay readable:

```
<engine>/
  driver/tools/            sdd.py, sdd_governed.py, agent_stage.py, sdd_seed_record.py
  driver/workflows/        the 6 sdd-*.yml
  driver/prompts/          the 12 stage prompts
  cloud/                   today's tools/sdd-cloud/, whole (sdd_cloud, job, image, terraform, prompts, tests, docs, adr, proposals, hooks)
  library/                 today's speckit-governed-sdd-library/, whole
  install/                 the installer and its tests (section 4)
  engine-manifest.yaml     every file the installer copies, with its place in a product (section 4.1)
  examples/sample-product/ the synthetic sample repository the tests use today (option C; section 8)
  AGENTS.md, CLAUDE.md, .claude/   the engine's own rules, installed from its own library
  VERSION, CHANGELOG.md
```

The engine's first commits come from this repository's history with `git filter-repo` (or `git subtree split`) over those paths, so every ADR, task note and blame line survives. The product repository is not rewritten.

### 3.2 A product repository after the install

Unchanged paths, now owned by the install:

| In the product | Kind | Who may change it |
|---|---|---|
| `tools/sdd.py`, `sdd_governed.py`, `agent_stage.py`, `sdd_seed_record.py`, `workflows/`, `prompts/` | **verbatim** engine files | the installer only |
| `tools/sdd-cloud/**` apart from `terraform/owner.tfvars`, `.terraform/` and the state | verbatim | the installer only |
| `.claude/hooks/*.py`, `.github/hooks/*.py`, `governance/scripts/*.py`, `.specify/presets/governed-sdd/**`, `.specify/extensions/**` | verbatim | the installer only |
| the generic skills and the `governance/prompts/A*`, `G*`, review prompts, `governance/templates/**` | verbatim where the product's copy equals the library's (section 4.1 decides) | the installer only |
| `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json`, the constitution, glossary, standards, registers, product skills | **seeded**: copied once from a template, then the product's | the product's owner |
| `features.yml`, `sdd-cloud.yaml`, `agent.env`, `governance/baseline/**`, approvals, decisions (DLG-001), the regulatory overlay, `specs/`, `.sdd/` | **product**: never from the engine | the product's owner and its agents, as today |
| `.sdd-engine.lock` (new) | the install record | the installer only |

### 3.3 The lock file (new, PROPOSAL)

```yaml
engine: <the engine repository, as a URL the owner chooses>
version: 1.0.0
commit: <the engine commit the version tag points at>
installed: 2026-12-2x
files:                      # every verbatim file, with the SHA-256 of what was copied
  tools/sdd.py: <sha256>
  ...
local_patches: []           # engine files this product changed on purpose, each with a reason and the upstream issue
seeded_from: 1.0.0          # the template version the seeded files came from; check only reports when newer
```

## 4. The installer (new; the engine's `install/`)

Built in Python, standard library only, as `install_into_repo.py` is, and tested first. PROPOSAL for the commands, run by a person because every target path is human-owned (the hooks refuse an agent, and the authority matrix keeps protected paths with people):

| Command | What it does | Refuses when |
|---|---|---|
| `sdd-engine install --from <engine>@v1.0.0 --into <product>` | copies every file in `engine-manifest.yaml` to its place, seeds the templates that are missing, writes the lock | a target file exists and matches no released version (a hand copy with local edits): it lists them |
| `sdd-engine upgrade --to v1.1.0` | for each verbatim file: unchanged since the lock → replaced; changed → stopped and listed (port the edit upstream, or record it in `local_patches`) | the product is mid-run: a feature the cloud holds, or `sdd status` shows a feature past its tasks gate (the owner may override) |
| `sdd-engine check` | every verbatim file matches the lock; `local_patches` apply cleanly; reports seeded files whose template is newer, without changing them | — |
| `sdd-engine diff --to v1.1.0` | what an upgrade would change, file by file | — |

### 4.1 Deciding the split, mechanically

The first step of the extraction, before any file moves: run `review_library.py` plus a hash comparison of every candidate path in this repository against the library's copy. Identical → verbatim engine file; different → seeded, with the diff kept as the product's adaptation. The result is `engine-manifest.yaml`, reviewed by the owner once. Nothing is classified by hand or by guess.

### 4.2 Where the checks run

- **On the laptop:** `sdd-engine check` before `sdd-cloud run` and `image build`. Today `refuse_dirty_driver_inputs` refuses uncommitted changes under `driver_inputs`; one small sdd-cloud change adds "differs from `.sdd-engine.lock`" as a refusal, so a product cannot send a drifted engine to the cloud.
- **In CI:** a workflow under `pipeline/proposed/` runs `sdd-engine check` on every pull request, for the owner to install.
- **In the job:** the outcome record already says which driver copy ran (FR-02); it gains the lock's `version` and `commit`, so every pack and audit event names the engine version that produced it.

## 5. The hard spots, and what option A does about each

| Spot | Option A |
|---|---|
| **FR-02: the job runs the driver from the restored commit** | Unchanged. The restored commit's driver is the installed, locked copy. The image's pinned `sdd-package` copy is built from the engine repository at the same version, so "own copy" and "pinned copy" cannot disagree without the lock saying so. |
| **Rules must be physically in each product** | They are: the install copies them. Protected paths stay protected; an upgrade is a person's commit. |
| **The image is partly the product's** (`COPY package.json package-lock.json /opt/npm-warm/`, `image_extra_tools`, Playwright) | Unchanged in A: `sdd-cloud image build` runs from the product root, so the engine's Dockerfile reads the product's lock files from the build context, as now. One image per product, built by that product's owner. A shared base image is a later option, not needed for A. |
| **The engine's own governance** | The engine repository installs its own library into itself: its `AGENTS.md`, `CLAUDE.md` and hooks protect its driver, workflows and library. Its spec, plan, tasks and ADRs move with `cloud/docs/`. Engine changes are pull requests on the engine repository, reviewed by the owner, one task per commit as today. |
| **Driver patches the owner applies by hand today** (`docs/proposals/*.patch`) | Become either an engine release (the normal route) or an entry in `local_patches`, applied by `install` and checked by `check`. The patch files keep their purpose and gain a place in the lock. |
| **Two sources of truth during the move** | From the day the engine repository exists, engine files in this repository change only by `upgrade`. `check` in CI makes an edit here visible at once. |
| **Tests that read this repository's root** (`test_stage_classes.py` and one test in `test_train.py` load the root `sdd-cloud.yaml`; `test_image_build.py` reads the build context) | They are product checks, not engine tests. They move into `sdd-engine check` ("your `stage_classes` cover every stage of the installed workflows"; "your `vcpu` fits the gate suite"), run against the product's own settings. The engine keeps its 1,062 tests, which build their own settings and sample repository. |
| **`SRIH_BROWSER_CHANNEL`** | A new optional key, PROPOSAL `pictures.browser_channel_env`, default none; the two lines read it. SRIH's `sdd-cloud.yaml` sets it to today's name. |
| **Work in the cloud at cutover** | The cutover waits for a quiet point: no feature held by the cloud (F-029 is held today). It is a product commit that replaces files with byte-identical copies plus the lock, then `sync-base`. If the bytes are identical, the image digest does not change either; the owner still rebuilds once so the self-test records the version. |
| **History** | `git filter-repo` on a fresh clone, never on this checkout; the product's history is untouched. |
| **The owner's acts** | Listed in section 7. Moving human-owned files and adding a dependency on another repository needs an ADR (PROPOSAL: ADR-SDDC-20) and a G3 change request, both drafted by the agent, decided by the owner. |

## 6. What option A does not change

`sdd-cloud.yaml`'s keys (apart from the new browser key), the bucket layout, the Terraform, the lease, the gate flow, DLG-001, the hooks' lists, `driver_inputs`, the merge step's `never_rewrite`, the ADRs 01 to 19. A product's day-to-day commands (`sdd`, `sdd-cloud`) are the same binaries at the same paths.

## 7. Steps, in order

| # | Step | Who | Output |
|---|---|---|---|
| 1 | Decide: this proposal; the engine repository's name and visibility; ADR-SDDC-20 accepted; the quiet point | owner | the decision, in the owner's words |
| 2 | Run the split (4.1); write `engine-manifest.yaml`; owner reviews it once | agent, then owner | the manifest |
| 3 | Build the installer with its tests, in this repository under `speckit-governed-sdd-library/tools/` (writable; it moves with the library) | agent | `install`, `upgrade`, `check`, `diff`; tests |
| 4 | Two sdd-cloud changes, tested first: the browser key; the engine version in the outcome record and the lock refusal in `run` | agent | commits on `chore/sdd-cloud` |
| 5 | Write the history script (`git filter-repo` over the engine paths, on a fresh clone) as a proposal with a dry run on a scratch clone | agent | `docs/proposals/engine-repository-history.md` |
| 6 | Create the engine repository; run the history script; push; tag `v1.0.0` | owner | the engine repository |
| 7 | At the quiet point: `sdd-engine install --from <engine>@v1.0.0 --into` this repository; confirm `git status` shows only `.sdd-engine.lock`; commit; merge into the base; `sync-base`; `image build` | owner | the cutover commit |
| 8 | The T174 sample repository installs the engine from `v1.0.0` instead of a hand copy; T174 then proves the extraction and the waves in one run | owner (the kit prepared by the agent) | `phase7-evidence.md` |
| 9 | Install the CI check from `pipeline/proposed/` | owner | the workflow |

Steps 2 to 5 are agent work on this branch and need no file outside the engine folders; steps 1, 6, 7 and 9 are the owner's.

## 8. Option C alongside: the sample product inside the engine

The sample repository the tests already use (`tests/fixtures/sample-repo/`, with `trunk` and `ops/sdd/`) becomes `examples/sample-product/` in the engine repository, so the engine's own end-to-end tests and the T174 kit are the same thing. T174's pushes and branch rules still need it as its own GitHub repository; the kit creates that from the example. This costs nothing beyond a folder move and is recommended with A.

## 9. The decision asked for

One: **go ahead with option A, or not.** If yes, the agent starts at step 2 and drafts ADR-SDDC-20 and the G3 change request as PROPOSALS; the owner names the repository when they create it (step 6).

Open questions the owner may answer later, none blocking step 2:

- Is `.claude/settings.json` verbatim or seeded? Today's allowlist has product entries, so seeded is likely (4.1 will show).
- Does the library's frozen inventory rule (`00-governance/prompt-change-control.md`) extend to the whole engine, or only to the library folder?
- Repository visibility, and whether the sample product also lives as a GitHub repository from day one.

## Sources used

| Path | Version |
|---|---|
| `sdd-cloud.yaml` (`driver`, `driver_inputs`, `merge_step.never_rewrite`) | `chore/sdd-cloud` at 5e6183190ce |
| `.claude/hooks/protected_paths.py` (`PROTECTED`, `ALLOWED`) | same |
| `tools/sdd-cloud/image/Dockerfile` (the `COPY` lines; the `npm-warm` step) | same |
| `tools/sdd-cloud/job/entrypoint.py` (`DEFAULT_PACKAGE_DIR`, the driver choice at line 495) | same |
| `tools/sdd-cloud/sdd_cloud/pictures.py:217`, `job/entrypoint.py:455` (`SRIH_BROWSER_CHANNEL`) | same |
| `tools/sdd-cloud/docs/spec.md` FR-02, FR-53, FR-57, SC-09; `tasks.md` T053, T133, T134, T173, T174 | same |
| `tools/sdd-cloud/docs/adr/README.md` (D12 note) | same |
| `speckit-governed-sdd-library/README.md`, `INVENTORY.md`, `tools/install_into_repo.py` | same |
| `tools/sdd-cloud/tests/test_stage_classes.py`, `test_train.py`, `test_portability.py` | same |
