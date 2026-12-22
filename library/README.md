# Governed SDD Prompt and Harness Library — v2.7 (inventory frozen)

A ready-to-install prompt inventory and guardrail set for building a product with **GitHub Spec Kit** (install-tested on `specify-cli` 0.12.11) and agent-assisted development, with **people approving every stage**.

> **Start here:** `00-governance/pack-alignment-review.md` lists the conflicts between the baseline specifications and the target architecture that people must settle before G0, and the gaps that remain.

> **Inventory frozen on 29 Nov 2026; extended under change control on 30 Nov 2026 (v2.4.0 to v2.7.0).** The list of template types and files is fixed in `00-governance/FROZEN-INVENTORY.md`. Add, remove or rename a file only through `00-governance/prompt-change-control.md`. `python3 tools/build_inventory.py --check` reports any drift.

## The one idea behind v2

Prompts guide the agent; they cannot stop it. So this library has three layers, and you need all three:

| Layer | What it is | Can the agent ignore it? |
|---|---|---|
| **Guide** | System prompts, role agents, stage overlays, review prompts, standards and skills (folders A, B, C, E, G, I01, J, K) | Yes — it is advice |
| **Enforce** | Tool permissions, blocked paths and blocked content (secrets, non-Australian regions), CI gate, residency and Graph scope checks, CODEOWNERS, branch rules (folder H) | No — it is enforced by the tooling |
| **Evidence** | Gate packs, approval records bound to file hashes, decision log, traceability (folders D, F) | No — CI checks it |

## Folder map

| Folder | Template type | Purpose |
|---|---|---|
| `00-governance/` | Prompt governance | Registry, authoring standard, change control, gate model, ID scheme |
| `A-foundation-instructions/` | Shared system and agent instructions | Baseline rules every agent follows, in every stage |
| `B-stage-role-agents/` | Stage role agents (system prompts) | One role per Spec Kit stage; builder and reviewer kept separate |
| `C-speckit-preset-governed-sdd/` | Stage command overlays + artifact templates | An installable Spec Kit **preset** that wraps each core `/speckit.*` command with governance before and after steps |
| `D-supplementary-artifact-templates/` | Extra artifacts | Baseline manifest, traceability, ADR, threat model, NFR verification, test strategy |
| `E-independent-review-prompts/` | Reviewer prompts | Independent checks run by a separate reviewer role, not the builder |
| `F-human-gates-and-approvals/` | Human gate templates | Gate checklists G0–G7, approval record, decision log, waiver, change request |
| `G-harness-control-prompts/` | Exception and control prompts | Stop, escalate, scope change, retry limit, rollback, handoff, incident |
| `H-enforcement-configs/` | Guardrail configuration | Spec Kit extension (hooks) and workflow (human gates), Claude Code permissions and hooks, Copilot, GitHub CI and CODEOWNERS |
| `I-prompt-evaluation/` | Prompt tests | Golden and red-team test cases for the prompts themselves |
| `J-agentic-harness/` | Agentic harness | Constitution draft with nine harness articles, the detail file for each (skills, guardrails, semantic governance, context, tools, orchestration, memory, human-in-the-loop, observability) and the skills |
| `K-standards-and-semantics/` | Product standards, semantics, agentic governance | Charter, gate catalogue, obligations register; standards for readable code, frontend, services, integration, connectors, Microsoft 365, API contracts, data and reporting, SaaS, security, privacy, quality and cost; integration catalogue and system of record; AI-assisted development policy, authority matrix, agent inventory, agentic threat model |
| `tools/` | Utilities | `install_into_repo.py` copies the library into a product repo; `review_library.py` compares any prompt folder with this library and reports gaps; `build_inventory.py` rebuilds or checks the inventory and manifest; `run_regression.py` runs the end-to-end regression (library, install, gates, Spec Kit, specifications, tools) |

### About "system prompts"
GitHub Copilot and Claude Code own the real system prompt; you cannot replace it. The files in A and B are loaded through the supported instruction surfaces (`AGENTS.md`, `CLAUDE.md`, `.github/instructions/`, `.github/agents/`, `.claude/agents/`). Treat them as the strongest guidance you can give, and rely on folder H for anything that must not happen.

## Lifecycle and gates

```
G0 Baseline ─ /speckit.constitution ─ G1 ─ /speckit.specify → /speckit.clarify ─ G2 ─
/speckit.plan → /speckit.checklist ─ G3 ─ /speckit.tasks → /speckit.analyze ─ G4 ─
/speckit.implement (per PR: G5) ─ /speckit.converge ─ G6 ─ Release ─ G7
```
Any change to an approved artifact goes through a **change request** (F14), an impact review (E11) and re-approval of that gate and every gate after it. Defects found after release go through B11 and back through G5.

## Where each file goes in your product repo

| From this library | To your repo |
|---|---|
| `A-foundation-instructions/A2-AGENTS.md` | `AGENTS.md` |
| `A-foundation-instructions/A1, A4, A5, A6` | `governance/prompts/` |
| `K-standards-and-semantics/governance/*` | `governance/` (`charter.md`, `gates/`, `regulatory/`, `standards/`, `semantics/`, `agentic/`) |
| `J-agentic-harness/*` (keeps its own layout) | `governance/packs/constitution/constitution.draft.md` (a person copies it to `.specify/memory/constitution.md`), `governance/harness/`, `.github/skills/` (and `.claude/skills/`) |
| `00-governance/*` | `governance/` |
| `I-prompt-evaluation/*` | `governance/evals/` |
| `A-foundation-instructions/A3-path-instructions/*` | `.github/instructions/` |
| `B-stage-role-agents/*.agent.md` | `.github/agents/` and `governance/prompts/` |
| `E-independent-review-prompts/*`, `I-prompt-evaluation/I01-*` | `.github/prompts/` and `governance/prompts/reviews/` |
| `G-harness-control-prompts/*` | `governance/prompts/` |
| `D-…`, `F-…` templates | `governance/templates/` |
| `H-enforcement-configs/governance-scripts/*.py` (gate, traceability, residency, Graph scopes) | `governance/scripts/` |
| `H-enforcement-configs/mcp-allowlist.yaml` | `governance/mcp-allowlist.yaml` |
| `H-enforcement-configs/claude-code/*` | repo root (`.claude/`, `CLAUDE.md`) |
| `H-enforcement-configs/policy-as-code/*` (not its README) | repo root (`.gitleaks.toml`, `.spectral.yaml`, `.dependency-cruiser.cjs`, `policy/`) |
| `H-enforcement-configs/copilot/.github/*`, `github/.github/*` | `.github/` |
| `C-…` preset, `H-…/speckit-extension-govgates`, `H-…/speckit-workflow` | install with `specify` (below) |

## Install order

Steps 2 and the starter folders can be done in one go: `python3 tools/install_into_repo.py --target <repo root> --dry-run`, then again without `--dry-run`. It never overwrites an existing file unless you pass `--force`, and it prints the steps it cannot do for you.

Before you start: `python3 -m pip install pyyaml` (needed by `check_gate.py`), and keep `specs/` for Spec Kit feature folders only — baseline documents go in `governance/baseline/`.


1. Commit your repo, then `specify init --here --integration <copilot|claude>`.
2. Copy files as in the table above. Replace `<org>/<team>` placeholders in CODEOWNERS. Keep only the A3 path rules that match the stack in your approved plan.
3. `specify preset add --dev ./C-speckit-preset-governed-sdd --priority 5`, then do the "Verify" step in the preset README.
4. `specify extension add --dev ./H-enforcement-configs/speckit-extension-govgates`.
5. Optional: `specify workflow add ./H-enforcement-configs/speckit-workflow/governed-sdd.workflow.yml`.
6. Turn on the branch rules in `H-enforcement-configs/github/rulesets-checklist.md`.
7. Settle the conflicts in `00-governance/pack-alignment-review.md`; owners confirm the **Proposed** values in the `K-standards-and-semantics/` files and approve the registers (Graph permissions, licences, agent inventory, obligations).
8. Fill the placeholders in `J-agentic-harness/` (see its README and `rollout-checklist.md`); pass its constitution draft to `/speckit.constitution` after G0.
9. Fill `D01-baseline-manifest.md` with your business intent, functional and NFR spec versions and hashes (`check_gate.py --hash <file>`). Get G0 approved, then start `/speckit.constitution`.
10. Before go-live of the process, run the cases in `I-prompt-evaluation/` once on a test repo.

## Check the harness itself

From the product repo root, after install:

```
python3 governance/scripts/check_skills.py      # skills meet the Agent Skills specification and have test cases
python3 governance/scripts/check_registers.py   # registers match their schemas and link to each other
python3 governance/scripts/test_hooks.py        # the guardrail hooks block what they should
```
Needs `pip install pyyaml jsonschema`. Which open-source tool is used for each harness file, and which are only configured or planned, is in `governance/agentic/harness-tooling-matrix.yaml`. Third-party tools are used only after the security lead approves them (`governance/agentic/component-vetting-policy.md`).

## Review your existing library

```
python3 tools/review_library.py <path to any prompt folder>
```
Writes `library-gap-report.md` next to where you run it.

## Sources used
Spec Kit docs (stages, presets, extensions, workflows), GitHub Copilot custom instructions and custom agents docs, Claude Code permissions and hooks docs. Check tool names against your exact Copilot surface and Claude Code version before rollout.
