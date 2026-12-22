# Where each part came from

Assembled on 22 December 2026 with `git archive` of each source commit, so only tracked files were copied. No history came with them: step 5 of the plan (README) brings it, run by a person.

| Part in this repository | Source repository | Commit | Source path | Note |
|---|---|---|---|---|
| `tools/sdd.py`, `tools/sdd_governed.py`, `tools/agent_stage.py`, `tools/sdd_seed_record.py` | stakeholder-management-rih (worktree `chore/sdd-cloud`) | d23c20f1a37 (equal to base `chore/sdd-factory-setup` 47c5dc0e9a7 for these paths) | same | the evolved driver: 1,763 lines against the orchestrator's 1,297; the governed bridge, seed records, the cloud adapter |
| `workflows/`, `prompts/` | stakeholder-management-rih | d23c20f1a37 | same | every workflow and seven prompts differ from the orchestrator's; two prompts (`author-self-check.md`, `independent-review.md`) exist only here |
| `tools/sdd-cloud/` | stakeholder-management-rih | d23c20f1a37 | same | whole module: code, job, image, Terraform (no `owner.tfvars`, no state), prompts, hooks, patches, tests, docs, ADRs, proposals |
| `agent.env`, `sdd-cloud.yaml`, `.claude/`, `.specify/` (less the constitution), `.github/`, `governance/` (the engine's parts), `CLAUDE.md`, `.gitleaks.toml` | stakeholder-management-rih | d23c20f1a37 | same | the installed and adapted copies the tests and hooks read; see `engine-manifest.yaml` for which equal the library |
| `library/` | stakeholder-management-rih | d23c20f1a37 | `speckit-governed-sdd-library/` | the governed SDD library, README v2.7, inventory 2.8.12 |
| `LICENSE`, `tests/` (driver end-to-end tests, the fake agent, `pty_drive.py`), `tools/setup_product_repo.py`, `features.yml` (sample backlog), `.specify/memory/constitution.md` (template) | gitspec-kit-orchestrator (`main`) | 8c59fbd | same | the driver's original home; its `tools/sdd.py` and `tools/sdd_governed.py` are older than the product's and were not taken |
| `docs/driver.md` | gitspec-kit-orchestrator | 8c59fbd | `README.md` | the driver's documentation, unchanged |
| `README.md`, `AGENTS.md`, `CHANGELOG.md`, `VERSION`, `engine-manifest.yaml`, this file | written here | | | |

Not taken from the orchestrator: its `.github/agents` and `.github/prompts` (Spec Kit's Copilot integration files; this repository carries the Claude integration from the product), its `.specify/` scaffolding (same Spec Kit version, the product's copy is used), its `agent.env` (Copilot flags; the product's Claude flags are used), its `.gitignore` (the new repository's own was kept and the sdd entries added).

Not taken from the product: anything of SRIH's: `apps/`, `services/`, `specs/`, `governance/baseline`, `approvals`, `decisions`, `regulatory`, `semantics`, `standards`, the glossary, the product skills' content beyond what the library ships, `features.yml`, the constitution.

## Deliberately left as the product had them

- `.claude/hooks/protected_paths.py` lists the product's protected paths. In this repository the driver, workflows and prompts are the source files agents work on, so `AGENTS.md` here names what is human-owned in the engine; the hook's list is to be brought in step with it before agents build here (open item in `CHANGELOG.md`).
- `tools/sdd.py` and `tools/sdd_governed.py` carry two pyflakes notes (an f-string without placeholders at `sdd.py:1103`; an unused `shutil` import in `sdd_governed.py`). They are the owner's driver files, unchanged.
