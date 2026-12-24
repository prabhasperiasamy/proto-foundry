# Proto Foundry: the SDD engine

One repository for everything that builds a product by spec-driven development with people approving every gate, and nothing of any product:

| Part | Where | What it is |
|---|---|---|
| The driver | `tools/sdd.py`, `tools/sdd_governed.py`, `tools/agent_stage.py`, `tools/sdd_seed_record.py`, `workflows/`, `prompts/` | Runs a backlog of features through Spec Kit's workflow engine, stage by stage, stopping at each human gate. Waves, foundation features, replanning. `docs/driver.md` explains it. |
| The cloud module | `tools/sdd-cloud/` | Runs the driver's stages as Google Cloud Run jobs in Australia; leases, the bucket as the state of record, the dispatcher, gate suites, the merge train, the coordinator, wave approvals, the intake. Its spec, plan, tasks, ADRs and runbook are in `tools/sdd-cloud/docs/`. |
| The governed SDD library | `library/` | The prompt inventory and guardrail set a product repository is installed from: instructions, stage agents, the Spec Kit preset, review prompts, gate templates, enforcement configs, standards. `library/README.md`. |
| The installer | `tools/sdd_engine.py` (`install`, `check`, `diff`, `upgrade`); `engine-manifest.yaml`; `tests/test_sdd_engine.py` | Puts the engine into a product repository at a pinned version, in place, and records every file's hash in the product's `.sdd-engine.lock`; keeps it there across upgrades. Section "Installing into a product". `init` (`tools/sdd_init.py`) sets a new product up from scratch, section "Starting a new product"; `library/tools/install_into_repo.py` remains the library's own installer for its tests. |
| The engine's own rules | `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.github/`, `governance/` | The engine is governed by its own library, installed into itself. |

**Status: released and installed.** The first product cut over to the engine on 22 December 2026 and runs v0.1.2 from this repository (its lock file records every engine file's hash); its cloud runs record the engine version they ran with. The files were first assembled from the repositories named in `docs/sources.md` by `git archive`, so nothing untracked (no Terraform variables, no state, no secrets) came with them.

## Why the root looks like a product

The proposal (`tools/sdd-cloud/docs/proposals/engine-repository.md`, section 3.1) drew the engine as `driver/`, `cloud/` and `library/` folders. This repository keeps the **product's paths at its root** instead: `tools/sdd.py`, `tools/sdd-cloud/`, `workflows/`, `prompts/`, `.claude/`, `.specify/`, `governance/scripts/`. Two reasons, both observed when the files were brought together:

1. The cloud module's 1,000-odd tests find the driver, the settings and the agent's permissions through the repository root (`tests/driver.py`: `REPO_ROOT / "tools" / "sdd.py"`, `REPO_ROOT / "sdd-cloud.yaml"`, `.claude/settings.json`, `agent.env`), and the driver's own end-to-end tests copy the repository and run `tools/sdd.py` in the copy. With the product's paths at the root they run unchanged.
2. The install rule of option A is "a product keeps exactly the paths it has today". A root with those paths **is** that layout: `sdd-engine install` copies the root's engine files to the same place in a product, and the engine repository is itself the first installed product, with no product in it.

Only the library moved: `speckit-governed-sdd-library/` is `library/` here.

## The sample product at the root

The root's product-level files belong to **Fieldnotes**, a small fictitious notes web app (TypeScript, vitest, Playwright) that exists only so the engine can be tested and so `sdd-engine init` has a complete example to write a product from. Nothing at the root names a real product.

- `sdd-cloud.yaml`: Fieldnotes' cloud settings. The stage classes are derived from the workflows and are the same for every product; the gate suite commands, the merge step's series and the browser variable are the sample's. The cloud module's tests read this file.
- `features.yml`: the sample backlog, born two-gate: every tier lists `[start, pr]` and `governed_gates: policy` (ADR-ENGINE-01). A product that wants a person at more gates lists them.
- `agent.env` and `.claude/settings.json`: the agent's models and permissions, product-neutral.
- `.specify/memory/constitution.md`: the Spec Kit constitution template. A product's constitution is written at its constitution stage.
- `governance/`: only the library-installed parts the engine itself needs (scripts, prompts, templates, harness, gates, schemas, agentic, evals, the governance documents). No product's baseline, approvals, decisions, regulatory overlay or semantics is here.
- `tools/sdd-cloud/docs/`: the cloud module's specification, plan, evidence and decisions as written while it was built for its first product. They are history and cite that product's paths; the live operating documents are `tools/sdd-cloud/docs/runbook.md` and `docs/onboarding.md`.

## Starting a new product

One command writes a product that passes the lock check, runs the driver and passes the hooks' own tests (`tests/test_sdd_init.py` proves each of these against this checkout):

```bash
uv run /Users/karansai/code/proto-foundry/proto-foundry/tools/sdd_engine.py init --from /Users/karansai/code/proto-foundry/proto-foundry --into /path/to/new-product --name "Fieldnotes" --owner-github <owner login> --owner-name "<owner name>" --delegate-github <agent login> --delegate-name "<agent display name>" --expires 2027-06-30
```

It writes, in this order: the product's `sdd-cloud.yaml` (base branch, region, bucket prefix, browser variable, from the sample's), `features.yml` born two-gate, the code owners file with the owner's login; the engine by `install`, with the lock; the library's installed documents, Spec Kit's generated files and state, the hooks' shared protected-paths module, the starter folders and seed files; then `AGENTS.md` with the product's name, the constitution draft with Article 2.1 as the two-gate mode needs it (`tools/sdd_init_templates/constitution-neutral.md`), and the delegation record `governance/decisions/agent-delegation.yaml` naming the delegate the gate policy approves as. It never overwrites a file the product already has, and it refuses a product that has the engine (use `upgrade`). It ends with the steps only a person can do: the first commit, the baseline and G0, the constitution stage, the cloud onboarding, the first start gate. Options: `--slug`, `--region`, `--base-branch`, `--bucket-prefix`.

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
| 6 | Tag the engine | owner | v0.1.0 (22 Dec), v0.1.1, v0.1.2 (23 Dec 2026) |
| 7 | The first product's cutover: install from the tag, commit the lock, `sync-base`, `image build` | owner | done 22 to 24 Dec 2026: on v0.1.2, cloud runs record the engine line |
| 8 | A new product from the engine alone: `sdd-engine init`, then `sdd-cloud onboard` | agent, then the owner's proof run | init and onboard done 24 Dec 2026 (`docs/independence.md`); the proof run is the owner's |
| 9 | The CI check from `pipeline/proposed/engine-ci.yml` | owner | draft written 24 Dec 2026; not yet run on GitHub |
| 10 | ENG-01, the coordinator pass: the gate watch as a scheduled job (ADR-ENGINE-02) | agent, then the owner's release, image, apply and one observed pass | built 24 Dec 2026 on `engine/eng-01-coordinator-pass`; release 0.3.0 pending |

## Licence

Apache License 2.0 (`LICENSE`), carried over from the orchestrator repository.
