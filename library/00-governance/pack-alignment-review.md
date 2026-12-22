# Pack alignment review — the library against the Governance Pack v2 (DNSP)

**Date:** 30 Nov 2026  **Reviewed:** this library, the four baseline specifications in `specs/`, and *Governance, Guardrails & Harness Pack for GitHub Spec Kit — v2 (electricity distribution)*.
**Result (v2.3.0, when this review was made):** the library's process controls were sound, but it had almost nothing specific to the product's technology. Version 2.4.0 closed most of that. Later versions are in the changelog; the latest end-to-end test and audit are in `readiness-test-report.md`. The conflicts in section 3 are addressed by draft specifications that still await approval, and several gaps in section 5 remain.

## 1. Headline findings

1. **The process layer was strong.** Gates G0–G7, hash-bound approvals, builder and reviewer separation, protected paths, traceability and prompt change control already met or exceeded the pack's sections 1, 9 and 10 for process.
2. **The technology layer was missing.** There was no standard, skill, path rule or enforced check for the React and TypeScript frontend, backend services, connectors, Microsoft Graph, data stores, the warehouse or SaaS products. The only stack-specific files were two short path rules (frontend accessibility, Power Platform).
3. **Nothing asked for human-readable code.** The only mention was one line in the code review prompt. For pair development this was the largest gap against the stated intent.
4. **The baseline and the target architecture disagree.** The specifications describe a model-driven Power App on Dataverse. The target is a custom React and TypeScript frontend with custom services on Azure. This must be settled before G0 (section 3).
5. **The pack is written for a different product.** It assumes a customer CRM at an NSW distributor. SRIH manages government relationships, is client-neutral, and its first client is in the ACT. About a third of the pack's DNSP items do not apply (section 4).

## 2. Coverage by pack section

| Pack section | Before (v2.3.0) | Now (v2.4.0) | Where |
|---|---|---|---|
| 1 Governance foundation: charter, decision rights | Gate model only | Added | `K/governance/charter.md` |
| 1 Gate catalogue with IDs and enforcement point | Stage gates only | Added: 21 controls | `K/governance/gates/gate-catalogue.yaml` |
| 1 Obligations register | Missing | Added: 10 entries, all "proposed" | `K/governance/regulatory/obligations-register.yaml` |
| 1 Exceptions, traceability IDs, ready and done | Waiver and ID scheme present | Extended: `REG-`, `GTE-`, `SYS-`, rule IDs; ready and done in the charter | `00-governance/traceability-model.md` |
| 2 Constitution in layers | Product principles were placeholders | 17 principles drafted, each with a source and a control; core, sector and client layers defined | `J/.specify/memory/constitution.md`, `domain-overlay-applicability.md` |
| 3 Standards: radar, frontend, backend, integration, connectors, Microsoft 365, API | Missing | Added | `K/governance/standards/` |
| 3 Standards: data and reporting, SaaS | Missing | Added | same |
| 3 Security, identity, secrets, supply chain, threat method, audit | Path rule and templates only | Added | `security-standard.md` |
| 3 Data classes, privacy, automated decisions, residency | One empty template | Added | `data-classification-privacy-standard.md` |
| 3 Quality, performance, observability, tests | Templates only | Added, citing baseline targets | `quality-performance-observability-standard.md` |
| 3 Cost: guardrails, capex and opex, licence register | One plan section | Added | `finops-cost-standard.md`, `licence-consumption-register.yaml` |
| 3 Engineering conventions, readable code | Missing | Added: 31 rules, lint starter, human tick | `code-readability-standard.md`, skill `readable-code` |
| 4 Semantics: glossary | Placeholder file | Unchanged — see gap G1 | `J/governance/harness/glossary.yaml` |
| 4 Integration catalogue, system of record, canonical model and mapping | Missing | Added | `K/governance/semantics/` |
| 4 Business rules, measures | In the baseline | Left in the baseline, referenced | Functional Specification 6.12, 10, 11 |
| 5 Preset: spec, plan, tasks, checklist sections | Generic | Rewritten with actors, data classes, touchpoints, governance flags, control-driven Constitution Check, processing location, simplicity check, required task types, checklist families | `C/templates/` |
| 5 Command overrides to load standards | Generic | Added to specify, plan, tasks, implement | `C/commands/` |
| 6 Artefact templates | ADR, threat model, NFR plan, test strategy | Added: architecture document with C4 and sequence diagrams, connector specification, privacy and automated-decision assessment, cost model, ring-fencing and residency assessment | `D10`–`D14` |
| 7 Extensions, hook map, workflow | Gate extension and workflow | Unchanged — see gap G4 | `H/` |
| 8 `AGENTS.md` with primer and "never" list | Placeholders | Filled | `A2` |
| 8 Path instructions | 8 generic | 18: added frontend, services, connectors, Graph, data and reporting, SaaS, readability, ring-fencing, simulation, review-only | `A3` |
| 8 Skills | 3 process skills | 18: added 15 technical and assurance skills | `J/.github/skills/` |
| 8 Custom agents | 12 stage roles | Unchanged; three new review prompts cover integration, compliance and cost — see gap G5 | `E12`–`E14` |
| 8 Hooks | Path and shell hooks | Added content hook: secrets, browser secrets, non-Australian regions; deploy commands blocked | `H/claude-code/.claude/hooks/guard_content.py` |
| 8 MCP policy, authority matrix | Allow list, tool policy | Added policy lines and the matrix | `mcp-allowlist.yaml`, `agent-authority-matrix.md` |
| 9 AI-assisted development policy, agentic threat model, agent inventory | Spread across harness files | Added | `K/governance/agentic/` |
| 9 Evaluation harness, change control | Present | 14 cases added | `I/eval-cases.yaml` |
| 10 CODEOWNERS, protected paths, CI | Present for governance | Extended to new paths; residency and Graph scope checks added to CI | `H/github/`, `H/governance-scripts/` |
| 10 Lint, layering, contract, performance, accessibility, cost jobs | Missing | Named as controls; **not built** — see gap G3 | `gate-catalogue.yaml` |

## 3. Conflicts people must settle before G0

An agent must not choose a side on any of these (prompt G02).

| # | Conflict | Baseline says | Target landscape says | Who decides |
|---|---|---|---|---|
| C1 | Experience layer | Model-driven Power App with custom pages (FS section 3, FS 9.8, NFR-ARC-03) | Custom React and TypeScript frontend | Product owner, architect, client |
| C2 | Where things run | All components in the client's Microsoft 365 tenant; no store, index, cache or log outside it (NFR-ARC-01) | Custom services, warehouses and SaaS on Azure and elsewhere | Architect, security lead, client |
| C3 | How mocks and systems are reached | Power Platform custom connectors (SIM-MCK-03) | A code connector framework called by services | Architect |
| C4 | Integration scope | MVP limited to Microsoft 365 through Graph and standard connectors; anything else needs three approvals and a risk assessment (NFR-INT-01, NFR-INT-02) | Dynamics 365, data warehouse, databases, reporting tools, SaaS | Product owner, client |
| C5 | Custom code | Kept to a minimum; supported features only (NFR-MNT-02, NFR-ARC-08) | Custom frontend and backend services | Architect, client |
| C6 | AI | Microsoft only; each new assistant approved (NFR-AI-02, NFR-AI-11, NFR-AI-12) | Local user Copilot and custom agents | Security lead, client |
| C7 | Accessibility level | WCAG 2.1 AA (NFR-UX-01) | Pack and one path rule said 2.2 AA | Product owner |
| C8 | Licence effect of a custom frontend | Reuse existing licences; no material increase (NFR-LIC-01) | A custom app reading Dataverse may change the licence needed | Cost owner |
| C9 | Folder use | Baseline documents sit in `specs/` | The library keeps `specs/` for Spec Kit feature folders; the baseline belongs in `governance/baseline/` | Tech lead |
| C10 | Approval state | All four specifications are "draft, not yet approved" | G0 needs approved versions and hashes | Product owner |
| C11 | Spec Kit version | The library was install-tested on `specify-cli` 0.12.11 | The pack describes Spec Kit 1.0 behaviour (constitution no longer flows into templates; bundles; extension catalogues) | Tech lead: pin one version and re-test |

**Update, 30 Nov 2026.** Draft specifications now address C1 to C6 and C8: Functional v1.4, Non-Functional v1.4, Integration Simulation v1.4 and Synthetic Data v1.2 (custom front end; direct and connector paths; a real connector and a mock service for each of 26 backends, Microsoft 365 included). They are drafts awaiting Evoenergy's approval, so the conflicts stay open until then. The integration catalogue follows the connector inventory in the simulation specification, section 3.2. C7, C9, C10 and C11 are unchanged.

Until C1 and C2 are settled, the frontend, backend and connector standards are marked **Proposed**, and the technology radar lists the custom stack as proposed and the Power App as baseline.

## 4. Pack items that do not apply to this product

Decided in `governance/regulatory/domain-overlay-applicability.md`; the compliance owner signs it. Not built on purpose: life support handling, National Metering Identifier validation and synthetic generators, outage, asset and spatial system patterns, Common Information Model mapping, the spatial standard, and NSW licence conditions. They are kept as "never" rules (no such data or system may enter the hub) rather than as features.

## 5. Gaps that remain after v2.4.0

| # | Gap | Why it was not closed here | Suggested owner |
|---|---|---|---|
| G1 | `glossary.yaml` is still placeholders | Meanings are owned by the product owner; an agent must not define them. The terms are in the Functional Specification sections 2 and 5 | Product owner |
| G2 | Copilot hooks are provided from v2.5.0 but **not yet run inside Copilot** | Written from GitHub's hooks reference and unit-tested with crafted payloads. The reference does not document the edit and create tool arguments, so a live test is needed | Tech lead |
| G3 | From v2.5.0 a `harness-quality` workflow and configs exist for secrets, contract lint, layering and region policy, each run locally on sample inputs but not yet on GitHub or on real code. Still not built: readability lint, layering rules, contract lint and parity tests, accessibility, performance, cost difference, synthetic-data scan, code and secret scanning | They need the real repository layout and pinned tools, which are decided at G3 | Tech lead |
| G4 | Spec Kit extension commands for architecture, threat, privacy, cost and residency reviews, and a bundle | Skills and review prompts cover the work; packaging them as extension commands depends on the pinned Spec Kit version (C11). Vet community extensions before use | Tech lead |
| G5 | No separate custom agents for integration engineer, test engineer, compliance reviewer or cost reviewer | The existing implementer and reviewer roles use the new skills and reviews; add roles only if the team wants separate tool lists | Tech lead |
| G6 | Azure Policy (allowed locations) and policy-as-code for infrastructure | Needs the client's subscription. The write hook and CI check only see literal regions in code | Architect, client |
| G7 | Nested `AGENTS.md` per package | Path rules already scope by folder; add nested files once the layout is fixed | Tech lead |
| G8 | Every regulatory entry is "proposed" | Legal applicability is a decision for the compliance owner, not an engineering default | Compliance owner |

## 5a. Review against the Harness Tooling Matrix (v2.5.0)

The matrix lists 31 harness files and 55 open-source tools. The adapted version, with a status for every tool, is `governance/agentic/harness-tooling-matrix.yaml`.

| Finding | Action |
|---|---|
| Skills were hand-written and checked only by my own script | Rebuilt with the skill-creator; validated three ways; 19 test cases added; one skill evaluated with and without |
| Three skills had invalid front matter that earlier checks missed | Fixed; `check_skills.py` now catches it |
| Registers had no schema | Seven JSON Schemas and a link check; found and fixed YAML `no` read as `false` |
| Hooks were tested by hand once | 19 repeatable unit tests |
| Copilot had no hooks | Added, sharing the Claude Code rule scripts |
| Rules that a maintained tool can enforce were enforced by prompts or custom scripts | Gitleaks, Spectral, dependency-cruiser and Conftest configs written and run on sample inputs |
| The existing gate workflow pasted pull-request values into shell commands and used unpinned actions | zizmor found 18 issues; all fixed |
| Community components are unaudited | Component vetting policy; tools cannot be marked in use until approved |
| Several matrix tools do not fit this product or stage | Recorded as not adopted with the reason: AgentRC, APM, Ruler, LinkML, Structurizr, custom MCP servers, and the metering, CIM and spatial rows |

## 6. What was tested

| Check | Result |
|---|---|
| Content hook: 11 cases (allowed region, two blocked regions, expression location, browser secret, token in `localStorage`, clean browser file, hard-coded secret, placeholder, private key, region in a document) | Passed |
| Path hook and shell hook with the new protected paths and deploy commands: 6 cases | Passed |
| `check_residency.py`: clean, non-Australian region, `--strict` with unrecorded locations | Passed |
| `check_graph_scopes.py`: no code, unapproved scope, banned scope, approved scopes, banned application permission in the register | Passed |
| Every YAML file parses; `settings.json` parses; all Python compiles | Passed |
| Install rehearsal with `install_into_repo.py` into an empty repo; checks and hook run from the installed layout | Passed |
| `build_inventory.py --check` (213 files); registry paths, eval links and cross-references to standards, skills and templates | Passed |
| `review_library.py` on the library | 59 of 59 template types, 6 of 6 enforcement items |
| Preset and gate extension installed with `specify-cli` 0.12.11 (Claude integration); generated specify, plan, tasks and implement commands hold the new governance text and the core steps | Passed |

**Not tested:** the eval cases have not been run against an agent; no `/speckit.*` command has been run end to end with the new templates; Copilot has not been install-tested; the lint starter has not been run against real code.
