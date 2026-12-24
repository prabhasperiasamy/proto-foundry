<!-- id: A2 | version: 2.8.0 | owner: tech-lead | stage: all | status: draft -->

# AGENTS.md — repository instructions (agent-neutral)

> Copy to repo root as `AGENTS.md`. Copilot, Claude Code (via `CLAUDE.md` import) and most agents read it. `sdd-engine init` writes it with the product's name; the owner fills the remaining `<...>` placeholders.

## Purpose
Product-wide rules for any agent working in this repository.

## Inputs
- Product: <PRODUCT NAME>: <one sentence on what it is for and who uses it>.
- Approved inputs: `governance/baseline/` (see manifest)
- Principles: `.specify/memory/constitution.md` (wins over this file if they conflict)
- Active work: `specs/<NNN-feature>/`

## Read before any work
1. `.specify/memory/constitution.md` — the rules that don't change
2. `governance/harness/guardrails.md` — safety, behaviour and operating limits
3. `governance/harness/context-manifest.yaml` — what you may load in each stage
4. `governance/harness/tool-policy.yaml` — what your role may use
5. `governance/harness/glossary.yaml` — approved business terms
6. `governance/harness/human-in-the-loop.md` — when to stop and who decides
7. Skills in `.github/skills/` (or `.claude/skills/`), listed in `governance/harness/skills-register.md`
8. `governance/standards/README.md` — the standard for the area you are working in
9. `governance/agentic/agent-authority-matrix.md` — what you may do alone, must ask first, or may never do

## Domain primer
- <The three or four facts about this product's domain every agent must know: what the core records are, what the product is not, and the one rule people most often get wrong. Cite the baseline IDs.>
- <Where access, sensitivity or regulatory rules are decided, if the product has them.>

## Pair development
A human developer builds this with you and must be able to read, explain and change every line. Follow `governance/standards/code-readability-standard.md`: simple code, glossary names, comments that say why, one task per commit, and a "How to read this change" note in every pull request.

## Never
- No real data: no client records, real people, real addresses or domains, in code, fixtures, prompts or notes. Synthetic data only.
- No secret, key or application-only permission in browser code.
- <The product's own hard limits: data classes it never holds, systems it never connects to, regions or services outside its residency rule, and the actions that stay a person's (sign-ins to real tenants, deploys, live connectors).>

## Connectors and mock services
- <If the product integrates with external systems: a real connector and a mock service for each backend in `governance/semantics/integration-catalogue.yaml`. Agents build and test against the mocks (simulated mode), with no tenant; a person runs sandbox mode; live mode exists only in the client environment. A mock applies a copy of the access rules and is early warning, never proof. Delete this section if the product has no connectors.>

## Rules
- Follow `governance/prompts/A1-system-baseline.md`.
- Stack: see `governance/standards/technology-radar.yaml`. Commands (confirm at G3): build `<cmd>`; test `<cmd>`; lint `<cmd>`; type check `<cmd>`; security scan `<cmd>`. Run all five before saying a task is done.
- Branches: one feature branch per spec folder. Never commit to `main`.
- **Stale approvals during implement and converge:** if the gate check reports G3 as STALE only for plan documents that the approved tasks told the implementer to update, or G4 as STALE because the implementer changed `tasks.md`, note the files in your status block and carry on. A person re-approves them at the code gate. Any other stale approval is still a reason to stop. The implementer changes `tasks.md` only to tick boxes; anything else it wants to record goes in `implementation-notes.md`.
- **Files that are never yours to write:** `AGENTS.md`, `CLAUDE.md` and everything under `.github/`. If a Spec Kit step asks you to update an agent context file, skip that step and say so in your status block; do not stop for it. If a task needs a CI workflow, write it under `pipeline/proposed/` and list it in the pack for a person to install.
- **What is approved:** `governance/baseline/BASELINE-MANIFEST.md` and a valid G0 decide which inputs are the approved baseline. A document listed there is the baseline to build from even if its own text calls it a draft or says it awaits a client's approval; the manifest states that status. Do not stop for this. Client approval matters only at release (G7).
- **When the sdd driver runs you** (the folder is under `.sdd/worktrees/`): this folder is a complete checkout. Read and write only inside it, with paths relative to it. The main checkout above it holds the same files and is out of bounds; a refused read there is not a blocker, so read the file here instead. The branch `sdd/<id>` it checked out is the correct branch (`sdd/F-…` a feature, `sdd/C-0` the constitution, `sdd/R-…` replanning). The constitution, roadmap and replanning stages have no active feature; that is expected. A person started or retried this run, and that is their decision to restart: a stop note left by an earlier run is history, so read it, and stop again only if what it describes is still true now.
- **Gates under the gate policy (constitution Article 2.1):** `features.yml` says which gates a person decides for each risk tier. A gate the policy leaves to fixed rules in code is approved in the delegation record's delegate's name when the stage's checks and its independent review are clean, by the driver's gate step, never by a model deciding. The start gate, the pull request gate and the constitution gate are always a person's.
- **The gate watch (the coordinator pass):** the cloud's scheduled pass, the `sdd-pass` job, holds the watch: every interval it writes the report of what waits for a person, raises a `gate-overdue` event for a gate waiting longer than `coordination.overdue_minutes`, and queues a pr gate's suite. An agent that coordinates for a person reads `sdd-cloud status` (the report comes first) and acts on its rows; it keeps no list of features or alarms of its own, and never decides a gate the pass shows as the owner's. A `gate-overdue` event is an incident: log it in the coordinator's decision log and tell the person at their next message. If `status` says the pass is not running, that is the first thing to tell them.
- Commits: one task per commit, message `T### [FR-###] short summary`.
- Tests first for any task that changes behaviour; a test must fail before the code makes it pass.
- New dependencies, new external services, schema changes and public API changes need an ADR and a G3 change request.
- Path-specific rules live in `.github/instructions/*.instructions.md`.

## Human-owned files (do not edit)
`.specify/memory/constitution.md`, `governance/baseline/**`, `governance/approvals/**`, `governance/decisions/**`, `governance/scripts/**`, `governance/harness/**`, `governance/standards/**`, `governance/semantics/**`, `governance/regulatory/**`, `governance/agentic/**`, `governance/gates/**`, `governance/charter.md`, `governance/schemas/**`, `policy/**`, `.gitleaks.toml`, `.spectral.yaml`, `.dependency-cruiser.cjs`, `.github/instructions/**`, `.github/hooks/**`, `governance/mcp-allowlist.yaml`, `.github/skills/**`, `.claude/skills/**`, `.github/workflows/**`, `.github/CODEOWNERS`, `.claude/settings.json`, `.claude/hooks/**`, `AGENTS.md`, `CLAUDE.md`, `features.yml`, `agent.env`.

## Stop conditions
As A1. When stopping, use `governance/prompts/G01-stop-and-escalate.md`.

## Output
Status summary per A6.

## Human gate
Every merge into the base branch or `main` needs a human code-owner review (G5). The start gate and the pull request gate of every feature are a person's; under the delegation record, the gate policy decides the gates between them in the delegate's name.
