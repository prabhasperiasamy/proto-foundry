<!-- id: A2 | version: 2.7.0 | owner: tech-lead | stage: all | status: draft -->

# AGENTS.md — repository instructions (agent-neutral)

> Copy to repo root as `AGENTS.md`. Copilot, Claude Code (via `CLAUDE.md` import) and most agents read it.

## Purpose
Product-wide rules for any agent working in this repository.

## Inputs
- Product: Stakeholder Relationship Intelligence Hub (SRIH) — one trusted place to manage stakeholder relationships, interactions, commitments, risks and approved messages. A client-neutral UST product; client specifics are settings.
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
8. `governance/standards/README.md` — the standard for the area you are working in (frontend, services, connectors, Microsoft 365, data, SaaS, security, cost)
9. `governance/agentic/agent-authority-matrix.md` — what you may do alone, must ask first, or may never do

## Domain primer
- The hub manages relationships with **government stakeholders**. It is not a customer CRM.
- A stakeholder's role is held on the link to an interaction, never on the stakeholder (decision D2).
- Every record has a ring-fence scope and a sensitivity level. The same access rule applies to screens, documents, reports and AI.
- Which energy-sector rules apply is decided in `governance/regulatory/domain-overlay-applicability.md`; obligations are in `obligations-register.yaml`.

## Pair development
A human developer builds this with you and must be able to read, explain and change every line. Follow `governance/standards/code-readability-standard.md`: simple code, glossary names, comments that say why, one task per commit, and a "How to read this change" note in every pull request.

## Never
- No real data: no client records, real people, real addresses or domains, in code, fixtures, prompts or notes. Synthetic data only.
- No customer, premises, metering, health or life-support data, and no government or financial identifiers.
- No secret, key or application-only permission in browser code.
- No Microsoft Graph scope that is not approved in the permission register; no application-wide mailbox or calendar access.
- No region, service, SaaS product or AI model outside Australia.
- No connection to operational technology, energy-market or customer systems.
- No connector set to `live`; no sign-in to a client tenant; no deploy.

## Connectors and mock services
- A real connector is built for every backend in `governance/semantics/integration-catalogue.yaml`, and a mock service for each one, Microsoft 365 included.
- You build and test against the mocks (simulated mode), with no tenant. A person runs sandbox mode (the UST tenant or a vendor test system). Live mode exists only in a client environment.
- A mock applies a copy of the access rules. It is early warning, never proof: evidence for access rules, AI behaviour and report security comes from real services.
- The web app calls the backend-for-frontend. A direct call to a service is allowed only where NFR-INT-06 permits and the plan lists it.

## Connectors and mock services
- A real connector is built for every backend in `governance/semantics/integration-catalogue.yaml`, and a mock service for each one, Microsoft 365 included.
- You build and test against the mocks (simulated mode), with no tenant. A person runs sandbox mode (the UST tenant or a vendor test system). Live mode exists only in a client environment.
- A mock applies a copy of the access rules. It is early warning, never proof: evidence for access rules, AI behaviour and report security comes from real services.
- The web app calls the backend-for-frontend. A direct call to a service is allowed only where NFR-INT-06 permits and the plan lists it.

## Rules
- Follow `governance/prompts/A1-system-baseline.md`.
- Stack: see `governance/standards/technology-radar.yaml`. Commands (confirm at G3): build `<cmd>`; test `<cmd>`; lint `<cmd>`; type check `<cmd>`; security scan `<cmd>`. Run all five before saying a task is done.
- Branches: one feature branch per spec folder. Never commit to `main`.
- **Stale approvals during implement and converge:** if the gate check reports G3 as STALE only for plan documents that the approved tasks told the implementer to update, or G4 as STALE because the implementer changed `tasks.md`, note the files in your status block and carry on. A person re-approves them at the code gate. Any other stale approval is still a reason to stop. The implementer changes `tasks.md` only to tick boxes; anything else it wants to record goes in `implementation-notes.md`.
- **Files that are never yours to write:** `AGENTS.md`, `CLAUDE.md` and everything under `.github/`. If a Spec Kit step asks you to update an agent context file, skip that step and say so in your status block; do not stop for it. If a task needs a CI workflow, write it under `pipeline/proposed/` and list it in the pack for a person to install.
- **What is approved:** `governance/baseline/BASELINE-MANIFEST.md` and a valid G0 decide which inputs are the approved baseline. A document listed there is the baseline to build from even if its own text calls it a draft or says it awaits a client's approval; the manifest states that status. Do not stop for this. Client approval matters only at release (G7).
- **When the sdd driver runs you** (the folder is under `.sdd/worktrees/`): this folder is a complete checkout. Read and write only inside it, with paths relative to it. The main checkout above it holds the same files and is out of bounds; a refused read there is not a blocker, so read the file here instead. the branch `sdd/<id>` it checked out is the correct branch (`sdd/F-…` a feature, `sdd/C-0` the constitution, `sdd/R-…` replanning). The constitution, roadmap and replanning stages have no active feature; that is expected. A person started or retried this run, and that is their decision to restart: a stop note left by an earlier run is history, so read it, and stop again only if what it describes is still true now.
- **Coordinating features under a delegation (gate watch):** an agent that decides gates for a person, such as under DLG-001, keeps a gate watch that cannot lapse through its own forgetting.
  - A one-shot alarm that the agent must re-arm after each event is not enough on its own. At the start of each session, also run a recurring check, at least every 30 minutes, of `uv run tools/sdd.py status`. The check lists every active feature that is `awaiting` a gate or `failed`.
  - Decide or report each gate you own when the check finds it. Re-arm any one-shot alarm in the same step that handles its event.
  - A gate that waits more than 30 minutes unseen is an incident. Log it in the coordinator's decision log and tell the person at their next message.
  - Watch every feature that `uv run tools/sdd.py status` shows as not closed, ready or blocked, read fresh at each check; never a hand-kept list of features. A feature started or restarted is watched from that moment.
- Commits: one task per commit, message `T### [FR-###] short summary`.
- Tests first for any task that changes behaviour; a test must fail before the code makes it pass.
- New dependencies, new external services, schema changes and public API changes need an ADR and a G3 change request.
- Path-specific rules live in `.github/instructions/*.instructions.md`.

## Human-owned files (do not edit)
`.specify/memory/constitution.md`, `governance/baseline/**`, `governance/approvals/**`, `governance/decisions/**`, `governance/scripts/**`, `governance/scripts/**`, `governance/harness/**`, `governance/standards/**`, `governance/semantics/**`, `governance/regulatory/**`, `governance/agentic/**`, `governance/gates/**`, `governance/charter.md`, `governance/schemas/**`, `policy/**`, `.gitleaks.toml`, `.spectral.yaml`, `.dependency-cruiser.cjs`, `.github/instructions/**`, `.github/hooks/**`, `governance/mcp-allowlist.yaml`, `.github/skills/**`, `.claude/skills/**`, `.github/workflows/**`, `.github/CODEOWNERS`, `.claude/settings.json`, `.claude/hooks/**`, `AGENTS.md`, `CLAUDE.md`.

## Stop conditions
As A1. When stopping, use `governance/prompts/G01-stop-and-escalate.md`.

## Output
Status summary per A6.

## Human gate
Every merge needs a human code-owner review (G5).
