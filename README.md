# Proto Foundry: the SDD engine

One repository for everything that builds a product by spec-driven development with people approving every gate, and nothing of any product:

| Part | Where | What it is |
|---|---|---|
| The driver | `tools/sdd.py`, `tools/sdd_governed.py`, `tools/agent_stage.py`, `tools/sdd_seed_record.py`, `workflows/`, `prompts/` | Runs a backlog of features through Spec Kit's workflow engine, stage by stage, stopping at each human gate. Waves, foundation features, replanning. `docs/driver.md` explains it. |
| The cloud module | `tools/sdd-cloud/` | Runs the driver's stages as Google Cloud Run jobs in Australia; leases, the bucket as the state of record, the dispatcher, gate suites, the merge train, the coordinator, wave approvals, the intake. Its spec, plan, tasks, ADRs and runbook are in `tools/sdd-cloud/docs/`. |
| The governed SDD library | `library/` | The prompt inventory and guardrail set a product repository is installed from: instructions, stage agents, the Spec Kit preset, review prompts, gate templates, enforcement configs, standards. `library/README.md`. |
| The installer | `tools/setup_product_repo.py`; `library/tools/install_into_repo.py` | Sets a product repository up: library, Spec Kit, preset, driver. The lock-file installer of the proposal (`sdd-engine install / upgrade / check / diff`) is not built yet. |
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

## Running the checks

From this folder:

```bash
cd tools/sdd-cloud && env -u PYTHONDONTWRITEBYTECODE uv run --quiet --python 3.11 --with pytest --with pyyaml --with google-cloud-storage==3.17.3 --with google-cloud-run==0.16.3 pytest tests -q -p no:cacheprovider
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
| 2 | The split: `engine-manifest.yaml` | agent, then the owner reviews | draft written; 40 adapted files await a decision each |
| 3 | The installer with its tests (`sdd-engine install`, `upgrade`, `check`, `diff`) | agent | not started |
| 4 | Two cloud-module changes: the browser key replacing `SRIH_BROWSER_CHANNEL`; the engine version in the outcome and the lock refusal in `run` | agent | not started |
| 5 | History: the engine's commits from the source repositories' history | owner (`git filter-repo` is a history rewrite; a person runs it) | not started; this 0.1.0 is a flat copy |
| 6 | Tag `v1.0.0` | owner | after 3 and 4 |
| 7 | SRIH's cutover at a quiet point: install from the tag, commit the lock, `sync-base`, `image build` | owner | not started |
| 8 | The T174 sample repository installs from the tag | owner, kit by the agent | not started |
| 9 | The CI check from `pipeline/proposed/` | owner | not started |

## Licence

Apache License 2.0 (`LICENSE`), carried over from the orchestrator repository.
