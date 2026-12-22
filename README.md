# Proto Foundry: the SDD engine

One repository for everything that builds a product by spec-driven development with people approving every gate, and nothing of any product:

| Part | Where | What it is |
|---|---|---|
| The driver | `tools/sdd.py`, `tools/sdd_governed.py`, `tools/agent_stage.py`, `tools/sdd_seed_record.py`, `workflows/`, `prompts/` | Runs a backlog of features through Spec Kit's workflow engine, stage by stage, stopping at each human gate. Waves, foundation features, replanning. `docs/driver.md` explains it. |
| The cloud module | `tools/sdd-cloud/` | Runs the driver's stages as Google Cloud Run jobs in Australia; leases, the bucket as the state of record, the dispatcher, gate suites, the merge train, the coordinator, wave approvals, the intake. Its spec, plan, tasks, ADRs and runbook are in `tools/sdd-cloud/docs/`. |
| The governed SDD library | `library/` | The prompt inventory and guardrail set a product repository is installed from: instructions, stage agents, the Spec Kit preset, review prompts, gate templates, enforcement configs, standards. `library/README.md`. |
| The installer | `tools/sdd_engine.py` (`install`, `check`, `diff`, `upgrade`); `engine-manifest.yaml`; `tests/test_sdd_engine.py` | Puts the engine into a product repository at a pinned version, in place, and records every file's hash in the product's `.sdd-engine.lock`; keeps it there across upgrades. Section "Installing into a product". The older `tools/setup_product_repo.py` and `library/tools/install_into_repo.py` set a new product up from scratch (Spec Kit, the library, the baseline manifest). |
| The engine's own rules | `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.github/`, `governance/` | The engine is governed by its own library, installed into itself. |

**Status: 0.1.0, assembled on 22 December 2026, not yet installed anywhere.** The files were copied from the three repositories named in `docs/sources.md`, at the commits named there, by `git archive`, so nothing untracked (no Terraform variables, no state, no secrets) came with them. The SRIH product repository still runs from its own copies until its cutover (step 7 of the proposal below).

## Why the root looks like a product

The proposal (`tools/sdd-cloud/docs/proposals/engine-repository.md`, section 3.1) drew the engine as `driver/`, `cloud/` and `library/` folders. This repository keeps the **product's paths at its root** instead: `tools/sdd.py`, `tools/sdd-cloud/`, `workflows/`, `prompts/`, `.claude/`, `.specify/`, `governance/scripts/`. Two reasons, both observed when the files were brought together:

1. The cloud module's 1,000-odd tests find the driver, the settings and the agent's permissions through the repository root (`tests/driver.py`: `REPO_ROOT / "tools" / "sdd.py"`, `REPO_ROOT / "sdd-cloud.yaml"`, `.claude/settings.json`, `agent.env`), and the driver's own end-to-end tests copy the repository and run `tools/sdd.py` in the copy. With the product's paths at the root they run unchanged.
2. The install rule of option A is "a product keeps exactly the paths it has today". A root with those paths **is** that layout: `sdd-engine install` copies the root's engine files to the same place in a product, and the engine repository is itself the first installed product, with no product in it.

Only the library moved: `speckit-governed-sdd-library/` is `library/` here.

## What at the root is still an example

- `sdd-cloud.yaml`, `agent.env` and `.claude/settings.json` are SRIH's copies, kept so the cloud module's tests pass (several read them: the stage classes, the merge step's four number series, the vCPU budget, the agent's permission flags). They hold no secret and no real data; the merge step's series names are SRIH's synthetic data files. They are to be replaced by the sample product's settings when those tests move to `sdd-engine check` (proposal, section 5, "tests that read this repository's root").
- `features.yml` and `.specify/memory/constitution.md` are the driver's own sample backlog and the Spec Kit constitution template, from the orchestrator repository.
- `governance/` holds only the library-installed parts the engine itself needs (scripts, prompts, templates, harness, gates, schemas, agentic, evals, the governance documents). Nothing of SRIH's baseline, approvals, decisions, regulatory overlay or semantics is here.

## Installing into a product

`tools/sdd_engine.py` is run by a person, from any folder, with `uv` (it installs PyYAML on first use, like `tools/sdd.py`). The engine checkout is this repository at the tag to install. The product is any repository; the engine's files land at the same paths they have here.

```bash
uv run /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_engine.py install --from /Users/karansai/code/proto-foundry/proto-foundry --into /path/to/product
```

```bash
uv run /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_engine.py check --in /path/to/product
```

```bash
uv run /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_engine.py diff --from /Users/karansai/code/proto-foundry/proto-foundry --in /path/to/product
```

```bash
uv run /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_engine.py upgrade --from /Users/karansai/code/proto-foundry/proto-foundry --in /path/to/product
```

What each does, and what it refuses:

| Command | Does | Refuses, writing nothing, when |
|---|---|---|
| `install` | copies every **verbatim** file of `engine-manifest.yaml` (only files the checkout tracks, so never a `.tfvars` or state), copies each **seeded** file the product lacks, skips the files marked `adapted_decision_pending`, writes `.sdd-engine.lock` (engine version, commit, the SHA-256 of each verbatim file, the seeded files' hashes, an empty `local_patches`) | the product already has a lock (use `upgrade`); a verbatim file exists in the product with other content (a hand copy with its own edits: compare first) |
| `check` | compares the product's engine files with the lock: unchanged, changed, missing; a path under `local_patches` counts as patched, not changed; with `--from`, also names seeded files whose template is newer, without touching them. Exit 0 when nothing changed or went missing, else 1 | no lock |
| `diff` | what an upgrade to the given checkout would add, replace, leave, and which locked files the engine no longer carries | no lock |
| `upgrade` | replaces the engine files the product has not changed since the lock, adds new ones, seeds missing seeded files, leaves files under `local_patches` alone (and records the engine's hash for them, so `check` knows), lists files the engine no longer carries without deleting them, writes the new lock | a product changed an engine file by hand (port it into the engine, or add it to `local_patches` with a reason); the cloud holds a feature (a lease copy under `.sdd/cloud/leases/`), unless `--even-while-held` |

`local_patches` in the lock is a list of `{path, reason}`: an engine file this product changes on purpose, usually a fix that waits for the next engine release. It replaces today's practice of a patch file under `tools/sdd-cloud/docs/proposals/` that the owner applies by hand.

Observed 22 Dec 2026, installing this checkout into an empty folder: 753 files copied, 3 seeded, 40 adapted files skipped; `check` ok; `diff` against the same checkout shows no change. The 40 skipped files are the decisions still pending in the manifest (section 3 there); a fresh product therefore gets no `.claude/settings.json` or `guard_bash.py` from the engine until each is ported into `library/` or marked seeded.

## Running the checks

From this folder:

```bash
cd tools/sdd-cloud && env -u PYTHONDONTWRITEBYTECODE uv run --quiet --python 3.11 --with pytest --with pyyaml --with google-cloud-storage==3.17.3 --with google-cloud-run==0.16.3 pytest tests -q -p no:cacheprovider
```

```bash
uv run --quiet --python 3.11 --with pytest --with pyyaml pytest tests/test_sdd_engine.py -q
```

```bash
bash tests/e2e.sh
```

```bash
bash tests/e2e-wave.sh
```

```bash
SDD_LIBRARY=/Users/karansai/code/proto-foundry/proto-foundry/library bash tests/e2e-governed.sh
```

```bash
uv run --quiet --python 3.11 --with pyflakes pyflakes tools/sdd.py tools/sdd_governed.py tools/agent_stage.py tools/sdd_seed_record.py tools/sdd-cloud/sdd_cloud tools/sdd-cloud/job
```

```bash
gitleaks dir . --config .gitleaks.toml --no-banner
```

The driver's end-to-end tests (`tests/e2e.sh`, `tests/e2e-wave.sh`, `tests/e2e-governed.sh`) need `uv` and `specify-cli` 0.12.11 on the PATH; they run a fake agent and cost nothing. The governed one takes the library from `SDD_LIBRARY`; here that is this repository's own `library/`. Until the owner applies `docs/owner-steps.md`, the secret scan reports four file hashes in `library/MANIFEST.json`, which are not secrets. The image build and the Terraform are run from a product repository, by its owner (`tools/sdd-cloud/docs/runbook.md`).

## Next steps (the proposal's plan)

| # | Step | Who | State |
|---|---|---|---|
| 1 | Decide option A; name the repository | owner | done 22 Dec 2026: "go ahead", this repository |
| 2 | The split: `engine-manifest.yaml` | agent, then the owner reviews | draft written; 40 adapted files await a decision each; 30 library-installed files listed with their library source |
| 3 | The installer with its tests (`sdd-engine install`, `upgrade`, `check`, `diff`) | agent | done 22 Dec 2026: `tools/sdd_engine.py`, 18 tests |
| 4 | Two cloud-module changes: the browser key replacing the product's variable name; the engine version in the outcome and the lock refusal in `run` | agent | done 22 Dec 2026: `browser_channel_env`; `sdd_cloud/engine_lock.py`; 12 tests |
| 5 | History: the engine's commits from the source repositories' history | owner (`git filter-repo` is a history rewrite; a person runs it) | not started; this 0.1.0 is a flat copy |
| 6 | Tag `v1.0.0` | owner | after 3 and 4 |
| 7 | SRIH's cutover at a quiet point: install from the tag, commit the lock, `sync-base`, `image build` | owner | not started |
| 8 | The T174 sample repository installs from the tag | owner, kit by the agent | not started |
| 9 | The CI check from `pipeline/proposed/` | owner | not started |

## Licence

Apache License 2.0 (`LICENSE`), carried over from the orchestrator repository.
