# Frozen template inventory — v2.7.0

**Frozen on:** 29 Nov 2026  **Scope:** every prompt, template and guardrail file needed to run GitHub Spec Kit spec-driven development under human review and control.

"Frozen" means the **list** of template types and files is fixed. It does not mean the content is approved: every asset is still `status: draft` in `PROMPT-REGISTRY.yaml` until its named owner approves it.

## 1. Decision

Use a **hybrid**: this library (`speckit-governed-sdd-library`) is the base, with eight templates and four rules brought across from `github-spec-kit-prompt-library`.

| Question | `github-spec-kit-prompt-library` | `speckit-governed-sdd-library` |
|---|---|---|
| Covers all nine Spec Kit stages | Yes | Yes, plus intake, release and defect triage |
| Installs into Spec Kit | No — copy and paste, fill `{{placeholders}}` each run | Yes — preset wraps the core commands, extension adds hooks |
| Can stop an agent | No — its own README says so | Yes — permission rules, hooks, CI gate job, CODEOWNERS |
| Approval bound to exact content | Asked for in words | Checked: SHA-256 in the approval record, stale approvals fail CI |
| Named gates and approvers | "Suggested reviewer" per prompt | G0–G7 with approver, checklist and record |
| Prompt versioning and tests | One evaluation prompt | Registry, change control, 65 eval cases plus 20 skill test cases |
| Delegation, resume, change impact, user acceptance, audit summary, defect triage | Yes | Missing — now added |

The portable library is good guidance and nothing more. The request is for stages that are *governed* and *under human control*, and guidance alone cannot deliver that. So the governed library is the base, and the portable library fills its gaps.

## 2. The template types (15)

| # | Type | Folder | Files | What it is for |
|---|---|---|---|---|
| 1 | Prompt governance | `00-governance/` | 8 | Registry, authoring standard, change control, gate model, trace IDs, this record, pack alignment review, readiness test report |
| 2 | Foundation (system) instructions | `A-…/A1, A4, A5, A6` | 4 | Rules every agent follows in every stage |
| 3 | Repository instructions | `A-…/A2`, `H-…/CLAUDE.md`, `copilot-instructions.md` | 3 | The file each coding agent reads first |
| 4 | Path-specific instructions | `A-…/A3-path-instructions/` | 18 | Extra rules by file area: API, data, UI, infra, security, tests, Power Platform, in-product AI, React frontend, services, connectors, Graph, data stores and reporting, SaaS, readability, ring-fencing, simulation, review-only |
| 5 | Stage role agents (stage system prompts) | `B-stage-role-agents/` | 12 | One role per stage: B00 intake to B11 defect triage |
| 6 | Stage command overlays | `C-…/commands/` | 10 | Wrap each `/speckit.*` command: gate check, core step, gate pack, stop |
| 7 | Core template additions | `C-…/templates/` | 5 | Governance sections appended to the Spec Kit artifact templates |
| 8 | Supplementary artifact templates | `D-…/` | 15 | Mock service specification, baseline manifest, traceability, ADR, threat model, NFR plan, data classes, test strategy, open items, user acceptance, architecture document, connector specification, privacy and automated-decision assessment, cost model, ring-fencing and residency assessment |
| 9 | Independent review prompts | `E-…/` | 15 | Read-only reviews E00–E14 that feed each gate |
| 10 | Human gate and approval templates | `F-…/` | 14 | Gate checklists G0–G7, approval record, decision log, waiver, change request, gate pack, audit summary |
| 11 | Harness control prompts | `G-…/` | 10 | Stop, conflict, scope change, retry limit, rollback, handoff, refresh, incident, delegation, resume |
| 12 | Enforcement configuration (incl. policy as code, Copilot hooks, harness checks) | `H-…/` | 38 | Spec Kit extension and workflow, Claude Code permissions and hooks, Copilot, CI job, CODEOWNERS, scripts |
| 13 | Prompt evaluation | `I-…/` | 3 | Evaluator prompt, eval cases, runbook |
| 14 | Agentic harness | `J-agentic-harness/` | 133 | Constitution draft with product principles and nine harness articles, a detail file per component, glossary, context manifest, tool policy, memory policy, nineteen skills with 96 test-case files, a skill template and a lint starter |
| 15 | Standards, semantics and agentic governance | `K-standards-and-semantics/` | 41 | Charter, gate catalogue, obligations register and domain overlay, fourteen standards (Azure hosting added) with three registers, integration catalogue, system-of-record matrix, mapping rules, AI-assisted development policy, authority matrix, agent inventory, agentic threat model, harness tooling matrix, component vetting policy, seven register schemas |

That is 329 files. Eight more support them: the library `README.md` and `CHANGELOG.md`, the preset `README.md` and `preset.yml`, and the four scripts in `tools/` — 337 in all. The full file list is `INVENTORY.md`; the hashes are `MANIFEST.json`.

## 3. Stage coverage

| Stage | Role | Overlay | Reviews | Gate |
|---|---|---|---|---|
| Intake | B00 | — | E00 | G0 |
| `/speckit.constitution` | B01 | yes | E00 | G1 |
| `/speckit.specify`, `/speckit.clarify` | B02, B03 | yes | E01 | G2 |
| `/speckit.plan`, `/speckit.checklist` | B04, B05 | yes | E02, E03, E04, E07, E09, E12, E13, E14 | G3 |
| `/speckit.tasks`, `/speckit.analyze`, `/speckit.taskstoissues` | B06, B07 | yes | E05, E10 | G4 |
| `/speckit.implement` | B08 | yes | E06, E03, E05, E07, E08, E09, E12, E13, E14 | G5 per pull request |
| `/speckit.converge` | B09 | yes | E04, E08, E10, E13, D09 | G6 |
| Release | B10 | — | F16 | G7 |
| Change after approval | — | — | E11 | F14, then the affected gates again |
| Defect after release | B11 | — | E06 | G5 |

## 4. What came from the portable library

| Portable template | Where it lives now |
|---|---|
| A01 System and developer instructions | A1 |
| A02 Repository and path instructions | A2, A3 |
| A03 Stage and reviewer role instructions | Gate model (builder ≠ reviewer), B roles, reviewer agent |
| A04 Approved context and source handling | A4 |
| A05 Tool use and data handling | A5 — **added** run budget, redaction, no routing round a denial |
| B01–B09 Stage prompts | B01–B09 and the C overlays |
| C01 Stage entry and handover | Gate-check hook, overlay "before" steps, G06, G07 |
| C02 Independent stage review | E01–E10, **new E00** for G0 and G1 |
| C03 Human decision request | F15 gate pack, G01 |
| C04 Change impact and reapproval | **New E11**, F14, G03 |
| C05 Stop, escalate and resume | G01, **new G10** |
| C06 Delegated task and result review | **New G09** |
| C07 Test design and user acceptance | D07, E05, **new D09** |
| C08 Security, privacy and dependency review | E03, E07, D04, D06 |
| C09 Pull request preparation and code review | B08 (prepare), E06 (review), PR template |
| C10 Release readiness and rollback | B10, G7 checklist, G05 |
| C11 Operational handover and defect triage | B10, **new B11** |
| C12 Prompt and agent evaluation | **New I01**, eval cases, runbook |
| C13 Evidence and audit summary | **New F16** |

Also taken across: the **Observed / Inferred** evidence labels and the **Ready for review / Blocked / Needs input** opening line (A6), and the note that host tools own the real system prompt (README).

`github-spec-kit-prompt-library` has since been removed from the repo; this table is the record of where its templates went.

### Agentic harness (added in v2.2.0)

The nine harness components are split two ways: one short article of "must" rules each in the constitution, and the detail in separate files under `governance/harness/`. Folder J was built from two earlier folders:

| Source | What was used |
|---|---|
| `agentic-harness-pack` (base) | Constitution with nine articles, the nine detail files, glossary, context manifest, tool policy, memory policy, `domain-terminology` skill, skill template |
| `spec-kit-harness` | `domain-spec-review` and `stage-gate-review` skills, interpretation decisions, checkpoint fields, "a hint, never a permission", rollout checklist, "passes only if the tooling blocked it" |
| Not used | `spec-kit-harness` `gates.json` and its second `check_gate.py` — a different gate model from G0–G7. Its `AGENTS.md` and `eval-suite.yaml` equivalents were merged into A2 and `eval-cases.yaml` instead of being copied |

Both source folders have since been removed from the repo; this table is the record of what was taken from each.

## 5. What was checked, and how

| Check | Result |
|---|---|
| Preset installs on `specify-cli` 0.12.11 (Claude integration) | Failed as shipped (`>=1.4.0`); passes after the fix |
| All 10 generated stage commands hold both governance text and the core steps, with valid front matter | Passed |
| Extension installs and registers its 9 hooks | Passed |
| Workflow file loads (`specify workflow info`) | Passed — 13 steps |
| Traceability checker with `FS-CAP-01`, `NFR-SEC-12` and `FR-012` together | Passed; missing task and untraced task are reported |
| Every registry path exists; every linked eval case exists; all YAML parses | Passed |

| v2.2.0: preset still installs with the constitution addition; path hook blocks edits to `governance/harness/` and the skills folders | Passed |

| v2.3.0: full install rehearsed with `install_into_repo.py`; 11 gate scenarios, traceability with `NFR-SEC-A09` and `SIM-` IDs, 6 path-hook and 6 shell-hook cases | Passed |

| v2.4.0: content hook (11 cases), path and shell hooks with new paths (6), residency and Graph scope checks, YAML and JSON parse, install rehearsal | Passed — see `pack-alignment-review.md` section 6 |
| v2.5.0: all skills pass the skill-creator validator, `gh skill publish --dry-run` and `check_skills.py`; `test_hooks.py` 19 tests; `check_registers.py` clean and failing cases; install rehearsal | Passed |
| v2.5.0: Conftest 0.71.1 (6 policy tests), Gitleaks 8.30.1, Spectral 6.17.1, dependency-cruiser 18.9.0, actionlint 1.7.12, zizmor 1.33.1, yamllint, check-jsonschema, each run locally on the configs and sample inputs | Passed after fixes (18 workflow findings from zizmor fixed) |
| v2.5.0: `harness-quality` workflow on GitHub; policy configs on real contracts and code; Copilot hook inside Copilot | **Not run** |

**Not checked:** the eval cases have not been run against an agent; the Copilot integration has not been install-tested; the workflow has not been run end to end; `check_gate.py` and the hooks were read, not re-tested.

## 6. Before first use (people, not agents)

1. Each owner in the registry reviews their assets and sets `status: approved` by pull request.
2. The specifications are **drafts, not yet approved** (latest: Functional v1.4, Non-Functional v1.4, Integration Simulation v1.4, Synthetic Data v1.2). G0 cannot pass until their owners approve them.
3. The business intent is in `.docx` and `.pptx`. Either list those files in the baseline manifest as they are (hashing works on any file) or convert them to Markdown and approve the converted versions.
4. Fill the placeholders: `<org>/<team>` in CODEOWNERS; product name, build, test, lint and scan commands in `AGENTS.md`.
5. Keep only the A3 path rules that match the approved plan, and confirm their globs at G3.
6. Confirm the path map in `check_gate.py` (`ci_required`) matches the repository layout approved at G3. It knows the proposed layout: `apps/`, `services/`, `connectors/`, `packages/`, `contracts/`, `solutions/`, `reporting/`, `warehouse/`, `infra/`, `mocks/`, `data/`, `tests/`.
7. Run the eval cases once on a throwaway repo (see `I-prompt-evaluation/eval-runbook.md`).
8. Fill the harness placeholders: Part A of the constitution draft, `glossary.yaml` (from the approved specs, each term approved by its owner), limits in `tool-policy.yaml` and retention in `memory-policy.yaml`. Follow `J-agentic-harness/governance/harness/rollout-checklist.md`.

## 7. Changing a frozen inventory

1. Raise a pull request under `prompt-change-control.md`. Say which type the file belongs to and why the existing files cannot cover the need.
2. Update `PROMPT-REGISTRY.yaml` and add an eval case for any new prompt.
3. Run `python3 tools/build_inventory.py`, then add a line to `CHANGELOG.md` and to the table below.
4. Product owner and tech lead approve. Folder H changes also need the security lead.

`python3 tools/build_inventory.py --check` fails if any file was added, removed or changed without this.

| Date | Version | Change | Approved by |
|---|---|---|---|
| 29 Nov 2026 | 2.1.0 | Inventory frozen (hybrid) | Pending — product owner, tech lead |
| 29 Nov 2026 | 2.2.0 | Type 14 added: agentic harness (folder J); A2, A5, preset constitution addition, eval cases and folder H protections updated | Pending — product owner, tech lead, security lead |
| 29 Nov 2026 | 2.3.0 | Readiness fixes: task-tick hashing, human-owned drafts, ID formats; install tool added | Pending — tech lead, security lead |
| 30 Nov 2026 | 2.4.0 | Type 15 added: standards, semantics and agentic governance (folder K). Types 4, 8, 9, 12 and 14 extended: ten path rules, five templates, three reviews, one hook and two CI checks, fifteen skills. Existing A2, B04, B08, C, E06, H and J files updated. Reason: `pack-alignment-review.md` | Pending — product owner, tech lead, architect, security lead, compliance owner |
| 30 Nov 2026 | 2.5.0 | Types 12, 14 and 15 extended: skill test cases, skill and register checks, hook tests, Copilot hooks, policy as code, harness-quality workflow, register schemas, tooling matrix, vetting policy. Skill template moved out of the skills folder. Reason: review against the Harness Tooling Matrix | Pending — tech lead, security lead |
| 30 Nov 2026 | 2.6.0 | No files added or removed. Integration catalogue rebuilt for 26 connectors; its schema, the connector standard, Microsoft guardrails, technology radar, connector skill and two path rules updated. Reason: Integration Simulation Specification v1.3 (draft), since superseded by v1.4 with no change to the connector inventory | Pending — architect, security lead |
| 30 Nov 2026 | 2.7.0 | Nine files added: readiness test report, Azure hosting standard, template D15, skill `mock-service-development` (five files), `protected_paths.py`; and the tool `run_regression.py`. Hooks, checks, CI, gate catalogue, guidance and templates updated. Reason: end-to-end test and audit, see `readiness-test-report.md` | Pending — product owner, tech lead, security lead, architect |
| 30 Nov 2026 | 2.7.1 | No files added or removed. Shell guard and protected paths extended for the orchestrator driver | Pending — tech lead, security lead |
| 30 Nov 2026 | 2.8.0 | No files added or removed. Charter and gate check allow a single approver under a recorded, dated waiver | Pending — product owner, tech lead, security lead |
| 30 Nov 2026 | 2.8.1 | No files added or removed. Gate check works without PyYAML; shell guard covers the driver's reset | Pending — tech lead, security lead |
| 30 Nov 2026 | 2.8.2 | No files added or removed. Tool policy edit paths for roadmap, reviews and notes; baseline status rule | Pending — tech lead, security lead |
| 30 Nov 2026 | 2.8.3 | No files added or removed. Worktree rule for agents; three review findings fixed in the constitution draft | Pending — tech lead, architect |
| 30 Nov 2026 | 2.8.4 | No files added or removed. Tool policy matched to what each Spec Kit stage has to do | Pending — security lead, tech lead |
| 30 Nov 2026 | 2.8.5 | No files added or removed. Gate check accepts the driver's feature id | Pending — tech lead |
| 1 Dec 2026 | 2.8.6 | No files added or removed. Implementer's shell rules filled in | Pending — security lead, tech lead |
| 1 Dec 2026 | 2.8.7 | No files added or removed. Rule for plan documents updated during implementation; guard covers rebind | Pending — tech lead, security lead |
| 1 Dec 2026 | 2.8.8 | No files added or removed. Traceability check accepts the driver's feature id | Pending — tech lead |
| 1 Dec 2026 | 2.8.9 | No files added or removed. Convergence runs when only expected approvals are stale | Pending — tech lead |
| 1 Dec 2026 | 2.8.10 | No files added or removed. Inert Write deny rules removed from the Claude Code settings | Pending — security lead |
| 1 Dec 2026 | 2.8.11 | No files added or removed. The stage-model wrapper is a protected path | Pending — security lead |
